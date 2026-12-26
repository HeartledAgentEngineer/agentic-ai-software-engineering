"""Auskunft zu einer Aufgabe: Ziel, Plan, was läuft, worauf gewartet wird, was danach kommt (#391).

Quelle ist nur das vorgehaltene Board (GitHub-Text der Aufgabe, Branch, Pull Request, letztes Chatsignal). Was dort
fehlt, heißt „nicht belegt“. Sensible Themen werden ausgelassen, Chat-Inhalte kommen nie vor.
"""
from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from . import chat_inspektor

HOECHSTENS = 8          # laufende Aufgaben im Faktensatz
DANACH = 2              # nächste Aufgaben je Projekt
_FRAGE = re.compile(
    r"\b(aufgaben?|issues?|shuttles?|plan(?:s|es)?|kurzfassung|als\s+nächstes|danach|"
    r"warum\s+dauert|wie\s+weit|was\s+(?:geht|passiert|läuft)\s+(?:da|dort|gerade|hier)|worauf\s+wartet)\b", re.I)
_BEFEHL = re.compile(r"\b(lege?|leg|erstell\w*|starte?|übergib|übergebe|setze?|lösch\w*|ändere?|benenne?)\b", re.I)
_CI = {"gruen": "Prüfungen bestanden", "rot": "Prüfung fehlgeschlagen", "laeuft": "Prüfungen laufen"}
_PROGRAMM = {"claude": "Claude Code", "codex": "Codex", "agy": "Antigravity", "hermes": "Hermes"}


def ist_aufgabenfrage(text: str) -> bool:
    """Wahr bei Fragen zum Inhalt oder Fortschritt einer Aufgabe, nie bei Befehlen."""
    return bool(_FRAGE.search(text or "")) and not _BEFEHL.search(text or "")


def _uhr(wert: Any) -> str:
    try:
        zeit = datetime.fromisoformat(str(wert))
        if zeit.tzinfo is not None:
            return zeit.astimezone().strftime("%H:%M")
    except (TypeError, ValueError, OSError, OverflowError):
        pass
    return ""


def _nummer(branch: Any) -> int | None:
    treffer = re.search(r"-(\d+)$", str(branch or ""))
    return int(treffer[1]) if treffer else None


def _version(titel: str) -> tuple[int, ...]:
    treffer = re.search(r"\bv(\d+(?:\.\d+)+)", titel)
    return tuple(int(x) for x in treffer[1].split(".")) if treffer else (9999,)


def _thema(titel: str) -> str:
    return re.sub(r"^\S+\s+v[\d.]+:\s*", "", titel).strip() or titel


def laufende(board: dict[str, Any]) -> list[dict[str, Any]]:
    """Alle begonnenen Aufgaben des Boards mit den Belegen, die es dazu gibt."""
    issues = {i.get("nummer"): i for i in board.get("issues") or [] if isinstance(i, dict)}
    plaetze = board.get("belegungen") or {}
    ergebnis = []
    for w in board.get("worktrees") or []:
        projekt, branch = str(w.get("projekt") or ""), w.get("branch")
        if branch in (None, "", "main", "detached") or not projekt or chat_inspektor.ist_sensibles_thema(projekt):
            continue
        nr = _nummer(branch)
        platz = plaetze.get(projekt) if isinstance(plaetze.get(projekt), dict) else {}
        ergebnis.append({
            "projekt": projekt, "nummer": nr, "issue": issues.get(nr) or {},
            "pr": next((p for p in board.get("prs") or [] if p.get("branch") == branch), None),
            "ungesichert": w.get("ungesichert"), "ungepusht": w.get("ungepusht"),
            "eigene": w.get("eigene"), "commits": w.get("commits") or [],
            "signal": platz if platz.get("status") == "aktiv" and platz.get("branch") == branch else {},
        })
    return ergebnis


def _warten(a: dict[str, Any]) -> str:
    pr, signal = a["pr"], a["signal"]
    if signal.get("art") == "wartet":
        seit = _uhr(signal.get("wartet_seit"))
        return "wartet auf eine Antwort von dir" + (f" seit {seit} Uhr" if seit else "")
    if pr:
        if pr.get("ci") == "rot":
            return "eine Prüfung auf GitHub ist fehlgeschlagen und muss repariert werden"
        if pr.get("ci") == "laeuft":
            return "wartet auf die Prüfungen auf GitHub"
        if pr.get("merge") == "bereit":
            return "darf landen, der zuständige Chat führt zusammen"
        if pr.get("merge") == "konflikt":
            return "ein Konflikt mit dem Hauptstand muss gelöst werden"
        return "wartet auf die Freigabe von GitHub"
    return ""


def _zeilen(a: dict[str, Any]) -> list[str]:
    issue, kurz = a["issue"], a["issue"].get("kurz") or {}
    kopf = f"Aufgabe {a['projekt']}" + (f" #{a['nummer']}" if a["nummer"] else "")
    zeilen = [kopf + (f": {_thema(str(issue.get('titel')))}" if issue.get("titel") else "")]
    if kurz.get("worum"):
        zeilen.append("  Ziel: " + kurz["worum"])
    plan = kurz.get("plan") or []
    if plan:
        fertig = [p["text"] for p in plan if p.get("fertig")]
        offen = [p["text"] for p in plan if not p.get("fertig")]
        zeilen.append(f"  Plan: {len(fertig)} von {len(plan)} Schritten fertig"
                      + (". Erledigt: " + "; ".join(fertig) if fertig else "")
                      + (". Offen: " + "; ".join(offen) if offen else ""))
    else:
        zeilen.append("  Plan: nicht belegt")
    signal = a["signal"]
    if signal:
        uhr = _uhr(signal.get("zeit"))
        zeilen.append(f"  Gerade: {_PROGRAMM.get(str(signal.get('harness')), 'ein Programm')} "
                      f"{signal.get('text') or 'arbeitet'}" + (f", letztes Signal {uhr} Uhr" if uhr else ""))
    else:
        zeilen.append("  Gerade: kein aktuelles Chatsignal belegt")
    if a["pr"]:
        zeilen.append(f"  Pull Request #{a['pr'].get('nummer')}: {_CI.get(a['pr'].get('ci'), 'Prüfstand unbekannt')}")
    else:
        zeilen.append("  Pull Request: noch keiner")
    if a["ungesichert"]:
        zeilen.append(f"  Nicht gesichert: {a['ungesichert']} Dateien")
    if a["ungepusht"]:
        zeilen.append(f"  Noch nicht hochgeladen: {a['ungepusht']} Commits")
    warten = _warten(a)
    zeilen.append("  Wartegrund: " + (warten or "nicht belegt"))
    return zeilen


def danach(board: dict[str, Any], projekt: str, laufend: set[int | None]) -> list[dict[str, Any]]:
    """Die nächsten geplanten Aufgaben eines Projekts in der Reihenfolge der Oberfläche."""
    reihe = (board.get("reihenfolge") or {}).get(projekt)
    karten = (board.get("issue_stand") or {}).get("karten") or {}
    offen = [i for i in board.get("issues") or [] if i.get("nummer") not in laufend
             and (karten.get(str(i.get("nummer"))) or {}).get("projekt") == projekt]
    platz = {nr: n for n, nr in enumerate(reihe or [])}
    offen.sort(key=lambda i: (platz.get(i.get("nummer"), 9999), _version(str(i.get("titel") or "")), i.get("nummer") or 0))
    return offen[:DANACH]


def fakten(board: dict[str, Any]) -> str:
    """Belegte Fakten zu allen laufenden Aufgaben und dem, was danach kommt."""
    aufgaben = laufende(board)
    nummern = {a["nummer"] for a in aufgaben}
    zeilen: list[str] = []
    for a in aufgaben[:HOECHSTENS]:
        zeilen += _zeilen(a)
    if not aufgaben:
        zeilen.append("Es läuft keine Aufgabe.")
    for projekt in sorted({a["projekt"] for a in aufgaben}):
        for i in danach(board, projekt, nummern):
            worum = (i.get("kurz") or {}).get("worum")
            zeilen.append(f"Danach in {projekt}: #{i.get('nummer')} {_thema(str(i.get('titel') or ''))}"
                          + (f" ({worum})" if worum else ""))
    alter = board.get("stand_alter_s") or 0
    if alter > 60:
        zeilen.append(f"Achtung: Dieser Stand ist {round(alter / 60)} Minuten alt.")
    return "\n".join(zeilen)


def antwort(board: dict[str, Any], text: str) -> str:
    """Antwort ohne Modell: die genannte Aufgabe, sonst jede laufende in einem Satz."""
    aufgaben = laufende(board)
    if not aufgaben:
        return "Gerade läuft keine Aufgabe."
    klein = (text or "").casefold()
    zahl = re.search(r"#?\b(\d{1,6})\b", klein)
    gemeint = [a for a in aufgaben if zahl and a["nummer"] == int(zahl[1])] or \
              [a for a in aufgaben if a["projekt"].casefold() in klein]
    saetze = []
    for a in (gemeint or aufgaben)[:3]:
        plan = (a["issue"].get("kurz") or {}).get("plan") or []
        offen = [p["text"] for p in plan if not p.get("fertig")]
        satz = f"{a['projekt']}: {_thema(str(a['issue'].get('titel') or 'Aufgabe ohne Beschreibung'))}."
        if plan:
            satz += f" {len(plan) - len(offen)} von {len(plan)} Schritten sind fertig."
        if offen:
            satz += f" Als Nächstes: {offen[0]}."
        warten = _warten(a)
        if warten:
            satz += f" Stand: {warten}."
        saetze.append(satz)
    return " ".join(saetze)
