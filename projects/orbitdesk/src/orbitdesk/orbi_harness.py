"""Orbi spricht über die Abo-Programme Claude Code, Codex und Antigravity (#391).

Je Programm bleibt ein Prozess offen, solange gesprochen wird. Gemessen am 23.12.2026: Claude braucht für eine
Folgefrage rund 2 s, bei einem Neustart je Frage dagegen 16 s. Jede Frage trägt Anweisung und Verlauf selbst mit;
das Gedächtnis des Prozesses ist nur Beschleunigung, nie Voraussetzung.

Grenzen:
* Kein API-Schlüssel gelangt in den Kindprozess, es zählt nur die Abo-Anmeldung. Kein stiller bezahlter Ersatz.
* Leerer Arbeitsordner, keine Werkzeuge (Claude) bzw. nur lesend (Codex, Antigravity), keine Hooks bei Claude und Codex, keine
  MCP-Server bei Claude, keine gespeicherten Sitzungen bei Claude und Codex.
* Der Datenschutzschalter sitzt davor in `orbi_brain.aufrufen`: Sensibles kommt hier nie an.
"""
from __future__ import annotations

import atexit
import json
import os
import shutil
import sys
import queue
import subprocess
import threading
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Callable

from . import umgebungsvariablen

HARNESSE = ("claude", "codex", "agy")
NAMEN = {"claude": "Claude", "codex": "Codex", "agy": "Antigravity", "hermes": "Hermes"}
FRIST_S = 60.0            # eine Antwort; die Programme brauchen beim ersten Mal bis zu 20 s
RUHE_S = 300.0            # danach endet ein ungenutzter Prozess
FRAGEN_JE_PROZESS = 12    # danach frisch, damit der Verlauf im Prozess nicht unbegrenzt wächst
GRUNDREGEL = ("Du bist Orbi, die Stimme von OrbitDesk. Jede Nachricht enthält Anweisung, Verlauf und Frage. "
              "Antworte nur mit dem verlangten Text. Nutze keine Werkzeuge und lies keine Dateien.")
# Orbi redet nur. Ohne diese Zusätze schickt Codex je Frage rund 6.000 statt 16.000 Token mit, wartet nicht auf Zusatzserver und führt nach
# der Antwort keinen Hook aus (#522). Gilt nur für diesen Prozess; einen unbekannten Namen meldet Codex nur als Warnung.
CODEX_AUS = ("hooks", "plugins", "apps", "shell_tool", "unified_exec", "multi_agent", "browser_use", "browser_use_external", "in_app_browser",
             "computer_use", "image_generation", "view_image", "goals", "sleep_tool", "skill_search", "tool_suggest", "workspace_dependencies",
             "code_mode_host")
_SCHLUESSEL = ("API_KEY", "AUTH_TOKEN", "OPENROUTER", "ANTHROPIC_", "CLAUDECODE", "CLAUDE_CODE")


class HarnessFehler(RuntimeError):
    """Das gewählte Programm hat nicht geantwortet (nicht installiert, Limit, Zeitgrenze, Abbruch)."""

    def __init__(self, harness: str, grund: str) -> None:
        super().__init__(f"{NAMEN.get(harness, harness)} antwortet nicht: {grund}")
        self.harness = harness
        self.grund = grund


def umgebung(quelle: Mapping[str, str] | None = None) -> dict[str, str]:
    """Umgebung ohne Schlüssel: Das Programm nutzt damit nur seine eigene Abo-Anmeldung."""
    quelle = os.environ if quelle is None else quelle
    return {k: v for k, v in quelle.items() if not any(t in k.upper() for t in _SCHLUESSEL)}


def _agy_programm() -> str | None:
    eigen = umgebungsvariablen.lesen("AGY_CLI")
    if eigen:
        return eigen
    if sys.platform != "win32":      # #346
        return shutil.which("agy")
    pfad = Path(os.environ.get("LOCALAPPDATA", "")) / "agy" / "bin" / "agy.exe"
    return str(pfad) if pfad.is_file() else None


def programm(harness: str) -> list[str] | None:
    """Aufrufanfang des installierten Programms oder `None`."""
    from . import codex_senden, modelle
    if harness == "claude":
        gefunden = modelle.claude_programm()
        return list(gefunden) if gefunden else None
    exe = codex_senden.programm() if harness == "codex" else _agy_programm() if harness == "agy" else None
    return [exe] if exe else None


def verfuegbar(harness: str) -> bool:
    return programm(harness) is not None


def befehl(harness: str, modell: str) -> list[str]:
    anfang = programm(harness)
    if not anfang:
        raise HarnessFehler(harness, "Programm nicht gefunden")
    if harness == "claude":
        return [*anfang, "-p", "--model", modell, "--effort", "low", "--tools", "", "--strict-mcp-config",
                "--setting-sources", "", "--no-session-persistence", "--disable-slash-commands",
                "--system-prompt", GRUNDREGEL, "--input-format", "stream-json", "--output-format", "stream-json",
                "--verbose"]
    if harness == "codex":
        return [*anfang, "app-server", *(t for name in CODEX_AUS for t in ("-c", f"features.{name}=false")), "-c", "web_search=disabled"]
    return [*anfang, "--mode", "plan", "--sandbox", "--disable-slash-commands", "--model", modell,
            "--input-format", "stream-json", "--output-format", "stream-json", "--print", ""]


def _leerer_ordner() -> Path:
    from . import signale
    ordner = signale.daten_ordner() / "orbi-leer"
    ordner.mkdir(parents=True, exist_ok=True)
    return ordner


def _starten(liste: list[str]) -> subprocess.Popen:
    return subprocess.Popen(
        liste, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, cwd=_leerer_ordner(),
        env=umgebung(), text=True, encoding="utf-8", errors="replace",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


class Prozess:
    """Ein offenes Programm; `frage` liefert genau eine Antwort oder wirft `HarnessFehler`."""

    def __init__(self, harness: str, modell: str, starten: Callable[[list[str]], Any] = _starten) -> None:
        self.harness, self.modell = harness, modell
        self.fragen = 0
        self.zuletzt = time.monotonic()
        self._zeilen: queue.Queue[str | None] = queue.Queue()
        self._nummer = 0
        self._faden_id = ""
        try:
            self._p = starten(befehl(harness, modell))
        except OSError as fehler:
            raise HarnessFehler(harness, f"Start fehlgeschlagen ({type(fehler).__name__})") from fehler
        threading.Thread(target=self._lesen, daemon=True).start()

    def _lesen(self) -> None:
        try:
            for zeile in self._p.stdout:
                self._zeilen.put(zeile)
        except (OSError, ValueError):
            pass
        self._zeilen.put(None)

    def lebt(self) -> bool:
        return self._p.poll() is None

    def _senden(self, objekt: dict[str, Any]) -> None:
        try:
            self._p.stdin.write(json.dumps(objekt, ensure_ascii=False) + "\n")
            self._p.stdin.flush()
        except (OSError, ValueError) as fehler:
            raise HarnessFehler(self.harness, "Programm wurde beendet") from fehler

    def _naechste(self, ende: float) -> dict[str, Any]:
        while True:
            try:
                zeile = self._zeilen.get(timeout=max(0.01, ende - time.monotonic()))
            except queue.Empty:
                raise HarnessFehler(self.harness, "Zeitgrenze erreicht") from None
            if zeile is None:
                raise HarnessFehler(self.harness, "Programm wurde beendet")
            try:
                objekt = json.loads(zeile)
            except ValueError:
                continue
            if isinstance(objekt, dict):
                return objekt

    def frage(self, text: str, frist: float = FRIST_S) -> str:
        ende = time.monotonic() + frist
        self.fragen += 1
        if self.harness == "agy":     # kennt hier keine eigene Systemanweisung
            text = f"[Regel]\n{GRUNDREGEL}\n\n{text}"
        antwort = self._codex(text, ende) if self.harness == "codex" else self._strom(text, ende)
        if not antwort.strip() and self.harness == "agy":
            # Ein versuchter Werkzeugaufruf wird abgelehnt und endet ohne Text: genau einmal nachhaken.
            antwort = self._strom("Werkzeuge sind gesperrt. Beantworte die letzte Nachricht jetzt direkt als Text.", ende)
        self.zuletzt = time.monotonic()
        if not antwort.strip():
            raise HarnessFehler(self.harness, "leere Antwort")
        return antwort.strip()

    def _strom(self, text: str, ende: float) -> str:
        claude = self.harness == "claude"
        self._senden({"type" if claude else "event": "user", "message": {"role": "user", "content": text}})
        while True:
            o = self._naechste(ende)
            if claude and o.get("type") == "result":
                if o.get("is_error") or o.get("subtype") != "success":
                    raise HarnessFehler("claude", "Limit oder Fehler gemeldet")
                return str(o.get("result") or "")
            if not claude and o.get("event") == "result":
                ergebnis = o.get("result") if isinstance(o.get("result"), dict) else {}
                if ergebnis.get("status") != "SUCCESS":
                    raise HarnessFehler("agy", "Limit oder Fehler gemeldet")
                return str(ergebnis.get("response") or "")

    def _rpc(self, methode: str, parameter: dict[str, Any], ende: float) -> dict[str, Any]:
        self._nummer += 1
        nummer = self._nummer
        self._senden({"id": nummer, "method": methode, "params": parameter})
        while True:
            o = self._naechste(ende)
            if o.get("id") == nummer and "method" not in o:
                if o.get("error") or not isinstance(o.get("result"), dict):
                    raise HarnessFehler("codex", "Anfrage abgelehnt")
                return o["result"]

    def bereitmachen(self, frist: float = FRIST_S) -> None:
        """Codex: Verbindung und Gespräch vorab öffnen. Claude und Antigravity starten schon mit dem Prozess."""
        if self.harness != "codex" or self._faden_id:
            return
        ende = time.monotonic() + frist
        self._rpc("initialize", {"clientInfo": {"name": "orbitdesk-orbi", "version": "1"}}, ende)
        self._senden({"method": "initialized"})
        ergebnis = self._rpc("thread/start", {
            "model": self.modell, "cwd": str(_leerer_ordner()), "sandbox": "read-only", "approvalPolicy": "never",
            "ephemeral": True, "baseInstructions": GRUNDREGEL}, ende)
        self._faden_id = str((ergebnis.get("thread") or {}).get("id") or "")
        if not self._faden_id:
            raise HarnessFehler("codex", "kein Gespräch geöffnet")

    def _codex(self, text: str, ende: float) -> str:
        self.bereitmachen(max(0.01, ende - time.monotonic()))
        self._rpc_ohne_warten("turn/start", {"threadId": self._faden_id, "effort": "high",
                                              "input": [{"type": "text", "text": text}]})
        teile: list[str] = []
        fertig = ""
        while True:
            o = self._naechste(ende)
            p = o.get("params") if isinstance(o.get("params"), dict) else {}
            methode = o.get("method")
            if o.get("error"):
                raise HarnessFehler("codex", "Anfrage abgelehnt")
            if methode == "item/agentMessage/delta":
                teile.append(str(p.get("delta") or ""))
            elif methode == "item/completed" and (p.get("item") or {}).get("type") == "agentMessage":
                fertig = str(p["item"].get("text") or "")
            elif methode == "turn/completed":
                if (p.get("turn") or {}).get("status") not in (None, "completed"):
                    raise HarnessFehler("codex", "Limit oder Fehler gemeldet")
                return fertig or "".join(teile)

    def _rpc_ohne_warten(self, methode: str, parameter: dict[str, Any]) -> None:
        self._nummer += 1
        self._senden({"id": self._nummer, "method": methode, "params": parameter})

    def beenden(self) -> None:
        """Nur der selbst gestartete Prozess endet: erst Eingabe schließen, nach 2 s abbrechen."""
        try:
            self._p.stdin.close()
        except (OSError, ValueError):
            pass
        try:
            self._p.wait(timeout=2)
        except subprocess.TimeoutExpired:
            self._p.kill()
        except OSError:
            pass


def nachrichten_text(messages: list[Mapping[str, Any]], json_mode: bool = False) -> str:
    """Anweisung, Verlauf und Frage als ein Text (die Programme kennen je Runde nur eine Nutzernachricht)."""
    marke = {"system": "Anweisung", "assistant": "Orbi", "user": "Robin"}
    teile = [f"[{marke.get(str(m.get('role')), 'Hinweis')}]\n{m.get('content') or ''}" for m in messages]
    if json_mode:
        teile.append("[Anweisung]\nAntworte nur mit dem JSON-Objekt, ohne Erklärung davor oder danach.")
    return "\n\n".join(teile)


class Leitung:
    """Hält höchstens einen Prozess je Programm offen."""

    def __init__(self, starten: Callable[[list[str]], Any] | None = None) -> None:
        self._starten = starten
        self._offen: dict[str, Prozess] = {}
        self._sperren = {h: threading.Lock() for h in HARNESSE}
        self._wecker: threading.Timer | None = None

    def _holen(self, harness: str, modell: str) -> Prozess:
        p = self._offen.get(harness)
        if p is not None and p.lebt() and p.modell == modell and p.fragen < FRAGEN_JE_PROZESS:
            return p
        if p is not None:
            self._offen.pop(harness, None)
            p.beenden()
        p = self._offen[harness] = Prozess(harness, modell, self._starten or _starten)
        return p

    def frage(self, harness: str, modell: str, text: str, frist: float = FRIST_S) -> str:
        if harness not in HARNESSE:
            raise HarnessFehler(harness, "kein Abo-Programm")
        with self._sperren[harness]:
            p = self._holen(harness, modell)
            try:
                antwort = p.frage(text, frist)
            except HarnessFehler:
                # Nach einem Fehler ist offen, was der Prozess noch nachliefert: nie weiterverwenden.
                self._offen.pop(harness, None)
                p.beenden()
                raise
        self._ruhe_planen()
        return antwort

    def vorwaermen(self, harness: str, modell: str) -> None:
        """Beim Abheben: Programm schon starten, ohne eine Frage zu stellen (verbraucht kein Kontingent)."""
        if harness not in HARNESSE:
            return
        with self._sperren[harness]:
            try:
                self._holen(harness, modell).bereitmachen()
            except HarnessFehler:
                p = self._offen.pop(harness, None)
                if p is not None:
                    p.beenden()
        self._ruhe_planen()

    def _ruhe_planen(self) -> None:
        if self._wecker is not None:
            self._wecker.cancel()
        self._wecker = threading.Timer(RUHE_S, self.aufraeumen)
        self._wecker.daemon = True
        self._wecker.start()

    def aufraeumen(self, alle: bool = False) -> None:
        """Beendet ungenutzte Prozesse; `alle` beim Auflegen und beim Programmende."""
        for harness in list(self._offen):
            with self._sperren[harness]:
                p = self._offen.get(harness)
                if p is not None and (alle or time.monotonic() - p.zuletzt >= RUHE_S - 1):
                    self._offen.pop(harness, None)
                    p.beenden()


_LEITUNG = Leitung()
atexit.register(lambda: _LEITUNG.aufraeumen(alle=True))


def frage(harness: str, modell: str, messages: list[Mapping[str, Any]], *, json_mode: bool = False,
          frist: float = FRIST_S) -> str:
    return _LEITUNG.frage(harness, modell, nachrichten_text(messages, json_mode), frist)


def vorwaermen(harness: str, modell: str) -> None:
    _LEITUNG.vorwaermen(harness, modell)


def auflegen() -> None:
    _LEITUNG.aufraeumen(alle=True)
