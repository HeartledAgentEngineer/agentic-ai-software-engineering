"""Schlafende Claude-Chats wecken (#597).

Der Weckruf über `wake.json` erreicht nur einen Chat, dessen Claude-Prozess noch läuft. Ist er beendet, setzt OrbitDesk
ihn mit `claude --bg --resume <Kennung>` unter derselben Kennung im Hintergrund fort. Den Auftrag selbst holt der Chat wie
immer aus dem Postfach, der Aufruf ist nur ein fester Anstoß.

Zu den Aufträgen zählen auch Übergaben aus dem Postfach des Wechselassistenten (#630). Läuft der Prozess noch und ruht,
hat der Hook den Weckruf verpasst (etwa bei Zeitüberschreitung unter Last); dann schreibt OrbitDesk ihn erneut.

Schranken: Geweckt wird je Auftrag höchstens einmal, nur ein dem Projekt zugeordneter Chat und nur, wenn die Prozessliste
von Claude Code lesbar ist und ihn als beendet zeigt. Weitere Schalter sind verboten, sie erzeugen eine Kopie des Chats.
Ein geweckter Chat, der länger ruht, wird wieder beendet, damit die Claude-App ihn normal öffnen kann.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import chat_inspektor, chat_nachricht as cn, chat_zuordnung, signale

ANSTOSS = ("OrbitDesk hat einen Auftrag in dein Postfach gelegt, er steht als Zusatz bei dieser Nachricht. "
           "Fehlt der Zusatz, antworte nur kurz und beende.")
MINDESTALTER = 20.0          # so lange hat der normale Weckruf Zeit
HOECHSTALTER = 6 * 3600.0    # ältere Aufträge weckt niemand mehr
STILLE = 120.0               # wer gerade noch ins Protokoll schrieb, ist nicht sicher beendet
WIRKUNG = 180.0              # danach gilt ein Weckversuch ohne Abholung als wirkungslos
FEIERABEND = 600.0           # so lange ruht ein geweckter Chat, bevor OrbitDesk ihn wieder beendet
PROZESS_PAUSE = 2.0
NACHFASSEN = 300.0           # Abstand, in dem ein ruhender Chat noch einmal gerufen wird
LISTE_FRISCH, LISTE_RUHIG = 20.0, 300.0
GEMERKT = 600.0              # so lange gilt die gemerkte Liste für Anzeigen
_sperre = threading.Lock()
_vorher: list[tuple[str, str]] = []
_gerufen: dict[str, float] = {}
_liste: tuple[float, dict[str, dict[str, Any]] | None] | None = None


def _ausfuehren(args: list[str], ordner: str | None = None, frist: float = 45.0) -> str:
    """Claude Code ohne API-Schlüssel in der Umgebung und ohne Fenster aufrufen."""
    from . import terminal_backend
    exe = shutil.which("claude")
    if not exe:
        raise OSError("claude fehlt")
    r = subprocess.run([exe, *args], cwd=ordner, env=terminal_backend.umgebung_bauen(), stdin=subprocess.DEVNULL, capture_output=True,
                       text=True, encoding="utf-8", errors="replace", timeout=frist, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return r.stdout if args[0] == "agents" else r.stdout + r.stderr


def liste(hoechstalter: float = LISTE_FRISCH) -> dict[str, dict[str, Any]] | None:
    """Chats laut Claude Code, je Kennung. `None` heißt: nicht lesbar, dann wird nichts entschieden."""
    global _liste
    with _sperre:
        if _liste and time.monotonic() - _liste[0] < hoechstalter:
            return _liste[1]
        try:
            roh = json.loads(_ausfuehren(["agents", "--json", "--all"], frist=10))
            chats: dict[str, dict[str, Any]] = {}
            for e in roh:
                if e.get("pid") or e["sessionId"] not in chats:
                    chats[e["sessionId"]] = {k: e.get(k) for k in ("pid", "id", "kind", "status")}
        except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError):
            _liste = (time.monotonic(), None)      # auch den Fehlschlag kurz merken, sonst wartet jedes Projekt erneut
            return None
        _liste = (time.monotonic(), chats)
        return chats


def _lage(chats: dict[str, dict[str, Any]] | None, sitzung: str) -> str:
    if chats is None:
        return "unbekannt"
    e = chats.get(sitzung)
    if not e or not e["pid"]:
        return "beendet"
    return {"idle": "ruht", "busy": "arbeitet", "waiting": "wartet"}.get(str(e["status"]), "unbekannt")


def lage(sitzung: str) -> str:
    """`beendet`, `ruht`, `arbeitet`, `wartet` (auf den Nutzer) oder `unbekannt`."""
    return _lage(liste(), sitzung)


def _gemerkte_lage(sitzung: str) -> str:
    """Wie `lage`, startet aber nie einen Prozess (für Anzeigen)."""
    gemerkt = _liste
    return _lage(gemerkt[1] if gemerkt and time.monotonic() - gemerkt[0] < GEMERKT else None, sitzung)


def wartende() -> dict[str, dict[str, str]]:
    """Projekte, deren verbundener Claude-Chat auf eine Antwort des Nutzers wartet."""
    from . import leitwarte_bindung
    return {leitwarte_bindung.chat_projekt(thema): {"text": "Chat wartet auf dich"}
            for schluessel, thema in chat_zuordnung.zuordnung_lesen().items()
            if schluessel.startswith("claude:") and _gemerkte_lage(schluessel[7:]) == "wartet"}


def _ordner() -> Path:
    return signale.daten_ordner() / "claude_wecken"


def _lesen(datei: Path) -> dict[str, Any]:
    try:
        roh = json.loads(datei.read_text(encoding="utf-8"))
        return roh if isinstance(roh, dict) else {}
    except (OSError, ValueError):
        return {}


def stand(sitzung: str, nid: str) -> tuple[str, str] | None:
    """Status und Satz zu einem nicht abgeholten Auftrag. `None`: Hier ist nichts Genaueres bekannt."""
    marke = _lesen(_ordner() / f"{nid}.json")
    if marke.get("status") == "geweckt" and time.time() - marke.get("zeit", 0) < WIRKUNG:
        return "eingereiht", "Der Chat war geschlossen. OrbitDesk hat ihn im Hintergrund geweckt."
    if marke:
        return "wartet_auf_weckung", {
            "geweckt": "Der Chat war geschlossen, das Wecken blieb ohne Wirkung.",
            "ordner": "Der Chat ist geschlossen und sein Ordner in Claude Code nicht freigegeben.",
        }.get(str(marke.get("status")), "Der Chat ist geschlossen und ließ sich nicht wecken.")
    return {"arbeitet": ("eingereiht", "Der Chat arbeitet noch und holt den Auftrag beim nächsten Schritt ab."),
            "wartet": ("wartet_auf_weckung", "Der Chat wartet auf eine Freigabe oder Antwort von dir."),
            "ruht": ("wartet_auf_weckung", "Der Chat ist offen, hat den Weckruf aber nicht gehört."),
            }.get(_gemerkte_lage(sitzung))


def _protokoll(sitzung: str) -> Path | None:
    treffer = list((Path.home() / ".claude" / "projects").glob(f"*/{sitzung}.jsonl"))
    return treffer[0] if len(treffer) == 1 else None


def _startordner(protokoll: Path) -> str | None:
    """Claude Code findet einen Chat nur in dem Ordner wieder, in dem er begann; dessen Name steckt im Protokollordner."""
    with protokoll.open(encoding="utf-8", errors="replace") as f:
        for _, zeile in zip(range(400), f):
            try:
                ordner = json.loads(zeile).get("cwd")
            except (ValueError, AttributeError):
                continue
            if isinstance(ordner, str) and re.sub(r"[^A-Za-z0-9]", "-", ordner) == protokoll.parent.name and Path(ordner).is_dir():
                return ordner
    return None


def _im_limit(thema: str) -> bool:
    from . import kaskade
    s = kaskade.alle_verfuegbarkeiten(thema=thema).get("claude")
    return s is not None and s.zustand == kaskade.LIMIT


def _uebergaben(sitzung: str) -> list[tuple[float, str, str]]:
    """Gültige Übergaben im Postfach: (Alter, Name, Thema). Gültigkeit entscheidet das Postfach selbst (Besitzmarke)."""
    from . import postfach
    ordner = postfach.ordner("claude", sitzung)
    if not any(ordner.glob("*_neu.json")):
        return []
    return [(time.time() - datetime.fromisoformat(v.inhalt["zeit"]).timestamp(), v.datei.stem, v.inhalt["thema"])
            for v in postfach.vormerken("claude", sitzung, frist=0.5) if v.inhalt["rolle"] == "neu"]


def _offene() -> list[tuple[str, str]]:
    """Nicht abgeholte Aufträge an zugeordnete Chats, je Chat nur der älteste: (Kennung, Auftrag)."""
    gefunden = []
    for schluessel, thema in chat_zuordnung.zuordnung_lesen().items():
        if not schluessel.startswith("claude:"):
            continue
        sitzung, faellig = schluessel[7:], []
        try:
            dateien = list(cn._sitzung_ordner("claude", sitzung).glob("*.json"))
            eintraege = _uebergaben(sitzung)
        except (ValueError, OSError):
            continue
        for datei in dateien:
            roh = _lesen(datei) if datei.name != cn.WATCH_MARKER else {}
            try:
                alter = time.time() - datetime.fromisoformat(roh["zeit"]).timestamp()
            except (KeyError, ValueError, TypeError):
                continue
            eintraege.append((alter, datei.stem, str(roh.get("thema"))))
        for alter, nid, fuer in eintraege:
            if MINDESTALTER <= alter <= HOECHSTALTER and \
                    chat_inspektor._normalisiere_thema(fuer) == chat_inspektor._normalisiere_thema(thema):
                # Wer seinen Weckversuch schon hatte, hält neuere Aufträge nicht auf. Allein bleibt er dran, bis er abgeholt ist (#630).
                faellig.append(((_ordner() / f"{nid}.json").exists(), -alter, nid))
        if faellig:
            gefunden.append((sitzung, min(faellig)[2], thema))
    return [(s, n) for s, n, t in gefunden if not _im_limit(t)]


def _prozess(sitzung: str) -> int | None:
    """Prozessnummer des eben geweckten Chats; Claude Code meldet sie erst nach einigen Sekunden."""
    for _ in range(6):
        if pid := ((liste(0) or {}).get(sitzung) or {}).get("pid"):
            return pid
        time.sleep(PROZESS_PAUSE)
    return None


def _nachfassen(sitzung: str, nid: str) -> None:
    """Der Chat ist offen und ruht: den normalen Weckruf wiederholen. Abholen kann ihn trotzdem nur ein Hook."""
    if time.monotonic() - _gerufen.get(nid, -NACHFASSEN) < NACHFASSEN:
        return
    _gerufen[nid] = time.monotonic()
    cn._wecke_claude_signal(sitzung, datetime.now(timezone.utc).isoformat(timespec="seconds"))


def _wecken(sitzung: str, nid: str) -> str:
    protokoll = _protokoll(sitzung)
    if protokoll is None or time.time() - protokoll.stat().st_mtime < STILLE:
        return ""
    ordner = _startordner(protokoll)
    marke = _ordner() / f"{nid}.json"
    marke.parent.mkdir(parents=True, exist_ok=True)
    eintrag = {"sitzung": sitzung, "zeit": time.time(), "status": "fehler"}
    try:
        with marke.open("x", encoding="utf-8") as f:      # zuerst belegen: höchstens ein Versuch je Auftrag
            json.dump(eintrag, f)
    except FileExistsError:
        return ""
    if ordner:
        try:
            aus = _ausfuehren(["--bg", "--resume", sitzung, ANSTOSS], ordner)
            kurz = re.search(r"backgrounded\W+([0-9a-f]{6,})", aus)
            if kurz and sitzung.startswith(kurz[1]):
                # Prozessnummer merken: Nur diesen Prozess beendet OrbitDesk später wieder.
                eintrag.update(status="geweckt", bg=kurz[1], pid=_prozess(sitzung))
            elif kurz:      # Claude Code hat doch eine Kopie angelegt: sofort beenden, sonst arbeiten zwei
                eintrag.update(status="kopie")
                _ausfuehren(["stop", kurz[1]])
            elif "not trusted" in aus:
                eintrag.update(status="ordner")
        except (OSError, subprocess.SubprocessError):
            pass
    signale._atomar_schreiben(marke, json.dumps(eintrag))
    return eintrag["status"]


def _feierabend(marken: list[Path]) -> None:
    for datei in marken:
        m = _lesen(datei)
        chats = liste(0)      # unmittelbar vor jedem Beenden: Inzwischen kann der Nutzer den Chat selbst geöffnet haben
        if chats is None:
            return
        e = chats.get(str(m.get("sitzung"))) or {}
        if e.get("kind") != "background" or not m.get("pid") or e.get("pid") != m["pid"]:      # beendet oder vom Nutzer neu gestartet
            signale._atomar_schreiben(datei, json.dumps({**m, "zu": True}))
            continue
        if e.get("status") == "idle":
            _ausfuehren(["stop", m["bg"]])


def _ausgeruht(datei: Path) -> bool:
    """Geweckter Chat, dessen Protokoll lange still ist; erst dann lohnt der Blick in die Prozessliste."""
    m = _lesen(datei)
    if m.get("status") != "geweckt" or m.get("zu") or time.time() - m.get("zeit", 0) < WIRKUNG:
        return False
    protokoll = _protokoll(str(m.get("sitzung")))
    return protokoll is None or time.time() - protokoll.stat().st_mtime > FEIERABEND


def beobachten(stop: threading.Event) -> None:
    """Eigener Faden im Webserver: Ein langsames Claude Code hält so weder Landungen noch Folgeaufträge auf."""
    while not stop.wait(30):
        try:
            takt()
        except Exception:
            continue      # keine privaten Fehlertexte; der nächste Takt versucht es neu


def takt() -> None:
    """Ohne Auftrag wird die Prozessliste nur alle fünf Minuten gelesen. Entschieden wird immer mit einer frischen."""
    global _vorher
    offen = _offene()
    marken = [d for d in _ordner().glob("*.json") if _ausgeruht(d)]
    # Neues sofort nachsehen, danach höchstens einmal je Minute: Jeder Blick startet einen Prozess.
    chats = liste(0 if offen != _vorher else 60 if offen else LISTE_RUHIG)
    _vorher = offen
    if chats is None:
        return
    for sitzung, nid in offen:
        lage_jetzt = _lage(chats, sitzung)
        try:
            if lage_jetzt == "beendet":
                _wecken(sitzung, nid)
            elif lage_jetzt == "ruht":
                _nachfassen(sitzung, nid)
        except OSError:
            continue      # ein nicht beschreibbarer Ordner hält die anderen Chats nicht auf
    _feierabend([d for d in marken if _ausgeruht(d)])      # Wecken kann gedauert haben: Ruhe neu prüfen
