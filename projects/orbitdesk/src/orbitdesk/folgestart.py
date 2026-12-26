"""Freigegebene Folgeaufträge. Reservierung und Reihenfolge teilen eine SQLite-Transaktion."""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from contextlib import contextmanager

from . import chat_inspektor, issue_reihenfolge as ir, leitwarte_bindung as bindung, projekt_folge


ALLE = "null"     # im Feld `erlaubt`: jede wartende Aufgabe des Projekts, in der gewählten Reihenfolge


class Warten(Exception):
    """Nur feste technische Meldungen ohne Kennungen oder Fehlertexte."""


@contextmanager
def _db():
    ir.PFAD.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(ir.PFAD)
    db.row_factory = sqlite3.Row
    try:
        with db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("""CREATE TABLE IF NOT EXISTS folgestart (
                projekt TEXT, pr INTEGER PRIMARY KEY, issue INTEGER, stand TEXT,
                autoren TEXT, pruefer TEXT, erlaubt TEXT, phase TEXT, ziel INTEGER, text TEXT, empfang TEXT)""")
            db.execute("""CREATE UNIQUE INDEX IF NOT EXISTS ein_lauf
                       ON folgestart(projekt) WHERE phase != 'fertig'""")
            db.execute(ir.SCHEMA)
            yield db
    finally:
        db.close()


def _familie(modell: str) -> str:
    name = modell.lower().split("/")[-1]
    for prefix, familie in (("gpt-", "openai"), ("claude-", "anthropic"), ("gemini-", "google"),
                            ("deepseek-", "deepseek")):
        if name.startswith(prefix) and re.fullmatch(r"[a-z0-9._-]+", name):
            return familie
    raise ValueError("Unbekannte Modellfamilie")


def vormerken(*, projekt: str, pr: int, issue: int, stand: str, autoren: list[str], pruefer: str,
              urteil: str, erlaubt: list[int]) -> bool:
    """Lokaler Prüfbeleg des Masters für genau einen PR. Keine browserseitige Freigabe."""
    projekt = bindung.projekt(projekt)
    if (not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", projekt) or not re.fullmatch("[0-9a-f]{40}", stand)
            or not erlaubt or issue in erlaubt or any(type(i) is not int or i <= 0 for i in [pr, issue, *erlaubt])
            or not autoren or urteil != "FREI" or _familie(pruefer) in {_familie(m) for m in autoren}
            or chat_inspektor.ist_sensibles_thema(projekt)):
        raise ValueError("Freigabe fehlt oder ist nicht eindeutig")
    with _db() as db:
        return bool(db.execute("""INSERT OR IGNORE INTO folgestart VALUES
            (?,?,?,?,?,?,?,'offen',NULL,'Wartet auf Merge','')""",
            (projekt, pr, issue, stand, json.dumps(autoren), pruefer, json.dumps(erlaubt))).rowcount)


def automatisch_vormerken(projekt: str, pr: int, issue: int, stand: str) -> bool:
    """Freigabe durch den Schalter „nächste Aufgabe starten“ (#200). Ein Pull Request löst höchstens einmal etwas aus."""
    projekt = bindung.projekt(projekt)
    if (not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", projekt) or not re.fullmatch("[0-9a-f]{40}", stand)
            or any(type(i) is not int or i <= 0 for i in (pr, issue)) or chat_inspektor.ist_sensibles_thema(projekt)):
        raise ValueError("Auftrag ist nicht eindeutig")
    with _db() as db:
        if (db.execute("SELECT 1 FROM folgestart WHERE pr=?", (pr,)).fetchone()
                or db.execute("SELECT 1 FROM folgestart WHERE projekt=? AND phase!='fertig' "
                              "AND NOT (erlaubt=? AND (phase='offen' OR ziel=?))", (projekt, ALLE, issue)).fetchone()):
            return False
        # Ein neuerer Merge belegt auch einen Auftrag als erledigt, dessen Quittung nie kam.
        db.execute("UPDATE folgestart SET phase='fertig',text='Durch neueren Merge erledigt' WHERE projekt=? AND phase!='fertig'",
                   (projekt,))
        db.execute("INSERT INTO folgestart VALUES (?,?,?,?,'[]','',?,'offen',NULL,'Prüft den nächsten Start','')",
                   (projekt, pr, issue, stand, ALLE))
        return True


def zuruecknehmen(projekt: str, text: str = "Ausgeschaltet") -> bool:
    """Einen automatischen, noch nicht reservierten Auftrag beenden. Versandtes bleibt unangetastet."""
    projekt = bindung.projekt(projekt)
    if not any(r["projekt"] == projekt for r in _offen()):
        return False
    with _db() as db:
        return bool(db.execute("UPDATE folgestart SET phase='fertig',text=? WHERE projekt=? AND phase='offen' AND erlaubt=?",
                               (text, projekt, ALLE)).rowcount)


def automatisch(projekt: str) -> bool:
    return any(r["projekt"] == bindung.projekt(projekt) and r["erlaubt"] == ALLE for r in _offen())


def sperrt(eintrag: dict | None) -> bool:
    """Ein automatischer Auftrag, der noch wartet, verhindert keinen Start von Hand."""
    return eintrag is not None and not (eintrag.get("auto") and eintrag.get("phase") == "offen")


def _offen():
    if not ir.PFAD.is_file():
        return []
    db = sqlite3.connect(ir.PFAD)
    db.row_factory = sqlite3.Row
    try:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='folgestart'").fetchone():
            return []
        return [dict(r, projekt=bindung.projekt(r["projekt"]))
                for r in db.execute("SELECT * FROM folgestart WHERE phase != 'fertig'")]
    finally:
        db.close()


def status() -> dict:
    return {r["projekt"]: {**{k: r[k] for k in ("pr", "issue", "ziel", "phase", "text")}, **({"auto": True} if r["erlaubt"] == ALLE else {})}
            for r in _offen()
            if not chat_inspektor.ist_sensibles_thema(r["projekt"])}


def bindungsbeleg(ziel: tuple[str, str]) -> str:
    """Lokaler Abgleich, ohne eine Sitzungskennung ins Board oder die Datenbank zu übernehmen."""
    return hashlib.sha256(json.dumps(ziel).encode()).hexdigest()


def quittieren(projekt: str, pr: int, ziel: int, empfang: tuple[str, str]) -> bool:
    """Nur die zum Auftrag passende lokale Quittung akzeptieren. Laufbeginn bleibt separat."""
    projekt = bindung.projekt(projekt)
    with _db() as db:
        return bool(db.execute("""UPDATE folgestart SET phase='quittiert', text='Quittiert · wartet auf Arbeitsbeginn'
                          WHERE projekt=? AND pr=? AND ziel=? AND phase='versand' AND empfang=?""",
                               (projekt, pr, ziel, bindungsbeleg(empfang))).rowcount)


def _melden(r, text, phase=None):
    with _db() as db:
        db.execute("UPDATE folgestart SET phase=?,text=? WHERE pr=? AND phase=?",
                   (phase or r["phase"], text, r["pr"], r["phase"]))


def _reservieren(r, board):
    thema = r["projekt"]
    if board.get("fehler") or (board.get("stand_alter_s") or 0) > 60:
        raise Warten("Stand unvollständig oder veraltet")
    if not any(p.get("nummer") == r["pr"] and bindung.projekt(p.get("projekt")) == thema
               and p.get("branch", "").endswith(f"-{r['issue']}") for p in board.get("gelandet", [])):
        raise Warten("Wartet auf Merge")
    if bindung.arbeitsplatz(thema, board.get("worktrees") or []) or any(
            bindung.projekt(a.get("thema")) == thema for a in board.get("aktivitaet", [])):
        raise Warten("Arbeitskopie oder Chat noch belegt")
    if r["erlaubt"] == ALLE and projekt_folge.sperren(board)(thema):
        raise Warten("Es arbeiten schon genug Projekte gleichzeitig")
    with _db() as db:
        liste = ir._liste(board, db).get(thema, [])
        ziel = next((i for i in liste if i != r["issue"]), None)
        if not ziel:
            raise Warten("Keine Folgeaufgabe offen")
        if r["erlaubt"] != ALLE and ziel not in json.loads(r["erlaubt"]):
            raise Warten("Nächste Aufgabe nicht freigegeben")
        # Commit vor dem externen Aufruf. Auch nach einem Absturz niemals blind erneut senden.
        if db.execute("""UPDATE folgestart SET ziel=?,empfang=?,phase='versand',text='Versand ungeklärt · wartet auf Quittung'
                      WHERE pr=? AND phase='offen'""",
                      (ziel, bindungsbeleg(r["bindung"]), r["pr"])).rowcount:
            return ziel
    return None


def takt(stand_fn, senden_fn, weck_fn=None):
    for r in _offen():
        if r["phase"] == "versand":
            grund = ""
            try:
                grund = weck_fn(r) if weck_fn else ""
            except Exception:
                pass
            if grund and r["text"] != grund:
                _melden(r, grund)
            continue
        try:
            board = stand_fn(r)
            if r["phase"] == "quittiert":
                platz = bindung.belegungen(board).get(r["projekt"], {})
                if platz.get("issue") == r["ziel"] and platz.get("status") == "aktiv":
                    _melden(r, "Arbeitsbeginn beobachtet", "fertig")
                continue
            ziel = _reservieren(r, board)
            if ziel:
                status = senden_fn(r, ziel)
                text = {"zugestellt": "Zugestellt", "eingereiht": "Eingereiht",
                        "wartet_auf_sitzungsaktivitaet": "Wartet auf Weckung"}.get(status, "Versand ungeklärt")
                _melden({**r, "phase": "versand"}, text + " · wartet auf Quittung")
        except Warten as exc:
            _melden(r, str(exc))
        except Exception:
            _melden(r, "Prüfung fehlgeschlagen · kein weiterer Start")
