"""Lokale Priorität je Projekt. Nur Issue-Nummern, kein Start und keine GitHub-Änderung."""
from __future__ import annotations

import re
import sqlite3
from contextlib import closing
from pathlib import Path

from . import issue_thema, signale
from .leitwarte_bindung import belegungen, zuordnung

SCHEMA = "CREATE TABLE IF NOT EXISTS folge (projekt TEXT, nr INTEGER, position INTEGER, PRIMARY KEY(projekt,nr))"
PFAD = signale.daten_ordner() / "issue-reihenfolge.sqlite"


def _version(titel: object) -> tuple[float, ...]:
    """Geplante Version aus „<Projekt> v0.10.71: …“. Ohne Version ans Ende (#395)."""
    treffer = re.match(r"[^:]*?\bv(\d+)\.(\d+)(?:\.(\d+))?[^:]*:", str(titel or ""), re.I)
    return tuple(float(t or 0) for t in treffer.groups()) if treffer else (float("inf"),)


def _liste(board: dict, db: sqlite3.Connection | None) -> dict[str, list[int]]:
    belegt = belegungen(board)
    lokal = issue_thema.laden()
    gruppen: dict[str, set[int]] = {}
    version: dict[int, tuple[float, ...]] = {}
    for i in board.get("issues") or []:
        name, nr = zuordnung(i, lokal)[0], i.get("nummer")
        if not name or type(nr) is not int or nr <= 0 or belegt.get(name, {}).get("issue") == nr:
            continue
        gruppen.setdefault(name, set()).add(nr)
        version[nr] = _version(i.get("titel"))
    rang = {}
    if db is not None:
        for name, nr, position in db.execute("SELECT projekt,nr,position FROM folge"):
            rang[name, nr] = position
    return {name: sorted(nummern, key=lambda n: (rang.get((name, n), float("inf")), version[n], n))
            for name, nummern in gruppen.items()}


def lesen(board: dict, pfad: Path | None = None) -> dict[str, list[int]]:
    datei = pfad or PFAD
    if not datei.exists():
        return _liste(board, None)
    with closing(sqlite3.connect(datei)) as db:
        return _liste(board, db)


def tauschen(board: dict, vorher: int, nachher: int, pfad: Path | None = None) -> dict[str, list[int]]:
    """Tauscht genau ein noch in dieser Reihenfolge benachbartes Paar."""
    if type(vorher) is not int or type(nachher) is not int or vorher == nachher:
        raise ValueError("Zwei verschiedene Issue-Nummern erforderlich.")

    def neu(liste: list[int]) -> list[int] | None:
        index = liste.index(vorher)
        if liste[index:index+2] != [vorher, nachher]:
            return None
        return [*liste[:index], nachher, vorher, *liste[index+2:]]

    return _umordnen(board, vorher, neu, pfad)


def verschieben(board: dict, nummer: int, vor: int | None, pfad: Path | None = None) -> dict[str, list[int]]:
    """Setzt eine wartende Aufgabe vor eine andere desselben Projekts; `None` heißt ans Ende (#200)."""
    if type(nummer) is not int or (vor is not None and type(vor) is not int) or nummer == vor:
        raise ValueError("Zwei verschiedene Issue-Nummern erforderlich.")

    def neu(liste: list[int]) -> list[int] | None:
        rest = [n for n in liste if n != nummer]
        if vor is not None and vor not in rest:
            return None
        index = len(rest) if vor is None else rest.index(vor)
        return [*rest[:index], nummer, *rest[index:]]

    return _umordnen(board, nummer, neu, pfad)


def _umordnen(board: dict, nummer: int, neu, pfad: Path | None) -> dict[str, list[int]]:
    if any(str(f).startswith(("worktrees:", "issues:")) for f in board.get("fehler") or []):
        raise ValueError("Board unvollständig. Bitte aktualisieren.")
    datei = pfad or PFAD
    datei.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(datei)) as db, db:
        db.execute(SCHEMA)
        db.execute("BEGIN IMMEDIATE")
        gruppen = _liste(board, db)
        for name, liste in gruppen.items():
            if nummer not in liste:
                continue
            if (db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='folgestart'").fetchone()
                    and db.execute("SELECT 1 FROM folgestart WHERE projekt=? AND phase IN ('versand','quittiert')",
                                   (name,)).fetchone()):
                raise ValueError("Folgeauftrag bereits reserviert.")
            geordnet = neu(liste)
            if geordnet is None:
                break
            gruppen[name] = geordnet
            db.execute("DELETE FROM folge WHERE projekt=?", (name,))
            db.executemany("INSERT INTO folge VALUES (?,?,?)",
                           ((name, n, i) for i, n in enumerate(geordnet)))
            return gruppen
        raise ValueError("Reihenfolge geändert oder Aufgabe belegt. Bitte aktualisieren.")
