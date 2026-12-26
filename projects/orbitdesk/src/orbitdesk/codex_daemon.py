"""Lokaler Codex-App-Server-Daemon: sicherstellen, dass `codex queue --resume` wirklich zustellt.

`codex queue --resume` setzt den Thread nur über den lokalen Daemon fort. Läuft keiner, kommt nur
eine Warnung, die Rückgabe bleibt trotzdem 0. Deshalb prüft `laeuft` per
`codex app-server daemon version` (rc 0 = läuft) und `sicherstellen` startet ihn bei Bedarf per
`codex app-server daemon start`.

Grundsatz: Ein gescheiterter Start blockiert nie den Versand. Alle Funktionen hier werfen nie.
"""
from __future__ import annotations

import subprocess
import time
from typing import Callable

from . import codex_senden

Ausfuehren = Callable[[list[str], int], int]   # (Argumentliste, Zeitgrenze) -> Rückgabewert

DROSSEL_SEKUNDEN = 60.0
_letzter_erfolg: float | None = None   # monotone Zeit der letzten erfolgreichen Prüfung (prozessweit)


def _standard_ausfuehren(liste: list[str], timeout: int) -> int:
    # Keine abgefangenen Datenströme: Der gestartete Daemon würde geerbte Pipes offen halten, und `run` wartete
    # dann bis zur Zeitgrenze. Gebraucht wird nur der Rückgabewert.
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return subprocess.run(liste, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                          timeout=timeout, creationflags=flags).returncode


def _zuruecksetzen() -> None:
    """Drosselung löschen (für Tests)."""
    global _letzter_erfolg
    _letzter_erfolg = None


def laeuft(programm: str | None = None, *, ausfuehren: Ausfuehren | None = None, timeout: int = 10) -> bool:
    """True nur, wenn `codex app-server daemon version` mit Rückgabewert 0 endet. Wirft nie."""
    try:
        programm = programm or codex_senden.programm()
        if not programm:
            return False
        return (ausfuehren or _standard_ausfuehren)([programm, "app-server", "daemon", "version"], timeout) == 0
    except Exception:  # noqa: BLE001 - jede Ausnahme heißt „nicht erreichbar“
        return False


def sicherstellen(programm: str | None = None, *, ausfuehren: Ausfuehren | None = None,
                  start_timeout: int = 30, jetzt_mono: float | None = None) -> bool:
    """Daemon laufen lassen; True, wenn er nach dem Versuch läuft. Wirft nie.

    Nach einer erfolgreichen Prüfung wird innerhalb von `DROSSEL_SEKUNDEN` nicht erneut geprüft.
    """
    global _letzter_erfolg
    try:
        jetzt = time.monotonic() if jetzt_mono is None else jetzt_mono
        if _letzter_erfolg is not None and 0 <= jetzt - _letzter_erfolg < DROSSEL_SEKUNDEN:
            return True
        programm = programm or codex_senden.programm()
        if not programm:
            return False
        if not laeuft(programm, ausfuehren=ausfuehren):
            try:
                (ausfuehren or _standard_ausfuehren)([programm, "app-server", "daemon", "start"], start_timeout)
            except Exception:  # noqa: BLE001 - ein gescheiterter Start blockiert nie
                pass
            if not laeuft(programm, ausfuehren=ausfuehren):
                return False
        _letzter_erfolg = jetzt
        return True
    except Exception:  # noqa: BLE001
        return False
