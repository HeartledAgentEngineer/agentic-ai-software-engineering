"""Datenquelle der Web-Leitwarte (Epic #383, Schritt W1 / Issue #384).

Bündelt in einem Datensatz, was das Board zeigt: Themen (aus der Statusübersicht), Worktrees,
offene Pull Requests, offene Issues und die Harness-Wechsel je Thema (Zeitachse aus
`protokoll.jsonl`). Die Daten kommen aus `git worktree list --porcelain` und
`gh … --json` (Ergebnis 60 s zwischengespeichert, damit das Board beim Aktualisieren GitHub nicht
überlastet).

Datenschutz: Von Worktrees wird nur der Ordnername gezeigt, nie der volle Pfad. Worktrees, PRs und
Issues eines sensiblen Projekts (`chat_inspektor.ist_sensibles_thema`) erscheinen nur als Anzahl.
Scheitert eine Quelle, steht das in `fehler`; die übrigen Quellen werden trotzdem geliefert.

`Vorhalter` (#96): Der Server hält den letzten Datensatz vor. Jede Anfrage bekommt ihn sofort (mit
`stand_alter_s`); ist er älter als `max_alter_s`, wird er in einem Hintergrund-Faden erneuert — nie
zwei Läufe gleichzeitig. Nur der allererste Abruf wartet auf die Daten.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from . import chat_inspektor, leitwarte_aktivitaet, leitwarte_bindung, leitwarte_technik as lt, protokoll, signale, umgebungsvariablen
from .entscheidungen import atomar_schreiben

Runner = Callable[[list[str], Path], str]
GH_CACHE_SEKUNDEN = 60.0
GH_NACHLADEN_BIS = 180.0       # so lange gilt der letzte Stand, während GitHub im Hintergrund neu gefragt wird (#444)
GH_LIMIT = 60
GH_FRIST_SEKUNDEN = 12.0

_cache: dict[tuple[str, ...], tuple[float, Any, str]] = {}
_cache_sperre = threading.Lock()


def _sicherung(schluessel: tuple[str, ...]) -> Path:
    """Datei des letzten guten Stands (#357). Andere Felder oder ein anderes Repo ergeben eine andere Datei."""
    kennung = hashlib.sha256("\0".join(schluessel).encode("utf-8")).hexdigest()[:12]
    return signale.daten_ordner() / f"leitwarte_gh_{schluessel[1]}_{kennung}.json"


def _sichern(schluessel: tuple[str, ...], daten: list[dict[str, Any]]) -> None:
    try:
        atomar_schreiben(_sicherung(schluessel), json.dumps(
            {"zeit": datetime.now(timezone.utc).isoformat(timespec="seconds"), "daten": daten}, ensure_ascii=False))
    except OSError:
        pass   # Die Sicherung ist nur ein Rückhalt: Die frische Liste gilt auch ohne sie.


def _gesichert(schluessel: tuple[str, ...]) -> tuple[str, list[dict[str, Any]]] | None:
    try:
        stand = json.loads(_sicherung(schluessel).read_text(encoding="utf-8"))
        zeit, daten = stand["zeit"], stand["daten"]
        datetime.fromisoformat(zeit)
        if isinstance(daten, list) and all(isinstance(d, dict) for d in daten):
            return zeit, daten
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None

_BRANCH_MUSTER = re.compile(r"^(?:[a-z]+/)?([a-z0-9]+(?:-ai)?)(?:-|$)")


def _ausfuehren(befehl: list[str], cwd: Path) -> str:
    # #191: kein Konsolenfenster bei jedem Board-Takt (Windows), kurze Frist statt 30 s Haenger.
    return subprocess.run(
        befehl, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=GH_FRIST_SEKUNDEN, check=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    ).stdout


def projekt_aus_branch(branch: str) -> str:
    """`fix/orbitdesk-x` → `orbitdesk`, `feat/personal-ai-y` → `personal-ai`; ohne Muster leer."""
    kurz = (branch or "").removeprefix("refs/heads/")
    if "/" in kurz:
        kurz = kurz.split("/", 1)[1]
    treffer = _BRANCH_MUSTER.match(kurz)
    return treffer.group(1) if treffer else ""


_BRANCH_ALIASSE = {"personal-ai": "personal-ai-agent"}   # Branch-Kürzel → Themenname


def _sensibel(projekt: str) -> bool:
    return bool(projekt) and chat_inspektor.ist_sensibles_thema(_BRANCH_ALIASSE.get(projekt, projekt))


def anzahl_dateien(roh: bytes) -> int:
    """Git porcelain -z liefert bei Umbenennung/Kopie einen zweiten Namen."""
    felder = iter(roh.split(b"\0"))
    anzahl = 0
    for feld in felder:
        if not feld:
            continue
        anzahl += 1
        if b"R" in feld[:2] or b"C" in feld[:2]:
            next(felder, None)
    return anzahl


COMMITS_MAX, COMMIT_DATEIEN_MAX = 60, 80
GIT_FRIST_SEKUNDEN = 8        # bei ausgelastetem PC dauerten die Abfragen fast 4 s
_letzter_arbeitsstand: dict[tuple[str, str], tuple[str, dict]] = {}


def _zuletzt_geaendert(pfad: Path, roh: bytes) -> str:
    """Wann eine der ungesicherten Dateien zuletzt geändert wurde (#444), höchstens 200 Dateien. Leer, wenn nicht lesbar."""
    zeiten = []
    for feld in [f for f in roh.split(b"\0") if len(f) > 3][:200]:
        try:
            zeiten.append((pfad / feld[3:].decode("utf-8")).stat().st_mtime)
        except (OSError, ValueError):       # gelöscht, umbenannt oder kein Pfad
            continue
    return datetime.fromtimestamp(max(zeiten), timezone.utc).isoformat() if zeiten else ""


def _git(pfad: Path, *args: str) -> bytes:
    return subprocess.run(
        ["git", "--no-optional-locks", *args], cwd=pfad, capture_output=True,
        check=True, timeout=GIT_FRIST_SEKUNDEN, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    ).stdout


def _commits(pfad: Path, anzahl: int, *mehr: str) -> list[dict[str, Any]]:
    """Eigene Commits eines Branches, neueste zuerst, ohne Zusammenführungen. Mit `--name-only` samt Dateien."""
    roh = _git(pfad, "log", "-z", f"-{anzahl}", "--no-merges", "--format=%x1e%h%x1f%cI%x1f%s%x1f", *mehr,
               "HEAD", "--not", "refs/remotes/origin/main").decode("utf-8", "replace")
    liste = []
    for block in roh.split("\x1e")[1:]:
        kurz, zeit, betreff, dateien = block.split("\x1f", 3)
        liste.append(dict(kurz=kurz, zeit=zeit, betreff=betreff[:200], dateien=[d for d in dateien.strip("\0\n").split("\0") if d]))
    return liste


def commits_der_aufgabe(repo: Path, name: str, runner: Runner = _ausfuehren) -> dict[str, Any]:
    """Alle Commits eines Arbeitsordners samt Dateien (#451). Der Aufrufer nennt nur den Ordnernamen, nie einen Pfad."""
    leer: dict[str, Any] = {"commits": [], "ordner": "", "mehr": 0}
    baeume = worktrees_lesen(repo, runner, lokal=True)
    technik = lt.eigene(baeume, _sensibel)      # #539: Code des Personal AI Agent ist frei, andere gesperrte Themen nicht
    offen, _ = _filtern(baeume)
    ziel = next((w for w in offen + technik if w["name"] == name and w.get("branch") not in ("", "main", "detached")), None)
    if ziel is None:
        return dict(leer, grund="Zu diesem Ordner gibt es gerade keine Aufgabe.")
    try:
        commits = _commits(Path(ziel["pfad"]), COMMITS_MAX + 1, "--name-only")
    except (OSError, ValueError, subprocess.SubprocessError):
        return dict(leer, grund="Die Commits ließen sich gerade nicht lesen.")
    mehr, commits = len(commits) > COMMITS_MAX, commits[:COMMITS_MAX]
    eltern = [d.rpartition("/")[0].split("/") for c in commits for d in c["dateien"] if "/" in d]
    gemeinsam = "/".join(os.path.commonprefix(eltern)) if eltern else ""
    for c in commits:
        c["dateien_anzahl"] = len(c["dateien"])
        c["dateien"] = [d.removeprefix(gemeinsam + "/") if gemeinsam else d for d in c["dateien"][:COMMIT_DATEIEN_MAX]]
    return {"commits": commits, "ordner": gemeinsam, "mehr": mehr, "grund": "" if commits else "Noch keine Commits."}


def arbeitsstand(pfad: Path, branch: str) -> dict:
    """Nur lokale Git-Daten. Keine Dateinamen, kein Fetch, keine Index-Aktualisierung.

    `eigene` zählt Commits, die noch nicht in main sind: Daran erkennt die Leitwarte angefangene Arbeit (#369).
    `commits` nennt die letzten drei davon mit Zeit und Betreff (#451).
    Antwortet Git nicht rechtzeitig, gilt der letzte Stand mit seiner Uhrzeit (`git_zeit`).
    """
    def git(*args):
        return _git(pfad, *args)

    schluessel = (str(pfad), branch)
    try:
        if pfad.drive.lower() == "p:" or pfad.drive.startswith("\\\\") or pfad.is_symlink():
            return {}
        roh = git("status", "--porcelain=v1", "-z", "--untracked-files=all")
        lokal = int(git("rev-list", "--count", "HEAD", "--not", "--remotes=origin"))
        eigene = int(git("rev-list", "--count", "HEAD", "--not", "refs/remotes/origin/main"))
        if git("branch", "--show-current").decode().strip() != branch:
            return {}
        stand = dict(ungesichert=anzahl_dateien(roh), ungepusht=lokal, eigene=eigene)
        if stand["ungesichert"]:
            stand["geaendert"] = _zuletzt_geaendert(pfad, roh)
        if eigene:
            stand["commits"] = [dict(zeit=c["zeit"], betreff=c["betreff"]) for c in _commits(pfad, 3)]
        _letzter_arbeitsstand[schluessel] = (datetime.now(timezone.utc).isoformat(), stand)
        return dict(stand)
    except subprocess.TimeoutExpired:
        zeit, alt = _letzter_arbeitsstand.get(schluessel, ("", {}))
        return dict(alt, git_zeit=zeit) if alt else {}
    except (OSError, ValueError, subprocess.SubprocessError):
        return {}


def worktrees_lesen(repo: Path, runner: Runner = _ausfuehren, *, lokal: bool = False) -> list[dict[str, str]]:
    """Worktrees als `{name, branch, projekt}`; `name` ist nur der letzte Ordnername."""
    eintraege: list[dict[str, str]] = []
    aktuell: dict[str, str] = {}
    for zeile in runner(["git", "worktree", "list", "--porcelain"], repo).splitlines() + [""]:
        if not zeile.strip():
            if aktuell.get("pfad"):
                branch = aktuell.get("branch", "")
                eintraege.append({
                    "name": Path(aktuell["pfad"]).name,
                    **({"pfad": aktuell["pfad"]} if lokal else {}),
                    "branch": branch,
                    "projekt": projekt_aus_branch(branch),
                    **({"gesperrt": True} if aktuell.get("gesperrt") else {}),
                })
            aktuell = {}
        elif zeile.startswith("worktree "):
            aktuell["pfad"] = zeile[len("worktree "):].strip()
        elif zeile.split(" ", 1)[0] in ("prunable", "locked"):
            aktuell["gesperrt"] = "ja"
        elif zeile.startswith("branch "):
            aktuell["branch"] = zeile[len("branch "):].strip().removeprefix("refs/heads/")
    return eintraege


_laedt: set[tuple[str, ...]] = set()


def _nachladen(schluessel, art, felder, repo, runner, uhr, zustand, limit, sichern) -> None:
    """Eine Liste im Hintergrund erneuern. Scheitert es, fragt der nächste Lauf nach Ablauf der Frist selbst und meldet es."""
    try:
        _gh_json(art, felder, repo, runner, uhr, zustand, limit, (lambda *_: None) if sichern else None, frisch=True)
    except Exception:  # noqa: BLE001 - der alte Stand bleibt stehen
        pass
    finally:
        with _cache_sperre:
            _laedt.discard(schluessel)


def _gh_json(art: str, felder: str, repo: Path, runner: Runner, uhr: Callable[[], float],
             zustand: str = "open", limit: int = GH_LIMIT,
             bei_alt: Callable[[str, Exception], None] | None = None, frisch: bool = False,
             abruf: list[str] | None = None) -> list[dict[str, Any]]:
    schluessel = (str(repo), art, felder, zustand, str(limit))
    jetzt = uhr()
    with _cache_sperre:
        treffer = _cache.get(schluessel)
        if treffer is not None and jetzt - treffer[0] < GH_CACHE_SEKUNDEN:
            if abruf is not None:
                abruf.append(treffer[2])
            return treffer[1]
        if treffer is not None and not frisch and runner is _ausfuehren and jetzt - treffer[0] < GH_NACHLADEN_BIS:
            if schluessel not in _laedt:
                _laedt.add(schluessel)
                threading.Thread(target=_nachladen, args=(schluessel, art, felder, repo, runner, uhr, zustand, limit, bei_alt is not None),
                                 daemon=True).start()
            if abruf is not None:
                abruf.append(treffer[2])
            return treffer[1]
    try:
        while True:
            daten = json.loads(runner(["gh", art, "list", "--state", zustand, "--limit", str(limit),
                                       "--json", felder], repo) or "[]")
            if art != "issue" or len(daten) < limit:
                break
            # gh paginiert intern. Erst eine unvollständige letzte Seite belegt das Ende.
            limit *= 2
    except Exception as exc:  # noqa: BLE001 - gh haengt/kaputt: alten Stand behalten, sonst Fehler melden
        with _cache_sperre:
            alt = _cache.get(schluessel)
        # Nur offene Listen melden ihr Alter und duerfen deshalb nach einem Neustart von der Platte kommen (#357).
        gesichert = _gesichert(schluessel) if bei_alt else None
        if alt is None and gesichert is None:
            raise
        if bei_alt:
            bei_alt(alt[2] if alt else gesichert[0], exc)
        return alt[1] if alt else gesichert[1]
    with _cache_sperre:
        zeit = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
        _cache[schluessel] = (jetzt, daten, zeit)
    if abruf is not None:
        abruf.append(zeit)
    if bei_alt:
        _sichern(schluessel, daten)
    return daten


def github_verwerfen(repo: Path) -> None:
    """Vor dem Knopf „Aktualisieren“ (#434): alle Listen neu holen. Der letzte Stand bleibt als Rückfall liegen."""
    with _cache_sperre:
        for schluessel, eintrag in list(_cache.items()):
            if schluessel[0] == str(repo) and len(schluessel) == 5:
                _cache[schluessel] = (float("-inf"), eintrag[1], eintrag[2])


def issues_verwerfen() -> None:
    """Nach einer eigenen Änderung die offenen Issues beim nächsten Abruf neu holen (#392)."""
    with _cache_sperre:
        for schluessel in [k for k in _cache if len(k) > 1 and k[1] == "issue"]:
            _cache.pop(schluessel, None)


def _github_url(wert: Any) -> str:
    """Nur echte GitHub-Links durchreichen (die Seite setzt sie als `href`)."""
    url = str(wert or "")
    return url if url.startswith("https://github.com/") else ""


_CI_ROT = {"FAILURE", "TIMED_OUT", "CANCELLED", "ACTION_REQUIRED", "ERROR", "STARTUP_FAILURE"}
_CI_LAEUFT = {"IN_PROGRESS", "QUEUED", "PENDING", "WAITING", "REQUESTED", "EXPECTED"}


def ci_zustand(rollup: Any) -> str:
    """CI-Stand eines PR aus `statusCheckRollup`: rot, laeuft, gruen oder leer (keine Checks)."""
    if not isinstance(rollup, list) or not rollup:
        return ""
    ergebnisse = []
    for check in rollup:
        if not isinstance(check, dict):
            continue
        ergebnis = str(check.get("conclusion") or check.get("state") or "").upper()
        status = str(check.get("status") or "").upper()
        ergebnisse.append((ergebnis, status))
    if any(e in _CI_ROT for e, _ in ergebnisse):
        return "rot"
    if any(s in _CI_LAEUFT or e in _CI_LAEUFT or (not e and s != "COMPLETED") for e, s in ergebnisse):
        return "laeuft"
    return "gruen"


_MERGE_ZUSTAND = {"CLEAN": "bereit", "HAS_HOOKS": "bereit", "UNSTABLE": "bereit", "BEHIND": "nachziehen",
                  "BLOCKED": "blockiert", "DIRTY": "konflikt", "DRAFT": "entwurf"}


def merge_zustand(roh: Any) -> str:
    """GitHub-`mergeStateStatus` → bereit, nachziehen (main fehlt), blockiert, konflikt, entwurf oder unbekannt."""
    return _MERGE_ZUSTAND.get(str(roh or "").upper(), "unbekannt")


DARF_LANDEN = "darf landen, der zuständige Chat führt zusammen"


def in_main_enthalten(repo: Path, oid: Any, runner: Runner = _ausfuehren) -> bool:
    """Liegt der Commit schon im örtlich bekannten `origin/main`? Im Zweifel nein (#378)."""
    if not re.fullmatch(r"[0-9a-f]{40}", str(oid or "")):
        return False
    try:
        runner(["git", "merge-base", "--is-ancestor", str(oid), "refs/remotes/origin/main"], repo)
        return True
    except Exception:  # noqa: BLE001 - Exit 1 heißt „nicht enthalten“, alles andere ist unbekannt
        return False


def _stand_text(zeit: str) -> str:
    try:
        wann = datetime.fromisoformat(zeit).astimezone()
    except (TypeError, ValueError):
        return "Alter Stand"
    heute = wann.date() == datetime.now().astimezone().date()
    return "Stand von " + wann.strftime("%H:%M" if heute else "%d.%m. %H:%M")


def landestand(p: dict[str, Any], alt_seit: str | None = None) -> dict[str, Any]:
    """Was für die Landung gilt, was fehlt und der nächste erlaubte Schritt (#427). `frei` heißt: gehört in die Landereihe.

    Ein grüner Haken allein reicht nie. Alles, was GitHub nicht belegt, steht als unbekannt da.
    """
    ci, merge = p.get("ci"), p.get("merge", "unbekannt")
    entwurf = bool(p.get("entwurf")) or merge == "entwurf"
    if merge == "gelandet":
        return {"stand": ["schon in main"], "schritt": "Arbeitsordner und Branch aufräumen", "frei": False}
    hinter = merge == "nachziehen"
    punkte = [  # (trifft zu, Text, Schritt oder leer); der erste Schritt gewinnt
        (merge == "konflikt", "Konflikt mit main", "Konflikt im Arbeitsordner lösen, danach prüft GitHub neu"),
        (ci == "rot", "Prüfung fehlgeschlagen", "Ursache beheben und neu hochladen"),
        (entwurf, "Entwurf", "Fertig bauen, dann auf GitHub als bereit melden"),
        (ci == "laeuft", "Prüfung läuft", "Prüfung abwarten"),
        (bool(p.get("freigabe_fehlt")), "Freigabe fehlt", "Freigabe auf GitHub geben"),
        (not ci, "keine Prüfung gefunden", "Prüfung auf GitHub starten"),
        (merge == "blockiert" and ci == "gruen" and not p.get("freigabe_fehlt"), "Pflichtprüfung fehlt", "Fehlende Pflichtprüfung auf GitHub starten"),
        (merge not in ("konflikt", "nachziehen", "blockiert", "bereit", "entwurf"), "Merge-Stand unbekannt", "Stand neu lesen"),
        (hinter, "hinter main", ""),
        (ci == "gruen", "Prüfung grün, aber für ein älteres main" if hinter else "Prüfung grün", ""),
    ]
    stand = [text for gilt, text, _ in punkte if gilt]
    schritt = next((s for gilt, _, s in punkte if gilt and s), "")
    frei = not schritt
    if frei:
        schritt = "Branch aktualisieren, danach prüft GitHub neu" if hinter else "Zusammenführen"
    if alt_seit is not None:
        stand, schritt = [_stand_text(alt_seit) + ", GitHub antwortet nicht", *stand], "Stand neu lesen"
    return {"stand": stand, "schritt": schritt, "frei": frei}


def landereihe(prs: list[dict[str, Any]], alt_seit: str | None = None) -> list[dict[str, Any]]:
    """Landewarteschlange (#121): CI-grüne PRs landen nacheinander, weil `main` strikt geschützt ist.

    Platz 1 ist der älteste landefähige PR (bereit vor nachziehen, dann nach Nummer). Nach jeder Landung müssen die
    übrigen `main` nachziehen, bevor sie landen dürfen – deshalb immer nur einer zugleich.

    `alt_seit` (#378): GitHub antwortet nicht, die Liste stammt von dieser Zeit. Dann verspricht die Reihe keine Landung.
    """
    kandidaten = [p for p in prs if landestand(p)["frei"]]      # nie ein Entwurf, Konflikt oder unbekannter Stand (#427)
    kandidaten.sort(key=lambda p: (p.get("merge") != "bereit", p.get("nummer") or 0))
    reihe = []
    for platz, p in enumerate(kandidaten, start=1):
        merge = p.get("merge", "unbekannt")
        if alt_seit is not None:
            hinweis = _stand_text(alt_seit) + ", GitHub antwortet nicht. Freigabe unbekannt"
        elif platz == 1:
            hinweis = DARF_LANDEN if merge == "bereit" else "erst main nachziehen, dann neu prüfen, dann landen"
        else:
            hinweis = f"wartet auf Platz {platz - 1}; danach main nachziehen"
        reihe.append({"nummer": p.get("nummer"), "platz": platz, "merge": merge, "hinweis": hinweis,
                      "projekt": p.get("projekt", ""), "alt": alt_seit is not None})
    return reihe


def landezustand(p: dict[str, Any]) -> str:
    """Wie `landestand`, aber als fester Code für die Wache (#432). Was nie wecken darf, steht vor der Prüfung."""
    ci, merge = p.get("ci"), p.get("merge", "unbekannt")
    regeln = [
        (merge == "gelandet", "gelandet"), (bool(p.get("entwurf")) or merge == "entwurf", "entwurf"), (merge == "konflikt", "konflikt"),
        (bool(p.get("freigabe_fehlt")), "freigabe_fehlt"), (ci == "rot", "rot"), (ci == "laeuft", "laeuft"), (not ci, "keine_pruefung"),
        (merge == "blockiert", "pflicht_fehlt"), (merge == "nachziehen", "main_fehlt"), (merge == "bereit" and ci == "gruen", "gruen"),
    ]
    return next((code for gilt, code in regeln if gilt), "unbekannt")


PR_FELDER = ("number,title,headRefName,isDraft,updatedAt,url,statusCheckRollup,mergeStateStatus,reviewDecision,headRefOid,"
             "isCrossRepository,baseRefName,author")


def pr_eintrag(p: dict[str, Any]) -> dict[str, Any]:
    return {
        "nummer": p.get("number"),
        "titel": p.get("title", ""),
        "branch": p.get("headRefName", ""),
        "entwurf": bool(p.get("isDraft")),
        "aktualisiert": p.get("updatedAt", ""),
        "projekt": projekt_aus_branch(p.get("headRefName", "")),
        "url": _github_url(p.get("url")),
        "ci": ci_zustand(p.get("statusCheckRollup")),
        "merge": merge_zustand(p.get("mergeStateStatus")),
        # #343: BLOCKED allein sagt nicht, warum - eine fehlende Freigabe belegt nur GitHubs Freigabestatus
        "freigabe_fehlt": p.get("reviewDecision") in ("REVIEW_REQUIRED", "CHANGES_REQUESTED"),
        "oid": p.get("headRefOid", ""),
        # #432: Die Wache weckt nur für eigene Branches nach main
        "fremd": p.get("isCrossRepository"),
        "ziel": p.get("baseRefName", ""),
        "autor": (p.get("author") or {}).get("login", ""),
    }


def prs_lesen(repo: Path, runner: Runner = _ausfuehren, uhr: Callable[[], float] = time.monotonic,
              bei_alt: Callable[[str, Exception], None] | None = None, abruf: list[str] | None = None) -> list[dict[str, Any]]:
    return [pr_eintrag(p) for p in _gh_json("pr", PR_FELDER, repo, runner, uhr, bei_alt=bei_alt, abruf=abruf)]


_KURZ_ABSCHNITT = re.compile(r"^#{2,3}[ \t]*Kurzfassung[ \t]*$(.*?)(?=^#{1,3}[ \t]|\Z)", re.M | re.S | re.I)


def kurzfassung(text: Any) -> dict[str, Any] | None:
    """Abschnitt „Kurzfassung“ einer GitHub-Aufgabe: worum es geht, was es bringt, wie es funktioniert, Plan und
    Testkriterien mit Haken (#395, #481). Ohne den Abschnitt zählen `**Ziel:**` und die Haken der ganzen Aufgabe."""
    alles = str(text or "").replace("\r\n", "\n")
    treffer = _KURZ_ABSCHNITT.search(alles)
    abschnitt = treffer.group(1) if treffer else alles

    def glatt(wert: str, laenge: int) -> str:
        wert = re.sub(r"\s+", " ", re.sub(r"[*`]", "", wert)).strip()
        return wert if len(wert) <= laenge else wert[:laenge - 1].rstrip() + "…"

    def satz(frage: str) -> str:
        zeile = re.search(rf"^\*\*{re.escape(frage)}\*\*[ \t]*(\S.*)$", abschnitt, re.M | re.I)
        return glatt(zeile.group(1), 280) if zeile else ""

    def haken(teil: str, hoechstens: int) -> list[dict[str, Any]]:
        return [{"text": glatt(schritt, 160), "fertig": h != " "}
                for h, schritt in re.findall(r"^[-*] \[([ xX])\][ \t]+(.+)$", teil, re.M)][:hoechstens]

    # Alles nach der Zeile „Testkriterien“ gehört zu den Kriterien, davor zum Plan.
    teile = re.split(r"^(?:\*\*|#{2,4}[ \t]*)Testkriterien:?(?:\*\*)?:?[ \t]*$", abschnitt, maxsplit=1, flags=re.M | re.I)
    ergebnis = {"worum": satz("Worum geht es?") or satz("Ziel:"), "davon": satz("Was hast du davon?"),
                "wie": satz("Wie funktioniert es?"), "plan": haken(teile[0], 7),
                "test": haken(teile[1], 7) if len(teile) > 1 else []}
    return ergebnis if any(ergebnis.values()) else None


def issues_lesen(repo: Path, runner: Runner = _ausfuehren, uhr: Callable[[], float] = time.monotonic,
                 bei_alt: Callable[[str, Exception], None] | None = None) -> list[dict[str, Any]]:
    roh = _gh_json("issue", "number,title,body,labels,createdAt,updatedAt,url", repo, runner, uhr, limit=100, bei_alt=bei_alt)
    return [{
        "nummer": i.get("number"),
        "titel": i.get("title", ""),
        "kurz": kurzfassung(i.get("body")),
        "labels": [l.get("name", "") for l in i.get("labels") or []],
        "erstellt": i.get("createdAt", ""),
        "aktualisiert": i.get("updatedAt", ""),
        "url": _github_url(i.get("url")),
    } for i in roh]


GELANDET_LIMIT = 12


def gelandet_lesen(repo: Path, runner: Runner = _ausfuehren,
                   uhr: Callable[[], float] = time.monotonic) -> list[dict[str, Any]]:
    """Zuletzt gemergte Pull Requests (Spalte „Gelandet“ und Lichter am Dock)."""
    roh = _gh_json("pr", "number,title,headRefName,mergedAt,url", repo, runner, uhr,
                   zustand="merged", limit=GELANDET_LIMIT)
    return [{
        "nummer": p.get("number"),
        "titel": p.get("title", ""),
        "branch": p.get("headRefName", ""),
        "gemergt": p.get("mergedAt", ""),
        "projekt": projekt_aus_branch(p.get("headRefName", "")),
        "url": _github_url(p.get("url")),
    } for p in roh]


def kontingente_lesen(staende_fn: Callable[[], dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """Kontingent je Harness für die Energieleiste (Zustand, höchster Prozentwert, Reset, Grund)."""
    if staende_fn is None:
        from . import kaskade
        staende_fn = kaskade.alle_verfuegbarkeiten
    ergebnis = []
    for harness, stand in staende_fn().items():
        reset = getattr(stand, "reset", None)
        prozent = getattr(stand, "max_prozent", None)
        ergebnis.append({
            "harness": harness,
            "zustand": str(getattr(stand, "zustand", "") or "UNBEKANNT").upper(),   # kaskade liefert klein
            "prozent": float(prozent) if isinstance(prozent, (int, float)) else None,
            "reset": reset.isoformat() if reset is not None else "",
            "grund": str(getattr(stand, "grund", ""))[:120],
        })
    return ergebnis


def _abo_harness(name: str) -> str:
    n = (name or "").strip().lower()
    if "claude" in n:
        return "claude"
    if "codex" in n:
        return "codex"
    if "gemini" in n or "antigravity" in n or "agy" in n:
        return "agy"
    return "hermes"


def abos_lesen(aufnehmen_fn: Callable[[], Any] | None = None) -> list[dict[str, Any]]:
    """1:1-Übernahme aller 5h- und Wochen-Kontingentbalken aus `uebersicht_modell.aufnehmen()`."""
    if aufnehmen_fn is None:
        from . import uebersicht_modell
        aufnehmen_fn = uebersicht_modell.aufnehmen
    snap = aufnehmen_fn()
    ergebnis: list[dict[str, Any]] = []
    for abo in getattr(snap, "abos", ()):
        harness = _abo_harness(abo.name)
        anzeige_name = "Antigravity" if harness == "agy" else abo.name
        balken = [
            {
                "fenster": b.fenster,
                "prozent": int(b.prozent),
                "text": b.text,
                "farbe": b.farbe,
                "reset": b.reset,
                "bekannt": bool(b.bekannt),
            }
            for b in abo.balken
        ]
        ergebnis.append({
            "harness": harness,
            "name": anzeige_name,
            "gemessen": abo.gemessen or "",
            "stand": abo.stand.isoformat() if getattr(abo, "stand", None) else "",   # Alter der Messung an der Karte
            "fehler": abo.fehler or "",
            "messfehler": abo.messfehler or "",
            "balken": balken,
        })
    return ergebnis


def kosten_lesen(basis: Path | None = None) -> dict[str, Any]:
    """Liest die bestehenden API- und Hermes-Kosten 1:1 aus `kosten_budget` (je Projekt und je Modell)."""
    from . import kosten_budget
    ordner = kosten_budget.kosten_ordner(basis)
    je_modell: dict[str, dict[str, Any]] = {}
    je_projekt: list[dict[str, Any]] = []
    gesamt_usd = 0.0
    gesamt_tokens = 0
    sensibel_usd = 0.0
    woche_usd = 0.0
    woche_tokens = 0
    jetzt = datetime.now(timezone.utc)

    def _frisch(zeit: str) -> bool:
        try:
            return (jetzt - datetime.fromisoformat(zeit)).days < 7
        except (TypeError, ValueError):
            return False

    if not ordner.is_dir():
        return {"gesamt_usd": 0.0, "gesamt_tokens": 0, "woche_usd": 0.0, "woche_tokens": 0,
                "je_projekt": [], "je_modell": {}, "sensibel_usd": 0.0}

    for pfad in sorted(ordner.glob("*.json")):
        if pfad.name.endswith("_historie.json"):
            continue
        thema = pfad.stem
        try:
            st = kosten_budget.budget_status_lesen(thema, basis)
        except Exception:  # noqa: BLE001
            continue
        hist = ordner / f"{thema}_historie.jsonl"
        if hist.is_file():
            try:
                with hist.open(encoding="utf-8", errors="replace") as f:
                    for zeile in f:
                        if not zeile.strip():
                            continue
                        try:
                            eintrag = json.loads(zeile)
                            mod = str(eintrag.get("modell") or "unbekannt").strip()
                            k_usd = float(eintrag.get("kosten_usd", 0.0) or 0.0)
                            toks = (
                                int(eintrag.get("input_tokens", 0) or 0)
                                + int(eintrag.get("output_tokens", 0) or 0)
                                + int(eintrag.get("zwischen_tokens", 0) or 0)
                            )
                            ziel = je_modell.setdefault(mod, {"kosten_usd": 0.0, "tokens": 0})
                            ziel["kosten_usd"] = round(ziel["kosten_usd"] + max(0.0, k_usd), 6)
                            ziel["tokens"] += max(0, toks)
                            if _frisch(str(eintrag.get("zeit") or "")):
                                woche_usd += max(0.0, k_usd)
                                woche_tokens += max(0, toks)
                        except (ValueError, TypeError, AttributeError):
                            continue
            except OSError:
                pass
        tokens_thema = st.gesamte_input_tokens + st.gesamte_output_tokens + st.gesamte_zwischen_tokens
        gesamt_usd += st.verbraucht_usd
        gesamt_tokens += tokens_thema
        if _sensibel(thema):
            sensibel_usd += st.verbraucht_usd
            continue
        je_projekt.append({
            "thema": st.thema,
            "kosten_usd": round(st.verbraucht_usd, 4),
            "budget_usd": round(st.budget_limit_usd, 2),
            "verbleibend_usd": round(st.verbleibend_usd, 4),
            "warnung": bool(st.warnung_aktiv),
            "stopp": bool(st.stopp_aktiv),
            "tokens": tokens_thema,
        })

    for mod in je_modell:
        je_modell[mod]["kosten_usd"] = round(je_modell[mod]["kosten_usd"], 4)
    return {
        "gesamt_usd": round(gesamt_usd, 4),
        "gesamt_tokens": gesamt_tokens,
        "woche_usd": round(woche_usd, 4),
        "woche_tokens": woche_tokens,
        "je_projekt": je_projekt,
        "je_modell": je_modell,
        "sensibel_usd": round(sensibel_usd, 4),
    }


WECHSEL_ENTSCHEIDUNGEN = ("angelegt", "kaskade_ausgeloest", "rolle_gesetzt", "gesendet", "bestaetigt", "verworfen")
WECHSEL_MAX = 200


def wechsel_lesen(lesen_fn: Callable[[], list[dict[str, Any]]] = protokoll.lesen) -> list[dict[str, str]]:
    """Harness-Wechsel je Thema für die Zeitachse (neueste zuletzt); sensible Themen fehlen."""
    eintraege = [
        {"zeit": str(e.get("zeit", "")), "thema": str(e.get("thema", "")), "vorgang": str(e.get("vorgang", "")),
         "entscheidung": str(e.get("entscheidung", "")), "grund": str(e.get("grund", ""))[:120]}
        for e in lesen_fn()
        if e.get("entscheidung") in WECHSEL_ENTSCHEIDUNGEN and not _sensibel(str(e.get("thema", "")))
    ]
    return eintraege[-WECHSEL_MAX:]


def _filtern(eintraege: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    offen = [e for e in eintraege if not _sensibel(e.get("projekt", ""))
             and not (e.get("name", "").lower().startswith("wt-") and _sensibel(e["name"].lower()[3:]))]
    return offen, len(eintraege) - len(offen)


def board_daten(
    repo: Path,
    *,
    themen_fn: Callable[[], list[dict[str, Any]]],
    runner: Runner = _ausfuehren,
    uhr: Callable[[], float] = time.monotonic,
    wechsel_fn: Callable[[], list[dict[str, str]]] = wechsel_lesen,
    kontingent_fn: Callable[[], list[dict[str, Any]]] | None = None,
    abos_fn: Callable[[], list[dict[str, Any]]] | None = None,
    kosten_fn: Callable[[], dict[str, Any]] | None = None,
    aktivitaet_fn: Callable[[], list[dict[str, str]]] | None = None,
    gelandet: bool = False,
) -> dict[str, Any]:
    """Ein Datensatz für das Board; jede Quelle scheitert einzeln (Eintrag in `fehler`)."""
    fehler: list[str] = []
    ergebnis: dict[str, Any] = {"themen": [], "worktrees": [], "prs": [], "issues": [], "wechsel": [],
                                "gelandet": [], "kontingente": [], "abos": [], "kosten": {}, "sensibel_anzahl": 0,
                                "aktivitaet": [], "landereihe": []}

    def quelle(name: str, fn: Callable[[], Any]) -> Any:
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001 - eine kaputte Quelle darf das Board nicht leeren
            fehler.append(f"{name}: {type(exc).__name__}")
            return []

    ergebnis["themen"] = quelle("themen", themen_fn)
    baeume = quelle("worktrees", lambda: worktrees_lesen(repo, runner, lokal=True))
    worktrees, w_sensibel = _filtern(baeume)
    technik: dict[str, Any] = {"worktrees": [], "prs": [], "gelandet": []}      # #529: eigener Auszug, nie in den Listen oben
    for w in lt.eigene(baeume, _sensibel):
        pfad = w.get("pfad")
        if runner is _ausfuehren and pfad and not w.get("gesperrt") and w.get("branch") not in ("", "main", "detached"):
            w = dict(w, **arbeitsstand(Path(pfad), w["branch"]))
        technik["worktrees"].append(lt.auszug(w, lt.BAUM))
    for w in worktrees:
        pfad = w.pop("pfad", None)
        if (runner is _ausfuehren and pfad and not w.get("gesperrt")
                and w.get("branch") not in ("", "main", "detached")
                and not _sensibel(w["name"].removeprefix("wt-"))):
            w.update(arbeitsstand(Path(pfad), w["branch"]))
    prs_alt: list[str] = []          # Zeit des alten Stands, falls GitHub nicht antwortet

    def prs_veraltet(zeit: str, exc: Exception) -> None:
        fehler.append(f"prs: {type(exc).__name__}")
        prs_alt.append(zeit)

    abruf: list[str] = []
    alle_prs = quelle("prs", lambda: prs_lesen(repo, runner, uhr, bei_alt=prs_veraltet, abruf=abruf))
    prs, p_sensibel = _filtern(alle_prs)
    technik_prs = lt.eigene(alle_prs, _sensibel)
    for p in prs + technik_prs:
        # Die Liste ist bis zu 60 s alt, bei gestörtem GitHub Stunden: Was schon in main liegt, wartet nicht mehr.
        oid = p.pop("oid", "")
        p["pr_commit"] = oid[:7] if re.fullmatch(r"[0-9a-f]{40}", str(oid or "")) else ""
        if p["ci"] == "gruen" and not p["entwurf"] and in_main_enthalten(repo, oid, runner):
            p["merge"] = "gelandet"
        p["landung"] = landestand(p, prs_alt[0] if prs_alt else None)
    ergebnis["github_abruf"] = next(iter(prs_alt or abruf), "")
    technik["prs"] = [lt.auszug(p, lt.PR) for p in technik_prs]

    def issues_alt(zeit: str, exc: Exception) -> None:
        fehler.append(f"issues: {type(exc).__name__}")   # sperrt Starts, bis die Liste wieder frisch ist
        ergebnis["issues_zeit"] = zeit

    issues = quelle("issues", lambda: issues_lesen(repo, runner, uhr, bei_alt=issues_alt))
    ergebnis.update(worktrees=worktrees, prs=prs, issues=issues, sensibel_anzahl=w_sensibel + p_sensibel,
                    landereihe=landereihe(prs, prs_alt[0] if prs_alt else None))
    ergebnis["wechsel"] = quelle("wechsel", wechsel_fn)
    if gelandet:
        alle_gelandet = quelle("gelandet", lambda: gelandet_lesen(repo, runner, uhr))
        ergebnis["gelandet"], g_sensibel = _filtern(alle_gelandet)
        technik_gelandet = lt.eigene(alle_gelandet, _sensibel)
        ergebnis["sensibel_anzahl"] += g_sensibel
        try:
            hier = set(runner(["git", "for-each-ref", "--format=%(refname:short)", "refs/heads"], repo).split())
        except Exception:  # noqa: BLE001 - ohne Branchliste zählen nur die Arbeitsordner
            hier = set()
        hier |= {w["branch"] for w in worktrees + technik["worktrees"]}
        for p in ergebnis["gelandet"] + technik_gelandet:      # #426: Arbeitsordner oder Branch liegt noch auf diesem PC
            p["aufzuraeumen"] = p["branch"] in hier
        technik["gelandet"] = [lt.auszug(p, lt.GELANDET) for p in technik_gelandet]
    if kontingent_fn is not None:
        ergebnis["kontingente"] = quelle("kontingente", kontingent_fn)
    if abos_fn is not None:
        ergebnis["abos"] = quelle("abos", abos_fn)
    if kosten_fn is not None:
        try:
            ergebnis["kosten"] = kosten_fn()
        except Exception as exc:  # noqa: BLE001
            fehler.append(f"kosten: {type(exc).__name__}")
            ergebnis["kosten"] = {}
    if aktivitaet_fn is not None:
        # Pfad nie ins Board: der Arbeitsordner wird hier auf den Worktree-Namen abgebildet und entfernt
        ergebnis["aktivitaet"] = leitwarte_aktivitaet.worktree_zuordnen(
            quelle("aktivitaet", aktivitaet_fn), {str(w.get("name", "")) for w in worktrees if w.get("name")})
    ergebnis["belegungen"] = leitwarte_bindung.belegungen(ergebnis)
    if any(technik.values()):
        ergebnis["technik"] = dict(technik, belegungen=lt.belegungen(technik, issues, []))
    ergebnis["fehler"] = fehler
    return ergebnis


class Vorhalter:
    """Hält das Ergebnis einer langsamen Funktion vor und erneuert es im Hintergrund (stale-while-revalidate)."""

    def __init__(self, fn: Callable[[], dict[str, Any]], *, max_alter_s: float = 20.0,
                 uhr: Callable[[], float] = time.monotonic,
                 faden: Callable[..., Any] = threading.Thread) -> None:
        self._fn = fn
        self._max_alter_s = max_alter_s
        self._uhr = uhr
        self._faden = faden
        self._sperre = threading.Lock()        # schützt Wert, Zeit und Lauf-Merker
        self._fertig = threading.Condition(self._sperre)
        self._lauf_sperre = threading.Lock()   # höchstens ein Lauf von `fn` zugleich
        self._wert: dict[str, Any] | None = None
        self._zeit = 0.0
        self._laeuft = False
        self._neu_sperre = threading.Lock()
        self._neu: threading.Event | None = None

    def neu(self, vorher: Callable[[], Any] = lambda: None) -> bool:
        """Auf Knopfdruck ganz neu lesen und darauf warten (#434). Weitere Klicks warten auf denselben Lauf.

        Ein schon laufender Abruf hat vielleicht vor dem Klick gelesen, deshalb folgt danach immer ein eigener.
        """
        with self._neu_sperre:
            laeuft = self._neu
            if laeuft is None:
                eigen = self._neu = threading.Event()
        if laeuft is not None:
            laeuft.wait()
            return bool(getattr(laeuft, "gelungen", False))
        eigen.gelungen = False
        try:
            with self._lauf_sperre:
                vorher()
                wert = self._fn()
                with self._sperre:
                    self._wert, self._zeit = wert, self._uhr()
            eigen.gelungen = True
        except Exception:  # noqa: BLE001 - der alte Stand bleibt stehen, die Antwort nennt den Fehlschlag
            pass
        finally:
            with self._neu_sperre:
                self._neu = None
            eigen.set()
        return eigen.gelungen

    def _erneuern(self) -> None:
        try:
            with self._lauf_sperre:
                wert = self._fn()
            with self._sperre:
                self._wert, self._zeit = wert, self._uhr()
        except Exception:  # noqa: BLE001 - der alte Stand bleibt stehen; der nächste Abruf versucht es erneut
            pass
        finally:
            with self._fertig:
                self._laeuft = False
                self._fertig.notify_all()

    def aktualisierung(self, timeout_s: float, *, max_alter_s: float) -> str:
        """Nur einen bereits angestoßenen Abruf abwarten, keine weitere Quelle aufrufen."""
        with self._fertig:
            def frisch() -> bool:
                return self._wert is not None and self._uhr() - self._zeit <= max_alter_s

            self._fertig.wait_for(lambda: frisch() or not self._laeuft, timeout=timeout_s)
            if frisch():
                return "frisch"
            return "laeuft" if self._laeuft else "fehlgeschlagen"

    def ergaenzen(self, **felder: Any) -> None:
        """Frische Teilwerte sofort in den vorgehaltenen Stand übernehmen (#373), ohne den langen Lauf abzuwarten."""
        with self._sperre:
            if self._wert is not None:
                self._wert = {**self._wert, **felder}

    def ohne_warten(self) -> dict[str, Any]:
        """Letzter Stand oder leer; ist er alt, wird er im Hintergrund erneuert (#444)."""
        with self._sperre:
            wert, zeit = self._wert, self._zeit
        if wert is None or self._uhr() - zeit > self._max_alter_s:
            self.vorwaermen()
        return wert or {}

    def vorwaermen(self) -> None:
        """Ersten Lauf im Hintergrund anstoßen (z. B. beim Serverstart)."""
        with self._sperre:
            if self._laeuft:
                return
            self._laeuft = True
        self._faden(target=self._erneuern, daemon=True).start()

    def holen(self) -> dict[str, Any]:
        with self._sperre:
            wert, zeit = self._wert, self._zeit
        if wert is None:                      # noch nie geladen: einmal warten (auch auf ein laufendes Vorwärmen)
            with self._lauf_sperre:
                with self._sperre:
                    wert, zeit = self._wert, self._zeit
                if wert is None:
                    wert = self._fn()
                    with self._sperre:
                        self._wert, self._zeit = wert, self._uhr()
                    zeit = self._zeit
        alter = max(0.0, self._uhr() - zeit)
        if alter > self._max_alter_s:
            self.vorwaermen()
        return {**wert, "stand_alter_s": round(alter, 1)}


def repo_wurzel() -> Path:
    """Repo für den Standard-Datensatz des Servers: `ORBITDESK_REPO`, sonst das Repo, in dem dieses Paket liegt."""
    if umgebungsvariablen.lesen("REPO"):      # #412: das Programm-Paket liegt in keinem Repo
        from . import uebergabe
        return uebergabe.repo_wurzel()
    hier = Path(__file__).resolve().parent
    return Path(_ausfuehren(["git", "rev-parse", "--show-toplevel"], hier).strip())
