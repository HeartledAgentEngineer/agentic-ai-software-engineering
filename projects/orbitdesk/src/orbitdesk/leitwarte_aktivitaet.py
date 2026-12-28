"""Was tun die Agenten gerade? (#120) – Tätigkeit je Chat für Shuttle und Issue-Karte im Glaspult.

Quelle sind die rechnenden Chats aus `chat_inspektor.wer_rechnet_gerade` und – für Claude Code und Codex – das Ende
des Sitzungsprotokolls. Daraus wird **nur der Werkzeugname** gelesen und einer Tätigkeit zugeordnet
(„durchsucht Dateien“, „plant“, „schreibt Code“, „testet“ …). Bei Shell-Befehlen wird lediglich geprüft, ob es ein
Testlauf ist; Befehlstexte, Dateiinhalte oder Antworten verlassen dieses Modul nie. Sensible Themen werden
ausgelassen (wie im Board).
"""
from __future__ import annotations

import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from . import chat_inspektor, pfadsuche

HERMES_KOSTEN = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "hermes" / "kosten" / "api_calls.jsonl"
HERMES_FRISCH_S = 900.0        # 15 Minuten: lange Werkzeuglaeufe nicht als "fertig" werten

ENDE_BYTES = 262_144          # nur das Ende des Protokolls lesen
TEST_MUSTER = re.compile(r"\b(pytest|unittest|vitest|jest|node\s+--test|npm\s+(run\s+)?test|cargo\s+test|go\s+test)\b",
                         re.IGNORECASE)

SUCHEN = {"read", "grep", "glob", "ls", "notebookread", "read_file", "list_dir", "search", "view_image", "file_search"}
SCHREIBEN = {"edit", "write", "multiedit", "notebookedit", "apply_patch", "write_file", "edit_file", "str_replace",
             "replace_file_content", "multi_replace_file_content", "write_to_file"}
PLANEN = {"todowrite", "update_plan", "enterplanmode", "exitplanmode", "taskcreate", "taskupdate"}
RECHERCHE = {"websearch", "webfetch", "web_search", "web_fetch"}
DELEGIEREN = {"task", "agent"}
BEFEHL = {"exec", "bash", "powershell", "shell", "exec_command", "local_shell", "run_command", "terminal"}

TEXTE = {
    "suchen": "durchsucht Dateien", "schreiben": "schreibt Code", "planen": "plant", "testen": "testet",
    "befehl": "führt Befehl aus", "recherche": "recherchiert", "delegieren": "delegiert an Subagent",
    "auswerten": "wertet Ergebnis aus", "wartet": "wartet auf dich", "denkt": "denkt nach", "werkzeug": "nutzt",
}


def einordnen(name: str | None, befehl: str = "") -> dict[str, str]:
    """Werkzeugname (+ optional Befehlstext nur für die Test-Erkennung) → {art, text}."""
    roh = str(name or "").strip()
    kurz = roh.split("__")[-1] if roh.startswith("mcp__") else roh
    n = kurz.lower()
    if n in SUCHEN:
        art = "suchen"
    elif n in SCHREIBEN:
        art = "schreiben"
    elif n in PLANEN:
        art = "planen"
    elif n in RECHERCHE:
        art = "recherche"
    elif n in DELEGIEREN:
        art = "delegieren"
    elif n in BEFEHL:
        art = "testen" if TEST_MUSTER.search(befehl or "") else "befehl"
    elif not n:
        return {"art": "denkt", "text": TEXTE["denkt"]}
    else:
        return {"art": "werkzeug", "text": f"{TEXTE['werkzeug']} {kurz[:40]}"}
    return {"art": art, "text": TEXTE[art]}


def _befehl_aus(eingabe: Any) -> str:
    """Befehlstext nur zur Test-Erkennung (wird nie ausgegeben)."""
    if isinstance(eingabe, str):
        try:
            eingabe = json.loads(eingabe)
        except ValueError:
            return eingabe
    if isinstance(eingabe, dict):
        wert = eingabe.get("command") or eingabe.get("cmd") or ""
        return " ".join(map(str, wert)) if isinstance(wert, list) else str(wert)
    return ""


def _ende_lesen(datei: Path) -> list[str]:
    with datei.open("rb") as f:
        f.seek(0, 2)
        groesse = f.tell()
        f.seek(max(0, groesse - ENDE_BYTES))
        daten = f.read().decode("utf-8", errors="ignore")
    zeilen = daten.splitlines()
    return zeilen[1:] if groesse > ENDE_BYTES else zeilen   # erste Zeile ist evtl. abgeschnitten


def _rueckfrage(name: object, zeit: object) -> dict[str, str] | None:
    """Nur blockierende Fragen. Asynchrone Eingaben lassen den Lauf weiterarbeiten."""
    if not isinstance(name, str) or name.removeprefix("functions.") not in ("request_user_input", "AskUserQuestion"):
        return None
    ergebnis = {"art": "wartet", "text": TEXTE["wartet"]}
    if isinstance(zeit, str):
        try:
            datum = datetime.fromisoformat(zeit)
            if datum.tzinfo is not None:
                ergebnis["wartet_seit"] = datum.astimezone(timezone.utc).isoformat()
        except (ValueError, OverflowError):
            pass
    return ergebnis


def letzte_taetigkeit(datei: Path) -> dict[str, str] | None:
    """Letzte Tätigkeit aus einem Claude-Code- oder Codex-Protokoll (JSONL); None = nichts erkennbar."""
    try:
        zeilen = _ende_lesen(datei)
    except OSError:
        return None
    for roh in reversed(zeilen):
        try:
            obj = json.loads(roh)
        except ValueError:
            continue
        if not isinstance(obj, dict):
            continue
        # Claude Code: {"type": "assistant"|"user", "message": {"content": [...]}}
        nachricht = obj.get("message")
        if obj.get("type") in ("assistant", "user") and isinstance(nachricht, dict):
            bloecke = nachricht.get("content")
            bloecke = bloecke if isinstance(bloecke, list) else []
            werkzeuge = [b for b in bloecke if isinstance(b, dict) and b.get("type") == "tool_use"]
            if obj["type"] == "assistant" and werkzeuge:
                letztes = werkzeuge[-1]
                frage = _rueckfrage(letztes.get("name"), obj.get("timestamp"))
                return frage or einordnen(letztes.get("name"), _befehl_aus(letztes.get("input")))
            if obj["type"] == "user" and any(isinstance(b, dict) and b.get("type") == "tool_result" for b in bloecke):
                return {"art": "auswerten", "text": TEXTE["auswerten"]}
            if obj["type"] == "assistant" and any(isinstance(b, dict) and b.get("type") == "text" for b in bloecke):
                return {"art": "wartet", "text": TEXTE["wartet"]}
            continue
        # Antigravity: {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": ..., "args": ...}]} (#473)
        if obj.get("type") == "PLANNER_RESPONSE":
            calls = obj.get("tool_calls")
            if isinstance(calls, list) and calls:
                letzter = calls[-1]
                if isinstance(letzter, dict):
                    tname = str(letzter.get("name") or "")
                    targs = letzter.get("args") if isinstance(letzter.get("args"), dict) else {}
                    if tname in ("ask_question", "notify_user"):
                        return _rueckfrage("AskUserQuestion", obj.get("created_at"))
                    return einordnen(tname, str(targs.get("CommandLine") or targs.get("command") or targs.get("cmd") or ""))
            if obj.get("content"):
                return {"art": "wartet", "text": TEXTE["wartet"]}
            if obj.get("thinking"):
                return {"art": "denkt", "text": TEXTE["denkt"]}
            continue
        # Codex: {"type": "response_item", "payload": {"type": "function_call", "name": …}}
        nutz = obj.get("payload")
        if obj.get("type") == "event_msg" and isinstance(nutz, dict):
            if nutz.get("type") in ("task_started", "user_message"):
                return {"art": "denkt", "text": TEXTE["denkt"]}
            if nutz.get("type") in ("turn_aborted", "task_complete"):
                return None
        if obj.get("type") == "response_item" and isinstance(nutz, dict):
            ptyp = nutz.get("type")
            if ptyp in ("function_call", "custom_tool_call", "local_shell_call"):
                frage = _rueckfrage(nutz.get("name"), obj.get("timestamp"))
                if frage:
                    return frage
                if nutz.get("name") in ("request_user_input_async", "functions.request_user_input_async"):
                    return {"art": "arbeitet", "text": "arbeitet"}
                return einordnen(nutz.get("name") or "shell", _befehl_aus(nutz.get("arguments") or nutz.get("input")
                                                                          or nutz.get("action")))
            if ptyp in ("function_call_output", "custom_tool_call_output"):
                return {"art": "auswerten", "text": TEXTE["auswerten"]}
            if ptyp == "message" and nutz.get("role") in ("user", "assistant"):
                return {"art": "arbeitet", "text": "arbeitet"}
            if ptyp == "reasoning":
                return {"art": "denkt", "text": TEXTE["denkt"]}
    return None


def arbeitsordner(datei: Path) -> str:
    """Arbeitsordner der Sitzung (nur intern zur Worktree-Zuordnung; verlässt das Board nie).

    Claude Code vermerkt `cwd` in jeder Zeile (letzte gewinnt), Codex nur in `session_meta` der ersten Zeile.
    """
    try:
        for roh in reversed(_ende_lesen(datei)):
            try:
                obj = json.loads(roh)
            except ValueError:
                continue
            if isinstance(obj, dict) and isinstance(obj.get("cwd"), str):
                return obj["cwd"]
        with datei.open("r", encoding="utf-8", errors="ignore") as f:
            obj = json.loads(f.readline() or "{}")
    except (OSError, ValueError):
        return ""
    nutz = obj.get("payload") if isinstance(obj, dict) else None
    return str(nutz.get("cwd") or "") if isinstance(nutz, dict) else ""


def protokoll_finden(harness: str, session_id: str) -> Path | None:
    """Sitzungsprotokoll zu einer Kennung (Claude Code: ~/.claude/projects, Codex: ~/.codex/sessions)."""
    if not re.fullmatch(r"[0-9A-Za-z-]{8,80}", str(session_id or "")):
        return None
    h = harness.strip().lower()
    if h.startswith("claude"):
        basis, muster = Path.home() / ".claude" / "projects", f"{session_id}.jsonl"
    elif h.startswith("codex"):
        basis, muster = Path.home() / ".codex" / "sessions", f"*{session_id}.jsonl"
    else:
        return None
    if not basis.is_dir():
        return None
    try:
        treffer = sorted(pfadsuche.finden(basis, muster), key=lambda p: p.stat().st_mtime, reverse=True)
    except OSError:
        return None
    return treffer[0] if treffer else None


_DETAIL_WERKZEUG = re.compile(r"^Führt (.+) aus$")


def aktivitaeten(
    rechnende_fn: Callable[[], list[dict[str, Any]]] = chat_inspektor.wer_rechnet_gerade,
    finden_fn: Callable[[str, str], Path | None] = protokoll_finden,
) -> list[dict[str, str]]:
    """Tätigkeit je rechnendem Chat: [{thema, harness, art, text, zeit}] – ohne sensible Themen."""
    ergebnis = []
    for r in rechnende_fn():
        thema = str(r.get("thema") or "")
        if not r.get("bestaetigt", True) or not thema or chat_inspektor.ist_sensibles_thema(thema):
            continue
        harness = str(r.get("harness") or "")
        taetigkeit, ordner = None, ""
        datei = finden_fn(harness, str(r.get("session_id") or ""))
        zeit = str(r.get("zeit") or "")
        if datei is not None:
            try:
                zeit = datetime.fromtimestamp(datei.stat().st_mtime, timezone.utc).isoformat()
            except OSError:
                pass
            taetigkeit = letzte_taetigkeit(datei)
            ordner = arbeitsordner(datei)
        if taetigkeit is None:
            treffer = _DETAIL_WERKZEUG.match(str(r.get("detail") or ""))
            taetigkeit = einordnen(treffer.group(1)) if treffer else {"art": "denkt", "text": TEXTE["denkt"]}
        ergebnis.append({"thema": thema, "harness": harness, **taetigkeit,
                         **({"worker": True} if r.get("worker") else {}),
                         "zeit": zeit, "cwd": ordner})
    ergebnis.extend(hermes_aktivitaet())
    return ergebnis


def hermes_aktivitaet(pfad: Path | None = None, jetzt: float | None = None) -> list[dict[str, str]]:
    """Hermes selbst (#232): eine frische Kostenzeile heisst, dass hier gerade gerechnet wird."""
    datei = pfad or HERMES_KOSTEN
    try:
        mtime = datei.stat().st_mtime
    except OSError:
        return []
    jetzt = time.time() if jetzt is None else jetzt
    if jetzt - mtime > HERMES_FRISCH_S:
        return []
    return [{"thema": "", "harness": "hermes", "art": "arbeitet", "text": "Hermes arbeitet",
             "zeit": datetime.fromtimestamp(mtime, tz=timezone.utc).isoformat(), "cwd": ""}]


def worktree_zuordnen(aktivitaeten_liste: list[dict[str, Any]], worktree_namen: set[str]) -> list[dict[str, Any]]:
    """Ersetzt den internen Arbeitsordner durch den Namen des passenden Worktrees (oder "")."""
    ergebnis = []
    for a in aktivitaeten_liste:
        a = dict(a)
        teile = Path(str(a.pop("cwd", "") or "")).parts
        a["worktree"] = next((t for t in reversed(teile) if t in worktree_namen), "")
        ergebnis.append(a)
    return ergebnis
