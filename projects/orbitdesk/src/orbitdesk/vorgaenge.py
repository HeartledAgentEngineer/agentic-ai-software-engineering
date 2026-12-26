"""Vorgänge der Automatik (`vorgaenge.json` im Datenordner).

Ein Vorgang ist genau ein Übergabeversuch an ein Thema. Seine Kennung ist
`<thema>@<Rücksetzzeit des auslösenden Fensters>` – damit entsteht **je Paar und Limitfenster**
höchstens ein Vorgang, und ein bereits vorhandener Vorgang (egal in welcher Phase) wird nie
erneut gesendet. Gespeichert werden Thema und Lauf-Kennung mit, damit ein abgebrochener Lauf
seine eigene Reservierung wiederfindet und nie eine fremde überschreibt.

Phasen:
* `sende`     – dauerhaft vermerkt, **bevor** etwas gesendet wird (Absturz hier = unklar, kein zweiter Versand)
* `gesendet`  – Transport gestartet und erfolgreich beendet
* `fehler`    – Transport nachweislich **nicht gestartet** (kein Kindprozess) oder Paketfehler
* `unklar`    – Transport gestartet, Ergebnis (Rückgabewert/Zeitüberschreitung/Abbruch) unklar
* `bestaetigt`– Codex hat die Übernahme mit `ACK <id>` bestätigt
* `entwertet` – durch Rückwechsel ungültig gemacht (verspäteter Auftrag/ACK)

Alle Schreibvorgänge laufen unter der **globalen** Zustandssperre (`zustand.sperre`) – kurz,
niemals während der 30-Sekunden-Wartezeit der Automatik.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable

from . import zustand
from .signale import _atomar_schreiben, _iso, daten_ordner

WARTET_AUF_WECKUNG = "wartet_auf_weckung"
WECKUNG_WARTET = "Nachricht eingereiht · wartet auf Weckung"
WECKUNG_UNBESTAETIGT = "Weckung unbestätigt"
WECKFRIST = timedelta(seconds=60)
WECKPHASEN = ("sende", WARTET_AUF_WECKUNG)

PHASEN = ("sende", "gesendet", WARTET_AUF_WECKUNG, "fehler", "unklar", "bestaetigt", "entwertet")
OFFEN = ("sende", "gesendet", WARTET_AUF_WECKUNG, "unklar")   # Phasen, in denen noch ein Auftrag unterwegs sein kann


@dataclass(frozen=True)
class Vorgang:
    id: str
    thema: str
    lauf_id: str
    phase: str
    zeit: str                 # ISO-Zeit der letzten Änderung
    fehler: str | None = None


def weckfrist_abgelaufen(zeit: str, jetzt: datetime) -> bool:
    seit = _iso(zeit)
    return seit is not None and jetzt - seit >= WECKFRIST


def weckfristen_pruefen(vorgangsliste: list[Vorgang], jetzt: datetime) -> list[Vorgang]:
    def abgelaufen(v: Vorgang) -> bool:
        return v.phase in WECKPHASEN and weckfrist_abgelaufen(v.zeit, jetzt)

    if not any(map(abgelaufen, vorgangsliste)):
        return vorgangsliste
    return aendern(lambda liste: [
        replace(v, phase="unklar", fehler=WECKUNG_UNBESTAETIGT) if abgelaufen(v) else v for v in liste
    ])


def datei() -> Path:
    return daten_ordner() / "vorgaenge.json"


def _vorgang(roh: object) -> Vorgang | None:
    if not isinstance(roh, dict):
        return None
    ident, thema = roh.get("id"), roh.get("thema")
    lauf_id, phase, zeit = roh.get("lauf_id"), roh.get("phase"), roh.get("zeit")
    if not isinstance(ident, str) or not ident:
        return None
    if not isinstance(thema, str) or not thema:
        return None
    if not isinstance(lauf_id, str) or not lauf_id:
        return None
    if not isinstance(phase, str) or phase not in PHASEN:
        return None
    if not isinstance(zeit, str) or not zeit:
        return None
    fehler = roh.get("fehler")
    return Vorgang(ident, thema, lauf_id, phase, zeit, fehler if isinstance(fehler, str) else None)


def lesen(datei_pfad: Path | None = None) -> list[Vorgang]:
    try:
        roh = json.loads((datei_pfad or datei()).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if not isinstance(roh, list):
        return []
    vorgaenge = [v for v in (_vorgang(e) for e in roh) if v is not None]
    return sorted(vorgaenge, key=lambda v: v.id)


def lesen_streng(datei_pfad: Path | None = None) -> list[Vorgang]:
    """Wie `lesen`, aber fail-closed: nur eine fehlende Datei ergibt `[]`.

    Wirft `ValueError` (bzw. `OSError`) bei nicht lesbarer Datei, kaputtem JSON, Nicht-Liste und einzelnen
    ungültigen Einträgen. Wer daraus auf „kein laufender Vorgang“ schließt (z. B. Reservierung freigeben), muss
    diese Funktion nehmen: eine stillschweigend leere Liste könnte einen laufenden Versand verbergen.
    """
    pfad = datei_pfad or datei()
    try:
        text = pfad.read_text(encoding="utf-8")
    except FileNotFoundError:
        return []
    roh = json.loads(text)
    if not isinstance(roh, list):
        raise ValueError("Vorgangsliste ist keine Liste")
    vorgaenge = [_vorgang(e) for e in roh]
    if any(v is None for v in vorgaenge):
        raise ValueError("Vorgangsliste enthält ungültige Einträge")
    return sorted((v for v in vorgaenge if v is not None), key=lambda v: v.id)


def aendern(funktion: Callable[[list[Vorgang]], list[Vorgang]], frist: float = zustand.FRIST_SEKUNDEN,
            datei_pfad: Path | None = None) -> list[Vorgang]:
    """Vorgangsliste lesen, `funktion` darauf anwenden, atomar zurückschreiben – unter der globalen Sperre.

    Gelesen wird streng (`lesen_streng`): eine beschädigte oder unlesbare Datei, eine Nicht-Liste oder ungültige
    Einträge werfen (`ValueError`/`OSError`) und es wird **nichts** geschrieben – sonst ginge der Bestand verloren.
    Nur eine fehlende Datei gilt als leere Liste.
    """
    with zustand.sperre(frist):
        alt = lesen_streng(datei_pfad)
        neu = funktion(alt)
        pfad = datei_pfad or datei()
        if neu != alt or not pfad.exists():
            _atomar_schreiben(pfad, json.dumps([asdict(v) for v in neu], ensure_ascii=False, indent=2))
        return neu


def finden(vorgangs_id: str, datei_pfad: Path | None = None) -> Vorgang | None:
    return next((v for v in lesen(datei_pfad) if v.id == vorgangs_id), None)


def offene(datei_pfad: Path | None = None) -> list[Vorgang]:
    """Vorgänge, bei denen noch ein Auftrag unterwegs sein könnte (für den Rückwechsel)."""
    return [v for v in lesen(datei_pfad) if v.phase in OFFEN]
