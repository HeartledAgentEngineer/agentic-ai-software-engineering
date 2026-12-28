"""Welcher Chat schreibt gerade in welchem Arbeitsordner? (#444)

OrbitDesk kannte bisher nur Chats, die von Hand mit einem Projekt verbunden wurden. Hier wird am Ende der jüngsten
Protokolle von Claude Code und Codex nachgesehen, in welchem Arbeitsordner (`wt-<projekt>`) zuletzt **geschrieben**
wurde. Ein gelesener oder nur erwähnter Ordner zählt nicht.

Heraus kommen Programm, Ordnername und Zeit, dazu intern die Sitzungskennung. Texte, Befehle und Dateinamen verlassen
dieses Modul nicht. Chats sensibler Themen und Helfer (Subagenten) werden ausgelassen. Einzige Ausnahme ist `technische`
(#529): Programm, Zeit und Tätigkeitsart für Projekte aus `leitwarte_technik.NUR_TECHNIK`, ohne Sitzungskennung. Das Ergebnis dient der Anzeige;
senden oder wechseln darf OrbitDesk erst, wenn der Chat verbunden ist.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import chat_inspektor, leitwarte_aktivitaet as la, leitwarte_bindung as lb, leitwarte_technik as lt, pfadsuche

FENSTER_S = 7 * 86400          # ältere Protokolle werden nicht geöffnet
HOECHSTENS = 25                # je Programm, neueste zuerst
AKTIV_S = 3600                 # arbeitet der Chat noch, schrieb hier aber länger nicht, ist er wohl woanders
ENDE_BYTES = 4_194_304         # beim ersten Mal; danach nur der neue Teil

_ORDNER = re.compile(r"[\\/](wt-[A-Za-z0-9][A-Za-z0-9_-]{0,63})(?=$|[\\/\"'\s;&|)])")
_SCHREIBBEFEHL = re.compile(r"\bgit\s+(?:-C\s+\S+\s+)?(?:commit|add|push|merge|apply|rm|mv)\b")
_KENNUNG = re.compile(r"([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})$")

_gelesen: dict[str, tuple[int, str, str]] = {}          # Datei -> (gelesene Bytes, Ordnername, Zeit)


def kennung(harness: str, sitzung: str) -> str:
    """Kurzer Verweis für die Oberfläche; die echte Sitzungskennung verlässt den Server nicht."""
    return hashlib.sha256(f"erkannt|{harness}|{sitzung}".encode("utf-8")).hexdigest()[:16]


def _einziger(text: str) -> str:
    """Genau ein genannter Arbeitsordner, sonst keiner: Bei zweien ist offen, in welchem geschrieben wurde."""
    namen = set(_ORDNER.findall(text))
    return namen.pop() if len(namen) == 1 else ""


def _text(wert: Any) -> str:
    return wert if isinstance(wert, str) else json.dumps(wert, ensure_ascii=False).replace("\\\\", "/") if wert else ""


_AGY_SCHREIBEN = {"edit_file", "write_file", "replace_file_content", "multi_replace_file_content", "write_to_file"}


def schreibort(eintrag: dict, cwd: str = "") -> str:
    """Name des Arbeitsordners, in den dieser Protokolleintrag schreibt, sonst leer."""
    if eintrag.get("type") == "assistant" and not eintrag.get("isSidechain"):
        inhalt = (eintrag.get("message") or {}).get("content")
        for block in reversed(inhalt if isinstance(inhalt, list) else []):
            if not isinstance(block, dict) or block.get("type") != "tool_use" or not isinstance(block.get("input"), dict):
                continue
            name, ein = str(block.get("name") or "").lower(), block["input"]
            if name in la.SCHREIBEN:
                ort = _einziger(str(ein.get("file_path") or ein.get("notebook_path") or ""))
            elif name in la.BEFEHL and _SCHREIBBEFEHL.search(str(ein.get("command") or "")):
                ort = _einziger(str(ein["command"])) or _einziger(str(eintrag.get("cwd") or ""))
            else:
                continue
            if ort:
                return ort
        return ""
    if eintrag.get("type") == "PLANNER_RESPONSE":
        calls = eintrag.get("tool_calls")
        for tc in reversed(calls if isinstance(calls, list) else []):
            if not isinstance(tc, dict):
                continue
            name = str(tc.get("name") or "").lower()
            args = tc.get("args") if isinstance(tc.get("args"), dict) else {}
            if name in _AGY_SCHREIBEN or name in la.SCHREIBEN:
                pfad = str(args.get("Path") or args.get("TargetFile") or args.get("file_path") or args.get("path") or "")
                ort = _einziger(pfad)
            elif name in la.BEFEHL:
                cmd = str(args.get("CommandLine") or args.get("command") or args.get("cmd") or "")
                ort = _einziger(cmd) if _SCHREIBBEFEHL.search(cmd) else ""
            else:
                continue
            if ort:
                return ort
        return ""
    nutz = eintrag.get("payload")
    if eintrag.get("type") == "response_item" and isinstance(nutz, dict) and nutz.get("type") in (
            "function_call", "custom_tool_call", "local_shell_call"):
        text = _text(nutz.get("arguments") or nutz.get("input") or nutz.get("action")).replace("\\\\", "/")
        if nutz.get("name") == "apply_patch" or "apply_patch" in text or _SCHREIBBEFEHL.search(text):
            return _einziger(text) or _einziger(cwd)
    return ""


def _kopf(datei: Path) -> dict:
    """Erste Zeile eines Codex-Protokolls: Arbeitsordner und ob es ein Helfer ist."""
    try:
        with datei.open("r", encoding="utf-8", errors="ignore") as f:
            nutz = json.loads(f.readline() or "{}").get("payload")
    except (OSError, ValueError, AttributeError):
        return {}
    return nutz if isinstance(nutz, dict) else {}


def _letzter_schreibort(datei: Path, groesse: int, cwd: str) -> tuple[str, str]:
    alt = _gelesen.get(str(datei), (0, "", ""))
    if alt[0] == groesse:
        return alt[1], alt[2]
    if alt[0] > groesse:                       # Datei neu begonnen
        alt = (0, "", "")
    ab = max(alt[0], groesse - ENDE_BYTES)
    with datei.open("rb") as f:
        f.seek(ab)
        daten = f.read(groesse - ab)
    ende = daten.rfind(b"\n") + 1              # eine halb geschriebene letzte Zeile kommt beim nächsten Mal dran
    ort, zeit = alt[1], alt[2]
    for zeile in reversed(daten[:ende].splitlines()):
        if b"wt-" not in zeile and not (cwd and b"response_item" in zeile):
            continue
        try:
            eintrag = json.loads(zeile)
        except ValueError:
            continue
        treffer = schreibort(eintrag, cwd) if isinstance(eintrag, dict) else ""
        if treffer:
            ort, zeit = treffer, str(eintrag.get("timestamp") or eintrag.get("created_at") or "")
            break
    _gelesen[str(datei)] = (ab + ende, ort, zeit)
    return ort, zeit


def _sekunden(zeit: str) -> float:
    try:
        wann = datetime.fromisoformat(zeit)
        return (wann if wann.tzinfo else wann.replace(tzinfo=timezone.utc)).timestamp()
    except ValueError:
        return 0.0


def _dateien(wurzel: Path, jetzt: float, begrenzen: bool = True) -> list[tuple[Path, int, float]]:
    """Jüngste Hauptprotokolle. Ein Tagesordner von Codex und ein Projektordner von Claude liegen verschieden tief."""
    treffer = []
    if not wurzel.is_dir():
        return []
    for datei in pfadsuche.finden(wurzel, "*.jsonl"):
        if "subagents" in datei.parts or not _KENNUNG.search(datei.stem):
            continue
        try:
            info = datei.stat()
        except OSError:
            continue
        if jetzt - info.st_mtime <= FENSTER_S:
            treffer.append((datei, info.st_size, info.st_mtime))
    sortiert = sorted(treffer, key=lambda t: t[2], reverse=True)
    return sortiert[:HOECHSTENS] if begrenzen else sortiert


def _ordner_projekt(name: str) -> str:
    wert = str(name or "").strip().lower()
    return lb.projekt(wert[3:]) if wert.startswith("wt-") else ""


def _agy_dateien(wurzel: Path, jetzt: float) -> list[tuple[Path, str, int, float]]:
    """Jüngste Antigravity-Transkripte (`<brain>/<uuid>/.system_generated/logs/transcript.jsonl`)."""
    treffer: list[tuple[Path, str, int, float]] = []
    if not wurzel.is_dir():
        return []
    try:
        ordner = list(wurzel.iterdir())
    except OSError:
        return []
    for eintrag in ordner:
        if not eintrag.is_dir() or not _KENNUNG.fullmatch(eintrag.name):
            continue
        datei = eintrag / ".system_generated" / "logs" / "transcript.jsonl"
        try:
            info = datei.stat()
        except OSError:
            continue
        if jetzt - info.st_mtime <= FENSTER_S:
            treffer.append((datei, eintrag.name, info.st_size, info.st_mtime))
    return sorted(treffer, key=lambda t: t[3], reverse=True)[:HOECHSTENS]


def _iso_zeit(wert: str) -> str:
    text = str(wert or "").strip()
    if not text:
        return ""
    try:
        dt = datetime.fromisoformat(text.replace(" ", "T"))
        return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).isoformat()
    except ValueError:
        return ""


def eindeutiger_codex_chat(liste: list[dict[str, Any]], worktree: str) -> dict[str, Any] | None:
    """#473: Unverbundener, eindeutig arbeitender Codex-Chat in diesem Arbeitsordner (nie bei Konkurrenz)."""
    if not worktree:
        return None
    ziel_projekt = _ordner_projekt(worktree)
    if ziel_projekt and chat_inspektor.ist_sensibles_thema(ziel_projekt):
        return None
    treffer = [e for e in liste if e.get("worktree") == worktree and e.get("aktiv")]
    if len(treffer) != 1:
        return None
    k = treffer[0]
    if k.get("harness") != "Codex" or k.get("thema"):
        return None
    return k


def schreibende(claude: Path | None = None, codex: Path | None = None, jetzt: float | None = None,
                gebunden: list[tuple[str, str, str]] | None = None,
                technik: list[dict[str, Any]] | None = None,
                kandidaten: list[dict[str, Any]] | None = None,
                agy: Path | None = None,
                hermes_status: bool | None = None) -> list[dict[str, Any]]:
    """Je Chat: Programm, Arbeitsordner, Zeit des letzten Schreibens, ob er gerade arbeitet. Neueste zuerst.

    `technik` nimmt den Auszug für sonst gesperrte Projekte auf. Ohne diese Liste werden deren Chats gar nicht geöffnet.
    `kandidaten` (#564) sammelt zusätzlich interne Sitzungskandidaten für explizite Zuordnung (auch bei abweichendem Startordner).
    #473: Erkennt zusätzlich Antigravity-Chats (bei sensiblen Projekten nur Status ohne Transkript) und
    gebundene Hermes-Chats (ausschließlich Status und Zuordnung, nie Titel oder Inhalte).
    """
    standard_modus = claude is None and codex is None and agy is None
    jetzt = time.time() if jetzt is None else jetzt
    gebunden = chat_inspektor.gebundene_sitzungen() if gebunden is None else gebunden
    themen = {(h, sid): thema for thema, h, sid in gebunden}
    ergebnis = []
    for h, name, wurzel in (("claude", "Claude", claude or Path.home() / ".claude" / "projects"),
                            ("codex", "Codex", codex or Path.home() / ".codex" / "sessions")):
        geprueft = 0
        for datei, groesse, mtime in _dateien(wurzel, jetzt, begrenzen=(h != "codex")):
            sid = _KENNUNG.search(datei.stem).group(1)
            thema = themen.get((h, sid), "")
            gesperrt = bool(thema) and chat_inspektor.ist_sensibles_thema(thema)
            if gesperrt and ((technik is None and kandidaten is None) or not lt.erlaubt(thema)):
                continue
            cwd = ""
            if h == "codex":
                kopf = _kopf(datei)
                if isinstance(kopf.get("source"), dict) and "subagent" in kopf["source"]:
                    continue
                cwd = str(kopf.get("cwd") or "")
            geprueft += 1
            if geprueft > HOECHSTENS:
                break
            try:
                ort, zeit = _letzter_schreibort(datei, groesse, cwd)
            except OSError:
                continue
            start_wt = _einziger(cwd) if cwd else ""
            if not ort and kandidaten is None:
                continue
            stand = chat_inspektor.agent_ausfuehrungs_status(h, sid, thema=thema or "unverbunden")
            laeuft = bool(stand.get("aktiv") or stand.get("status") == "rechnet")
            iso_mtime = datetime.fromtimestamp(mtime, timezone.utc).isoformat()
            taetigkeit = (la.letzte_taetigkeit(datei) if laeuft else None) or {"art": "arbeitet"}
            if kandidaten is not None:
                kandidaten.append({
                    "id": kennung(name, sid),
                    "harness": name,
                    "sitzung": sid,
                    "thema": thema,
                    "worktree": ort,
                    "start_worktree": start_wt,
                    "aktiv": laeuft,
                    "geschrieben": zeit,
                    "zeit": str(stand.get("zeit") or iso_mtime),
                    **taetigkeit,
                })
            if not ort:
                continue
            aktiv = laeuft and jetzt - _sekunden(zeit) <= AKTIV_S
            fund = {"harness": name, "worktree": ort, "thema": thema, "sitzung": sid, "aktiv": aktiv,
                    "geschrieben": zeit, "zeit": iso_mtime, **taetigkeit}
            if technik is not None and lt.erlaubt(ort.removeprefix("wt-")):      # nur der Ordner des Projekts, nie ein anderer
                technik.append(lt.auszug(fund, ("harness", "worktree", "aktiv", "geschrieben", "zeit", "art", "wartet_seit")))
            if not gesperrt:
                ergebnis.append(fund)

    # #473: Antigravity-Chats erkennen (bei sensiblen Projekten niemals Transkript öffnen, nur Status-Metadaten)
    agy_wurzel = agy if agy is not None else (Path.home() / ".gemini" / "antigravity" / "brain" if standard_modus else None)
    agy_gesehen: set[str] = set()
    if agy_wurzel is not None:
        for datei, sid, groesse, mtime in _agy_dateien(agy_wurzel, jetzt):
            agy_gesehen.add(sid)
            thema = themen.get(("agy", sid), "")
            gesperrt = bool(thema) and chat_inspektor.ist_sensibles_thema(thema)
            if gesperrt and ((technik is None and kandidaten is None) or not lt.erlaubt(thema)):
                continue
            stand = chat_inspektor.agent_ausfuehrungs_status("agy", sid, thema=thema or "unverbunden")
            laeuft = bool(stand.get("aktiv") or stand.get("status") == "rechnet")
            iso_zeit = _iso_zeit(str(stand.get("zeit") or "")) or datetime.fromtimestamp(mtime, timezone.utc).isoformat()
            if gesperrt:
                # Nur technischer Status aus der Metadaten-DB, niemals Transkriptinhalt lesen.
                ort = f"wt-{lb.projekt(thema)}"
                fund = {"harness": "Antigravity", "worktree": ort, "thema": thema, "sitzung": sid,
                        "aktiv": laeuft, "geschrieben": iso_zeit if laeuft else "", "zeit": iso_zeit, "art": "arbeitet"}
                if technik is not None and (laeuft or iso_zeit):
                    technik.append(lt.auszug(fund, ("harness", "worktree", "aktiv", "geschrieben", "zeit", "art", "wartet_seit")))
                if kandidaten is not None:
                    kandidaten.append({"id": kennung("Antigravity", sid), "start_worktree": ort, **fund})
                continue
            try:
                ort, zeit = _letzter_schreibort(datei, groesse, "")
            except OSError:
                continue
            if not ort and thema:
                ort = f"wt-{lb.projekt(thema)}"
            if not ort and kandidaten is None:
                continue
            taetigkeit = (la.letzte_taetigkeit(datei) if laeuft else None) or {"art": "arbeitet"}
            if kandidaten is not None:
                kandidaten.append({
                    "id": kennung("Antigravity", sid),
                    "harness": "Antigravity",
                    "sitzung": sid,
                    "thema": thema,
                    "worktree": ort,
                    "start_worktree": ort,
                    "aktiv": laeuft,
                    "geschrieben": zeit,
                    "zeit": iso_zeit,
                    **taetigkeit,
                })
            if not ort:
                continue
            aktiv = laeuft and (not zeit or jetzt - _sekunden(zeit) <= AKTIV_S)
            fund = {"harness": "Antigravity", "worktree": ort, "thema": thema, "sitzung": sid, "aktiv": aktiv,
                    "geschrieben": zeit or (iso_zeit if aktiv else ""), "zeit": iso_zeit, **taetigkeit}
            if technik is not None and lt.erlaubt(ort.removeprefix("wt-")):
                technik.append(lt.auszug(fund, ("harness", "worktree", "aktiv", "geschrieben", "zeit", "art", "wartet_seit")))
            ergebnis.append(fund)

    # Gebundene Antigravity-Chats ohne lokales Brain-Transkript (z. B. NUR_TECHNIK-Status aus conversation_summaries.db)
    if standard_modus or agy is not None:
        for thema, h, sid in gebunden:
            if h != "agy" or sid in agy_gesehen:
                continue
            gesperrt = chat_inspektor.ist_sensibles_thema(thema)
            if gesperrt and ((technik is None and kandidaten is None) or not lt.erlaubt(thema)):
                continue
            stand = chat_inspektor.agent_ausfuehrungs_status("agy", sid, thema=thema)
            laeuft = bool(stand.get("aktiv") or stand.get("status") == "rechnet")
            iso_zeit = _iso_zeit(str(stand.get("zeit") or ""))
            if not laeuft and not iso_zeit:
                continue
            ort = f"wt-{lb.projekt(thema)}"
            fund = {"harness": "Antigravity", "worktree": ort, "thema": thema, "sitzung": sid,
                    "aktiv": laeuft, "geschrieben": iso_zeit if laeuft else "", "zeit": iso_zeit, "art": "arbeitet"}
            if technik is not None and lt.erlaubt(thema):
                technik.append(lt.auszug(fund, ("harness", "worktree", "aktiv", "geschrieben", "zeit", "art", "wartet_seit")))
            if kandidaten is not None:
                kandidaten.append({"id": kennung("Antigravity", sid), "start_worktree": ort, **fund})
            if not gesperrt and laeuft:
                ergebnis.append(fund)

    # #473: Hermes — ausschließlich Zustand und Zuordnung für gebundene Chats, niemals Titel oder Inhalte (#279).
    if standard_modus if hermes_status is None else hermes_status:
        for thema, h, sid in gebunden:
            if h != "hermes" or not thema:
                continue
            gesperrt = chat_inspektor.ist_sensibles_thema(thema)
            if gesperrt and (technik is None or not lt.erlaubt(thema)):
                continue
            stand = chat_inspektor.agent_ausfuehrungs_status("hermes", sid, thema=thema)
            laeuft = bool(stand.get("aktiv") or stand.get("status") == "rechnet")
            iso_zeit = _iso_zeit(str(stand.get("zeit") or ""))
            if not laeuft or not iso_zeit:
                continue
            ort = f"wt-{lb.projekt(thema)}"
            fund = {"harness": "Hermes", "worktree": ort, "thema": thema, "sitzung": sid,
                    "aktiv": True, "geschrieben": iso_zeit, "zeit": iso_zeit, "art": "arbeitet"}
            if technik is not None and lt.erlaubt(thema):
                technik.append(lt.auszug(fund, ("harness", "worktree", "aktiv", "geschrieben", "zeit", "art", "wartet_seit")))
            if not gesperrt:
                ergebnis.append(fund)

    if kandidaten is not None:
        kandidaten.sort(key=lambda e: (1 if e["aktiv"] else 0, e["zeit"] or e["geschrieben"]), reverse=True)
    return sorted(ergebnis, key=lambda e: e["geschrieben"] or e["zeit"], reverse=True)


def fuer_ordner(liste: list[dict[str, Any]], worktree: str) -> dict[str, Any] | None:
    """Der Chat dieses Arbeitsordners: ein arbeitender vor dem, der zuletzt schrieb. Zwei arbeitende: keine Aussage."""
    if not worktree:
        return None
    ziel_projekt = _ordner_projekt(worktree)
    hier = [e for e in liste if e.get("worktree") == worktree
            or (ziel_projekt and _ordner_projekt(e.get("worktree", "")) == ziel_projekt)]
    aktiv = [e for e in hier if e["aktiv"]]
    return aktiv[0] if len(aktiv) == 1 else None if aktiv else hier[0] if hier else None


def standard() -> dict[str, Any]:
    technik: list[dict[str, Any]] = []
    kandidaten: list[dict[str, Any]] = []
    liste = schreibende(technik=technik, kandidaten=kandidaten)
    technik.sort(key=lambda e: e["geschrieben"] or e["zeit"], reverse=True)
    return {"liste": liste, "technik": technik, "kandidaten": kandidaten}
