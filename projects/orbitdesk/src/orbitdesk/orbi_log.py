"""Datei-Log für Orbis Sprachfluss: `orbi.log` im Datenordner (Rotation 1 MB x 3).

Je Äußerung werden Zeitstempel je Stufe, Längen (Sekunden/Zeichen/Bytes) und Fehlerklassen festgehalten, damit
gemessen werden kann, wo Zeit verloren geht. **Nie** geloggt werden Transkripte, Antworttexte oder Schlüssel: Werte sind
nur Zahlen oder kurze Kennwörter (Buchstaben/Ziffern, höchstens 40 Zeichen); alles andere wird zu `?`.
Das Log darf den Sprachfluss nie stören: jeder Fehler beim Schreiben wird verschluckt.
"""
from __future__ import annotations

import logging
import logging.handlers
import re
import threading
from datetime import datetime
from pathlib import Path
from typing import Any

from . import signale

LOG_NAME = "orbi.log"
MAX_BYTES = 1_000_000
BACKUPS = 3

_sperre = threading.Lock()
_handler: logging.handlers.RotatingFileHandler | None = None
_handler_pfad: Path | None = None
_logger = logging.getLogger("orbitdesk.orbi_log")
_logger.setLevel(logging.INFO)
_logger.propagate = False

_KENNWORT = re.compile(r"[A-Za-z0-9_.:+-]{1,40}")


def pfad() -> Path:
    """Pfad der Logdatei (folgt `ORBITDESK_DATEN` über `signale.daten_ordner`)."""
    return signale.daten_ordner() / LOG_NAME


def _wert(wert: Any) -> str:
    if isinstance(wert, bool):
        return "1" if wert else "0"
    if isinstance(wert, int):
        return str(wert)
    if isinstance(wert, float):
        return f"{wert:.3f}"
    if isinstance(wert, str) and _KENNWORT.fullmatch(wert):
        return wert
    return "?"


def _handler_holen() -> logging.handlers.RotatingFileHandler | None:
    global _handler, _handler_pfad
    ziel = pfad()
    if _handler is not None and _handler_pfad == ziel:
        return _handler
    if _handler is not None:
        _logger.removeHandler(_handler)
        try:
            _handler.close()
        except Exception:  # noqa: BLE001
            pass
        _handler = None
    ziel.parent.mkdir(parents=True, exist_ok=True)
    handler = logging.handlers.RotatingFileHandler(ziel, maxBytes=MAX_BYTES, backupCount=BACKUPS, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(message)s"))
    _logger.addHandler(handler)
    _handler, _handler_pfad = handler, ziel
    return handler


def schliessen() -> None:
    """Gibt die Logdatei frei (Tests, Programmende)."""
    global _handler, _handler_pfad
    with _sperre:
        if _handler is not None:
            _logger.removeHandler(_handler)
            try:
                _handler.close()
            except Exception:  # noqa: BLE001
                pass
        _handler, _handler_pfad = None, None


def ereignis(name: str, /, **felder: Any) -> None:
    """Schreibt eine Zeile `<ISO-Zeit> <name> schluessel=wert ...`; Fehler beim Schreiben werden verschluckt."""
    try:
        zeile = " ".join([datetime.now().astimezone().isoformat(timespec="milliseconds"), _wert(name)]
                         + [f"{_wert(k)}={_wert(v)}" for k, v in felder.items()])
        with _sperre:
            if _handler_holen() is not None:
                _logger.info(zeile)
    except Exception:  # noqa: BLE001
        pass
