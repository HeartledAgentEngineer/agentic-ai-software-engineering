"""Issue-Aktionen aus der Leitwarte (#235): schliessen und umbenennen.

Bewusst klein: nur diese zwei Aktionen, jede ueber `gh` mit derselben harten Frist und ohne
Konsolenfenster wie das Board. Projekt-Zuordnung (Thema) ist kein GitHub-Begriff und folgt separat.
"""
from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Callable

from . import issue_thema

FRIST_SEKUNDEN = 20.0
AKTIONEN = ("schliessen", "titel", "thema", "thema_weg")
TITEL_MIN, TITEL_MAX = 3, 200


class AktionsFehler(Exception):
    """Ungueltige Aktion oder ungueltiger Wert."""


Runner = Callable[[list[str], Path], str]


def _ausfuehren(befehl: list[str], cwd: Path) -> str:
    return subprocess.run(
        befehl, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=FRIST_SEKUNDEN, check=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    ).stdout


def ausfuehren(aktion: str, nummer: int, *, wert: str | None = None, repo: Path | None = None,
               runner: Runner | None = None) -> dict:
    """Fuehrt eine erlaubte Issue-Aktion aus und liefert eine kurze Rueckmeldung."""
    aktion = str(aktion or "").strip().lower()
    if aktion not in AKTIONEN:
        raise AktionsFehler(f"Unbekannte Aktion (erlaubt: {', '.join(AKTIONEN)}).")
    try:
        nr = int(nummer)
    except (TypeError, ValueError):
        raise AktionsFehler("Ungueltige Issue-Nummer.") from None
    if nr <= 0:
        raise AktionsFehler("Ungueltige Issue-Nummer.")
    lauf = runner or _ausfuehren
    ordner = repo or Path.cwd()
    if aktion == "thema":
        thema = str(wert or "").strip()
        try:
            issue_thema.setzen(nr, thema)
        except ValueError as fehler:
            raise AktionsFehler(str(fehler)) from None
        return {"ok": True, "text": f"#{nr} dem Projekt {thema} zugeordnet"}
    if aktion == "thema_weg":
        issue_thema.entfernen(nr)
        return {"ok": True, "text": f"Zuordnung von #{nr} entfernt"}
    if aktion == "schliessen":
        lauf(["gh", "issue", "close", str(nr)], ordner)
        return {"ok": True, "text": f"#{nr} geschlossen"}
    titel = str(wert or "").strip()
    if not TITEL_MIN <= len(titel) <= TITEL_MAX:
        raise AktionsFehler(f"Titel muss {TITEL_MIN} bis {TITEL_MAX} Zeichen haben.")
    lauf(["gh", "issue", "edit", str(nr), "--title", titel], ordner)
    return {"ok": True, "text": f"#{nr} umbenannt"}
