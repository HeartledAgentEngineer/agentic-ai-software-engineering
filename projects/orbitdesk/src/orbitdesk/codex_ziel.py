"""Codex-Ziele nach einem Limit fortsetzen (#593).

Ein Codex-Ziel (`/goal`) bleibt nach einem Nutzungslimit auf `usageLimited` stehen. OrbitDesk liest den Zustand am App-Server und setzt
das Ziel wieder auf `active`, sobald Codex frei ist. Das allein startet nichts: Erst eine kurze Nachricht über den normalen Sendeweg
lässt den Chat weiterlaufen, danach arbeitet Codex von selbst bis zum Ziel.

Schranken: nur `usageLimited`, nur wenn das Projekt Codex gehört, der Chat ruht und Codex frisch gemessen frei ist. Je Limit gibt es
höchstens einen Versuch. Der Zieltext wird weder gespeichert noch angezeigt noch verändert.
"""
from __future__ import annotations

import time
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import chat_inspektor, chat_nachricht, codex_messen, codex_senden, folge_dienst as fd, folgestart as fs
from . import leitwarte_bindung as bindung, projekt_folge, zusammenhang

LIMIT = "usageLimited"
LAEUFT_S = 120.0              # so lange gilt ein begonnener Versuch als laufend, auch für den Knopf
NOCHMAL = "Erneuter Weckruf. Arbeitest du schon am Ziel, ist nichts weiter zu tun. "
SCHLAEFT = "schlaeft"         # nur hier: Ziel ist aktiv, der Chat ist aber nicht aufgewacht
TEXTE = {"active": "Codex-Ziel läuft", LIMIT: "Codex-Ziel steht seit dem Limit", "paused": "Codex-Ziel ist pausiert",
         "blocked": "Codex-Ziel ist blockiert", "budgetLimited": "Codex-Ziel hat sein Budget verbraucht", "complete": "Codex-Ziel ist erreicht",
         SCHLAEFT: "Codex-Ziel ist aktiv, der Chat ist aber nicht aufgewacht"}
LESEN_S = 300.0              # so oft wird der Zustand gelesen
ABSTAND_S = 3600.0           # frühestens so bald nach einem Versuch der nächste, auch nach einem neuen Limit
HOECHSTALTER_S = 7 * 86400.0     # ein älteres Ziel setzt nur noch der Nutzer fort
ANZEIGE_S = 6 * 3600.0
FRIST_S = 20.0
SCHEMA = """CREATE TABLE IF NOT EXISTS codexziel (projekt TEXT PRIMARY KEY, thema TEXT, sitzung TEXT, stand TEXT, seit REAL,
            versuch TEXT, versucht REAL, ergebnis TEXT)"""
NACHRICHT = ("OrbitDesk: Dein Kontingent ist wieder frei und dein Ziel ist wieder aktiv. Prüfe mit der Besitzdatei, ob du für {thema} noch "
             "zuständig bist, sieh dir git status an und arbeite im selben Ordner und Branch am Ziel weiter. Nichts verwerfen. Führt "
             "inzwischen ein anderes Programm, hör auf.")
_gelesen = {"zeit": 0.0}


def _zeilen() -> dict[str, dict[str, Any]]:
    if not fs.ir.PFAD.is_file():
        return {}
    with fs._db() as db:
        db.execute(SCHEMA)
        return {z["projekt"]: dict(z) for z in db.execute("SELECT * FROM codexziel")}


def _merken(z: dict[str, Any]) -> None:
    with fs._db() as db:
        db.execute(SCHEMA)
        db.execute("INSERT OR REPLACE INTO codexziel VALUES (:projekt,:thema,:sitzung,:stand,:seit,:versuch,:versucht,:ergebnis)", z)


def _reservieren(alt: dict[str, Any], neu: dict[str, Any]) -> bool:
    """Knopf und Automatik können gleichzeitig prüfen. Nur einer von beiden bekommt den Versuch."""
    with fs._db() as db:
        return bool(db.execute("""UPDATE codexziel SET versuch=?,versucht=?,ergebnis=? WHERE projekt=? AND sitzung=? AND stand=? AND versuch=?
                                  AND versucht=?""", (neu["versuch"], neu["versucht"], neu["ergebnis"], alt["projekt"], alt["sitzung"],
                                                      alt["stand"], alt["versuch"], alt["versucht"])).rowcount)


def aus() -> dict[str, str]:
    """Projekte, in denen der Nutzer das automatische Fortsetzen abgeschaltet hat."""
    return projekt_folge._freigaben("projektzielaus")


def schalten(projekt: str, an: bool) -> None:
    projekt_folge._freigabe_setzen("projektzielaus", projekt, not an)


def _ziel_rpc(auftraege: list[tuple[str, dict[str, Any]]]) -> list[dict[str, Any] | None]:
    """Fragt den App-Server. Je Auftrag kommt das Ziel zurück, ein leeres Feld ohne Ziel oder `None`, wenn es nicht lesbar war."""
    def gespraech(g: codex_messen._Gespraech) -> list[dict[str, Any] | None]:
        ergebnis: list[dict[str, Any] | None] = []
        for nr, (methode, werte) in enumerate(auftraege, 2):
            g.senden(codex_messen._nachricht(id=nr, method=methode, params=werte))
            try:
                ziel = g.antwort(nr).get("goal")
                ergebnis.append(ziel if isinstance(ziel, dict) else {})
            except codex_messen.MessFehler as fehler:
                if fehler.klasse != codex_messen.FEHLERANTWORT:
                    raise
                ergebnis.append(None)      # ein Chat, den Codex nicht kennt, hält die anderen nicht auf
        return ergebnis

    programm = codex_senden.programm()
    if not programm:
        raise codex_messen.MessFehler(codex_messen.PROGRAMM)
    return codex_messen._abfragen(programm, FRIST_S, gespraech, {"experimentalApi": True})


def _stand(ziel: dict[str, Any]) -> tuple[str, float]:
    stand, seit = ziel.get("status"), ziel.get("updatedAt")
    return (stand if stand in TEXTE else "", float(seit) if isinstance(seit, (int, float)) and not isinstance(seit, bool) else 0.0)


def lesen(rpc: Callable[..., list[dict[str, Any] | None]] = _ziel_rpc) -> None:
    """Zustand der Ziele aller eindeutig verbundenen Codex-Chats auffrischen."""
    chats: dict[str, tuple[str, str]] = {}
    for thema, _h, _s in chat_inspektor.gebundene_sitzungen(harness="codex"):
        ziel = None if chat_inspektor.ist_sensibles_thema(thema) else chat_inspektor.gebundene_sitzung(thema, harness="codex")
        if ziel:
            chats[bindung.chat_projekt(thema)] = (thema, ziel[1])
    antworten = rpc([("thread/goal/get", {"threadId": s}) for _t, s in chats.values()]) if chats else []
    alt = _zeilen()
    for (projekt, (thema, sitzung)), ziel in zip(chats.items(), antworten):
        if ziel is None:
            continue
        stand, seit = _stand(ziel)
        bisher = alt.get(projekt)
        if not stand and not bisher:
            continue
        if bisher and bisher["stand"] == SCHLAEFT and stand == "active" and seit == bisher["seit"]:
            stand = SCHLAEFT      # seit dem Versuch hat sich nichts bewegt
        gleich = bisher if bisher and bisher["sitzung"] == sitzung else {}
        _merken(dict(projekt=projekt, thema=thema, sitzung=sitzung, stand=stand, seit=seit, versuch=gleich.get("versuch") or "",
                     versucht=gleich.get("versucht") or 0.0,
                     ergebnis="" if stand == LIMIT and seit != gleich.get("seit") else gleich.get("ergebnis") or ""))      # neues Limit
    for projekt in set(alt) - set(chats):
        _merken({**alt[projekt], "stand": ""})      # kein eindeutiger Chat mehr: nichts anzeigen, nichts fortsetzen


def fortsetzen(repo: Path, projekt: str, *, vom_nutzer: bool = False, rpc: Callable[..., list[dict[str, Any] | None]] = _ziel_rpc,
               uhr: Callable[[], float] = time.time) -> str:
    """Setzt ein vom Limit angehaltenes Ziel fort. `Warten` nennt den Grund, warum es gerade nicht geht."""
    projekt = bindung.chat_projekt(projekt)
    z = _zeilen().get(projekt)
    if not z or z["stand"] not in ((LIMIT, SCHLAEFT) if vom_nutzer else (LIMIT,)):
        raise fs.Warten("Kein Codex-Ziel, das am Limit steht")
    if 0 <= uhr() - z["versucht"] < LAEUFT_S:
        raise fs.Warten("Das Ziel wird gerade schon fortgesetzt")
    nochmal = z["stand"] == SCHLAEFT
    ziel = fd._bindung(repo, z["thema"], freigegeben=True)
    if ziel[0] != "codex" or ziel[1] != z["sitzung"]:
        raise fs.Warten("Das Projekt führt gerade ein anderes Programm oder ein anderer Chat")
    fd._frei("codex", z["thema"])
    jetzt = uhr()
    if chat_inspektor.agent_ausfuehrungs_status(*ziel, thema=z["thema"]).get("aktiv") or not zusammenhang.chat_ruht(
            *ziel, datetime.fromtimestamp(jetzt, timezone.utc)):
        raise fs.Warten("Codex arbeitet gerade oder ist noch nicht zur Ruhe gekommen")
    frisch = (rpc([("thread/goal/get", {"threadId": ziel[1]})]) or [None])[0]
    stand, seit = _stand(frisch or {})
    if stand != (LIMIT if z["stand"] == LIMIT else "active") or seit != z["seit"]:
        if frisch is not None:
            _merken({**z, "stand": stand, "seit": seit})
        raise fs.Warten("Das Ziel hat sich inzwischen geändert")
    beleg = f"{ziel[1]}:{seit:.0f}"
    if not vom_nutzer and (z["versuch"] == beleg or jetzt - z["versucht"] < ABSTAND_S or jetzt - seit > HOECHSTALTER_S):
        raise fs.Warten("Für dieses Limit gab es schon einen Versuch")
    neu = {**z, "versuch": beleg, "versucht": jetzt, "ergebnis": "Fortsetzen ist nicht bestätigt · bitte im Chat nachsehen"}
    if not _reservieren(z, neu):      # vor dem Eingriff: nie doppelt
        raise fs.Warten("Das Ziel wird gerade schon fortgesetzt")
    z = neu
    if fd._bindung(repo, z["thema"], freigegeben=True) != ziel:      # die Abfragen dauern Sekunden
        raise fs.Warten("Das Projekt hat gerade das Programm gewechselt")
    if stand == LIMIT:
        gesetzt = (rpc([("thread/goal/set", {"threadId": ziel[1], "status": "active", "origin": "user" if vom_nutzer else "automatic"})])
                   or [None])[0]
        stand, seit = _stand(gesetzt or {})
        if stand != "active":
            _merken({**z, "ergebnis": "Codex hat das Ziel nicht wieder aktiviert"})
            raise fs.Warten("Codex hat das Ziel nicht wieder aktiviert")
    z = {**z, "stand": SCHLAEFT, "seit": seit, "ergebnis": ""}
    _merken(z)      # bis der Weckruf bestätigt ist
    if fd._bindung(repo, z["thema"], freigegeben=True) != ziel:
        raise fs.Warten("Das Projekt hat gerade das Programm gewechselt, der Chat wurde nicht geweckt")
    erg = chat_nachricht.senden(*ziel, z["thema"], (NOCHMAL if nochmal else "") + NACHRICHT.format(thema=z["thema"]), hintergrund=True)
    if not erg.ok or erg.status == "wartet_auf_weckung":
        raise fs.Warten("Das Ziel ist aktiv, aber der Chat ist nicht aufgewacht")
    text = "Codex-Ziel fortgesetzt" if vom_nutzer else "Codex-Ziel nach dem Limit selbst fortgesetzt"
    _merken({**z, "stand": "active", "ergebnis": text})
    return text


def takt(repo: Path, rpc: Callable[..., list[dict[str, Any] | None]] = _ziel_rpc, uhr: Callable[[], float] = time.time,
         darf: Callable[[], bool] = lambda: True) -> None:
    """Liest immer. Von selbst fortgesetzt wird nur, wenn `darf` zustimmt, also nie aus einem Entwicklungsstand."""
    jetzt = uhr()
    if 0 <= jetzt - _gelesen["zeit"] < LESEN_S:
        return
    _gelesen["zeit"] = jetzt
    lesen(rpc)
    if not darf():
        return
    erlaubt = set(projekt_folge.weiter()) - set(aus())
    for projekt, z in _zeilen().items():
        if z["stand"] != LIMIT or projekt not in erlaubt:
            continue
        try:
            fortsetzen(repo, projekt, rpc=rpc, uhr=uhr)
        except Exception:  # noqa: BLE001 - Warten oder Fehler: keine privaten Texte, ein Projekt hält die anderen nicht auf
            continue


def status(uhr: Callable[[], float] = time.time) -> dict[str, dict[str, Any]]:
    """Für den Projektkopf. Ein erreichtes Ziel verschwindet nach sechs Stunden."""
    ergebnis = {}
    for projekt, z in _zeilen().items():
        if not z["stand"] or chat_inspektor.ist_sensibles_thema(z["thema"]) or (z["stand"] == "complete" and uhr() - z["seit"] > ANZEIGE_S):
            continue
        frisch = z["ergebnis"] if z["ergebnis"] and uhr() - z["versucht"] < ANZEIGE_S else ""
        ergebnis[projekt] = {"stand": z["stand"], "thema": z["thema"], "text": TEXTE[z["stand"]] + (f" · {frisch}" if frisch else ""),
                             "knopf": z["stand"] in (LIMIT, SCHLAEFT)}
    return ergebnis
