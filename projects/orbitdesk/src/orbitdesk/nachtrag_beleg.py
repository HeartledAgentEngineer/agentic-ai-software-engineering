"""Nur technische Rückmeldungen zu genau einem Nachtrag. Keine Nachrichtenspeicherung."""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

from . import ack, chat_nachricht

_HERKUNFT = re.compile(r":[^|\n]{1,80}\|")   # gespiegelte Kopfzeile wie ":Codex | Von: Orbi | …"


def stufe(h: str, obj: dict, kennung: str) -> str:
    if not isinstance(obj, dict) or not kennung:
        return ""
    text = None
    if h == "codex":
        text = ack._antwort_text(obj)
    elif h == "claude" and obj.get("type") == "assistant" and not obj.get("isSidechain"):
        msg = obj.get("message")
        if isinstance(msg, dict) and msg.get("role") == "assistant":
            text = msg.get("content")
            if isinstance(text, list):
                text = next((b.get("text") for b in text
                             if isinstance(b, dict) and b.get("type") == "text"), None)
    elif h == "agy" and obj.get("type") == "PLANNER_RESPONSE":
        text = obj.get("content")
    if not isinstance(text, str):
        return ""
    erste, _, rest = text.partition("\n")
    erste = erste.rstrip("\r")
    if _HERKUNFT.match(erste):
        # Der Versandkopf bittet, die Herkunft in der Kopfzeile zu spiegeln; genau diese eine Zeile darf vorangehen.
        erste = rest.partition("\n")[0].rstrip("\r")
    return {"ORBI-ACK " + kennung: "bestaetigt", "ORBI-DONE " + kennung: "umgesetzt"}.get(erste, "")


def _datei(h, sid):
    if h == "agy":
        return (Path.home() / ".gemini" / "antigravity" / "brain" / sid /
                ".system_generated" / "logs" / "transcript.jsonl")
    if h == "claude":
        pfade = list((Path.home() / ".claude" / "projects").rglob(sid + ".jsonl"))
    elif h == "codex":
        pfade = ack.rollout_dateien(sid)
    else:
        return None
    return pfade[0] if len(pfade) == 1 else None


def zeit():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Beleg:
    """Liest nur angehängte Zeilen seit Versand, pro Abruf höchstens 2 MiB."""

    def __init__(self, ziel, bindung, kennung, bis):
        self.ziel, self.bindung = ziel, bindung
        self.kennung, self.bis = kennung, bis
        self.status, self.zeit = "wartet", zeit()
        self.nid = ""
        self.datei = None
        self.offset = 0
        self.rest = False
        try:
            self.datei = _datei(ziel["harness"], bindung[0])
            if self.datei:
                self.offset = self.datei.stat().st_size
        except OSError:
            self.datei = None

    def _meldung(self, status):
        if ((status in ("zugestellt", "bestaetigt") and self.status in ("unklar", "wartet", "zugestellt"))
                or (status == "umgesetzt" and self.status == "bestaetigt")):
            if self.status != status:
                self.status, self.zeit = status, zeit()

    def lesen(self):
        h = self.ziel["harness"]
        if self.status == "umgesetzt":
            return
        if h == "claude" and self.nid and chat_nachricht.ist_zugestellt(self.bindung[0], self.nid):
            self._meldung("zugestellt")
        if not self.datei:
            self.datei = _datei(h, self.bindung[0])
            if not self.datei or not self.datei.is_file():
                self.datei = None
                return
        with self.datei.open("rb") as f:
            if f.seek(0, 2) < self.offset:
                raise OSError("Log verkürzt")
            f.seek(self.offset)
            grenze = self.offset + 2 * 1024 * 1024
            while self.offset < grenze:
                roh = f.readline(min(grenze - self.offset, 256 * 1024))
                if not roh:
                    break
                if not roh.endswith(b"\n"):
                    if len(roh) == 256 * 1024:
                        self.offset = f.tell()
                        self.rest = True
                        continue
                    break
                self.offset = f.tell()
                if self.rest:
                    self.rest = False
                    continue
                if self.kennung.encode("ascii") not in roh:
                    continue
                try:
                    obj = json.loads(roh)
                except (ValueError, RecursionError):
                    continue
                if not isinstance(obj, dict):
                    continue
                if h == "codex" and ("ORBI-REF " + self.kennung) in (ack._nutzer_text(obj) or "").splitlines():
                    self._meldung("zugestellt")
                self._meldung(stufe(h, obj, self.kennung))
