"""Chatprotokolle finden, ohne jedes Mal alle Ordner zu durchsuchen (#381).

Die Leitwarte fragt fortlaufend, welcher Chat arbeitet. Statt jeder Frage eine Vollsuche zu geben, wird je Wurzelordner
ein Verzeichnis geführt. Ein Ordner wird nur neu eingelesen, wenn sich sein Änderungszeitpunkt geändert hat; das tut er,
sobald darin eine Datei entsteht oder verschwindet. Weil diese Uhr grob ist, gilt ein eben erst geänderter Ordner noch
nicht als gemerkt und wird erneut gelesen. Das Ergebnis entspricht damit immer dem aktuellen Stand.
Dateiinhalte werden hier nicht gelesen.
"""
from __future__ import annotations

import fnmatch
import os
import re
import threading
import time
from pathlib import Path

RUHE_NS = 3_000_000_000      # gröbster üblicher Zeitstempel sind 2 s (FAT)
_sperre = threading.Lock()
# Wurzel -> Ordner -> (Änderungszeitpunkt, Unterordner, Dateinamen)
_index: dict[str, dict[str, tuple[int, list[str], list[str]]]] = {}


def _einlesen(ordner: str) -> tuple[list[str], list[str]]:
    unter, dateien = [], []
    with os.scandir(ordner) as eintraege:
        for e in eintraege:
            (unter if e.is_dir(follow_symlinks=False) else dateien).append(e.name)
    return unter, dateien


def finden(basis: Path, muster: str) -> list[Path]:
    """Wie `sorted(basis.rglob(muster))` für ein Muster auf den Dateinamen."""
    regel = re.compile(fnmatch.translate(os.path.normcase(muster)))
    treffer: list[Path] = []
    with _sperre:
        alt, neu = _index.get(str(basis), {}), {}
        offen = [str(basis)]
        while offen:
            ordner = offen.pop()
            try:
                zeit = os.stat(ordner).st_mtime_ns      # vor dem Einlesen: spätere Änderungen fallen auf
                stand = alt.get(ordner)
                if stand is None or stand[0] != zeit:
                    ruhig = time.time_ns() - zeit > RUHE_NS
                    stand = (zeit if ruhig else -1, *_einlesen(ordner))
            except OSError:                             # verschwunden oder gesperrt, wie bei rglob auslassen
                continue
            neu[ordner] = stand
            offen.extend(os.path.join(ordner, u) for u in stand[1])
            treffer.extend(Path(ordner, d) for d in stand[2] if regel.match(os.path.normcase(d)))
        _index[str(basis)] = neu
    return sorted(treffer)
