"""Kurze Aufträge aus dem Hauptfenster an das Taskleistensymbol (#393): anmelden, Modelle abgleichen, beenden.

Das Fenster legt einen Auftrag in den Datenordner, das Symbol quittiert und führt ihn mit seinen eigenen Wegen aus.
So bleibt es bei einer Anmeldung zur Zeit und einem Abgleich zur Zeit. Alte Aufträge verfallen, damit ein
„Beenden“ von gestern nie das heute gestartete Symbol schließt.
"""
from __future__ import annotations

import json
import time
import uuid
from pathlib import Path

from .signale import _atomar_schreiben, daten_ordner

ARTEN = ("anmelden", "modelle", "beenden")
GILT_S = 20.0          # älter: verfallen
FRIST_S = 6.0          # so lange wartet das Fenster auf die Quittung
KEIN_SYMBOL = "Das OrbitDesk-Symbol in der Taskleiste antwortet nicht. Starte OrbitDesk über die Verknüpfung neu."


def _datei() -> Path:
    return daten_ordner() / "leiste-auftrag.json"


def _quittung() -> Path:
    return daten_ordner() / "leiste-quittung.json"


def _lesen(datei: Path) -> dict:
    try:
        wert = json.loads(datei.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return wert if isinstance(wert, dict) else {}


def abholen(letzte: str = "", jetzt: float | None = None) -> tuple[str, str] | None:
    """Für das Symbol: neuen, frischen Auftrag quittieren und als (Kennung, Art) zurückgeben; sonst `None`."""
    auftrag = _lesen(_datei())
    kennung, art, zeit = auftrag.get("id"), auftrag.get("art"), auftrag.get("zeit")
    if not isinstance(kennung, str) or kennung == letzte or art not in ARTEN or not isinstance(zeit, (int, float)):
        return None
    if not 0 <= (time.time() if jetzt is None else jetzt) - zeit <= GILT_S or _lesen(_quittung()).get("id") == kennung:
        return None
    _atomar_schreiben(_quittung(), json.dumps({"id": kennung}))
    return kennung, art


def senden(art: str, frist: float = FRIST_S, takt: float = 0.1) -> bool:
    """Für das Fenster: Auftrag ablegen und auf die Quittung warten. `False` heißt: Das Symbol läuft nicht."""
    if art not in ARTEN:
        raise ValueError(f"Unbekannter Auftrag: {art!r}")
    kennung = uuid.uuid4().hex
    _atomar_schreiben(_datei(), json.dumps({"id": kennung, "art": art, "zeit": time.time()}))
    ende = time.monotonic() + frist
    while time.monotonic() < ende:
        if _lesen(_quittung()).get("id") == kennung:
            return True
        time.sleep(takt)
    _atomar_schreiben(_datei(), "{}")      # nicht abgeholt: nicht liegen lassen
    return False
