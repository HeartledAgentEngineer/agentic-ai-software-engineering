"""Knopf „Aktualisieren“ an den Kontingentkarten (#373): alle Abos einmal jetzt messen.

Gemessen wird nur, was der Anbieter verträgt: Zwischen zwei Durchläufen liegen mindestens
`MINDEST_ABSTAND_S` Sekunden. Claude bleibt außen vor, solange der Wert frisch ist oder der Server
die letzte Abfrage gerade abgelehnt hat – sonst verlängert der Knopf nur die Sperre.
"""
from __future__ import annotations

import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from . import claude_messen, codex_messen, signale

MINDEST_ABSTAND_S = 15.0
CLAUDE_FRISCH = timedelta(seconds=45)
CLAUDE_PAUSE = timedelta(minutes=5)


def claude_darf(jetzt: datetime | None = None) -> bool:
    """Falsch bei frischem Wert oder wenn der letzte Fehlversuch keine fünf Minuten her ist."""
    jetzt = jetzt or datetime.now(timezone.utc)
    stand = signale.claude_lesen(jetzt=jetzt).stand
    if stand is not None and timedelta(0) <= jetzt - stand < CLAUDE_FRISCH:
        return False
    fehler = signale.messfehler_lesen().get("claude")
    return fehler is None or fehler.kategorie != "http" or jetzt - fehler.zuletzt >= CLAUDE_PAUSE


class Frischmessung:
    """Höchstens ein Durchlauf zugleich; ein zu früher Klick misst nicht noch einmal."""

    def __init__(self, uhr: Callable[[], float] = time.monotonic) -> None:
        self._uhr = uhr
        self._sperre = threading.Lock()
        self._letzte: float | None = None

    def messen(self) -> bool:
        """Misst Antigravity, Codex und Claude gleichzeitig. `False`: Es lief gerade erst eine Messung."""
        if not self._sperre.acquire(blocking=False):
            return False
        try:
            if self._letzte is not None and self._uhr() - self._letzte < MINDEST_ABSTAND_S:
                return False
            wege = [signale.gemini_messen, codex_messen.messen]
            if claude_darf():
                wege.append(claude_messen.messen)
            with ThreadPoolExecutor(max_workers=len(wege)) as pool:
                for lauf in [pool.submit(weg) for weg in wege]:
                    lauf.exception()   # eine gescheiterte Messung meldet die Karte selbst (`messfehler.json`)
            self._letzte = self._uhr()
            return True
        finally:
            self._sperre.release()
