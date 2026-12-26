"""Live-Anruf mit Orbi aus OrbitDesk Web (#101).

Die Weboberfläche steuert dieselbe `sprach_agent.JarvisLiveSession` wie früher das Tk-Fenster: Mikrofon und
Lautsprecher bleiben am PC, der Telefonmodus (Orbi hört sich nicht selbst, #409) gilt unverändert. Diese Klasse hält
nur eine Sitzung, merkt sich Zustand und die letzten Gesprächszeilen und liefert sie zum Abholen an die Seite.
"""
from __future__ import annotations

import threading
from collections import deque
from datetime import datetime, timezone
from typing import Any, Callable

MAX_ZEILEN = 40
MAX_TEXT = 500

SitzungFabrik = Callable[..., Any]


def _anzeige() -> dict[str, Any]:
    from . import orbi_sitzung      # spät: lädt den Sprachagenten erst beim Anruf
    return orbi_sitzung.anzeige()


def _standard_fabrik(**kwargs: Any) -> Any:
    from . import sprach_agent   # spät importiert: zieht Audio-Bibliotheken nur beim echten Anruf

    return sprach_agent.JarvisLiveSession(**kwargs)


class Anruf:
    """Ein Anruf zur Zeit. `starten`/`beenden` kehren sofort zurück; der Aufbau läuft im eigenen Faden."""

    def __init__(self, fabrik: SitzungFabrik | None = None, *, faden: Callable[..., Any] | None = None,
                 uhr: Callable[[], datetime] | None = None, board_fn: Callable[[], dict] | None = None,
                 anzeige_fn: Callable[[], dict] | None = None) -> None:
        self._board_fn = board_fn
        self._fabrik = fabrik or _standard_fabrik
        self._faden = faden or (lambda ziel: threading.Thread(target=ziel, daemon=True).start())
        self._uhr = uhr or (lambda: datetime.now(timezone.utc))
        self._sperre = threading.Lock()
        self._sitzung: Any = None
        self._aktiv = False
        self._zustand = "bereit"
        self._info = ""
        self._zeilen: deque[dict[str, Any]] = deque(maxlen=MAX_ZEILEN)
        self._nr = 0
        self._anzeige_fn = anzeige_fn or _anzeige
        self._anzeige_ab = 0

    # Rückrufe aus der Sprach-Pipeline (fremde Fäden)
    def _bei_zustand(self, zustand: str, info: str = "") -> None:
        with self._sperre:
            self._zustand = str(zustand)[:40]
            self._info = str(info)[:120]

    def _bei_transkript(self, sprecher: str, text: str) -> None:
        text = str(text or "").strip()
        if not text:
            return
        with self._sperre:
            self._nr += 1
            self._zeilen.append({"nr": self._nr, "wer": "du" if sprecher == "Nutzer" else "orbi",
                                 "text": text[:MAX_TEXT], "zeit": self._uhr().isoformat()})

    def starten(self) -> dict[str, Any]:
        with self._sperre:
            if self._aktiv:
                return self._stand_ohne_sperre(0)
            if self._sitzung is None:
                self._sitzung = self._fabrik(callback_zustand=self._bei_zustand,
                                             callback_transkript=self._bei_transkript)
                if self._board_fn is not None:
                    self._sitzung.board_fn = self._board_fn
            self._aktiv = True
            self._anzeige_ab = self._anzeige_fn().get("nr", 0)
            self._zustand, self._info = "verbinden", "Verbindung wird aufgebaut …"
            sitzung = self._sitzung
        self._faden(sitzung.anruf_starten)
        return self.stand()

    def beenden(self) -> dict[str, Any]:
        with self._sperre:
            if not self._aktiv:
                return self._stand_ohne_sperre(0)
            self._aktiv = False
            sitzung = self._sitzung
        try:
            sitzung.anruf_beenden()
        finally:
            with self._sperre:
                self._zustand, self._info = "aufgelegt", "Anruf beendet."
        return self.stand()

    def stand(self, ab: int = 0) -> dict[str, Any]:
        with self._sperre:
            return self._stand_ohne_sperre(ab)

    def _stand_ohne_sperre(self, ab: int) -> dict[str, Any]:
        anzeige = self._anzeige_fn() if self._aktiv else {}      # #439: worüber Orbi in diesem Anruf spricht
        return {"aktiv": self._aktiv, "zustand": self._zustand, "info": self._info,
                **({"zeigen": anzeige} if anzeige.get("nr", 0) > self._anzeige_ab else {}),
                "zeilen": [dict(z) for z in self._zeilen if z["nr"] > ab]}
