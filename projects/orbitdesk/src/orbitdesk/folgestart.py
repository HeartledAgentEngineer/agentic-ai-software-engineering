"""Freigegebene Folgeaufträge. Reservierung und Reihenfolge teilen eine SQLite-Transaktion."""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

from . import chat_inspektor, issue_reihenfolge as ir, leitwarte_bindung as bindung, projekt_folge


ALLE = "null"     # im Feld `erlaubt`: jede wartende Aufgabe des Projekts, in der gewählten Reihenfolge


def _jetzt_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Warten(Exception):
    """Nur feste technische Meldungen ohne Kennungen oder Fehlertexte."""


def _spalten_ergaenzen(db: sqlite3.Connection) -> None:
    vorhanden = {row[1] for row in db.execute("PRAGMA table_info(folgestart)")}
    for spalte in ("zeit", "empfang_zeit"):
        if spalte not in vorhanden:
            db.execute(f"ALTER TABLE folgestart ADD COLUMN {spalte} TEXT DEFAULT ''")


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
                autoren TEXT, pruefer TEXT, erlaubt TEXT, phase TEXT, ziel INTEGER, text TEXT, empfang TEXT,
                zeit TEXT DEFAULT '', empfang_zeit TEXT DEFAULT '')""")
            _spalten_ergaenzen(db)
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
        return bool(db.execute("""INSERT OR IGNORE INTO folgestart
            (projekt, pr, issue, stand, autoren, pruefer, erlaubt, phase, ziel, text, empfang, zeit, empfang_zeit)
            VALUES (?,?,?,?,?,?,?,'offen',NULL,'Wartet auf Merge','',?,'')""",
            (projekt, pr, issue, stand, json.dumps(autoren), pruefer, json.dumps(erlaubt), _jetzt_iso())).rowcount)


def automatisch_vormerken(projekt: str, pr: int, issue: int, stand: str) -> bool:
    """Freigabe durch den Schalter „nächste Aufgabe starten“ (#200). Ein Pull Request löst höchstens einmal etwas aus."""
    projekt = bindung.projekt(projekt)
    if (not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", projekt) or not re.fullmatch("[0-9a-f]{40}", stand)
            or any(type(i) is not int or i <= 0 for i in (pr, issue)) or chat_inspektor.ist_sensibles_thema(projekt)):
        raise ValueError("Auftrag ist nicht eindeutig")
    with _db() as db:
        if (db.execute("SELECT 1 FROM folgestart WHERE pr=?", (pr,)).fetchone()
                or db.execute("SELECT 1 FROM folgestart WHERE projekt=? AND phase!='fertig' "
                              "AND NOT (erlaubt=? AND (phase='offen' OR ziel=? OR text LIKE 'Überholt%'))", (projekt, ALLE, issue)).fetchone()):
            return False
        # Ein neuerer Merge belegt auch einen Auftrag als erledigt, dessen Quittung nie kam.
        db.execute("UPDATE folgestart SET phase='fertig',text='Durch neueren Merge erledigt' WHERE projekt=? AND phase!='fertig'",
                   (projekt,))
        db.execute("""INSERT INTO folgestart
            (projekt, pr, issue, stand, autoren, pruefer, erlaubt, phase, ziel, text, empfang, zeit, empfang_zeit)
            VALUES (?,?,?,?,'[]','',?,'offen',NULL,'Prüft den nächsten Start','',?,'')""",
            (projekt, pr, issue, stand, ALLE, _jetzt_iso()))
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
    """Ein automatischer Auftrag, der noch wartet, verhindert keinen Start von Hand. Ein überholter auch nicht (#594)."""
    return eintrag is not None and not eintrag.get("ueberholt") and not (eintrag.get("auto") and eintrag.get("phase") == "offen")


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
    ergebnis = {}
    for r in _offen():
        if chat_inspektor.ist_sensibles_thema(r["projekt"]):
            continue
        empfang_ok = r["phase"] == "quittiert"
        ueberholt = str(r.get("text") or "").startswith(("Überholt", "Ungeklärt/überholt"))
        ergebnis[r["projekt"]] = {
            **{k: r[k] for k in ("pr", "issue", "ziel", "phase", "text")},
            "zeit": r.get("zeit") or "",
            "empfang_bestaetigt": empfang_ok,
            "empfang_zeit": r.get("empfang_zeit") or "" if empfang_ok else "",
            "arbeitsbeginn": False,
            "ueberholt": ueberholt,
            **({"auto": True} if r["erlaubt"] == ALLE else {}),
        }
    return ergebnis


def _aktives_issue_im_baum(projekt: str, board: dict) -> tuple[int | None, str]:
    """Prüft, ob im stehenden Arbeitsbaum inzwischen ein anderer Branch / ein anderes Issue belegt ist (#562)."""
    ziel = bindung.projekt(projekt)
    for w in board.get("worktrees") or []:
        name = str(w.get("name") or "").lower()
        branch = str(w.get("branch") or "")
        if branch in ("", "main", "detached"):
            continue
        w_proj = bindung.projekt(w.get("projekt") or (name[3:] if name.startswith("wt-") else ""))
        if w_proj != ziel and not (name.startswith("wt-") and bindung.projekt(name[3:]) == ziel):
            continue
        m = re.search(r"-(\d+)$", branch)
        return (int(m.group(1)) if m else None), branch
    return None, ""


def anreichern(auftraege: dict[str, dict], board: dict) -> dict[str, dict]:
    """#562: Gleiche offene Folgeaufträge lesend gegen den aktuellen Arbeitsbaum ab (keine Löschung, keine erfundene Quittung)."""
    belegungen = board.get("belegungen") or {}
    ergebnis = {}
    for projekt, eintrag in auftraege.items():
        neu = dict(eintrag)
        ziel_issue = neu.get("ziel")
        aktives_issue, branch = _aktives_issue_im_baum(projekt, board)
        platz = belegungen.get(bindung.projekt(projekt)) or {}
        if ziel_issue and platz.get("issue") == ziel_issue and platz.get("status") == "aktiv":
            neu["arbeitsbeginn"] = True
        elif branch and (not ziel_issue or aktives_issue != ziel_issue) and neu.get("phase") in ("versand", "quittiert"):
            neu["ueberholt"] = True
            if aktives_issue:
                neu["aktives_issue"] = aktives_issue
            if not str(neu.get("text") or "").startswith(("Überholt", "Ungeklärt/überholt")):
                neu["text"] = "Überholt · anderes Issue im Arbeitsordner"
        ergebnis[projekt] = neu
    return ergebnis


def bindungsbeleg(ziel: tuple[str, str]) -> str:
    """Lokaler Abgleich, ohne eine Sitzungskennung ins Board oder die Datenbank zu übernehmen."""
    return hashlib.sha256(json.dumps(ziel).encode()).hexdigest()


def quittieren(projekt: str, pr: int, ziel: int, empfang: tuple[str, str]) -> bool:
    """Nur die zum Auftrag passende lokale Quittung akzeptieren. Laufbeginn bleibt separat."""
    projekt = bindung.projekt(projekt)
    jetzt = _jetzt_iso()
    with _db() as db:
        return bool(db.execute("""UPDATE folgestart SET phase='quittiert', text='Quittiert · wartet auf Arbeitsbeginn',
                          empfang_zeit=?
                          WHERE projekt=? AND pr=? AND ziel=? AND phase='versand' AND empfang=?""",
                               (jetzt, projekt, pr, ziel, bindungsbeleg(empfang))).rowcount)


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
        if db.execute("""UPDATE folgestart SET ziel=?,empfang=?,phase='versand',
                      text='Versand ungeklärt · wartet auf Quittung',zeit=?
                      WHERE pr=? AND phase='offen'""",
                      (ziel, bindungsbeleg(r["bindung"]), _jetzt_iso(), r["pr"])).rowcount:
            return ziel
    return None


class NichtGesendet(Warten):
    """Vor dem Versand abgebrochen: Der Chat hat sicher nichts bekommen, der Auftrag darf später erneut versucht werden (#630)."""


def takt(stand_fn, senden_fn, weck_fn=None, belegung_fn=None):
    for r in _offen():
        if r["phase"] == "versand":
            # #562: Vor einem Weck-Check prüfen, ob im einzigen Arbeitsbaum inzwischen ein anderes Issue läuft.
            if belegung_fn is not None:
                try:
                    board = belegung_fn(r)
                except Exception:
                    board = None
                if isinstance(board, dict):
                    aktives_issue, branch = _aktives_issue_im_baum(r["projekt"], board)
                    if branch and aktives_issue != r.get("ziel"):
                        text = "Überholt · anderes Issue im Arbeitsordner"
                        if r["text"] != text:
                            _melden(r, text)
                        continue
            if str(r["text"]).startswith("Überholt"):      # #594: Der Ordner ist wieder frei, der alte Auftrag gilt trotzdem nicht mehr
                continue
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
        except NichtGesendet as exc:
            _melden({**r, "phase": "versand"}, str(exc), "offen")
        except Warten as exc:
            _melden(r, str(exc))
        except Exception:
            _melden(r, "Prüfung fehlgeschlagen · kein weiterer Start")
