"""Reihenfolge der Projekte, eingeklappte Projekte und die Grenze für gleichzeitige Arbeit (#200).

Sortieren und Einklappen startet nichts und stoppt nichts. Der Schalter `weiter` gibt frei, dass nach einem Merge die
nächste Aufgabe des Projekts von allein startet (`folge_dienst`). Gespeichert wird lokal neben
der Reihenfolge der Aufgaben (`issue_reihenfolge`), GitHub bleibt unverändert.
"""
from __future__ import annotations

import re
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from typing import Any, Callable

from . import chat_inspektor, issue_reihenfolge as ir, leitwarte_bindung as bindung

SCHEMA = ("CREATE TABLE IF NOT EXISTS projektfolge (projekt TEXT PRIMARY KEY, position INTEGER, zu INTEGER NOT NULL DEFAULT 0)",
          "CREATE TABLE IF NOT EXISTS projektgrenze (id INTEGER PRIMARY KEY CHECK (id = 1), anzahl INTEGER)")
GRENZEN = (1, 2, 3, 4, 5)
STANDARD_GRENZE = 3
MUSTER = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")


def _gespeichert() -> tuple[list[tuple[str, int | None, int]], int]:
    if not ir.PFAD.exists():
        return [], STANDARD_GRENZE
    with closing(sqlite3.connect(ir.PFAD)) as db:
        tabellen = {z[0] for z in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        zeilen = list(db.execute("SELECT projekt,position,zu FROM projektfolge")) if "projektfolge" in tabellen else []
        grenze = db.execute("SELECT anzahl FROM projektgrenze").fetchone() if "projektgrenze" in tabellen else None
    return zeilen, grenze[0] if grenze and grenze[0] in GRENZEN else STANDARD_GRENZE


def _freigaben(tabelle: str) -> dict[str, str]:
    if not ir.PFAD.exists():
        return {}
    with closing(sqlite3.connect(ir.PFAD)) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (tabelle,)).fetchone():
            return {}
        return {bindung.chat_projekt(p): seit for p, seit in db.execute(f"SELECT projekt,seit FROM {tabelle}")}


def weiter() -> dict[str, str]:
    """Projekte, die nach einer Aufgabe selbst mit der nächsten weitermachen, mit dem Zeitpunkt des Einschaltens."""
    return _freigaben("projektweiter")


def landen() -> dict[str, str]:
    """Projekte, deren Chat OrbitDesk für offene Pull Requests weckt (#432), mit dem Zeitpunkt des Einschaltens."""
    return _freigaben("projektlanden")


def _freigabe_setzen(tabelle: str, projekt: str, an: bool) -> str:
    name = bindung.chat_projekt(projekt)      # #594: Merges und Aufgaben gehören zum Projekt, auch wenn der Chat anders heißt
    if not MUSTER.fullmatch(name):
        raise ValueError("Projekt ist ungültig.")
    ir.PFAD.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(ir.PFAD)) as db, db:
        db.execute(f"CREATE TABLE IF NOT EXISTS {tabelle} (projekt TEXT PRIMARY KEY, seit TEXT NOT NULL)")
        if an:
            db.execute(f"INSERT OR IGNORE INTO {tabelle} VALUES (?,?)",
                       (name, datetime.now(timezone.utc).isoformat(timespec="seconds")))
        else:
            for (alt,) in list(db.execute(f"SELECT projekt FROM {tabelle}")):
                if bindung.chat_projekt(alt) == name:
                    db.execute(f"DELETE FROM {tabelle} WHERE projekt=?", (alt,))
    return name


def landen_setzen(projekt: str, an: bool) -> None:
    """Bewusste Freigabe je Projekt, dass sein Chat für Prüfung, Nachziehen und Merge geweckt wird (#432)."""
    from . import landung
    name = _freigabe_setzen("projektlanden", projekt, an)
    if not an:
        landung.zuruecknehmen(name)


def weiter_setzen(projekt: str, an: bool) -> None:
    """Bewusste Freigabe je Projekt. Beim Ausschalten entfällt auch ein noch nicht versandter Auftrag."""
    from . import folgestart
    name = _freigabe_setzen("projektweiter", projekt, an)
    if not an:
        folgestart.zuruecknehmen(name)


def arbeitende(board: dict) -> set[str]:
    """Projekte, in denen gerade ein Chat arbeitet. Ein ruhender Chat oder ein liegender Branch zählt nicht.

    Gleiche Quellen wie die Anzeige: eindeutige Belegung, Aktivität und laufende Chats ohne Branch.
    """
    chats = [a for a in [*(board.get("aktivitaet") or []), *(board.get("chatstand") or [])]
             if a.get("thema") and a.get("harness") and a.get("bestaetigt", True) and not a.get("ruht")]
    namen = {bindung.projekt(a["thema"]) for a in chats}
    return ({bindung._CHAT_PROJEKTE.get(n, n) for n in namen}
            | {p for p, platz in (board.get("belegungen") or {}).items() if platz.get("status") == "aktiv" and platz.get("harness")})


def lesen(board: dict) -> dict[str, Any]:
    """Für das Board: sortierte Projekte, eingeklappte Projekte, Grenze und Zahl der arbeitenden Projekte."""
    zeilen, grenze = _gespeichert()
    return {"folge": [p for p, platz, _ in sorted(zeilen, key=lambda z: (z[1] is None, z[1] or 0, z[0])) if platz is not None],
            "zu": sorted(p for p, _, zu in zeilen if zu), "grenze": grenze, "arbeiten": len(arbeitende(board)), "weiter": sorted(weiter())}


def sperren(board: dict) -> Callable[[str], str]:
    """Einmal messen, dann je Projekt fragen: Grund, warum es gerade nicht starten darf; leer, wenn Platz ist."""
    laufend = arbeitende(board)
    try:
        grenze = _gespeichert()[1]
    except sqlite3.Error:
        grenze = STANDARD_GRENZE        # nicht lesbar: die Vorgabe gilt weiter
    voll = "" if len(laufend) < grenze else (
        f"Gleichzeitig arbeitende Projekte: {len(laufend)}, eingestellt sind höchstens {grenze}. "
        "Starte es, sobald eines fertig ist, oder ändere die Grenze in den Einstellungen.")
    return lambda projekt: "" if bindung.projekt(projekt) in laufend else voll


def _einsortieren(alt: list[str], neu: list[str]) -> list[str]:
    """Die Oberfläche schickt nur sichtbare Projekte. Die übrigen behalten ihren Platz, etwa weil dort gerade alles
    in Arbeit ist und nichts wartet (#438)."""
    rest = list(neu)
    folge = [rest.pop(0) if p in neu else p for p in alt]
    return folge + rest


def aendern(anfrage: dict[str, Any]) -> None:
    """Genau eine Änderung: `folge` (Liste), `projekt` mit `zu` oder `weiter` (an/aus) oder `grenze`."""
    if not isinstance(anfrage, dict) or len(set(anfrage) & {"folge", "projekt", "grenze"}) != 1:
        raise ValueError("Genau eine Änderung angeben: Reihenfolge, Projekt oder Grenze.")
    folge, projekt, grenze = anfrage.get("folge"), anfrage.get("projekt"), anfrage.get("grenze")
    if "folge" in anfrage:
        namen = [bindung.projekt(p) for p in folge] if isinstance(folge, list) and all(isinstance(p, str) for p in folge) else []
        if not namen or len(namen) > 200 or len(set(namen)) != len(namen) or not all(MUSTER.fullmatch(p) for p in namen):
            raise ValueError("Reihenfolge der Projekte ist ungültig.")
    elif "projekt" in anfrage:
        name = bindung.projekt(projekt) if isinstance(projekt, str) else ""
        felder = set(anfrage) & {"zu", "weiter"}
        if not MUSTER.fullmatch(name) or len(felder) != 1 or not isinstance(anfrage[next(iter(felder))], bool):
            raise ValueError("Projekt und an/aus erforderlich.")
        if "weiter" in anfrage:
            if chat_inspektor.ist_sensibles_thema(name):
                raise ValueError("Dieses Projekt startet nie von allein.")
            weiter_setzen(name, anfrage["weiter"])
            return
    elif isinstance(grenze, bool) or grenze not in GRENZEN:
        raise ValueError(f"Die Grenze liegt zwischen {GRENZEN[0]} und {GRENZEN[-1]} Projekten.")
    ir.PFAD.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(ir.PFAD)) as db, db:
        for tabelle in SCHEMA:
            db.execute(tabelle)
        if "folge" in anfrage:
            alt = [z[0] for z in db.execute("SELECT projekt FROM projektfolge WHERE position IS NOT NULL ORDER BY position")]
            for platz, p in enumerate(_einsortieren(alt, namen)):
                db.execute("INSERT INTO projektfolge (projekt,position) VALUES (?,?) "
                           "ON CONFLICT(projekt) DO UPDATE SET position=excluded.position", (p, platz))
        elif "projekt" in anfrage:
            db.execute("INSERT INTO projektfolge (projekt,zu) VALUES (?,?) ON CONFLICT(projekt) DO UPDATE SET zu=excluded.zu",
                       (name, int(anfrage["zu"])))
        else:
            db.execute("INSERT INTO projektgrenze VALUES (1,?) ON CONFLICT(id) DO UPDATE SET anzahl=excluded.anzahl", (grenze,))
