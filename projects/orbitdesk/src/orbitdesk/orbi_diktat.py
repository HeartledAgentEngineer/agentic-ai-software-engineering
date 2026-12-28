"""Gesprochene Nachricht an Orbi (#525): Der Browser schickt eine kurze Aufnahme, zurück kommt nur Text.

Die Aufnahme bleibt im Arbeitsspeicher und wird nie gespeichert. Gesendet wird an Orbi nichts: Der Text landet im Eingabefeld,
abgeschickt wird er erst von Hand. Umgewandelt wird über denselben Dienst wie beim Live-Anruf, mit derselben Datenschutzprüfung davor.
"""
from __future__ import annotations

import io
import threading
import wave
from typing import Callable

HOECHSTENS_S = 60
MAX_BYTES = 2_000_000      # 60 Sekunden Sprache, 16 kHz, ein Kanal, 16 Bit
_EINE_ZUR_ZEIT = threading.Lock()


class DiktatFehler(ValueError):
    def __init__(self, status: int, text: str) -> None:
        super().__init__(text)
        self.status = status


def _pruefen(ton: bytes) -> None:
    try:
        with wave.open(io.BytesIO(ton)) as w:
            form, dauer, bilder = (w.getnchannels(), w.getsampwidth(), w.getframerate()), w.getnframes() / w.getframerate(), w.readframes(w.getnframes())
    except (wave.Error, EOFError, ValueError, ZeroDivisionError):
        raise DiktatFehler(400, "Die Aufnahme ist nicht lesbar.") from None
    if form != (1, 2, 16000):
        raise DiktatFehler(400, "Die Aufnahme hat ein unbekanntes Format.")
    if dauer > HOECHSTENS_S + 1:
        raise DiktatFehler(413, f"Höchstens {HOECHSTENS_S} Sekunden am Stück.")
    if len(bilder) < 6400:      # unter 0,2 Sekunden: nur ein Tipper
        raise DiktatFehler(422, "Die Aufnahme war zu kurz.")


def umwandeln(ton: bytes, stt: Callable[[bytes], str] | None = None) -> str:
    """Text der Aufnahme. Jeder Fehlschlag kommt als ganzer Satz, den die Oberfläche zeigt."""
    from . import sprach_agent
    _pruefen(ton)
    if sprach_agent.stt_blockiert_grund(wav_bytes=ton, audio_upload=True):
        raise DiktatFehler(403, "Der Sensibel-Modus ist an. Gesprochenes wird deshalb nicht umgewandelt.")
    if not _EINE_ZUR_ZEIT.acquire(blocking=False):
        raise DiktatFehler(409, "Eine andere Aufnahme wird gerade umgewandelt.")
    try:
        text = (stt or sprach_agent.transkribiere_wav_bytes)(ton)
        fehler = None if stt else sprach_agent.STT_LETZTER_FEHLER
    finally:
        _EINE_ZUR_ZEIT.release()
    if text:
        return text
    if fehler:
        raise DiktatFehler(502, "Die Umwandlung in Text klappt gerade nicht. Bitte noch einmal versuchen oder tippen.")
    raise DiktatFehler(422, "Ich habe nichts gehört.")
