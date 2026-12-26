"""Aktivitätsbeleg eines Codex-Chats aus seinem Rollout (Issue #231, Teil von #106).

Codex schreibt keinen Hook-Status wie Claude oder Antigravity. Sein registrierter Rollout
(`rollout-*-<thread>.jsonl`) enthält aber echte Lebenszyklus-Ereignisse im `event_msg`-Block:

* `task_started` – beobachteter Arbeitsbeginn,
* `task_complete` – Turn beendet,
* `turn_aborted` – Turn abgebrochen.

Ausgewertet werden **nur** diese technischen Ereignisse (keine Chattexte, Pfade oder Sitzungsschlüssel
in der Ausgabe). Gelesen wird ausschließlich das Ende der Datei (höchstens `_LIMIT` Bytes); ein alter oder
laufend geschriebener Ausschnitt ergibt `unbekannt`. Ein `task_started` zählt nur als `arbeitet`,
solange die Datei innerhalb von `_FRISCH` geändert wurde – ein fehlendes Stop-Ereignis ist kein
Ruhenachweis.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import ack

ARBEITET, RUHT, UNBEKANNT = "arbeitet", "ruht", "unbekannt"

_SIGNAL = {"task_started": ARBEITET, "task_complete": RUHT, "turn_aborted": RUHT}
_LIMIT = 64 * 1024 * 1024   # Obergrenze für aktive Läufe, gelesen wird blockweise
_FRISCH = timedelta(minutes=5)
_SKEW = timedelta(seconds=5)   # Dateizeit darf minimal „vor“ der Abfrage liegen (Uhrtoleranz)


@dataclass(frozen=True)
class Beobachtung:
    """Zustand samt Belegzeit; `unbekannt` trägt keine sichere Zeit."""

    zustand: str
    zeit: datetime | None = None


def _zeit(wert: object) -> datetime | None:
    if not isinstance(wert, str):
        return None
    try:
        zeit = datetime.fromisoformat(wert.replace("Z", "+00:00"))
    except ValueError:
        return None
    return zeit.astimezone(timezone.utc) if zeit.tzinfo is not None else None


# Nur der Kopf eines bekannten Verdichtungsdatensatzes darf übersprungen werden.
# Text oder eingebettete alte Ereignisse im payload sind keine neuen Signale.
_VERDICHTUNG = re.compile(
    rb'^\s*\{\s*(?:"timestamp"\s*:\s*"[0-9T:.+Z-]+"\s*,\s*)?'
    rb'(?:"ordinal"\s*:\s*\d+\s*,\s*)?"type"\s*:\s*"compacted"\s*,\s*"payload"\s*:'
)


def _zeile(teile, laenge):
    if laenge > 2 * 1024 * 1024:
        if not _VERDICHTUNG.match(b"".join(reversed(teile))[:512]):
            raise ValueError("Unbekannte Großzeile")
        return b"\n"
    return b"".join(reversed(teile)) + b"\n"


def _rueckwaerts(strom, groesse: int, limit: int):
    """Liest vom Ende bis zur ersten benötigten vollständigen Zeile, ohne die Datei zu laden."""
    if groesse <= 0:
        raise ValueError("Datei endet ohne LF")
    if limit <= 0:
        raise ValueError("limit muss positiv sein")

    anfang = max(0, groesse - limit)
    position = groesse
    teile = []
    laenge = 0
    erstes_stueck = True

    while position > anfang:
        umfang = min(128 * 1024, position - anfang)
        position -= umfang
        strom.seek(position)
        block = strom.read(umfang)
        if len(block) != umfang:
            raise OSError("Unvollständiger Lesevorgang")

        if erstes_stueck:
            if not block.endswith(b"\n"):
                raise ValueError("Datei endet ohne LF")
            block = block[:-1]
            erstes_stueck = False

        ende = len(block)
        while True:
            trennung = block.rfind(b"\n", 0, ende)
            teil = block[trennung + 1:ende]
            laenge += len(teil)
            if laenge > 2 * 1024 * 1024:
                # Rückwärts gelesen genügen ab jetzt die zwei kopfnächsten Blöcke.
                teile[:] = teile[-1:]
            if teil:
                teile.append(teil)
            if trennung < 0:
                break
            yield _zeile(teile, laenge)
            teile.clear()
            laenge = 0
            ende = trennung

    if anfang == 0:
        yield _zeile(teile, laenge)


_MARKER = tuple(key.encode("ascii") for key in _SIGNAL)


def letzte_beobachtung(datei: Path, jetzt: datetime, *, limit: int = _LIMIT) -> Beobachtung:
    """Letztes Lebenszyklus-Ereignis aus dem Dateiende; alt, unvollständig oder kaputt ergibt `unbekannt`."""
    try:
        with datei.open("rb") as strom:
            groesse = strom.seek(0, 2)
            letzte_aenderung = datetime.fromtimestamp(datei.stat().st_mtime, timezone.utc)
            # Ein abgelaufener Lauf kann nicht aktiv sein. Die kurze Suche reicht
            # dann für das bisherige Ruhe- oder Alterssignal.
            if jetzt - letzte_aenderung > _FRISCH:
                limit = min(limit, 2 * 1024 * 1024)
            for zeile in _rueckwaerts(strom, groesse, limit):
                if b'"event_msg"' not in zeile or not any(marker in zeile for marker in _MARKER):
                    continue
                try:
                    eintrag = json.loads(zeile)
                except (ValueError, UnicodeError):
                    continue
                if not isinstance(eintrag, dict) or eintrag.get("type") != "event_msg":
                    continue
                payload = eintrag.get("payload")
                if not isinstance(payload, dict):
                    continue
                signal = payload.get("type")
                if not isinstance(signal, str) or signal not in _SIGNAL:
                    continue
                zeit = _zeit(eintrag.get("timestamp"))
                if zeit is None or zeit > jetzt:
                    return Beobachtung(UNBEKANNT)
                if signal == "task_started" and not -_SKEW <= jetzt - letzte_aenderung <= _FRISCH:
                    return Beobachtung(UNBEKANNT, zeit)
                return Beobachtung(_SIGNAL[signal], zeit)
    except (OSError, ValueError):
        return Beobachtung(UNBEKANNT)
    return Beobachtung(UNBEKANNT)


def stand(kennung: str, jetzt: datetime) -> Beobachtung:
    """Zustand des gebundenen Codex-Chats; ohne eindeutigen Rollout `unbekannt`."""
    if not isinstance(kennung, str) or not kennung:
        return Beobachtung(UNBEKANNT)
    try:
        dateien = ack.rollout_dateien(kennung)
    except OSError:
        return Beobachtung(UNBEKANNT)
    if len(dateien) != 1:
        return Beobachtung(UNBEKANNT)
    return letzte_beobachtung(dateien[0], jetzt)
