"""Seite „Verlauf“: erledigte Aufgaben und Pull Requests, alle Branches und was wann aufgeräumt wurde (#421).

Ersetzt das alte GitHub-Fenster (bis v0.10.82) und führt dessen Verlaufsdatei weiter. Es wird nur gelesen; geschrieben wird
allein diese Datei im Datenordner. Sensible Projekte und Ordnerpfade verlassen den Server nicht.
"""
from __future__ import annotations

import hashlib
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path, PureWindowsPath
from typing import Any, Callable

from . import chat_inspektor, leitwarte_daten as ld, signale

LISTE_MAX = 60
ABGAENGE_MAX = 500
TAKT_SEKUNDEN = 600.0
_sperre = threading.Lock()


def _datei(repo: Path) -> Path:
    kennung = hashlib.sha256(str(repo.resolve()).encode()).hexdigest()[:16]
    return signale.daten_ordner() / "github-workflow" / f"{kennung}.json"


def _slug(repo: Path, runner: ld.Runner) -> str:
    adresse = runner(["git", "remote", "get-url", "origin"], repo).strip().removesuffix("/").removesuffix(".git")
    teile = adresse.replace(":", "/").split("/")
    if "github.com" not in adresse or len(teile) < 2 or not all(teile[-2:]):
        raise ValueError("origin zeigt nicht auf GitHub")
    return "/".join(teile[-2:])


def _lokal(repo: Path, runner: ld.Runner) -> list[str]:
    return runner(["git", "for-each-ref", "--format=%(refname:short)", "refs/heads"], repo).splitlines()


def _github(repo: Path, runner: ld.Runner) -> tuple[str, list[str]]:
    slug = _slug(repo, runner)
    return slug, runner(["gh", "api", "--paginate", f"repos/{slug}/branches?per_page=100", "--jq", ".[].name"], repo).splitlines()


def _bestand(repo: Path, runner: ld.Runner) -> tuple[dict[str, Any], list[str]]:
    """Branches und Arbeitsbäume, wie sie jetzt sind. Was nicht lesbar ist, fehlt und gilt nie als aufgeräumt."""
    quellen: dict[str, Callable[[], Any]] = {
        "lokal": lambda: _lokal(repo, runner), "github": lambda: _github(repo, runner),
        "baeume": lambda: ld.worktrees_lesen(repo, runner, lokal=True)}
    return _sammeln(quellen)


def _sammeln(quellen: dict[str, Callable[[], Any]]) -> tuple[dict[str, Any], list[str]]:
    ergebnis, fehler = {}, []
    with ThreadPoolExecutor(max_workers=len(quellen)) as pool:
        for name, lauf in {n: pool.submit(f) for n, f in quellen.items()}.items():
            try:
                ergebnis[name] = lauf.result()
            except Exception:  # noqa: BLE001 - jede Quelle scheitert einzeln, die Seite nennt sie
                fehler.append(name)
    return ergebnis, fehler


def _lesen(datei: Path) -> dict[str, Any]:
    try:
        daten = json.loads(datei.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"version": 1, "quellen": {}, "abgaenge": [], "zeit": ""}
    if (not isinstance(daten, dict) or daten.get("version") != 1 or not isinstance(daten.get("quellen"), dict)
            or not isinstance(daten.get("abgaenge"), list) or not isinstance(daten.get("zeit"), str)
            or not all(isinstance(a, dict) and isinstance(a.get("name"), str) for a in daten["abgaenge"])):
        raise ValueError("Verlaufsdatei ungültig")   # nie überschreiben, was wir nicht verstehen
    return daten


def _fortschreiben(repo: Path, bestand: dict[str, Any], jetzt: datetime) -> list[dict[str, str]]:
    """Vergleicht mit dem letzten Bestand: Was fehlt, wurde seitdem aufgeräumt."""
    stand: dict[str, dict[str, str]] = {}
    if "lokal" in bestand:
        stand["lokaler Branch"] = dict.fromkeys(bestand["lokal"], "")
    if "github" in bestand:
        slug, namen = bestand["github"]
        stand[f"Branch auf GitHub:{slug.casefold()}"] = dict.fromkeys(namen, "")
    if "baeume" in bestand:
        stand["Worktree"] = {b["pfad"]: b["branch"] for b in bestand["baeume"]}
    datei, zeit = _datei(repo), jetzt.astimezone(timezone.utc).isoformat()
    with _sperre:
        daten = _lesen(datei)
        if zeit <= daten["zeit"] or not stand:
            return daten["abgaenge"]
        for schluessel, aktuell in stand.items():
            vorher = daten["quellen"].get(schluessel, {})
            vorher = vorher if isinstance(vorher, dict) else dict.fromkeys(vorher, "")
            daten["abgaenge"][:0] = [{"art": schluessel.partition(":")[0], "name": n, "beobachtet": zeit, "branch": vorher[n]}
                                     for n in sorted(vorher.keys() - aktuell.keys())]
            daten["quellen"][schluessel] = aktuell
        daten.update(zeit=zeit, abgaenge=daten["abgaenge"][:ABGAENGE_MAX])
        signale._atomar_schreiben(datei, json.dumps(daten, ensure_ascii=False, indent=2))
        return daten["abgaenge"]


def _projekt(labels: list[dict[str, Any]]) -> str:
    return next((n.removeprefix("projekt:") for n in (str(l.get("name", "")) for l in labels) if n.startswith("projekt:")), "")


def _gh(art: str, felder: str, repo: Path, runner: ld.Runner) -> list[dict[str, Any]]:
    return json.loads(runner(["gh", art, "list", "--state", "closed", "--limit", str(LISTE_MAX),
                              "--search", "sort:updated-desc", "--json", felder], repo) or "[]")


def _aufgaben(repo: Path, runner: ld.Runner) -> list[dict[str, Any]]:
    return sorted(({"nummer": i.get("number"), "titel": i.get("title", ""), "zeit": i.get("closedAt") or "",
                    "projekt": _projekt(i.get("labels") or []), "url": ld._github_url(i.get("url"))}
                   for i in _gh("issue", "number,title,labels,closedAt,url", repo, runner)), key=lambda e: e["zeit"], reverse=True)


def _prs(repo: Path, runner: ld.Runner) -> list[dict[str, Any]]:
    return sorted(({"nummer": p.get("number"), "titel": p.get("title", ""), "zeit": p.get("closedAt") or "",
                    "gemergt": bool(p.get("mergedAt")), "projekt": ld.projekt_aus_branch(p.get("headRefName", "")),
                    "url": ld._github_url(p.get("url"))}
                   for p in _gh("pr", "number,title,headRefName,mergedAt,closedAt,url", repo, runner)),
                  key=lambda e: e["zeit"], reverse=True)


def _branches(bestand: dict[str, Any]) -> list[dict[str, Any]]:
    hier, github = set(bestand.get("lokal", ())), set(bestand.get("github", ("", ()))[1])
    baum = {b["branch"]: b["name"] for b in bestand.get("baeume", ()) if b["branch"]}
    return [{"name": n, "projekt": ld.projekt_aus_branch(n), "pc": n in hier or n in baum, "github": n in github, "baum": baum.get(n, "")}
            for n in sorted((hier | github | set(baum)) - {"main"})]


def _abgang(a: dict[str, str]) -> dict[str, str]:
    ordner = PureWindowsPath(a["name"]).name if a.get("art") == "Worktree" else ""
    branch = str(a.get("branch") or "") if ordner else a["name"]
    projekt = ld.projekt_aus_branch(branch) or ordner.removeprefix("wt-")
    return {"art": {"Worktree": "Arbeitsbaum", "lokaler Branch": "Branch auf dem PC"}.get(a.get("art", ""), str(a.get("art", ""))),
            "name": ordner or a["name"], "branch": branch if ordner else "", "zeit": str(a.get("beobachtet", "")), "projekt": projekt}


def _offen(eintraege: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Ohne sensible Projekte: am Projekt, am Branch, am Ordnernamen und am Titel erkannt."""
    def sensibel(e: dict[str, Any]) -> bool:
        ordner = str(e.get("baum") or e.get("name") or "").removeprefix("wt-")
        return (any(ld._sensibel(p) for p in (e.get("projekt", ""), ordner, ld.projekt_aus_branch(ordner)))
                or chat_inspektor._ist_sensibler_kontext(e.get("titel")))
    return [e for e in eintraege if not sensibel(e)]


def daten(repo: Path | None = None, *, runner: ld.Runner = ld._ausfuehren, jetzt: datetime | None = None) -> dict[str, Any]:
    repo = repo or ld.repo_wurzel()
    teile, fehler = _sammeln({"aufgaben": lambda: _aufgaben(repo, runner), "prs": lambda: _prs(repo, runner),
                              "bestand": lambda: _bestand(repo, runner)})
    bestand, luecken = teile.get("bestand", ({}, []))
    fehler += luecken
    abgaenge: list[dict[str, str]] = []
    try:
        abgaenge = [_abgang(a) for a in _fortschreiben(repo, bestand, jetzt or datetime.now(timezone.utc))]
    except (OSError, ValueError):
        fehler.append("aufgeraeumt")
    return {"aufgaben": _offen(teile.get("aufgaben", [])), "prs": _offen(teile.get("prs", [])),
            "branches": _offen(_branches(bestand)), "aufgeraeumt": _offen(abgaenge), "fehler": sorted(set(fehler))}


def beobachten(stop: threading.Event, repo: Path | None = None, *, runner: ld.Runner = ld._ausfuehren,
               takt_s: float = TAKT_SEKUNDEN) -> None:
    """Läuft im Webserver mit, damit auch Aufgeräumtes erscheint, das zwischen zwei Besuchen der Seite kam und ging."""
    while not stop.wait(takt_s):
        try:
            ziel = repo or ld.repo_wurzel()
            _fortschreiben(ziel, _bestand(ziel, runner)[0], datetime.now(timezone.utc))
        except Exception:  # noqa: BLE001 - der Verlauf ist Beiwerk und darf den Webserver nie stören
            continue
