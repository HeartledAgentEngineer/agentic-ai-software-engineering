"""Bestätigung (ACK) eines Automatikauftrags im Rollout des Zielchats.

Ausgewertet werden **ausschließlich** die Rollout-Dateien des Zielchats
(`rollout-*-<codex_thread>.jsonl`, gesucht unter dem Ordner aus `signale.codex_ordner()`), und
dort nur Einträge **nach** dem Sendezeitpunkt sowie nur **Assistentenantworten**
(`response_item` mit `role == "assistant"` bzw. `event_msg` vom Typ `agent_message`). Deren Text
muss mit `ACK <id>` **beginnen**. Die eigene Nutzernachricht (der Prompt) zählt nie, auch wenn sie
die Kennung enthält. Die Aktivierung wird getrennt durch den Hash der Nutzernachricht belegt.
Beide Auswertungen speichern keine Nachrichteninhalte.
"""
from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path

from . import pfadsuche, signale

BESTAETIGUNG_NACH_MINUTEN = 15


def _text(inhalt: object) -> str:
    """Text einer Antwort aus `payload.content` (Zeichenkette oder Liste von Blöcken)."""
    if isinstance(inhalt, str):
        return inhalt
    if isinstance(inhalt, list):
        teile = []
        for block in inhalt:
            if isinstance(block, str):
                teile.append(block)
            elif isinstance(block, dict) and isinstance(block.get("text"), str):
                teile.append(block["text"])
        return "\n".join(teile)
    return ""


def _antwort_text(obj: dict) -> str | None:
    """Assistentenantwort einer Rollout-Zeile oder None, wenn die Zeile keine ist."""
    nutzlast = obj.get("payload")
    if not isinstance(nutzlast, dict):
        return None
    art = obj.get("type") or nutzlast.get("type")
    if art == "response_item" and nutzlast.get("type") == "message" and nutzlast.get("role") == "assistant":
        return _text(nutzlast.get("content"))
    if art == "event_msg" and nutzlast.get("type") == "agent_message":
        return _text(nutzlast.get("message")) or _text(nutzlast.get("content"))
    return None


def _zeit(wert: object) -> datetime | None:
    return signale._iso(wert)


def rollout_dateien(thread: str, ordner: Path | None = None) -> list[Path]:
    """Nur die Rollout-Dateien des Zielchats (`**/rollout-*-<uuid>.jsonl`)."""
    ordner = ordner or signale.codex_ordner()
    if not ordner.is_dir():
        return []
    try:
        return pfadsuche.finden(ordner, f"rollout-*-{thread}.jsonl")
    except OSError:
        return []


def _nutzer_text(obj: dict) -> str | None:
    nutzlast = obj.get("payload")
    if not isinstance(nutzlast, dict):
        return None
    if obj.get("type") == "response_item" and nutzlast.get("type") == "message":
        if nutzlast.get("role") == "user":
            return _text(nutzlast.get("content"))
    if obj.get("type") == "event_msg" and nutzlast.get("type") == "user_message":
        return _text(nutzlast.get("message")) or _text(nutzlast.get("content"))
    return None


def _eintraege(thread: str, seit: datetime, ordner: Path | None, *,
               muss_enthalten: str = "") -> Iterator[tuple[datetime, dict]]:
    seit = seit.astimezone(timezone.utc)
    for datei in rollout_dateien(thread, ordner):
        try:
            with datei.open(encoding="utf-8", errors="replace") as f:
                for zeile in f:
                    if muss_enthalten not in zeile:
                        continue
                    try:
                        obj = json.loads(zeile)
                    except ValueError:
                        continue
                    if not isinstance(obj, dict):
                        continue
                    zeit = _zeit(obj.get("timestamp"))
                    if zeit is not None and zeit >= seit:
                        yield zeit, obj
        except OSError:
            continue


def _erste_zeile(text: str) -> str:
    zeilen = text.strip().splitlines()
    return zeilen[0].strip() if zeilen else ""


def pruefen(vorgangs_id: str, thread: str, seit: datetime, ordner: Path | None = None, *,
            exakt: bool = False) -> bool:
    """True, wenn eine Assistentenantwort des Zielchats ab `seit` mit `ACK <id>` beginnt.

    Mit `exakt=True` (Wechselassistent) muss die erste Zeile genau `ACK <id>` lauten.
    Standard bleibt das Praefix des Direktpfads.
    """
    erwartet = f"ACK {vorgangs_id}"
    for _, obj in _eintraege(thread, seit, ordner, muss_enthalten="ACK"):
        text = _antwort_text(obj)
        if text is None:
            continue
        if exakt:
            if _erste_zeile(text) == erwartet:
                return True
        elif text.strip().startswith(erwartet):
            return True
    return False


def aktivierungszeiten(vorgangs_id: str, thread: str, seit: datetime, nachrichten_hash: str, *,
                      ordner: Path | None = None, start_ab: datetime | None = None,
                      ) -> tuple[datetime | None, datetime | None, datetime | None]:
    """Früheste Zeiten für Zustellung im Chat, ACK und darauf folgenden START."""
    aktiviert = quittiert = None
    startzeiten = []
    erwartet_ack = f"ACK {vorgangs_id}"
    erwartet_start = f"START {vorgangs_id}"
    for zeit, obj in _eintraege(thread, seit, ordner):
        antwort = _antwort_text(obj)
        if antwort is not None:
            erste_zeile = _erste_zeile(antwort)
            if erste_zeile == erwartet_ack and (quittiert is None or zeit < quittiert):
                quittiert = zeit
            elif erste_zeile == erwartet_start:
                startzeiten.append(zeit)
            continue
        if aktiviert is None or zeit < aktiviert:
            nachricht = _nutzer_text(obj)
            if nachricht is not None and sha256(nachricht.strip().encode("utf-8")).hexdigest() == nachrichten_hash:
                aktiviert = zeit
    mindestzeit = start_ab if start_ab is not None else quittiert
    gestartet = min((zeit for zeit in startzeiten if mindestzeit is not None and zeit >= mindestzeit),
                    default=None)
    return aktiviert, quittiert, gestartet
