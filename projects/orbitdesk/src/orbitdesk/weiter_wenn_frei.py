"""„Weiter, sobald frei“ (#279): Ein Projekt im Limit wartet auf sein Programm und wird danach genau einmal geweckt.

Gewartet wird nur auf ausdrücklichen Klick. Geweckt wird nach einer frischen Frei-Messung, nie nach einer angenommenen
Uhrzeit. Hat inzwischen ein anderes Programm übernommen, entfällt das Warten.
"""
from __future__ import annotations

import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from . import chat_inspektor, chat_nachricht, folge_dienst as fd, folgestart as fs, kaskade, leitwarte_bindung as bindung, zusammenhang

SCHEMA = """CREATE TABLE IF NOT EXISTS weiterfrei (projekt TEXT PRIMARY KEY, thema TEXT, harness TEXT, empfang TEXT, zeit REAL,
            phase TEXT, text TEXT)"""
HOECHSTENS_S = 8 * 86400.0      # länger als ein Wochenfenster wartet niemand
ANZEIGE_S = 6 * 3600.0


def _zeilen() -> list[dict[str, Any]]:
    with fs._db() as db:
        db.execute(SCHEMA)
        return [dict(z) for z in db.execute("SELECT * FROM weiterfrei")]


def _setzen(z: dict[str, Any], phase: str, text: str, jetzt: float | None = None) -> bool:
    with fs._db() as db:
        return bool(db.execute("UPDATE weiterfrei SET phase=?,text=?,zeit=? WHERE projekt=? AND phase=? AND zeit=?",
                               (phase, text, z["zeit"] if jetzt is None else jetzt, z["projekt"], z["phase"], z["zeit"])).rowcount)


def merken(repo: Path, thema: str, uhr: Callable[[], float] = time.time) -> str:
    """Merkt das Warten vor und liefert den Namen des Programms. `Warten` nennt den Grund, warum es nicht geht."""
    ziel = fd._bindung(repo, thema, freigegeben=True)
    if ziel[0] == "hermes":
        raise fs.Warten("Hermes hat kein Abo-Limit")
    stand = kaskade.alle_verfuegbarkeiten(thema=thema).get(ziel[0])
    name = fd.anzeige.MASTER_NAMEN.get(ziel[0], ziel[0])
    if stand is None or stand.zustand != kaskade.LIMIT:
        raise fs.Warten(f"{name} ist gerade nicht im Limit")
    with fs._db() as db:
        db.execute(SCHEMA)
        db.execute("INSERT OR REPLACE INTO weiterfrei VALUES (?,?,?,?,?,'offen',?)",
                   (bindung.projekt(thema), thema, ziel[0], fs.bindungsbeleg(ziel), uhr(), f"macht weiter, sobald {name} frei ist"))
    return name


def entfernen(thema: str) -> None:
    with fs._db() as db:
        db.execute(SCHEMA)
        db.execute("DELETE FROM weiterfrei WHERE projekt=? AND phase='offen'", (bindung.projekt(thema),))


def offen() -> bool:
    return any(z["phase"] == "offen" for z in _zeilen())


def takt(repo: Path, uhr: Callable[[], float] = time.time) -> None:
    for z in _zeilen():
        if z["phase"] != "offen":
            continue
        name, jetzt = fd.anzeige.MASTER_NAMEN.get(z["harness"], z["harness"]), uhr()
        if jetzt - z["zeit"] > HOECHSTENS_S:
            _setzen(z, "vorbei", "Warten abgelaufen", jetzt)
            continue
        try:
            ziel = fd._bindung(repo, z["thema"], freigegeben=True)
            if ziel[0] != z["harness"] or fs.bindungsbeleg(ziel) != z["empfang"]:
                _setzen(z, "vorbei", "ein anderer Chat hat übernommen", jetzt)
                continue
            fd._frei(ziel[0], z["thema"])
            chat = chat_inspektor.agent_ausfuehrungs_status(*ziel, thema=z["thema"])
            if chat.get("aktiv"):
                _setzen(z, "vorbei", f"{name} arbeitet schon wieder", jetzt)
                continue
            # Der Status allein genügt nie: „bereit“ kommt auch bei Lesefehlern, „inaktiv“ sagt nichts. Es zählt das stille Protokoll.
            if chat.get("status") not in ("bereit", "inaktiv") or not zusammenhang.chat_ruht(
                    *ziel, datetime.fromtimestamp(jetzt, timezone.utc)):
                text = f"{name} ist frei, aber der Chat ist gerade nicht klar erkennbar"
                if z["text"] != text:
                    _setzen(z, "offen", text)
                continue
        except fs.Warten:
            continue                                       # weiter warten, der Text am Shuttle stimmt noch
        if not _setzen(z, "versand", f"{name} ist frei, Versand noch nicht bestätigt", jetzt):      # vor dem Aufruf: nie doppelt
            continue
        z = {**z, "phase": "versand", "zeit": jetzt}
        text = (f"OrbitDesk: Dein Kontingent ist wieder frei. Prüfe mit der Besitzdatei, ob du für {z['thema']} noch zuständig bist, "
                "sieh dir git status an und arbeite im selben Ordner und Branch weiter. Nichts verwerfen.")
        try:
            erg = chat_nachricht.senden(*ziel, z["thema"], text, hintergrund=True, als_user=ziel[0] == "agy")
            ok = bool(erg.ok)
        except Exception:  # noqa: BLE001 - vielleicht doch angekommen, nicht wiederholen
            ok = False
        _setzen(z, "gesendet" if ok else "ungeklaert",
                f"{name} ist wieder frei und geweckt" if ok else f"Wecken von {name} nicht bestätigt · bitte im Chat nachsehen")


def status(uhr: Callable[[], float] = time.time) -> dict[str, dict[str, str]]:
    return {z["projekt"]: {"phase": z["phase"], "text": z["text"]} for z in _zeilen()
            if not chat_inspektor.ist_sensibles_thema(z["thema"]) and (z["phase"] == "offen" or uhr() - z["zeit"] < ANZEIGE_S)}
