"""Zuordnung Issue -> Thema (Projekt) fuer die Leitwarte (#235).

GitHub kennt kein "Thema"; die Leitwarte braucht die Zuordnung trotzdem, damit ein Issue ohne
sprechenden Titel im richtigen Projekt landet. Die Zuordnung liegt als kleine JSON-Datei neben
dem mobilen Token und ist damit unabhaengig von GitHub.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from . import signale


def _pfad(pfad: Path | None = None) -> Path:
    if pfad is not None:
        return Path(pfad)
    return Path(os.environ.get("ORBITSESK_ISSUE_THEMA") or signale.daten_ordner() / "issue-thema.json")


def laden(pfad: Path | None = None) -> dict[int, str]:
    """Gibt die gespeicherte Zuordnung Issue-Nummer -> Thema zurueck (leer, wenn nichts da ist)."""
    datei = _pfad(pfad)
    try:
        roh = json.loads(datei.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(roh, dict):
        return {}
    ergebnis: dict[int, str] = {}
    for schluessel, wert in roh.items():
        try:
            nummer = int(schluessel)
        except (TypeError, ValueError):
            continue
        thema = str(wert or "").strip()
        if thema:
            ergebnis[nummer] = thema
    return ergebnis


def setzen(nummer: int, thema: str, pfad: Path | None = None) -> dict[int, str]:
    """Ordnet ein Issue einem Thema zu und schreibt die Datei."""
    thema = str(thema or "").strip()
    if not thema:
        raise ValueError("Thema fehlt.")
    if len(thema) > 80:
        raise ValueError("Thema ist zu lang.")
    try:
        nr = int(nummer)
    except (TypeError, ValueError):
        raise ValueError("Ungueltige Issue-Nummer.") from None
    if nr <= 0:
        raise ValueError("Ungueltige Issue-Nummer.")
    bestand = laden(pfad)
    bestand[nr] = thema
    _schreiben(bestand, pfad)
    return bestand


def entfernen(nummer: int, pfad: Path | None = None) -> dict[int, str]:
    """Loescht die Zuordnung eines Issues."""
    try:
        nr = int(nummer)
    except (TypeError, ValueError):
        raise ValueError("Ungueltige Issue-Nummer.") from None
    bestand = laden(pfad)
    bestand.pop(nr, None)
    _schreiben(bestand, pfad)
    return bestand


def _schreiben(bestand: dict[int, str], pfad: Path | None = None) -> None:
    datei = _pfad(pfad)
    datei.parent.mkdir(parents=True, exist_ok=True)
    datei.write_text(json.dumps({str(k): v for k, v in sorted(bestand.items())}, ensure_ascii=False, indent=2),
                     encoding="utf-8")
