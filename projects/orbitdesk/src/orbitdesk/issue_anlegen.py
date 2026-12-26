"""Aus einer erzählten Idee eine GitHub-Aufgabe machen (#392).

Das Repo ist öffentlich. Deshalb läuft vor dem Vorlesen und noch einmal vor dem Anlegen dieselbe Prüfung auf persönliche
Daten wie vor jedem Commit (`werkzeuge/pii_schranke.py`). Fehlt sie oder bricht sie ab, wird nichts angelegt.
"""
from __future__ import annotations

import importlib.util
import json
import re
import subprocess
from datetime import date
from pathlib import Path
from typing import Any, Callable

from . import chat_inspektor, issue_aktionen, leitwarte_bindung as bindung, leitwarte_daten as ld

TITEL_MIN, TITEL_MAX, TEXT_MAX = 3, 80, 600
_VERSION = re.compile(r"^(.+?)\s+v(\d+)\.(\d+)\.(\d+)\s*:", re.I)


class Abgelehnt(ValueError):
    """Verständlicher Grund ohne den beanstandeten Inhalt."""


def projekte() -> set[str]:
    """Projekte mit stehender Arbeitskopie, auch wenn noch kein Chat-Thema dazu besteht."""
    try:
        return {bindung.projekt(w["name"][3:]) for w in ld.worktrees_lesen(ld.repo_wurzel()) if str(w.get("name", "")).startswith("wt-")}
    except Exception:  # noqa: BLE001 - dann gelten nur die bekannten Themen
        return set()


def _pii_funde(text: str, repo: Path, *, namen_pflicht: bool = False) -> list[str]:
    """Nur die Art der Funde, nie der Inhalt."""
    datei = repo / "werkzeuge" / "pii_schranke.py"
    spec = importlib.util.spec_from_file_location("orbitdesk_pii_schranke", datei)
    if spec is None or spec.loader is None or not datei.is_file():
        raise FileNotFoundError("pii_schranke")
    pii = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pii)
    erlaubt = pii.Erlaubt()
    erlaubt.lade(repo / pii.ERLAUBT_DATEI)
    quellen = [q for q in [*pii.finde_personen_dateien(str(repo)), repo / pii.NAMEN_LOKAL_DATEI] if q.is_file()]
    if namen_pflicht and not pii.lade_namen(quellen):
        raise FileNotFoundError("Namensliste")          # ohne Liste blieben Namen unbemerkt (#279)
    namen = pii.namen_muster(pii.lade_namen(quellen))
    zeilen = text.replace(pii.MARKIERUNG, "").splitlines()      # die Ausnahme-Markierung gilt hier nicht
    return sorted({f.kategorie for z in zeilen for f in pii.pruefe_zeile("aufgabe", 1, z, erlaubt, namen)})


def entwurf(projekt: str, titel: str, text: str = "", *, repo: Path | None = None,
            pii_fn: Callable[[str, Path], list[str]] = _pii_funde) -> dict[str, str]:
    """Bereinigt und prüft. Jede Ablehnung ist ein `Abgelehnt` mit Grund."""
    projekt = bindung.projekt(projekt)
    if not projekt or chat_inspektor.ist_sensibles_thema(projekt):
        raise Abgelehnt(f"Zu {projekt or 'diesem Projekt'} lege ich keine Aufgabe an, das Projekt ist sensibel und GitHub ist öffentlich.")
    titel, text = (re.sub(r"\s+", " ", str(w or "")).strip() for w in (titel, text))
    if len(text) > TEXT_MAX:
        raise Abgelehnt(f"Die Beschreibung ist länger als {TEXT_MAX} Zeichen. Bitte kürzer.")
    try:
        funde = pii_fn(f"{titel}\n{text}\n", repo or ld.repo_wurzel())      # im Original, vor jeder Bereinigung
    except Exception:  # noqa: BLE001 - ohne Prüfung geht nichts nach draußen
        raise Abgelehnt("Die Prüfung auf persönliche Daten läuft gerade nicht.") from None
    if funde:
        raise Abgelehnt(f"Darin steckt etwas Persönliches ({', '.join(funde)}). GitHub ist öffentlich, bitte sag es ohne.")
    titel, text = titel.replace("@", "").strip(" .:-–"), text.replace("@", "")      # „@name“ würde fremde Leute benachrichtigen
    if not TITEL_MIN <= len(titel) <= TITEL_MAX:
        raise Abgelehnt(f"Der Titel braucht {TITEL_MIN} bis {TITEL_MAX} Zeichen.")
    return {"thema": projekt, "titel": titel, "text": text}


def _voller_titel(projekt: str, titel: str, offene: list[dict[str, Any]]) -> str:
    """`<Projekt> v<nächste Version>: <Kurztitel>`; ohne bekannte Version entfällt sie."""
    treffer = [m for i in offene if (m := _VERSION.match(str(i.get("title", ""))))]
    if not treffer:
        return f"{projekt}: {titel}"
    letzte = max(treffer, key=lambda m: tuple(int(m[n]) for n in (2, 3, 4)))
    return f"{letzte[1]} v{letzte[2]}.{letzte[3]}.{int(letzte[4]) + 1}: {titel}"


def _text(titel: str, text: str, herkunft: str = "Über Orbi") -> str:
    return (f"## Kurzfassung\n**Worum geht es?** {text or titel}\n\n**Plan**\n- [ ] Umfang klären\n- [ ] Bauen und testen\n\n"
            f"## Einzelheiten\n{herkunft} angelegt am {date.today().strftime('%d.%m.%Y')}. Der Umfang ist noch nicht ausgearbeitet.\n")


def anlegen(projekt: str, titel: str, text: str = "", *, repo: Path | None = None, herkunft: str = "Über Orbi",
            runner: Callable[[list[str], Path], str] = issue_aktionen._ausfuehren,
            pii_fn: Callable[[str, Path], list[str]] = _pii_funde) -> tuple[int, str]:
    """Legt genau eine Aufgabe an und liefert Nummer und Titel. Wiederholt nie von allein."""
    repo = repo or ld.repo_wurzel()
    d = entwurf(projekt, titel, text, repo=repo, pii_fn=pii_fn)
    labels = [l["name"] for l in json.loads(runner(["gh", "label", "list", "--search", "projekt:", "--limit", "200", "--json", "name"], repo))
              if l["name"].lower().startswith("projekt:") and bindung.projekt(l["name"].split(":", 1)[1]) == d["thema"]]
    if len(labels) != 1:
        raise Abgelehnt(f"Für {d['thema']} gibt es auf GitHub kein eindeutiges Projekt-Label.")
    offene = json.loads(runner(["gh", "issue", "list", "--state", "open", "--label", labels[0], "--limit", "200",
                                "--json", "number,title"], repo))
    for i in offene:
        if str(i["title"]).split(":", 1)[-1].strip().lower() == d["titel"].lower():
            raise Abgelehnt(f"Diese Aufgabe gibt es schon als Nummer {i['number']}.")
    voll = _voller_titel(d["thema"], d["titel"], offene)
    try:
        ausgabe = runner(["gh", "issue", "create", "--title", voll, "--body", _text(d["titel"], d["text"], herkunft), "--label", labels[0]], repo)
        ld.issues_verwerfen()
    except subprocess.TimeoutExpired:
        raise Abgelehnt("GitHub hat nicht rechtzeitig geantwortet. Schau bitte nach, ob die Aufgabe trotzdem da ist.") from None
    nummer = re.search(r"/issues/(\d+)\s*$", ausgabe.strip())
    if not nummer:
        raise Abgelehnt("GitHub hat keine Nummer genannt. Schau bitte nach, ob die Aufgabe da ist.")
    return int(nummer[1]), voll
