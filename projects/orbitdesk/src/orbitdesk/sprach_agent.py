"""Autonomer Sprach- und Leitwarten-Agent („Jarvis-Modus“ / Klaus Voice Engine) für OrbitDesk.

Ermöglicht vollständige bidirektionale Echtzeit-Sprachsteuerung:
- Sprachausgabe mit der natürlichen „Klaus“-Stimme (Microsoft MAI-Voice-2-Flash / de-DE-Klaus:MAI-Voice-2 über OpenRouter)
  inklusive lokalem MP3-Cache und unterbrechbarem Abspielen (Barge-In).
- Fallback auf Windows-Sprachsynthese bei Offline-Betrieb.
- 4-Queue Voll-Duplex Voice Engine mit Zero-CPU VAD und < 10 ms Sofort-Barge-In.
- Sprachbefehle für ALLE Funktionen von OrbitDesk:
  * Navigation & Status: „Was läuft wo?“, „Blocker?“, „Fragen an mich?“, „Quoten?“
  * Rollenverteilung: Master, Prüfer, Ausführer (Worker), Modell, Arbeitsweise je Thema ändern.
  * Versionierte Goals: Ziele abfragen, neues Goal anlegen, nächsten Schritt diktieren.
  * Verbräuche & Quoten: Claude-, Codex-, Antigravity- (5h, Woche) & Multi-Modell-Stand abfragen.
  * Budgets: Budget-Limits und aufgelaufene Kosten prüfen und anpassen.
  * Chat-Erkennung & -Übernahme: Neue Chats erkennen und auf Sprachbefehl direkt in OrbitDesk registrieren.
"""
from __future__ import annotations

import asyncio
import hashlib
import io
import json
import logging
import math
import os
import re
import struct
import subprocess
import threading
import time
import urllib.parse
import urllib.request
import uuid
import wave
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Optional

# Optionale Drittanbieter-Pakete für Audio und HTTP-Streaming
# #391: PortAudio sucht schon beim Import die Tongeräte und beendete dabei gelegentlich den ganzen Prozess. Deshalb
# lädt `audio_laden` es erst, wenn ein Anruf beginnt oder Orbi sprechen soll.
sd: Any = None


def audio_laden() -> Any:
    """`sounddevice` beim ersten Gebrauch; `None`, wenn es fehlt oder nicht startet."""
    global sd
    if sd is None:
        try:
            import sounddevice
            sd = sounddevice
        except (ImportError, OSError):
            return None
    return sd

try:
    import httpx
except ImportError:
    httpx = None

from . import (
    alle,
    anzeige,
    arbeitsweise,
    assistent,
    chat_discovery,
    chat_zuordnung,
    kosten_budget,
    modi,
    orbi_brain,
    orbi_harness,
    orbi_log,
    paare,
    pruefer_wahl,
    signale,
    sprach_zentrale,
    ziele,
)

logger = logging.getLogger(__name__)

OPENROUTER_SPEECH_URL = "https://openrouter.ai/api/v1/audio/speech"
OPENROUTER_CHAT_URL = "https://openrouter.ai/api/v1/chat/completions"
OPENROUTER_TRANSCRIPTION_URL = "https://openrouter.ai/api/v1/audio/transcriptions"
KLAUS_MODELL = "microsoft/mai-voice-2-flash"
KLAUS_STIMME = "de-DE-Klaus:MAI-Voice-2"
GOOGLE_TTS_MODELL = "google/gemini-3.8-flash-lite-tts"
STIMMEN_PROFILE = {
    "klaus": (KLAUS_MODELL, KLAUS_STIMME, "klaus"),
    "sadaltager": (GOOGLE_TTS_MODELL, "Sadaltager", "sadaltager"),
    "erinome": (GOOGLE_TTS_MODELL, "Erinome", "erinome"),
}


def stimmen_profil() -> tuple[str, str, str]:
    """(Modell, Stimme, Cache-Präfix) der gewählten Orbi-Stimme; Klaus bleibt Standard."""
    return STIMMEN_PROFILE.get(anzeige.stimme_lesen(), STIMMEN_PROFILE[anzeige.STANDARD_STIMME])
PCM_RATE = 24000   # Antwort von `response_format: "pcm"`: audio/pcm;rate=24000;channels=1, 16 bit
FAST_BRAIN_MODELL = "deepseek/deepseek-v4.1-flash"

_STANDARD_SPEECH_STYLE = (
    "SPRECHSTIL (strikt einhalten für natürliche Klaus TTS-Sprachausgabe): "
    "Kling sympathisch, aufgeweckt, warm und professionell als Robins Co-Pilot. "
    "Antworte in 1 bis maximal 2 flüssigen, wohlklingenden Sätzen (insgesamt 15 bis 35 Wörter). "
    "Verwende abwechslungsreiche, natürliche Satzanfänge (z. B. 'Klar Robin, ...', 'Alles erledigt: ...', 'Ich hab nachgesehen: ...', 'Läuft: ...'). "
    "Verwende absolut KEIN Markdown (keine Sternchen, Rauten, Backticks, Unterstriche oder Listen) und keine Tabellen. "
    "Sprich Zahlen, Dezimalstellen, Versionen und Uhrzeiten natürlich aus."
)
EVERLAST_SPEECH_STYLE, SPEECH_STYLE_VERSION = orbi_brain.lade_prompt(
    "orbi_speech_style_v1", fallback=_STANDARD_SPEECH_STYLE
)
if EVERLAST_SPEECH_STYLE:
    EVERLAST_SPEECH_STYLE = " ".join(EVERLAST_SPEECH_STYLE.splitlines()).replace("  ", " ").strip()
else:
    EVERLAST_SPEECH_STYLE = _STANDARD_SPEECH_STYLE


def orbi_payload_absichern(payload: dict[str, Any]) -> dict[str, Any]:
    """Setzt für ALLE Chat-Aufrufe von Orbi `provider.data_collection = deny` (keine Speicherung/Nutzung beim Anbieter)."""
    provider = payload.get("provider")
    provider = dict(provider) if isinstance(provider, dict) else {}
    provider["data_collection"] = "deny"
    payload["provider"] = provider
    return payload


BESTAETIGUNG_NOETIG = "Dafür brauche ich deine Bestätigung."


class NurLokal(str):
    """Satz aus einem Chat (#521): Nur die Windows-Stimme liest ihn vor. Er geht an keinen Sprachdienst und in keine Audiodatei."""


def audio_cache_ordner() -> Path:
    ordner = signale.daten_ordner() / "audio_cache"
    ordner.mkdir(parents=True, exist_ok=True)
    return ordner


# ─────────────────────────────────────────────────────────────────────────────
# Stdlib Audio-Hilfsfunktionen & VAD (Zero-CPU ohne numpy)
# ─────────────────────────────────────────────────────────────────────────────

def berechne_rms_pegel(pcm_bytes: bytes) -> float:
    """Berechnet den normierten RMS-Pegel (0.0 bis 1.0) aus 16-Bit-Mono-PCM-Bytes ohne numpy.

    Skaliert auf typische Sprachamplitude (8000). Leere oder unvollständige Bytes ergeben 0.0.
    """
    if not pcm_bytes or len(pcm_bytes) < 2:
        return 0.0
    anzahl = len(pcm_bytes) // 2
    if anzahl == 0:
        return 0.0
    try:
        samples = struct.unpack(f"<{anzahl}h", pcm_bytes[: anzahl * 2])
    except struct.error:
        return 0.0
    summe_quadrate = sum(s * s for s in samples)
    rms = math.sqrt(summe_quadrate / anzahl)
    return float(min(1.0, max(0.0, rms / 8000.0)))


def pcm_zu_wav(pcm_bytes: bytes, sample_rate: int = 16000, channels: int = 1, sampwidth: int = 2) -> bytes:
    """Wandelt rohe PCM-Bytes im Speicher in einen validen WAV-Container um."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(sampwidth)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)
    return buf.getvalue()


STT_TIMEOUT_S = 8.0
STT_LETZTER_FEHLER: str | None = None   # Fehlerklasse des letzten STT-Aufrufs (nur Klassenname, nie Inhalte), fürs Log


def _thema_sensibel_im_text(text: str | None) -> str | None:
    """Erkennt, ob eine Eingabe ausdrücklich ein als sensibel markiertes Thema nennt."""
    roh = (text or "").strip().lower()
    if not roh:
        return None
    norm = re.sub(r"[\s_]+", "-", roh)
    from . import anzeige, chat_inspektor
    kandidaten = set(anzeige.sensible_themen_lesen())
    for k in kandidaten:
        k_norm = chat_inspektor._normalisiere_thema(k)
        if k_norm and (k_norm in norm or k_norm.replace("-", " ") in roh):
            return k_norm
    if "personal-ai-agent" in kandidaten and ("personal-agent" in norm or "personalaiagent" in norm or "personal agent" in roh):
        return "personal-ai-agent"
    return None


def _thema_sensibel_in_audio(wav_bytes: bytes | None) -> str | None:
    """Prüft eingebettete Text-/Metadaten-Segmente in Audio-Bytes auf sensible Themennamen."""
    if not wav_bytes:
        return None
    roh_txt = wav_bytes.decode("latin1", errors="ignore")
    segmente = re.findall(r"[A-Za-zÄÖÜäöüß0-9_-]{4,}", roh_txt)
    if not segmente:
        return None
    return _thema_sensibel_im_text(" ".join(segmente))


def stt_blockiert_grund(
    *,
    fokus_thema: str | None = None,
    sensibel_modus: bool | None = None,
    text: str | None = None,
    wav_bytes: bytes | None = None,
    audio_upload: bool = False,
) -> str | None:
    """Prüft VOR jeder Audio-/Textübertragung an Cloud-/OpenRouter-APIs die Datenschutzgrenze (`AGENTS.md:189-192`).

    Kein Fokus bzw. „(alle)“ ist der Leitwarten-Modus und sperrt nicht (Issue #163, Entscheidung Robin 23.11.2026):
    Fragen wie „Wer hat noch Kontingent?“ gehen ohne Themenwahl. Gesperrt bleibt bei Sensibel-Modus, sensiblem
    Fokus-Thema, sensiblen Audio-Metadaten und sensiblem Text. `audio_upload` bleibt als Parameter für Aufrufer erhalten.
    """
    from . import anzeige, chat_inspektor
    sens = anzeige.sensibel_modus_lesen() if sensibel_modus is None else bool(sensibel_modus)
    if sens:
        return "Sensibel-Modus aktiv: keine Übertragung an externe APIs; bitte Hermes mit Retention-Ausschluss nutzen."
    if fokus_thema and fokus_thema.strip().lower() != "(alle)":
        if chat_inspektor.ist_sensibles_thema(fokus_thema):
            return (
                f"Fokus-Thema {fokus_thema} ist sensibel: keine Übertragung an externe APIs; "
                "bitte Hermes mit Retention-Ausschluss nutzen."
            )
    if wav_bytes:
        treffer_audio = _thema_sensibel_in_audio(wav_bytes)
        if treffer_audio:
            return (
                f"Audio-Metadaten zu {treffer_audio} sind sensibel: keine Übertragung an externe APIs; "
                "bitte Hermes mit Retention-Ausschluss nutzen."
            )
    if text:
        treffer = _thema_sensibel_im_text(text)
        if treffer:
            return (
                f"Thema {treffer} ist sensibel: keine Übertragung an externe APIs; "
                "bitte Hermes mit Retention-Ausschluss nutzen."
            )
    return None


def transkribiere_wav_bytes(
    wav_bytes: bytes,
    *,
    fokus_thema: str | None = None,
    sensibel_modus: bool | None = None,
) -> str:
    """Transkribiert WAV-Audiodaten via OpenRouter STT (microsoft/mai-transcribe-2, Whisper nur als Ersatz bei Fehlern).

    Blockiert sensible Themen/Modi bereits VOR jeder API-Prüfung und Audioübertragung (`DatenschutzSperre`).
    Ein leeres Ergebnis bei HTTP 200 bedeutet Stille: es gibt KEINEN Zweitversuch. Das zweite Modell (Whisper) wird nur
    bei einem HTTP-Fehler oder einer Ausnahme (z. B. Zeitüberschreitung, Limit 8 s) befragt. Die Fehlerklasse des letzten
    Aufrufs steht in `STT_LETZTER_FEHLER` (nur der Klassenname, nie Inhalte).
    """
    global STT_LETZTER_FEHLER
    STT_LETZTER_FEHLER = None
    if not wav_bytes or len(wav_bytes) < 44:
        return ""
    grund = stt_blockiert_grund(
        fokus_thema=fokus_thema,
        sensibel_modus=sensibel_modus,
        wav_bytes=wav_bytes,
        audio_upload=True,
    )
    if grund:
        STT_LETZTER_FEHLER = "DatenschutzSperre"
        logger.info("STT vor OpenRouter blockiert: %s", grund)
        return ""
    api_key = os.environ.get("OPENROUTER_API_KEY") or os.environ.get("OPENROUTER_TTS_KEY")
    if not api_key:
        logger.warning("Kein OpenRouter API-Key für STT vorhanden.")
        STT_LETZTER_FEHLER = "KeinSchluessel"
        return ""

    modelle = ["microsoft/mai-transcribe-2", "openai/whisper-large-v3-turbo"]

    if httpx:
        for model in modelle:
            try:
                files = {"file": ("audio.wav", wav_bytes, "audio/wav")}
                data = {"model": model, "language": "de"}
                headers = {"Authorization": f"Bearer {api_key}"}
                with httpx.Client(timeout=STT_TIMEOUT_S) as client:
                    resp = client.post(OPENROUTER_TRANSCRIPTION_URL, headers=headers, data=data, files=files)
                if resp.status_code == 200:
                    ergebnis = resp.json()
                    return str(ergebnis.get("text", "") or "").strip()   # leer = Stille, kein Zweitversuch
                STT_LETZTER_FEHLER = f"HTTP{resp.status_code}"
                logger.debug("STT mit %s: HTTP %s", model, resp.status_code)
            except Exception as err:
                STT_LETZTER_FEHLER = type(err).__name__
                logger.debug("STT mit %s fehlgeschlagen: %s", model, type(err).__name__)
                continue
    else:
        # Stdlib multipart/form-data Fallback
        boundary = f"----WebKitFormBoundary{uuid.uuid4().hex}"
        for model in modelle:
            try:
                body = io.BytesIO()
                body.write(f"--{boundary}\r\nContent-Disposition: form-data; name=\"model\"\r\n\r\n{model}\r\n".encode("utf-8"))
                body.write(f"--{boundary}\r\nContent-Disposition: form-data; name=\"language\"\r\n\r\nde\r\n".encode("utf-8"))
                body.write(f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"audio.wav\"\r\nContent-Type: audio/wav\r\n\r\n".encode("utf-8"))
                body.write(wav_bytes)
                body.write(f"\r\n--{boundary}--\r\n".encode("utf-8"))
                payload = body.getvalue()

                req = urllib.request.Request(
                    OPENROUTER_TRANSCRIPTION_URL,
                    data=payload,
                    headers={
                        "Authorization": f"Bearer {api_key}",
                        "Content-Type": f"multipart/form-data; boundary={boundary}",
                    },
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=STT_TIMEOUT_S) as resp:
                    res_json = json.loads(resp.read().decode("utf-8"))
                    return str(res_json.get("text", "") or "").strip()   # leer = Stille, kein Zweitversuch
            except Exception as err:
                STT_LETZTER_FEHLER = type(err).__name__
                logger.debug("urllib STT mit %s fehlgeschlagen: %s", model, type(err).__name__)
                continue

    return ""


# ─────────────────────────────────────────────────────────────────────────────
# Zahlenfester SentenceAggregator (Streaming-Chunker)
# ─────────────────────────────────────────────────────────────────────────────

class SentenceAggregator:
    """Puffert gestreamte Text-Tokens und spaltet Teilsätze an sicheren Grenzen auf.

    Schützt Uhrzeiten wie 10:30 und Dezimal-/Versionsnummern wie v0.6.1 oder 3.5 vor dem Zerschneiden.
    Entfernt störendes Markdown für die Sprachsynthese.
    """

    def __init__(self) -> None:
        self._puffer: str = ""

    @staticmethod
    def bereinige_markdown(text: str) -> str:
        """Entfernt Markdown-Sonderzeichen für die Sprachsynthese."""
        t = text
        t = re.sub(r"[*_`#]", "", t)
        t = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", t)
        t = re.sub(r"^\s*[-*+]\s+", "", t, flags=re.MULTILINE)
        t = re.sub(r"[ \t]+", " ", t)
        return t.strip()

    def feed(self, token: str) -> list[str]:
        """Nimmt ein Text-Token auf und liefert fertige Teilsätze zurück."""
        self._puffer += token
        fertige: list[str] = []

        while True:
            # Satzgrenzen erkennen:
            # 1. Zeilenumbruch \n+
            # 2. [?!;] gefolgt von Whitespace
            # 3. Punkt gefolgt von Whitespace (nicht gefolgt von Ziffer)
            # 4. Doppelpunkt gefolgt von Whitespace (nicht nach Ziffer)
            m = re.search(r"(\n+|[?!;]\s+|\.\s+(?!\d)|(?<!\d):\s+)", self._puffer)
            if not m:
                break

            idx = m.end()
            satz_raw = self._puffer[:idx]
            rest = self._puffer[idx:]

            sauber = self.bereinige_markdown(satz_raw)
            if sauber:
                fertige.append(sauber)
            self._puffer = rest

        return fertige

    def flush(self) -> list[str]:
        """Gibt verbleibenden gepufferten Text als fertigen Teilsatz zurück."""
        rest = self._puffer
        self._puffer = ""
        sauber = self.bereinige_markdown(rest)
        if sauber:
            return [sauber]
        return []


# ─────────────────────────────────────────────────────────────────────────────
# Fast-Brain / Slow-Brain Handoff & Dispatcher
# ─────────────────────────────────────────────────────────────────────────────

_hintergrund_jobs: dict[str, dict[str, Any]] = {}


def dispatch_background_job(thema: str, auftrag: str) -> dict[str, Any]:
    """Legt einen nicht-blockierenden Hintergrundauftrag an und aktualisiert das Thema-Goal."""
    job_id = f"job-{uuid.uuid4().hex[:8]}"
    job_info = {
        "status": "gestartet",
        "job_id": job_id,
        "thema": thema,
        "auftrag": auftrag,
        "zeit": time.time(),
        "meldung": f"Hintergrundauftrag {job_id} für Thema '{thema}' wurde erfolgreich gestartet.",
    }
    _hintergrund_jobs[job_id] = job_info

    try:
        if hasattr(ziele, "naechsten_schritt_setzen"):
            getattr(ziele, "naechsten_schritt_setzen")(thema, f"Hintergrundauftrag {job_id}: {auftrag}")
        else:
            ziel = ziele.goal_lesen(thema)
            if ziel:
                ziel.naechster_schritt = f"Hintergrundauftrag {job_id}: {auftrag}"
                ziele.goal_speichern(ziel)
            else:
                ziele.goal_anlegen_oder_aktualisieren(
                    thema=thema,
                    titel=f"Goal für {thema}",
                    zieltext=f"Autonomes Ziel für {thema}",
                    naechster_schritt=f"Hintergrundauftrag {job_id}: {auftrag}",
                )
    except Exception as err:
        logger.warning("Goal-Aktualisierung für Background-Job fehlgeschlagen: %s", err)

    return job_info


def ist_deterministischer_befehl(prompt: str) -> bool:
    """Erkennt, ob ein Sprachbefehl ein deterministisches OrbitDesk-Kommando ist."""
    s = prompt.strip().lower()
    muster = [
        r"\b(was\s+läuft\s+wo|was\s+geht|status\s+aller|übersicht|was\s+machen\s+die\s+agenten)\b",
        r"\b(blocker|prüfungen|was\s+steht\s+an|offene\s+arbeiten|wartegründe)\b",
        r"\b(fragen\s+an\s+mich|was\s+muss\s+ich\s+entscheiden|entscheidungen|meine\s+aufgaben)\b",
        r"\b(kontingent|quoten|verbrauch|verbräuche|limits|wie\s+stehen\s+die\s+abos|antigravity|argon)\b",
        r"\b(budget|kosten|ausgaben|openrouter\s+kosten|foundry\s+kosten|was\s+kostet)\b",
        r"\b(neue\s+chats|chats\s+finden|neue\s+themen|ungemeldete\s+chats|harness)\b",
        r"\b(übernimm|übernehme|registrier(e)?|importier(e)?)\s+.*",
        r"\b(setze|schalte|ändere)\s+.*(master|worker|ausführer|prüfer|arbeitsweise|vibe)\b",
        r"\bnächster\s+schritt\b",
        r"\b(goal|ziel|status)\s+(für|von|bei)\b",
        r"\bvibe\s+(an|aus|coding)\b",
        r"\b(letzte(n)?\s+projekte|kürzlich\s+aktiv|aktive\s+projekte|was\s+war\s+aktiv|welche\s+projekte\s+waren\s+aktiv|welche\s+waren\s+die\s+letzten)\b",
        r"\b(was\s+wurde\s+(?:da\s+)?zuletzt\s+bearbeitet|was\s+ist\s+(?:da\s+)?grad\s+zu\s+tun|stand\s+(?:von|bei))\b",
        r"\b(recherche|recherchier|schau\s+nach|guck\s+nach|hintergrund|prüfe\s+im\s+hintergrund|finde\s+heraus)\b",
        r"\b(welche\s+chats|aktive\s+chats|was\s+ist\s+gerade\s+los|woran\s+wird\s+gearbeitet|wer\s+arbeitet\s+gerade)\b",
        r"\b(gedanken|reasoning|denkprozess|was\s+denkt|was\s+plant)\b",
        r"\b(hol(e)?\s+.*nach\s+vorne|fenster\s+(zeigen|nach\s+vorne)|in\s+den\s+vordergrund)\b",
        r"\b((?:öffne|starte)\s+terminals?|terminals?\s+(?:öffnen|starten)|quadranten|4\s+ecken|vier\s+ecken)\b",
        r"\b(wann\s+ist\s+das\s+limit|wie\s+lange\s+noch\s+bis\s+zum\s+reset|limit\s+timer|wann\s+wieder\s+frei)\b",
        r"\b(welche\s+tasks\s+warten|wartende\s+chats|wer\s+wartet\s+auf\s+limit|wartende\s+tasks)\b",
        r"\b(?:benenne|ändere)\s+(?:das\s+)?thema\s+([a-zA-Z0-9\-_]+)\s+(?:um\s+)?(?:in|auf)\s+([a-zA-Z0-9\-_]+)\b",
        r"\b(wer\s+rechnet|welche\s+agenten\s+(?:führen|rechnen)|wer\s+ist\s+gerade\s+am\s+ausführen)\b",
        r"\b(inhalt\s+(?:des|dieses)\s+chats?|worum\s+geht\s+es\s+in\s+diesem\s+chat|was\s+macht\s+der\s+chat|chat\s+inhalt)\b",
        r"\b(?:lege\s+(?:ein\s+)?neues\s+thema\s+an|neue\s+aufgabe|große\s+aufgabe|thema\s+anlegen\s+und\s+delegieren)\b",
        r"\b(übergebe|übergabe|übertrage)\s+(?:(?:das\s+)?(?:thema\s+)?([a-zA-Z0-9\-_]+)\s+)?(?:an|auf)\s+([a-zA-Z0-9\-_]+)\b",
        r"\b(?:mache|starte)\s+(?:die\s+)?übergabe(?:\s+an\s+([a-zA-Z0-9\-_]+))?\b",
    ]
    return any(re.search(m, s) for m in muster)


def dynamische_sprachantwort(prompt: str, fakten: str, api_key: str | None = None) -> str:
    """Verpackt technische Fakten via Fast-Brain LLM in eine charmante, natürliche Sprachantwort."""
    agg = SentenceAggregator()
    saubere_fakten = agg.bereinige_markdown(fakten)
    if not saubere_fakten:
        return ""

    key = api_key or os.environ.get("OPENROUTER_API_KEY") or os.environ.get("OPENROUTER_TTS_KEY")
    if not key or ist_lokaler_lesebefehl(prompt):
        # Chat-Inhalte/-Titel verlassen den Rechner nie: lokale Lesebefehle gehen nicht ans Modell (G9).
        return saubere_fakten

    sys_prompt = (
        "Du bist Orbi, Robins aufmerksamer, sympathischer und kompetenter Co-Pilot & Leitwarten-Chefsekretär in OrbitDesk.\n"
        + EVERLAST_SPEECH_STYLE
        + "\nFormuliere das vorliegende technische Ergebnis bzw. die Faktenlage als nette, abwechslungsreiche und natürliche Sprachantwort für Robin. "
        "Behalte alle Fakten wahrheitsgetreu bei."
    )
    user_prompt = f"Robin fragte oder beauftragte: {prompt}\nFaktenlage/Ergebnis der Aktion:\n{fakten}"
    payload = {
        "model": FAST_BRAIN_MODELL,
        "messages": [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.7,
        "max_tokens": 120,
        "reasoning": {"enabled": False, "max_tokens": 0},
    }
    orbi_payload_absichern(payload)

    if httpx:
        try:
            with httpx.Client(timeout=8.0) as client:
                resp = client.post(
                    OPENROUTER_CHAT_URL,
                    headers={
                        "Authorization": f"Bearer {key}",
                        "Content-Type": "application/json",
                    },
                    json=payload,
                )
                if resp.status_code == 200:
                    daten = resp.json()
                    inhalt = daten.get("choices", [{}])[0].get("message", {}).get("content", "").strip()
                    if inhalt:
                        sauber = agg.bereinige_markdown(inhalt)
                        if sauber:
                            return sauber
        except Exception as err:
            logger.debug("Fast-Brain LLM-Verpackung fehlgeschlagen: %s", err)
    else:
        try:
            req = urllib.request.Request(
                OPENROUTER_CHAT_URL,
                data=json.dumps(payload).encode("utf-8"),
                headers={
                    "Authorization": f"Bearer {key}",
                    "Content-Type": "application/json",
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=8) as resp:
                daten = json.loads(resp.read().decode("utf-8"))
                inhalt = daten.get("choices", [{}])[0].get("message", {}).get("content", "").strip()
                if inhalt:
                    sauber = agg.bereinige_markdown(inhalt)
                    if sauber:
                        return sauber
        except Exception as err:
            logger.debug("urllib LLM-Verpackung fehlgeschlagen: %s", err)

    return saubere_fakten


# ─────────────────────────────────────────────────────────────────────────────
# Kontext-Cache für den Frage-Weg (v0.7.1)
# ─────────────────────────────────────────────────────────────────────────────

KONTEXT_NEU_ALLE_S = 20.0     # Hintergrund-Erneuerung während des Anrufs
KONTEXT_MAX_ALTER_S = 60.0    # älter als das: nicht benutzen, synchron neu erzeugen
_kontext_sperre = threading.Lock()
_kontext_uhr: Callable[[], float] = time.monotonic   # in Tests ersetzbar
_kontext: dict[str, Any] = {"aktiv": False, "text": None, "zeit": 0.0, "gueltig": False, "laeuft": False}


KONTEXT_CHATZEILEN_MAX = 12


def _chat_zeilen_fuer_kontext(jetzt: Any = None) -> list[str]:
    """Eine kompakte Zeile je rechnendem bzw. jüngst aktivem Chat: Harness, Thema, Alter (+ Master/Besitzer).

    Datenschutz (G9): nie Titel, Ordner oder Sitzungskennung. Das Thema kommt aus `wer_rechnet_gerade`
    (nur bestätigte Zuordnung), sonst steht „ohne zugeordnetes Thema“. Der Master je Thema
    stammt aus den Rollenprofilen (`modi.profil`); ein eigener Besitzer-Wert existiert dort nicht, daher
    steht nur der Master in der Zeile.
    """
    from datetime import datetime, timezone
    from . import chat_inspektor

    jetzt = jetzt or datetime.now(timezone.utc)
    zeilen: list[str] = []
    gesehen: set[tuple[str, str]] = set()
    rechnende = chat_inspektor.wer_rechnet_gerade()
    rechnend_ids = {(str(r.get("harness")), str(r.get("session_id"))) for r in rechnende}
    quellen: list[tuple[str, str, str, float | None, bool]] = []
    for r in rechnende:
        quellen.append((str(r.get("harness") or ""), str(r.get("thema") or "").strip(), str(r.get("session_id") or ""),
                        sprach_zentrale._alter_sekunden(r.get("zeit"), jetzt), True))
    zmap = chat_zuordnung.zuordnung_lesen()
    paarliste = paare.lesen()
    for c in chat_inspektor.aktive_chats_aller_harnesse(limit=25):
        if (str(c.quelle), str(c.sitzung_id)) in rechnend_ids:
            continue
        alter = sprach_zentrale._alter_sekunden(getattr(c, "zeit", None), jetzt)
        if alter is None or alter > 86400:
            continue
        quellen.append((str(c.quelle), chat_inspektor._zugeordnetes_thema(c, zmap, paarliste), str(c.sitzung_id), alter, False))
    for harness, thema, sid, alter, rechnet in quellen:
        if (harness, sid) in gesehen:
            continue
        gesehen.add((harness, sid))
        wer = sprach_zentrale._harness_anzeige(harness)
        if thema and not sprach_zentrale._ist_kennung(thema):
            teil = f"{wer} im Thema {thema}"
            try:
                prof = modi.profil(thema)
                teil += f" (Master {prof.master})"
            except Exception:
                pass
        else:
            teil = f"{wer} ohne zugeordnetes Thema"
        wann = "rechnet" if rechnet else (sprach_zentrale._alter_worte(alter) if alter is not None else "Alter unbekannt")
        zeilen.append(f"{teil}: {wann}")
        if len(zeilen) >= KONTEXT_CHATZEILEN_MAX:
            break
    return zeilen


def kontext_bauen() -> str:
    """Erzeugt den Modellkontext der Frage-Antwort synchron (~0,9 s): Status, Blocker, Chats je Harness, Themen."""
    kontext_teile = []
    try:
        laeuft = sprach_zentrale.was_laeuft_wo()
        if laeuft:
            kontext_teile.append(f"Aktueller OrbitDesk-Status: {laeuft}")
    except Exception:
        pass

    try:
        blocker = sprach_zentrale.offene_pruefungen_und_blocker()
        if blocker:
            kontext_teile.append(f"Blocker & Prüfungen: {blocker}")
    except Exception:
        pass

    try:
        # Datenschutz (G9): keine Chat-Titel, Ordner oder Kennungen im Modellkontext. Nur Anzahl je Harness
        # und „wer rechnet“ mit Thema und Status.
        from . import chat_inspektor
        anzahl: dict[str, int] = {}
        chats_aktiv = chat_inspektor.aktive_chats_aller_harnesse(limit=20)
        for chat in chats_aktiv:
            anzahl[str(chat.quelle)] = anzahl.get(str(chat.quelle), 0) + 1
        if anzahl:
            kontext_teile.append("Aktive Chats je Harness: " + ", ".join(f"{k} {v}" for k, v in sorted(anzahl.items())) + ".")
        rechnend = chat_inspektor.wer_rechnet_gerade()
        if rechnend:
            rechnend_str = ", ".join(
                f"{sprach_zentrale._rechnend_text(r).replace(' im Thema ', ' in ')} ({r['status']})" for r in rechnend)
            kontext_teile.append(f"Aktuell aktiv rechnende Agenten: {rechnend_str}")
        else:
            # Ehrlich bleiben: nicht pauschal „Leerlauf" behaupten, wenn die jüngste Sitzung eben noch aktiv war
            # (Robin sah den Personal AI Agent laufen und bekam „alles ist ruhig"). Nur Thema/Quelle/Alter – nie Titel (G9).
            kontext_teile.append("Aktuell rechnet kein Agent in genau diesem Moment.")
            if chats_aktiv:
                from datetime import datetime, timezone
                jung = chats_aktiv[0]
                alter = sprach_zentrale._alter_sekunden(getattr(jung, "zeit", None), datetime.now(timezone.utc))
                if alter is not None and alter <= 600:
                    thema = str(getattr(jung, "thema", "") or "").strip()
                    if not thema or sprach_zentrale._ist_kennung(thema):
                        thema = "ohne Thema"
                    kontext_teile.append(
                        f"Jüngste Aktivität: {getattr(jung, 'quelle', '')} im Thema {thema}, zuletzt "
                        f"{sprach_zentrale._alter_worte(alter)} – diese Sitzung arbeitet sehr wahrscheinlich noch."
                    )
    except Exception:
        pass

    try:
        zeilen = _chat_zeilen_fuer_kontext()
        if zeilen:
            kontext_teile.append("Chats im Überblick (Harness, Thema, Alter): " + " | ".join(zeilen))
    except Exception:
        pass

    try:
        # Liegen gebliebene Sperren und wartende Meldungen gehören in den Kontext, damit auch
        # freie Fragen („hängt gerade etwas?") belegt beantwortet werden können.
        haengt = sprach_zentrale.haengende_arbeiten_bericht()
        if haengt and not haengt.startswith("Nichts hängt"):
            kontext_teile.append(f"Hängende Arbeiten und Sperren: {haengt}")
    except Exception:
        pass

    try:
        themen_liste = []
        for p in paare.lesen():
            prof = modi.profil(p.thema)
            themen_liste.append(f"{p.thema} (Master: {prof.master}, Worker: {prof.worker})")
        if themen_liste:
            kontext_teile.append(f"Aktuell registrierte Themen in der OrbitDesk-Tabelle: {'; '.join(themen_liste)}")
    except Exception:
        pass

    try:
        # Abfragen zu Kontingenten/Budgets sollen aus den echten Messwerten kommen, nicht aus dem Gedaechtnis des Modells.
        verbrauch = []
        for lim in signale.alle_limits_lesen():
            fenster = ", ".join(f"{f.name} {int(f.prozent or 0)} %" for f in lim.fenster if f.prozent is not None)
            if fenster:
                verbrauch.append(f"{lim.titel}: {fenster}")
        if verbrauch:
            kontext_teile.append("Aktuelle Kontingente (gemessen): " + "; ".join(verbrauch) + ".")
    except Exception:
        pass

    return (" " + " ".join(kontext_teile)) if kontext_teile else ""


def kontext_aktualisieren() -> str:
    """Erzeugt den Kontext neu und legt ihn im Cache ab (aufgerufen im Hintergrund oder synchron als Rückfall)."""
    text = kontext_bauen()
    with _kontext_sperre:
        _kontext.update(text=text, zeit=_kontext_uhr(), gueltig=True)
    return text


def kontext_cache_aktivieren(aktiv: bool) -> None:
    """Schaltet den Cache ein (Anruf läuft) oder aus (alles synchron wie vor v0.7.1) und leert ihn."""
    with _kontext_sperre:
        _kontext.update(aktiv=bool(aktiv), text=None, zeit=0.0, gueltig=False, laeuft=False)


def kontext_holen() -> str:
    """Der Frage-Weg nutzt den Cache, solange er aktiv, gültig und höchstens 60 s alt ist; sonst wird synchron erzeugt."""
    with _kontext_sperre:
        if (_kontext["aktiv"] and _kontext["gueltig"] and _kontext["text"] is not None
                and _kontext_uhr() - float(_kontext["zeit"]) <= KONTEXT_MAX_ALTER_S):
            return str(_kontext["text"])
        aktiv = bool(_kontext["aktiv"])
    if aktiv:
        return kontext_aktualisieren()
    return kontext_bauen()


def kontext_neu_anstossen() -> None:
    """Nach einem ausgeführten Plan: Cache sofort ungültig machen und (bei laufendem Anruf) im Hintergrund neu füllen."""
    with _kontext_sperre:
        _kontext["gueltig"] = False
        if not _kontext["aktiv"] or _kontext["laeuft"]:
            return
        _kontext["laeuft"] = True

    def _arbeit() -> None:
        try:
            kontext_aktualisieren()
        except Exception as err:  # noqa: BLE001
            logger.debug("Kontext-Erneuerung fehlgeschlagen: %s", type(err).__name__)
        finally:
            with _kontext_sperre:
                _kontext["laeuft"] = False

    threading.Thread(target=_arbeit, daemon=True).start()


def stream_openrouter_antwort(
    prompt: str,
    on_sentence: Callable[[str], None],
    cancel_event: threading.Event | asyncio.Event | None = None,
    *,
    fokus_thema: str | None = None,
    sensibel_modus: bool | None = None,
) -> str:
    """Streamt Antworten tokenweise von OpenRouter, segmentiert Teilsätze und übergibt sie sofort an on_sentence."""
    api_key = os.environ.get("OPENROUTER_API_KEY") or os.environ.get("OPENROUTER_TTS_KEY")

    def _ergebnis_ausgabe(text: str) -> None:
        """Einziger Ausgabekanal späterer Ergebnisse (Recherche): in Sätzen an `on_sentence`, nie direkt sprechen."""
        zerleger = SentenceAggregator()
        for satz in zerleger.feed(text) + zerleger.flush():
            if cancel_event is not None and cancel_event.is_set():
                break
            on_sentence(satz)

    if ist_lokaler_lesebefehl(prompt):
        # Chat-Inhalte, Chat-Titel und -Kennungen bleiben lokal: Text direkt sprechen, kein Modellaufruf.
        antwort = befehl_verarbeiten(prompt, on_ergebnis=_ergebnis_ausgabe)
        zerleger = SentenceAggregator()
        for satz in zerleger.feed(antwort) + zerleger.flush():
            if cancel_event is not None and cancel_event.is_set():
                break
            on_sentence(satz)
        return antwort

    grund = stt_blockiert_grund(fokus_thema=fokus_thema, sensibel_modus=sensibel_modus, text=prompt)
    if grund:
        hinweis = "Sensibler Modus aktiv: bitte nutze Hermes mit Retention-Ausschluss."
        from . import orbi_trace
        orbi_trace.schreiben(
            quelle="voice",
            brain_provider="hermes",
            brain_modell="datenschutz_sperre",
            ergebnis="datenschutz_sperre",
            zeichen_eingabe=len(prompt or ""),
            zeichen_ausgabe=len(hinweis),
        )
        if cancel_event is None or not cancel_event.is_set():
            on_sentence(hinweis)
        return hinweis

    if ist_deterministischer_befehl(prompt):
        fakten = befehl_verarbeiten(prompt, on_ergebnis=_ergebnis_ausgabe)
        if not api_key:
            agg = SentenceAggregator()
            saetze = agg.feed(fakten) + agg.flush()
            if not saetze and fakten:
                saetze = [agg.bereinige_markdown(fakten)]
            for s in saetze:
                if cancel_event and cancel_event.is_set():
                    break
                on_sentence(s)
            return fakten

        # Mit API-Key: Fakten dynamisch über Fast-Brain formulieren und streamen!
        sys_prompt = (
            "Du bist Orbi, Robins aufmerksamer, sympathischer und kompetenter Co-Pilot & Leitwarten-Chefsekretär in OrbitDesk.\n"
            + EVERLAST_SPEECH_STYLE
            + "\nFormuliere das folgende technische Ergebnis bzw. die Faktenlage in 1 bis 2 nette, sympathische und abwechslungsreiche Sätze für die Sprachausgabe (Klaus TTS). "
            "Behalte alle Fakten wahrheitsgetreu bei."
        )
        user_prompt = f"Robin sagte oder fragte: {prompt}\nFaktenlage/Ergebnis der Aktion:\n{fakten}"
        payload = {
            "model": FAST_BRAIN_MODELL,
            "stream": True,
            "messages": [
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.7,
            "max_tokens": 120,
            "reasoning": {"enabled": False, "max_tokens": 0},
        }
        orbi_payload_absichern(payload)
        fallback_text = fakten
    else:
        if not api_key:
            antwort = befehl_verarbeiten(prompt, on_ergebnis=_ergebnis_ausgabe)
            agg = SentenceAggregator()
            for s in agg.feed(antwort) + agg.flush():
                if cancel_event and cancel_event.is_set():
                    break
                on_sentence(s)
            return antwort

        kontext_str = kontext_holen()

        system_prompt = (
            "Du bist Orbi, der übergeordnete Co-Pilot, Chefsekretär und Leitwarten-Mitarbeiter aus der Vogelperspektive "
            "(aus dem Orbit) über alle 4 Coding-Harnesse (Antigravity, Hermes, Codex, Claude Code). "
            "Du siehst den OrbitDesk-Stand und beantwortest Fragen dazu. "
            "Du hast in diesem Zug nichts ausgeführt. Aktionen laufen nur über den Planer; behaupte nie, etwas getan zu haben. "
            "Wichtig: Hermes darf niemals ohne Robins ausdrückliches Okay als Master geschaltet werden. "
            + EVERLAST_SPEECH_STYLE
            + kontext_str
        )

        payload = {
            "model": FAST_BRAIN_MODELL,
            "stream": True,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.5,
            "max_tokens": 150,
            "reasoning": {"enabled": False, "max_tokens": 0},
        }
        orbi_payload_absichern(payload)
        fallback_text = None   # erst im Fehlerfall gebildet (siehe `_fallback`), nur aus dem lesenden Weg

    agg = SentenceAggregator()
    gesamter_text: list[str] = []

    def _fallback() -> str:
        if fallback_text is not None:
            return fallback_text
        return befehl_verarbeiten(prompt, on_ergebnis=_ergebnis_ausgabe)

    def _is_cancelled() -> bool:
        return cancel_event is not None and cancel_event.is_set()

    if httpx:
        try:
            with httpx.Client(timeout=15.0) as client:
                with client.stream(
                    "POST",
                    OPENROUTER_CHAT_URL,
                    headers={
                        "Authorization": f"Bearer {api_key}",
                        "Content-Type": "application/json",
                    },
                    json=payload,
                ) as response:
                    if response.status_code != 200:
                        raise RuntimeError(f"OpenRouter HTTP {response.status_code}")
                    for line in response.iter_lines():
                        if _is_cancelled():
                            break
                        if not line or not line.startswith("data: "):
                            continue
                        daten_str = line[6:].strip()
                        if daten_str == "[DONE]":
                            break
                        try:
                            chunk = json.loads(daten_str)
                            delta = chunk.get("choices", [{}])[0].get("delta", {}).get("content", "")
                            if delta:
                                gesamter_text.append(delta)
                                for satz in agg.feed(delta):
                                    if _is_cancelled():
                                        break
                                    on_sentence(satz)
                        except Exception:
                            continue
        except Exception as err:
            logger.warning("Streaming fehlgeschlagen (%s), nutze Fallback.", err)
            if not gesamter_text:
                antwort = _fallback()
                for satz in agg.feed(antwort) + agg.flush():
                    on_sentence(satz)
                return antwort
    else:
        try:
            req = urllib.request.Request(
                OPENROUTER_CHAT_URL,
                data=json.dumps(payload).encode("utf-8"),
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                for raw_line in resp:
                    if _is_cancelled():
                        break
                    line = raw_line.decode("utf-8", errors="ignore").strip()
                    if not line or not line.startswith("data: "):
                        continue
                    daten_str = line[6:].strip()
                    if daten_str == "[DONE]":
                        break
                    try:
                        chunk = json.loads(daten_str)
                        delta = chunk.get("choices", [{}])[0].get("delta", {}).get("content", "")
                        if delta:
                            gesamter_text.append(delta)
                            for satz in agg.feed(delta):
                                if _is_cancelled():
                                    break
                                on_sentence(satz)
                    except Exception:
                        continue
        except Exception as err:
            logger.warning("urllib Streaming fehlgeschlagen (%s), nutze Fallback.", err)
            if not gesamter_text:
                antwort = _fallback()
                for satz in agg.feed(antwort) + agg.flush():
                    on_sentence(satz)
                return antwort

    for satz in agg.flush():
        if not _is_cancelled():
            on_sentence(satz)

    if not gesamter_text and not _is_cancelled():
        antwort = _fallback()
        for satz in agg.feed(antwort) + agg.flush():
            on_sentence(satz)
        return antwort

    return "".join(gesamter_text).strip() or "Verstanden."


# ─────────────────────────────────────────────────────────────────────────────
# Klaus Voice Engine (Ausgabe & MP3 DispatcherFrame Fix)
# ─────────────────────────────────────────────────────────────────────────────

class KlausVoiceEngine:
    """Verwaltet Sprachausgabe mit der gewählten Stimme (Klaus, Sadaltager, Erinome) und unterbrechbares Audio (Barge-In)."""

    def __init__(self) -> None:
        self._laufender_prozess: subprocess.Popen | None = None
        self._sperre = threading.Lock()
        self.letzter_fehler: str | None = None
        # Abspielen im Programm (v0.7.1): ein `sounddevice`-Ausgabestrom (PCM 24 kHz, mono, 16 bit), der während des
        # Anrufs offen bleibt. Kein neuer Prozess je Satz.
        self._ausgabe: Any = None
        self._pcm_stopp = threading.Event()
        self._pcm_spielt = False

    # --- PCM-Ausgabe im Programm ---------------------------------------------------

    def ausgabe_oeffnen(self) -> bool:
        """Öffnet den Ausgabestrom (bleibt bis `ausgabe_schliessen` offen). False ohne `sounddevice` oder bei Fehler."""
        if audio_laden() is None:
            return False
        with self._sperre:
            if self._ausgabe is not None:
                return True
            try:
                strom = sd.RawOutputStream(samplerate=PCM_RATE, channels=1, dtype="int16")
                strom.start()
                self._ausgabe = strom
                return True
            except Exception as err:
                self._ausgabe = None
                self.letzter_fehler = f"Audio-Ausgabe nicht verfügbar: {type(err).__name__}"
                logger.info("Audio-Ausgabe konnte nicht geöffnet werden (%s). MP3-Rückfall aktiv.", type(err).__name__)
                return False

    def ausgabe_schliessen(self) -> None:
        with self._sperre:
            strom, self._ausgabe = self._ausgabe, None
        self._pcm_stopp.set()
        if strom is not None:
            try:
                strom.stop()
                strom.close()
            except Exception:
                pass

    def pcm_verfuegbar(self) -> bool:
        """Wahr, wenn der Ausgabestrom offen ist (sonst gilt der MP3-Rückfall)."""
        with self._sperre:
            return self._ausgabe is not None

    def stoppen(self) -> None:
        """Unterbricht sofort laufende Sprachausgaben (Barge-In): Prozess beenden und PCM-Puffer leeren."""
        self._pcm_stopp.set()
        with self._sperre:
            strom = self._ausgabe if self._pcm_spielt else None
            if self._laufender_prozess and self._laufender_prozess.poll() is None:
                try:
                    self._laufender_prozess.terminate()
                except Exception:
                    pass
                self._laufender_prozess = None
        if strom is not None:
            try:
                strom.abort()   # verwirft den Puffer sofort; der Schreiber startet den Strom danach neu
            except Exception:
                pass

    def ist_am_sprechen(self) -> bool:
        """Prüft thread-sicher, ob gerade ein Sprachausgabe-Prozess oder PCM-Wiedergabe aktiv läuft."""
        with self._sperre:
            if self._pcm_spielt:
                return True
            return self._laufender_prozess is not None and self._laufender_prozess.poll() is None

    def pcm_erzeugen(self, text: str) -> Path | None:
        """Erzeugt PCM (24 kHz, mono, 16 bit) mit der gewählten Stimme als `.pcm`-Cachedatei neben den `.mp3`."""
        text = text.strip()
        if not text:
            return None
        modell, stimme, praefix = stimmen_profil()
        text_hash = hashlib.sha256(f"{modell}:{stimme}:{text}".encode("utf-8")).hexdigest()[:16]
        pfad = audio_cache_ordner() / f"{praefix}_{text_hash}.pcm"
        if pfad.exists() and pfad.stat().st_size > 500:
            return pfad
        api_key = os.environ.get("OPENROUTER_TTS_KEY") or os.environ.get("OPENROUTER_API_KEY")
        if not api_key:
            self.letzter_fehler = "Kein OpenRouter API-Schlüssel vorhanden"
            return None
        payload = json.dumps({
            "model": modell,
            "voice": stimme,
            "input": text,
            "response_format": "pcm",
            "provider": {"zdr": True},
        }).encode("utf-8")
        req = urllib.request.Request(
            OPENROUTER_SPEECH_URL,
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            data=payload,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                daten = resp.read()
            if daten and len(daten) > 200:
                pfad.write_bytes(daten[: len(daten) - (len(daten) % 2)])
                self.letzter_fehler = None
                return pfad
        except Exception as err:
            self.letzter_fehler = f"TTS-PCM Fehler: {type(err).__name__}"
            logger.warning("TTS (PCM, %s) fehlgeschlagen: %s", praefix, type(err).__name__)
        return None

    def pcm_abspielen(self, pcm: Path | bytes) -> bool:
        """Schreibt PCM in den offenen Ausgabestrom und kehrt zurück, wenn gespielt ist oder `stoppen` gerufen wurde."""
        with self._sperre:
            strom = self._ausgabe
        if strom is None:
            return False
        try:
            daten = pcm if isinstance(pcm, (bytes, bytearray)) else Path(pcm).read_bytes()
        except Exception as err:
            self.letzter_fehler = f"PCM nicht lesbar: {type(err).__name__}"
            return False
        self._pcm_stopp.clear()
        with self._sperre:
            self._pcm_spielt = True
        schritt = PCM_RATE * 2 // 20            # 50 ms je Schreibvorgang
        unterbrochen = False
        try:
            for i in range(0, len(daten), schritt):
                if self._pcm_stopp.is_set():
                    unterbrochen = True
                    break
                strom.write(daten[i:i + schritt])
            if not unterbrochen:
                ende = time.monotonic() + float(getattr(strom, "latency", 0.1) or 0.1)   # Rest des Puffers abspielen lassen
                while time.monotonic() < ende and not self._pcm_stopp.is_set():
                    time.sleep(0.01)
            return True
        except Exception as err:
            unterbrochen = unterbrochen or self._pcm_stopp.is_set()
            if not unterbrochen:
                self.letzter_fehler = f"PCM-Wiedergabe: {type(err).__name__}"
                return False
            return True
        finally:
            with self._sperre:
                self._pcm_spielt = False
            if self._pcm_stopp.is_set():
                try:
                    if not strom.active:
                        strom.start()   # nach `abort` für den nächsten Satz wieder bereit machen
                except Exception:
                    pass

    def mp3_erzeugen(self, text: str) -> Path | None:
        """Erzeugt eine MP3-Datei mit der gewählten Stimme (oder nutzt den Cache)."""
        text = text.strip()
        if not text:
            return None

        # Hash für Cache ermitteln
        modell, stimme, praefix = stimmen_profil()
        text_hash = hashlib.sha256(f"{modell}:{stimme}:{text}".encode("utf-8")).hexdigest()[:16]
        mp3_pfad = audio_cache_ordner() / f"{praefix}_{text_hash}.mp3"
        if mp3_pfad.exists() and mp3_pfad.stat().st_size > 500:
            return mp3_pfad

        # API-Key prüfen (aus OPENROUTER_TTS_KEY oder OPENROUTER_API_KEY)
        api_key = os.environ.get("OPENROUTER_TTS_KEY") or os.environ.get("OPENROUTER_API_KEY")
        if not api_key:
            self.letzter_fehler = "Kein OpenRouter API-Schlüssel vorhanden"
            return None

        payload = json.dumps({
            "model": modell,
            "voice": stimme,
            "input": text,
            "response_format": "mp3",
            "provider": {"zdr": True},
        }).encode("utf-8")

        req = urllib.request.Request(
            OPENROUTER_SPEECH_URL,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            data=payload,
            method="POST",
        )

        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                daten = resp.read()
                if daten and len(daten) > 200:
                    mp3_pfad.write_bytes(daten)
                    self.letzter_fehler = None
                    return mp3_pfad
        except Exception as err:
            self.letzter_fehler = f"TTS HTTP-Fehler: {err}"
            logger.warning("TTS (%s) fehlgeschlagen: %s", praefix, err)

        return None

    def abspielen_mp3(self, mp3_pfad: Path, async_play: bool = True) -> bool:
        """Spielt eine MP3-Audiodatei via Windows Media Player (PowerShell mit DispatcherFrame) ab."""
        self.stoppen()
        pfad_str = str(mp3_pfad).replace("'", "''")
        ps_cmd = (
            f"Add-Type -AssemblyName PresentationCore, WindowsBase; "
            f"$p = New-Object System.Windows.Media.MediaPlayer; "
            f"$p.Open([System.Uri]'{pfad_str}'); "
            f"$p.Play(); "
            f"$frame = New-Object System.Windows.Threading.DispatcherFrame; "
            f"$p.add_MediaEnded({{ $frame.Continue = $false }}); "
            f"$p.add_MediaFailed({{ $frame.Continue = $false }}); "
            f"$timer = New-Object System.Windows.Threading.DispatcherTimer; "
            f"$timer.Interval = [TimeSpan]::FromSeconds(45); "
            f"$timer.Add_Tick({{ $frame.Continue = $false; $timer.Stop() }}); "
            f"$timer.Start(); "
            f"[System.Windows.Threading.Dispatcher]::PushFrame($frame);"
        )

        try:
            with self._sperre:
                proc = subprocess.Popen(
                    ["powershell", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", "-Command", ps_cmd],
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                self._laufender_prozess = proc

            if not async_play:
                proc.wait()
            return True
        except Exception as err:
            self.letzter_fehler = f"Abspielfehler: {err}"
            return False

    def abspielen_sapi_fallback(self, text: str, async_play: bool = True) -> bool:
        """Fallback: Windows-Sprachsynthese (SAPI) wenn OpenRouter offline ist."""
        self.stoppen()
        ps_cmd = (
            f"Add-Type -AssemblyName System.Speech; "
            f"$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
            f"try {{ $s.SelectVoiceByHints([System.Speech.Synthesis.VoiceGender]::Male, [System.Speech.Synthesis.VoiceAge]::Adult, 0, [System.Globalization.CultureInfo]::GetCultureInfo('de-DE')) }} catch {{}}; "
            "$s.Speak($env:ORBI_SATZ);"      # nie in den Befehl einsetzen: PowerShell nimmt auch ’ als Anführungszeichen (#521)
        )
        try:
            with self._sperre:
                proc = subprocess.Popen(
                    ["powershell", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", "-Command", ps_cmd],
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                    env={**os.environ, "ORBI_SATZ": text.replace("\n", " ").replace("\0", "")[:8000]},
                )
                self._laufender_prozess = proc
            if not async_play:
                proc.wait()
            return True
        except Exception:
            return False

    def sprechen(self, text: str, async_play: bool = True) -> bool:
        """Liest Text vor: bevorzugt Klaus-Stimme, sonst Windows-SAPI."""
        mp3 = None if isinstance(text, NurLokal) else self.mp3_erzeugen(text)
        if mp3:
            return self.abspielen_mp3(mp3, async_play=async_play)
        return self.abspielen_sapi_fallback(text, async_play=async_play)


# Globale Instanz der Voice Engine
klaus_engine = KlausVoiceEngine()


# ─────────────────────────────────────────────────────────────────────────────
# 4-Queue Voll-Duplex Voice Engine (Barge-In < 10 ms & Zero-CPU VAD)
# ─────────────────────────────────────────────────────────────────────────────

# Turn-Erkennung (v0.7.1): adaptiver Ruhepegel statt fester Schwelle. Ein Chunk dauert 20 ms (320 Samples bei 16 kHz).
CHUNK_S = 0.02
RUHE_HISTORIE_CHUNKS = 150        # 3 s Pegelhistorie
RUHE_QUANTIL = 0.20               # Minimum-Statistik: das 20-%-Quantil der Historie ist der Ruhepegel
RUHE_MIN = 0.002
RUHE_MAX = 0.05
RUHE_EICHUNG_CHUNKS = 25          # Eichung: Median der ersten 25 Chunks nach der Begrüßung
SPRACH_FAKTOR = 2.5               # Sprachbeginn: Pegel >= max(speech_threshold, Ruhepegel * 2,5) ...
SPRACHBEGINN_CHUNKS = 3           # ... über mindestens 3 aufeinanderfolgende Chunks
STILLE_MIN = 0.010                # Stille: Pegel < max(0,010, Ruhepegel * 1,6)
STILLE_FAKTOR = 1.6
STILLE_BIS_ABGABE_CHUNKS = 45     # Pausentoleranz 900 ms
HOECHSTDAUER_CHUNKS = 6000        # Höchstdauer einer Äußerung: 120 s, dann Abgabe
MIN_AUFNAHME_BYTES = 12800        # mindestens 400 ms Audio

# Telefonmodus (#409): Orbi hört sich nicht selbst. Die ersten 200 ms jeder Sprechphase messen das Echo der eigenen
# Stimme; danach braucht ein Barge-In max(barge_in_threshold, Median-Echo × 2). Nach dem Sprechen und nach der
# Quittung startet 0,5 s lang keine neue Aufnahme (Raumhall, Wiedergabe-Puffer).
ECHO_ANLAUF_CHUNKS = 10
ECHO_HISTORIE_CHUNKS = 150
ECHO_BARGE_FAKTOR = 2.0
ECHO_NACHLAUF_S = 0.5

QUITTUNG_NACH_S = 2.0             # Sofortquittung erst, wenn es nach der Abgabe länger als 2,0 s dauert
QUITTUNGEN = ("Moment.", "Ich schau nach.")


def _bestaetigung(text: str) -> bool:
    from . import orbi_sitzung   # später Import: orbi_sitzung importiert dieses Modul
    return orbi_sitzung.ist_bestaetigung(text)


@dataclass
class _Abgabe:
    """Eine abgegebene Aufnahme (Ende der Äußerung erkannt) auf dem Weg durch STT, Zustellung und Quittung."""
    nr: int
    zeit: float
    saetze_basis: int
    text: str | None = None
    stt_fertig: bool = False
    zugestellt: bool = False
    stt_ms: int | None = None


@dataclass
class _Aeusserung:
    """Ein erkannter Text auf dem Weg zum Lauf."""
    text: str
    abgabe: _Abgabe | None = None


@dataclass
class _Wiedergabe:
    """Ein Antwortsatz auf dem Weg zum Lautsprecher: Audio wird schon erzeugt, während der Satz davor noch spielt."""
    gen: int
    satz: str
    audio: Any   # asyncio.Task -> (art, daten)


class _Lauf:
    """Ein Lauf-Task der Pipeline: ein Aufruf von `orbi_sitzung.antworten` in einem Arbeitsthread."""

    def __init__(self, text: str, gen: int, lauf_obj: Any) -> None:
        self.text = text
        self.gen = gen
        self.lauf_obj = lauf_obj          # orbi_sitzung.Lauf
        self.ende: Any = None             # Future: Arbeitsthread beendet (wird nie von Barge-In abgebrochen)
        self.task: Any = None             # Task, den `trigger_barge_in` abbrechen darf
        self.saetze = 0
        self.erster_satz_geloggt = False


class FullDuplexVoicePipeline:
    """4-Queue Vollduplex-Voice-Pipeline für OrbitDesk (Zero-CPU & Barge-In < 10 ms).

    Aufnahme und Transkription sind entkoppelt: `_mic_loop` verarbeitet jeden Chunk sofort (die VAD läuft auch in DENKEN
    in Echtzeit), eine fertige Aufnahme geht in `stt_queue`, `_stt_loop` transkribiert. Setzt Robin nach einer Pause
    fort, solange Orbi noch nicht antwortet, wird alles zu EINER Äußerung zusammengeführt (siehe `_text_input_loop`).
    """

    def __init__(
        self,
        loop: asyncio.AbstractEventLoop,
        klaus_engine_inst: KlausVoiceEngine | None = None,
        on_zustand_wechsel: Optional[Callable[[str, str], None]] = None,
        on_pegel: Optional[Callable[[float], None]] = None,
        on_transkript: Optional[Callable[[str, str], None]] = None,
        barge_in_threshold: float = 0.04,
        speech_threshold: float = 0.015,
        uhr: Optional[Callable[[], float]] = None,
        kontext_cache: bool = True,
        fokus_thema: str | None = None,
        fokus_provider: Optional[Callable[[], str | None]] = None,
    ) -> None:
        self.loop = loop
        self.klaus_engine = klaus_engine_inst or klaus_engine
        self.on_zustand_wechsel = on_zustand_wechsel
        self.on_pegel = on_pegel
        self.on_transkript = on_transkript
        self.barge_in_threshold = barge_in_threshold
        self.speech_threshold = speech_threshold      # absolute Untergrenze für den Sprachbeginn
        self.stille_threshold = STILLE_MIN            # absolute Untergrenze für "Stille"
        self._uhr = uhr or time.monotonic
        self._kontext_cache = kontext_cache
        self.fokus_thema: str | None = fokus_thema
        self.fokus_provider = fokus_provider

        # asynchrone Queues (mic -> stt -> text_input -> tts_sentence -> speaker)
        self.mic_queue: asyncio.Queue[bytes] = asyncio.Queue(maxsize=200)
        self.stt_queue: asyncio.Queue[Any] = asyncio.Queue(maxsize=20)
        self.text_input_queue: asyncio.Queue[Any] = asyncio.Queue(maxsize=50)
        self.tts_sentence_queue: asyncio.Queue[Any] = asyncio.Queue(maxsize=50)
        self.speaker_queue: asyncio.Queue[Any] = asyncio.Queue(maxsize=50)

        self.zustand: str = LiveAnrufZustand.BEREIT
        self.interrupt_event = threading.Event()
        self._laute_chunks_zaehler = 0
        self._stille_chunks_zaehler = 0
        self._aktive_sprach_chunks = 0
        self._barge_in_puffer: list[bytes] = []
        self._echo_pegel: deque[float] = deque(maxlen=ECHO_HISTORIE_CHUNKS)   # Telefonmodus: gemessenes Eigen-Echo
        self._sprechphase_chunks = 0
        self._sprach_vorher = False
        self._echo_nachlauf_bis = 0.0
        self._aktuelle_aufnahme_chunks: list[bytes] = []
        self._laufender_stream_task: asyncio.Task | None = None
        self._aktiv = False
        self._tasks: list[asyncio.Task] = []

        # Ruhepegel (Minimum-Statistik)
        self._historie: deque[float] = deque(maxlen=RUHE_HISTORIE_CHUNKS)
        self._ruhe_eichung: float | None = None
        self.ruhepegel: float = RUHE_MIN
        self._vorlauf: list[bytes] = []
        self._begruessung_aktiv = False
        self._begruessung_gesehen = False
        self._begruessung_bis = 0.0

        # Äußerungen, Läufe, Zusammenführen
        self._generation = 0
        self._abgabe_nr = 0
        self._offene_abgabe: _Abgabe | None = None
        self._letzter: _Lauf | None = None
        self._fenster_offen = False
        self._zeit_ton_start = 0.0   # Beginn des ersten Antwortsatzes des laufenden Laufs (0 = noch keiner)
        self._saetze_gesamt = 0

        # Quittung und Wiedergabe
        self._quittung_aktiv = False
        self._quittung_schon = False
        self._quittung_idx = 0
        self._quittungen: dict[str, tuple[str, Any]] = {}
        self._pcm_fehler = 0
        self._pcm_aus = False
        self._zeit_abgabe = 0.0

    def setze_fokus_thema(self, thema: str | None) -> None:
        self.fokus_thema = thema

    def _aktueller_fokus(self) -> str | None:
        if self.fokus_provider is not None:
            try:
                dyn = self.fokus_provider()
                if dyn is not None:
                    return dyn
            except Exception:
                pass
        return self.fokus_thema

    # --- Hilfen -----------------------------------------------------------------

    def begruessung_beginnt(self, max_wartezeit_s: float = 4.0) -> None:
        """Die Begrüßung läuft: ihr Pegel fließt nicht in die Ruhepegel-Eichung ein."""
        self._begruessung_aktiv = True
        self._begruessung_gesehen = False
        self._begruessung_bis = self._uhr() + max_wartezeit_s

    def _begruessung_laeuft(self) -> bool:
        if not self._begruessung_aktiv:
            return False
        if isinstance(self.klaus_engine, KlausVoiceEngine) and self.klaus_engine.ist_am_sprechen():
            self._begruessung_gesehen = True
            return True
        if self._begruessung_gesehen or self._uhr() > self._begruessung_bis:
            self._begruessung_aktiv = False
            return False
        return True   # der Abspielprozess ist noch nicht angelaufen

    def _ist_aktiv_sprechend(self) -> bool:
        if self.zustand == LiveAnrufZustand.SPRECHEN:
            return True
        if isinstance(self.klaus_engine, KlausVoiceEngine) and self.klaus_engine.ist_am_sprechen():
            return True
        return False

    def _safe_put_mic(self, pcm_bytes: bytes) -> None:
        try:
            self.mic_queue.put_nowait(pcm_bytes)
        except (asyncio.QueueFull, Exception):
            pass

    def enqueue_mic_from_thread(self, pcm_bytes: bytes) -> None:
        """Nimmt thread-sicher Chunks aus dem PortAudio-Callback entgegen."""
        try:
            self.loop.call_soon_threadsafe(self._safe_put_mic, pcm_bytes)
        except Exception as err:
            logger.debug("call_soon_threadsafe fehlgeschlagen: %s", err)

    def _setze_zustand(self, neuer_zustand: str, info: str = "") -> None:
        self.zustand = neuer_zustand
        if self.on_zustand_wechsel:
            try:
                self.on_zustand_wechsel(neuer_zustand, info)
            except Exception:
                pass

    def _seit_abgabe(self) -> float:
        return max(0.0, self._uhr() - self._zeit_abgabe) if self._zeit_abgabe else 0.0

    def trigger_barge_in(self) -> None:
        """Löst sofort ein lokales Barge-In (< 10 ms) aus: leert Queues, stoppt Audio, setzt Zustand."""
        self.interrupt_event.set()
        self._generation += 1   # noch unterwegs befindliche Sätze des unterbrochenen Laufs sind damit ungültig
        self._fenster_offen = False   # Barge-In heißt: Orbi sprach schon, es wird nicht mehr zusammengeführt

        # Queues synchron leeren
        while not self.speaker_queue.empty():
            try:
                item = self.speaker_queue.get_nowait()
            except Exception:
                break
            audio = getattr(item, "audio", None)
            if audio is not None and hasattr(audio, "cancel"):
                audio.cancel()

        while not self.tts_sentence_queue.empty():
            try:
                self.tts_sentence_queue.get_nowait()
            except Exception:
                break

        if self.klaus_engine:
            self.klaus_engine.stoppen()

        if self._laufender_stream_task and not self._laufender_stream_task.done():
            self._laufender_stream_task.cancel()

        if self._barge_in_puffer:
            self._aktuelle_aufnahme_chunks = list(self._barge_in_puffer)
            self._aktive_sprach_chunks = len(self._barge_in_puffer)
            self._stille_chunks_zaehler = 0
            self._barge_in_puffer.clear()

        self._setze_zustand(LiveAnrufZustand.UNTERBROCHEN, "⚡ Unterbrochen – Klaus hört zu …")
        self._laute_chunks_zaehler = 0
        if self._letzter is not None and getattr(self._letzter.lauf_obj, "ton_bereit", None) is not None:
            self._letzter.lauf_obj.ton_bereit.set()

    def verarbeite_mic_chunk(self, chunk: bytes) -> float:
        """Verarbeitet einen einzelnen PCM-Chunk synchron (Pegel, Barge-In-Zähler)."""
        pegel = berechne_rms_pegel(chunk)
        if self.on_pegel:
            try:
                self.on_pegel(pegel)
            except Exception:
                pass

        if self._quittung_aktiv:
            # Während der kurzen Quittung wird das Mikrofon ignoriert (Echo): weder Barge-In noch Aufnahme.
            self._barge_in_puffer.clear()
            self._laute_chunks_zaehler = 0
            self._echo_nachlauf_bis = self._uhr() + ECHO_NACHLAUF_S
            return pegel

        sprechend = self._ist_aktiv_sprechend()
        if sprechend:
            if not self._sprach_vorher:
                self._sprechphase_chunks = 0
            self._sprechphase_chunks += 1
            if self._sprechphase_chunks > ECHO_ANLAUF_CHUNKS and pegel >= self._barge_schwelle():
                self._barge_in_puffer.append(chunk)
                self._laute_chunks_zaehler += 1
                if self._laute_chunks_zaehler >= 10:  # 200 ms
                    self.trigger_barge_in()
            else:
                self._echo_pegel.append(pegel)   # Anlauf oder leiser als die Schwelle: das ist Orbis eigenes Echo
                self._laute_chunks_zaehler = 0
                self._barge_in_puffer.clear()
        else:
            if self._sprach_vorher:
                self._echo_nachlauf_bis = self._uhr() + ECHO_NACHLAUF_S
            if self._barge_in_puffer:
                self._barge_in_puffer.clear()
        self._sprach_vorher = sprechend
        return pegel

    def _barge_schwelle(self) -> float:
        """Telefonmodus: Barge-In nur deutlich über dem gemessenen Eigen-Echo (mindestens `barge_in_threshold`)."""
        if len(self._echo_pegel) < ECHO_ANLAUF_CHUNKS:
            return self.barge_in_threshold
        werte = sorted(self._echo_pegel)
        return max(self.barge_in_threshold, werte[len(werte) // 2] * ECHO_BARGE_FAKTOR)

    # --- Turn-Erkennung ----------------------------------------------------------------

    def _ruhe_nachfuehren(self, pegel: float) -> float:
        """Führt den Ruhepegel nach: 20-%-Quantil der letzten 150 Chunks, begrenzt auf [0,002; 0,05].

        Vor dem ersten Füllen der Historie gilt der Median der ersten 25 Chunks (nach Ende der Begrüßung)."""
        self._historie.append(pegel)
        n = len(self._historie)
        if self._ruhe_eichung is None and n >= RUHE_EICHUNG_CHUNKS:
            erste = sorted(list(self._historie)[:RUHE_EICHUNG_CHUNKS])
            self._ruhe_eichung = erste[len(erste) // 2]
        if n >= RUHE_HISTORIE_CHUNKS:
            ruhe = sorted(self._historie)[max(0, math.ceil(n * RUHE_QUANTIL) - 1)]
        elif self._ruhe_eichung is not None:
            ruhe = self._ruhe_eichung
        else:
            ruhe = RUHE_MIN
        self.ruhepegel = min(RUHE_MAX, max(RUHE_MIN, ruhe))
        return self.ruhepegel

    def _chunk_verarbeiten(self, chunk: bytes) -> None:
        """Ein Chunk: Barge-In-Regel, Ruhepegel, VAD. Läuft in HOEREN, DENKEN und UNTERBROCHEN in Echtzeit."""
        pegel = self.verarbeite_mic_chunk(chunk)
        if self._quittung_aktiv:
            return
        begruessung = self._begruessung_laeuft()   # zuerst auswerten: merkt sich, dass die Begrüßung angelaufen ist
        if self._ist_aktiv_sprechend() or begruessung:
            self._vorlauf.clear()   # solange Orbi spielt, gilt nur die Barge-In-Regel; die Historie bleibt unberührt
            return
        if self.zustand not in (LiveAnrufZustand.HOEREN, LiveAnrufZustand.DENKEN, LiveAnrufZustand.UNTERBROCHEN):
            return

        ruhe = self._ruhe_nachfuehren(pegel)
        start_schwelle = max(self.speech_threshold, ruhe * SPRACH_FAKTOR)
        stille_schwelle = max(self.stille_threshold, ruhe * STILLE_FAKTOR)

        if self._aktuelle_aufnahme_chunks:   # eine Aufnahme läuft
            self._aktuelle_aufnahme_chunks.append(chunk)
            if pegel >= stille_schwelle:
                self._aktive_sprach_chunks += 1
                self._stille_chunks_zaehler = 0
            else:
                self._stille_chunks_zaehler += 1
            if (self._stille_chunks_zaehler >= STILLE_BIS_ABGABE_CHUNKS
                    or len(self._aktuelle_aufnahme_chunks) >= HOECHSTDAUER_CHUNKS):
                self._aufnahme_abgeben()
            return

        if self._uhr() < self._echo_nachlauf_bis:   # Telefonmodus: Nachhall von Orbis Stimme startet keine Aufnahme
            self._vorlauf.clear()
            return

        if pegel >= start_schwelle and self._ruhe_eichung is not None:   # während der Eichung (0,5 s) wird nichts erkannt
            self._vorlauf.append(chunk)
            if len(self._vorlauf) >= SPRACHBEGINN_CHUNKS:
                self._aktuelle_aufnahme_chunks = list(self._vorlauf)
                self._aktive_sprach_chunks = len(self._vorlauf)
                self._stille_chunks_zaehler = 0
                self._vorlauf.clear()
                if self.zustand == LiveAnrufZustand.DENKEN:
                    self._setze_zustand(LiveAnrufZustand.DENKEN, "🎙️ Sprache erkannt – Klaus hört dir zu …")
                else:
                    self._setze_zustand(LiveAnrufZustand.HOEREN, "🎙️ Sprache erkannt – Klaus hört dir zu …")
        else:
            self._vorlauf.clear()

    def _aufnahme_abgeben(self) -> None:
        """Ende der Äußerung (Pause oder Höchstdauer): die Aufnahme geht als (Generation, WAV) in die `stt_queue`."""
        aufnahme = b"".join(self._aktuelle_aufnahme_chunks)
        dauer_s = len(self._aktuelle_aufnahme_chunks) * CHUNK_S
        self._aktuelle_aufnahme_chunks.clear()
        self._aktive_sprach_chunks = 0
        self._stille_chunks_zaehler = 0
        self._vorlauf.clear()
        if len(aufnahme) < MIN_AUFNAHME_BYTES:
            return
        self._abgabe_nr += 1
        abgabe = _Abgabe(self._abgabe_nr, self._uhr(), self._saetze_gesamt)
        self._offene_abgabe = abgabe
        self._zeit_abgabe = abgabe.zeit
        orbi_log.ereignis("satzende", aeusserung=abgabe.nr, dauer_s=dauer_s, ruhe=self.ruhepegel)
        if self.zustand in (LiveAnrufZustand.HOEREN, LiveAnrufZustand.UNTERBROCHEN):
            self._setze_zustand(LiveAnrufZustand.DENKEN, "Klaus verarbeitet Sprache …")
        try:
            self.stt_queue.put_nowait((self._generation, pcm_zu_wav(aufnahme), abgabe))
        except asyncio.QueueFull:
            orbi_log.ereignis("fehler", aeusserung=abgabe.nr, stufe="stt_queue", klasse="QueueFull")
            self._offene_abgabe = None
            if self.zustand == LiveAnrufZustand.DENKEN and not self._lauf_laeuft():
                self._setze_zustand(LiveAnrufZustand.HOEREN, "Orbi hört zu …")

    def _lauf_laeuft(self) -> bool:
        return self._letzter is not None and self._letzter.ende is not None and not self._letzter.ende.done()

    # --- Start / Stop -----------------------------------------------------------------

    def start(self) -> None:
        """Startet die asynchronen Loops."""
        self._aktiv = True
        self.zustand = LiveAnrufZustand.HOEREN
        if self._kontext_cache:
            kontext_cache_aktivieren(True)
        self._tasks = [
            self.loop.create_task(self._mic_loop()),
            self.loop.create_task(self._stt_loop()),
            self.loop.create_task(self._text_input_loop()),
            self.loop.create_task(self._tts_sentences_loop()),
            self.loop.create_task(self._speaker_loop()),
            self.loop.create_task(self._quittung_loop()),
            self.loop.create_task(self._audio_vorbereiten()),
            self.loop.create_task(self._kontext_loop()),
        ]

    def stop(self) -> None:
        """Stoppt die Pipeline sauber."""
        self._aktiv = False
        self.trigger_barge_in()
        for t in self._tasks:
            t.cancel()
        self._tasks.clear()
        if self._kontext_cache:
            kontext_cache_aktivieren(False)
        try:
            self.klaus_engine.ausgabe_schliessen()
        except Exception:
            pass

    # --- Loops: Aufnahme und Transkription ------------------------------------------------

    async def _mic_loop(self) -> None:
        """Verarbeitet jeden Chunk sofort. Wartet nie auf die Transkription."""
        while self._aktiv:
            try:
                chunk = await self.mic_queue.get()
            except asyncio.CancelledError:
                break
            self._chunk_verarbeiten(chunk)

    async def _stt_loop(self) -> None:
        """Transkribiert abgegebene Aufnahmen nacheinander und reicht den Text weiter (Reihenfolge bleibt erhalten)."""
        while self._aktiv:
            try:
                _generation, wav_bytes, abgabe = await self.stt_queue.get()
            except asyncio.CancelledError:
                break
            t0 = self._uhr()
            text = ""
            klasse = ""
            fokus = self._aktueller_fokus()
            grund = stt_blockiert_grund(fokus_thema=fokus, wav_bytes=wav_bytes, audio_upload=True)
            if grund:
                global STT_LETZTER_FEHLER
                STT_LETZTER_FEHLER = "DatenschutzSperre"
                klasse = "DatenschutzSperre"
                abgabe.stt_ms = 0
                from . import orbi_trace
                orbi_trace.schreiben(
                    quelle="voice",
                    stt_ms=0,
                    ergebnis="datenschutz_sperre_vor_stt",
                )
                self._setze_zustand(LiveAnrufZustand.HOEREN, f"🔒 {grund}")
            else:
                try:
                    kwargs = {"fokus_thema": fokus} if fokus is not None else {}
                    text = await asyncio.to_thread(transkribiere_wav_bytes, wav_bytes, **kwargs)
                    klasse = STT_LETZTER_FEHLER or ""
                except asyncio.CancelledError:
                    break
                except Exception as err:
                    klasse = type(err).__name__
                abgabe.stt_ms = max(0, round((self._uhr() - t0) * 1000))
            text = (text or "").strip()
            if text and stt_blockiert_grund(fokus_thema=fokus, text=text):
                STT_LETZTER_FEHLER = "DatenschutzSperre"
                klasse = "DatenschutzSperre"
                from . import orbi_trace
                orbi_trace.schreiben(
                    quelle="voice",
                    stt_ms=abgabe.stt_ms,
                    ergebnis="datenschutz_sperre_nach_stt",
                )
                text = ""
                self._setze_zustand(LiveAnrufZustand.HOEREN, "🔒 Sensibel: Transkript verworfen (Hermes)")
            abgabe.text = text
            abgabe.stt_fertig = True
            orbi_log.ereignis("stt_fertig", aeusserung=abgabe.nr, dauer_s=self._uhr() - t0,
                              seit_abgabe_s=self._uhr() - abgabe.zeit, zeichen=len(text), fehler=klasse or "keiner")
            if text:
                if self.on_transkript:
                    try:
                        self.on_transkript("Nutzer", text)
                    except Exception:
                        pass
                await self.text_input_queue.put(_Aeusserung(text, abgabe))
            else:
                if (self.zustand == LiveAnrufZustand.DENKEN and not self._lauf_laeuft() and self.stt_queue.empty()
                        and not self._aktuelle_aufnahme_chunks):
                    self._setze_zustand(LiveAnrufZustand.HOEREN, "Orbi hört zu …")

    # --- Loops: Läufe und Zusammenführen -------------------------------------------------

    def _darf_verbinden(self, neu: str, alt: _Lauf) -> bool:
        """Zusammenführen nur, wenn weder die vorige noch die neue Äußerung eine Bestätigung ist und der vorige Lauf
        keinen ändernden Plan ausgeführt hat."""
        if alt.lauf_obj.ausgefuehrt:
            return False
        return not (_bestaetigung(alt.text) or _bestaetigung(neu))

    def _lauf_starten(self, text: str, abgabe: _Abgabe | None, ersetzt: Any = None, verbunden: bool = False) -> _Lauf:
        from . import orbi_sitzung   # später Import: orbi_sitzung importiert dieses Modul

        self._generation += 1
        gen = self._generation
        self.interrupt_event.clear()
        if not verbunden:
            self._quittung_schon = False
        self._fenster_offen = True
        self._zeit_ton_start = 0.0   # neuer Lauf: sein erster Antwortsatz ist noch nicht gespielt
        self._setze_zustand(LiveAnrufZustand.DENKEN, "Orbi denkt nach …")
        stt_ms = getattr(abgabe, "stt_ms", None) if abgabe is not None else 0
        lauf_obj = orbi_sitzung.neuer_lauf(fokus_thema=self._aktueller_fokus(), stt_ms=stt_ms)
        lauf_obj.board_fn = getattr(self, "board_fn", None)
        if self._tasks:
            lauf_obj.ton_bereit = threading.Event()
        handle = _Lauf(text, gen, lauf_obj)

        def _on_sentence(satz: str) -> None:
            if self.interrupt_event.is_set() or gen != self._generation:
                return
            handle.saetze += 1
            self._saetze_gesamt += 1
            if not handle.erster_satz_geloggt:
                handle.erster_satz_geloggt = True
                orbi_log.ereignis("erster_satz", seit_abgabe_s=self._seit_abgabe(), zeichen=len(satz))
            try:
                asyncio.run_coroutine_threadsafe(self.tts_sentence_queue.put((gen, satz)), self.loop)
            except Exception:
                pass

        def _arbeit() -> str:
            return orbi_sitzung.antworten(text, _on_sentence, self.interrupt_event, lauf=lauf_obj, ersetzt=ersetzt)

        handle.ende = self.loop.run_in_executor(None, _arbeit)
        handle.task = self.loop.create_task(self._abwarten(handle.ende))
        self._laufender_stream_task = handle.task
        self._letzter = handle
        if abgabe is not None:
            abgabe.zugestellt = True
        return handle

    async def _abwarten(self, ende: Any) -> None:
        """Task, den `trigger_barge_in` abbrechen darf; der Arbeitsthread selbst (`ende`) bleibt davon unberührt."""
        try:
            await asyncio.shield(ende)
        except asyncio.CancelledError:
            raise
        except Exception:
            pass

    def _lauf_beendet(self, lauf: _Lauf) -> None:
        """Aufräumen nach dem Ende eines Arbeitsthreads (Ausnahme loggen, Zustand zurücksetzen, Fenster schließen)."""
        ende = lauf.ende
        if ende is not None and ende.done() and not ende.cancelled() and ende.exception() is not None:
            orbi_log.ereignis("fehler", stufe="lauf", klasse=type(ende.exception()).__name__)
        if self._laufender_stream_task is lauf.task:
            self._laufender_stream_task = None
        if lauf is self._letzter and lauf.gen == self._generation:
            if getattr(lauf.lauf_obj, "ton_bereit", None) is not None and not lauf.lauf_obj.ton_bereit.is_set():
                lauf.lauf_obj.ton_bereit.set()
            if (lauf.saetze == 0 and self.tts_sentence_queue.empty() and self.speaker_queue.empty()
                    and not self.interrupt_event.is_set()):
                self._fenster_offen = False   # nichts gesagt: spätere Sprache ist eine neue Äußerung
                self._zeit_ton_start = 0.0
                self._setze_zustand(LiveAnrufZustand.HOEREN, "Orbi hört zu …")

    async def _verbinden(self, neu_text: str, abgabe: _Abgabe | None, alt: _Lauf) -> _Lauf:
        """Zusammenführen: Generation erhöhen, `interrupt_event` DIREKT setzen (kein `trigger_barge_in`: kein Zustand
        UNTERBROCHEN, keine Queues leeren, die Generation filtert die alten Sätze), auf das Ende des vorigen Laufs warten,
        dann die zusammengeführte Äußerung als neuer Lauf, der den vorigen zurücknimmt."""
        self._generation += 1
        self.interrupt_event.set()
        try:
            self.klaus_engine.stoppen()   # überholten Antwortsatz sofort verstummen lassen (kein doppeltes Hören)
        except Exception:
            pass
        if alt.ende is not None:
            await asyncio.wait({alt.ende})
        self._lauf_beendet(alt)
        if alt.lauf_obj.ausgefuehrt:   # ein bestätigter Plan wird nie zurückgenommen: eigene Äußerung ohne Verbindung
            orbi_log.ereignis("verbinden", ergebnis="abgelehnt")
            return self._lauf_starten(neu_text, abgabe)
        orbi_log.ereignis("verbinden", ergebnis="ok", zeichen=len(alt.text) + len(neu_text))
        return self._lauf_starten(f"{alt.text} {neu_text}", abgabe, ersetzt=alt.lauf_obj, verbunden=True)

    def _verbindung_erlaubt(self, abgabe: _Abgabe | None) -> bool:
        """Zählt die neue Äußerung noch zum vorigen Lauf?

        Offenes Fenster (Orbi denkt noch): immer. Geschlossenes Fenster (Orbi sprach schon): nur, wenn Robins
        Sprache VOR dem ersten Antwortsatz endete — die Spracherkennung liefert ihren Text typisch 1–2 s später,
        deshalb entscheidet der Zeitpunkt des Sprechendes, nicht der der Text-Ankunft (sonst zerfallen Wortfetzen).
        """
        if self._letzter is None:
            return False
        if self._fenster_offen:
            return True
        if abgabe is None or self._zeit_ton_start <= 0.0:
            return False   # gar kein Antwortsatz gespielt oder keine Sprachaufnahme: neue Äußerung
        return abgabe.zeit < self._zeit_ton_start

    async def _zustellen(self, item: Any, lauf: _Lauf | None) -> _Lauf:
        if isinstance(item, _Aeusserung):
            text, abgabe = item.text, item.abgabe
        else:
            text, abgabe = str(item), None
        alt = self._letzter if self._verbindung_erlaubt(abgabe) else None
        if alt is not None and self._darf_verbinden(text, alt):
            return await self._verbinden(text, abgabe, alt)
        if lauf is not None and lauf.ende is not None:
            await asyncio.wait({lauf.ende})   # immer höchstens EIN Lauf: der nächste wartet auf das Ende des vorigen
            self._lauf_beendet(lauf)
        return self._lauf_starten(text, abgabe)

    async def _text_input_loop(self) -> None:
        """Nimmt Äußerungen entgegen und startet je Äußerung einen Lauf (höchstens einer gleichzeitig). Eine neue Äußerung
        während DENKEN wird, solange Orbi noch nicht antwortet, mit der vorigen zusammengeführt."""
        get_task: asyncio.Future | None = None
        lauf: _Lauf | None = None
        try:
            while self._aktiv:
                if get_task is None:
                    get_task = asyncio.ensure_future(self.text_input_queue.get())
                warten: set = {get_task}
                if lauf is not None and lauf.ende is not None:
                    warten.add(lauf.ende)
                fertig, _ = await asyncio.wait(warten, return_when=asyncio.FIRST_COMPLETED)
                if lauf is not None and lauf.ende in fertig:
                    self._lauf_beendet(lauf)
                    lauf = None
                if get_task in fertig:
                    item = get_task.result()
                    get_task = None
                    lauf = await self._zustellen(item, lauf)
        except asyncio.CancelledError:
            pass
        finally:
            if get_task is not None and not get_task.done():
                get_task.cancel()
                try:
                    await get_task
                except (asyncio.CancelledError, Exception):
                    pass

    # --- Loops: Sprachausgabe ------------------------------------------------------------

    def _pcm_ok(self) -> bool:
        if self._pcm_aus:
            return False
        try:
            return getattr(self.klaus_engine, "pcm_verfuegbar")() is True
        except Exception:
            return False

    def _audio_erzeugen_sync(self, text: str) -> tuple[str, Any]:
        """Erzeugt Audio für einen Satz: PCM (Cache `.pcm`), sonst MP3 (Cache `.mp3`), sonst Windows-Stimme."""
        if isinstance(text, NurLokal):
            return ("sapi", text)
        eng = self.klaus_engine
        try:
            if self._pcm_ok():
                pfad = eng.pcm_erzeugen(text)
                if pfad:
                    self._pcm_fehler = 0
                    return ("pcm", pfad)
                self._pcm_fehler += 1
                if self._pcm_fehler >= 2:
                    self._pcm_aus = True   # PCM geht nicht: für den Rest des Anrufs der bisherige MP3-Weg
            mp3 = eng.mp3_erzeugen(text)
            if mp3:
                return ("mp3", mp3)
        except Exception as err:
            orbi_log.ereignis("fehler", stufe="tts", klasse=type(err).__name__)
        return ("sapi", text)

    async def _audio_erzeugen(self, satz: str) -> tuple[str, Any]:
        t0 = self._uhr()
        audio = await asyncio.to_thread(self._audio_erzeugen_sync, satz)
        orbi_log.ereignis("tts_fertig", dauer_s=self._uhr() - t0, seit_abgabe_s=self._seit_abgabe(),
                          zeichen=len(satz), art=audio[0])
        return audio

    def _abspielen(self, audio: tuple[str, Any]) -> bool:
        """Spielt erzeugtes Audio bis zum Ende oder bis zum Barge-In (läuft im Arbeitsthread)."""
        art, daten = audio
        eng = self.klaus_engine
        if self.interrupt_event.is_set():
            return False   # Barge-In kam zwischen Prüfung und Start: gar nicht erst spielen
        if art == "pcm":
            ok = eng.pcm_abspielen(daten)
            if not ok:
                self._pcm_aus = True
            return bool(ok)
        if art == "mp3":
            return bool(eng.abspielen_mp3(daten, False))
        return bool(eng.abspielen_sapi_fallback(daten, False))

    async def _tts_sentences_loop(self) -> None:
        """Startet die Audio-Erzeugung für jeden Satz sofort (Satz n+1 wird erzeugt, während Satz n noch spielt) und gibt
        die Sätze in Reihenfolge an den Lautsprecher weiter. Sätze fremder Generationen werden übersprungen."""
        while self._aktiv:
            try:
                item = await self.tts_sentence_queue.get()
            except asyncio.CancelledError:
                break
            gen, satz = item if isinstance(item, tuple) else (self._generation, item)
            if gen != self._generation or self.interrupt_event.is_set():
                continue
            audio = self.loop.create_task(self._audio_erzeugen(satz))
            await self.speaker_queue.put(_Wiedergabe(gen, satz, audio))

    async def _speaker_loop(self) -> None:
        while self._aktiv:
            try:
                item = await self.speaker_queue.get()
            except asyncio.CancelledError:
                break
            if not isinstance(item, _Wiedergabe):
                continue
            if item.gen != self._generation or self.interrupt_event.is_set():
                item.audio.cancel()
                continue
            try:
                await asyncio.wait({item.audio})
            except asyncio.CancelledError:
                break
            if item.audio.cancelled() or item.audio.exception() is not None:
                continue
            audio = item.audio.result()
            while self._quittung_aktiv and self._aktiv:
                await asyncio.sleep(0.02)   # nie zwei Töne gleichzeitig
            if item.gen != self._generation or self.interrupt_event.is_set():
                continue

            if self._zeit_ton_start <= 0.0:
                self._zeit_ton_start = self._uhr()   # erster Antwortsatz dieses Laufs beginnt jetzt
                if self._letzter is not None and self._letzter.gen == item.gen:
                    lobj = self._letzter.lauf_obj
                    lobj.tts_ttft_ms = max(0, round((time.monotonic() - lobj.t_start) * 1000))
                    if getattr(lobj, "ton_bereit", None) is not None:
                        lobj.ton_bereit.set()
            self._fenster_offen = False   # ab dem ersten Antwortsatz wird nicht mehr zusammengeführt
            self._setze_zustand(LiveAnrufZustand.SPRECHEN, "Orbi spricht …")
            if self.on_transkript:   # Der Text erscheint erst, wenn die Wiedergabe dieses Satzes beginnt.
                try:
                    self.on_transkript("Klaus", item.satz)
                except Exception:
                    pass
            orbi_log.ereignis("ton_startet", seit_abgabe_s=self._seit_abgabe(), zeichen=len(item.satz), art=audio[0])
            try:
                await asyncio.to_thread(self._abspielen, audio)
            except asyncio.CancelledError:
                break
            except Exception as err:
                orbi_log.ereignis("fehler", stufe="wiedergabe", klasse=type(err).__name__)
            finally:
                unterbrochen = self.interrupt_event.is_set() or item.gen != self._generation
                if unterbrochen and self.on_transkript:
                    try:
                        self.on_transkript("Klaus", f"{item.satz} (unterbrochen)")
                    except Exception:
                        pass
                if self.speaker_queue.empty() and self.tts_sentence_queue.empty() and not self.interrupt_event.is_set():
                    self._setze_zustand(LiveAnrufZustand.HOEREN, "Orbi hört zu …")

    # --- Sofortquittung --------------------------------------------------------------------

    async def _audio_vorbereiten(self) -> None:
        """Beim Anrufstart: Ausgabestrom öffnen und die Quittungen vorab erzeugen (kommen danach aus dem Cache)."""
        try:
            await asyncio.to_thread(self.klaus_engine.ausgabe_oeffnen)
            for text in QUITTUNGEN:
                self._quittungen[text] = await asyncio.to_thread(self._audio_erzeugen_sync, text)
        except asyncio.CancelledError:
            return
        except Exception as err:
            orbi_log.ereignis("fehler", stufe="vorbereiten", klasse=type(err).__name__)

    def _quittung_pruefen(self, abgabe: _Abgabe) -> str:
        """'jetzt', 'warten' (später erneut prüfen) oder 'nie' (für diese Abgabe verfällt die Quittung)."""
        if self.zustand != LiveAnrufZustand.DENKEN:
            return "nie"
        if self._saetze_gesamt != abgabe.saetze_basis or (self._letzter is not None and self._letzter.saetze > 0):
            return "nie"   # nie, nachdem schon ein Satz kam
        if self._aktuelle_aufnahme_chunks:
            return "warten"   # Robin spricht gerade weiter: nicht ins Wort fallen
        if not abgabe.stt_fertig or not abgabe.zugestellt:
            return "nie" if (abgabe.stt_fertig and not abgabe.text) else "warten"
        if _bestaetigung(abgabe.text or "") or self._quittung_schon:
            return "nie"   # nie bei Bestätigungsantworten, höchstens eine je Äußerung
        return "jetzt"

    async def _quittung_loop(self) -> None:
        while self._aktiv:
            try:
                await asyncio.sleep(0.1)
            except asyncio.CancelledError:
                break
            abgabe = self._offene_abgabe
            if abgabe is None or self._uhr() - abgabe.zeit < QUITTUNG_NACH_S:
                continue
            entscheidung = self._quittung_pruefen(abgabe)
            if entscheidung == "warten":
                continue
            self._offene_abgabe = None
            if entscheidung == "jetzt":
                try:
                    await self._quittung_abspielen()
                except asyncio.CancelledError:
                    break

    async def _quittung_abspielen(self) -> None:
        text = QUITTUNGEN[self._quittung_idx % len(QUITTUNGEN)]
        self._quittung_idx += 1
        audio = self._quittungen.get(text)
        if not audio:
            return
        self._quittung_schon = True
        self._quittung_aktiv = True
        orbi_log.ereignis("quittung", seit_abgabe_s=self._seit_abgabe(), art=audio[0])
        try:
            await asyncio.to_thread(self._abspielen, audio)
        finally:
            self._quittung_aktiv = False

    # --- Kontext-Cache -----------------------------------------------------------------------

    async def _kontext_loop(self) -> None:
        """Erzeugt den Modellkontext der Frage-Antwort im Hintergrund (beim Start, danach alle 20 s)."""
        if not self._kontext_cache:
            return
        while self._aktiv:
            if os.environ.get("OPENROUTER_API_KEY") or os.environ.get("OPENROUTER_TTS_KEY"):
                try:
                    await asyncio.to_thread(kontext_aktualisieren)
                except asyncio.CancelledError:
                    break
                except Exception as err:
                    orbi_log.ereignis("fehler", stufe="kontext", klasse=type(err).__name__)
            try:
                await asyncio.sleep(KONTEXT_NEU_ALLE_S)
            except asyncio.CancelledError:
                break


# ─────────────────────────────────────────────────────────────────────────────
# Chat-Übernahme in die OrbitDesk-Steuerzentrale
# ─────────────────────────────────────────────────────────────────────────────

def chat_in_orbitdesk_uebernehmen(thema_id: str, titel: str, quelle: str = "auto") -> tuple[bool, str]:
    """Registriert einen neu erkannten Chat verbindlich als Thema in OrbitDesk.

    1. Bereinigt die Thema-ID nach den Systemregeln (Kleinbuchstaben, Ziffern, Bindestriche).
    2. Registriert das Thema in `paare.json`.
    3. Initialisiert das Profil in `modi.json` (Standard: Kontingent-Steuerung).
    4. Hinterlegt das Anfangs-Goal in `ziele.py`.
    """
    thema_sauber = re.sub(r"[^a-z0-9-]+", "-", thema_id.lower().strip()).strip("-")
    if not thema_sauber:
        return False, "Ungültige Thema-Kennung."

    try:
        paare.thema_pruefen(thema_sauber)
    except Exception as err:
        return False, f"Ungültiges Themenformat: {err}"

    # 1. In paare.json registrieren
    try:
        vorhandene = {p.thema: p for p in paare.lesen()}
        if thema_sauber not in vorhandene:
            paare.setzen(
                thema=thema_sauber,
                codex_thread=str(uuid.uuid4()),
                laufend=paare.laufend_bilden(thema_sauber),
                aktiv=False,
            )
    except Exception as err:
        return False, f"Fehler beim Anlegen in paare.json: {err}"

    # 2. In modi.json setzen (Master auf 'kontingent')
    try:
        modi.master_setzen(thema_sauber, "kontingent")
    except Exception as err:
        return False, f"Fehler beim Initialisieren des Profils: {err}"

    # 3. Versioniertes Goal anlegen
    try:
        ziele.goal_anlegen_oder_aktualisieren(
            thema=thema_sauber,
            titel=titel or f"Neues Thema {thema_sauber}",
            zieltext=f"Autonom erkannter Chat aus {quelle}: {titel}",
            abnahmekriterien=["Initialer Entwurf geprüft", "Rollenverteilung festgelegt"],
            naechster_schritt="Aufgaben und Abnahmekriterien abstimmen",
        )
    except Exception as err:
        logger.warning("Goal-Erstellung bei Chat-Übernahme fehlgeschlagen: %s", err)

    return True, f"Chat erfolgreich als Thema '{thema_sauber}' in OrbitDesk übernommen!"


# ─────────────────────────────────────────────────────────────────────────────
# Intelligenter Sprachbefehl-Interpreter
# ─────────────────────────────────────────────────────────────────────────────

def recherche_mit_ack(frage: str, recherche_fn: Callable[[], str], on_ergebnis: Optional[Callable[[str], None]] = None) -> str:
    """Gibt sofort ein akustisches Zwischen-Feedback ('Ich prüfe das kurz...') und führt die Recherche asynchron aus.

    `on_ergebnis` ist der EINE Ausgabekanal: Ist ein Rückruf gesetzt (die Orbi-Sitzung übergibt `on_sentence`), läuft
    kein direkter `klaus_engine.sprechen`-Aufruf (keine Doppelansage). Ohne Rückruf bleibt das bisherige Verhalten.
    """
    ack = "Ich schaue kurz im Hintergrund nach und melde mich gleich bei dir mit dem Ergebnis."

    def _hintergrund():
        try:
            ergebnis = recherche_fn()
        except Exception as err:
            ergebnis = f"Bei der Recherche ist ein Fehler aufgetreten: {err}"

        if on_ergebnis is None:
            klaus_engine.sprechen(ergebnis, async_play=True)
        else:
            try:
                on_ergebnis(ergebnis)
            except Exception:
                pass

    threading.Thread(target=_hintergrund, daemon=True).start()
    return ack


def neues_thema_anlegen_und_delegieren(titel: str, auftrag: str) -> str:
    """Legt bei großen Aufgaben autonom ein neues Thema in OrbitDesk an und delegiert an den besten freien Harness.

    Prioritätskaskade: Claude -> Codex -> Antigravity (Modell: gemini-3.8-flash).
    Hermes-Schutzschalter: Sind alle 3 Primär-Harnesse an der Schaltschwelle (>=95%), stoppt Orbi und fragt Robin via Human-in-the-Loop.
    """
    limits = signale.alle_limits_lesen()

    def _ist_frei(name: str) -> bool:
        for lim in limits:
            kennung = f"{lim.anbieter} {lim.titel}".lower()
            if name.lower() in kennung:
                if lim.fehler:
                    return False
                if any(f.prozent is not None and f.prozent >= 95.0 for f in lim.fenster):
                    return False
                return True
        return True

    gewaehlter_master = ""
    gewaehltes_modell = ""

    if _ist_frei("claude"):
        gewaehlter_master = "claude"
    elif _ist_frei("codex"):
        gewaehlter_master = "codex"
    elif _ist_frei("gemini") or _ist_frei("antigravity"):
        gewaehlter_master = "agy"
        gewaehltes_modell = "gemini-3.8-flash"
    else:
        return (
            "Alle drei primären Entwicklungsumgebungen Claude, Codex und Antigravity sind an der Schaltschwelle von 95 Prozent ausgelastet. "
            "Robin, soll Hermes ausnahmsweise als Coding-Master übernehmen oder möchtest du auf Vibe-Coding umstellen?"
        )

    slug = chat_discovery.thema_bereinigen(titel)
    thread_id = str(uuid.uuid4())
    laufend = paare.laufend_bilden(slug)

    paare.setzen(slug, thread_id, laufend, aktiv=True)
    modi.master_setzen(slug, gewaehlter_master)
    if gewaehltes_modell:
        modi.modell_setzen(slug, gewaehltes_modell)

    ziele.goal_anlegen_oder_aktualisieren(
        slug,
        titel=titel,
        zieltext=auftrag,
        laufende_arbeit="Initialer Auftrag angelegt und delegiert.",
        naechster_schritt="Planung und Umsetzung starten.",
    )

    master_name = {
        "claude": "Claude Code",
        "codex": "Codex",
        "agy": "Antigravity (Gemini 3.8 Flash)",
    }.get(gewaehlter_master, gewaehlter_master)
    return f"Ich habe das neue Thema '{slug}' in OrbitDesk angelegt und autonom an {master_name} delegiert."


# ─────────────────────────────────────────────────────────────────────────────
# Erkennung schreibender Einzelschritte (führt NICHTS aus)
# ─────────────────────────────────────────────────────────────────────────────

_RE_UMBENENNEN = re.compile(r"\b(?:benenne|ändere)\s+(?:das\s+)?thema\s+([a-zA-Z0-9\-_]+)\s+(?:um\s+)?(?:in|auf)\s+([a-zA-Z0-9\-_]+)\b")
_RE_UEBERGEBEN = re.compile(r"\b(übergebe|übergabe|übertrage)\s+(?:(?:das\s+)?(?:thema\s+)?([a-zA-Z0-9\-_]+)\s+)?(?:an|auf)\s+([a-zA-Z0-9\-_]+)\b")
_RE_UEBERGABE_MACHEN = re.compile(r"\b(?:mache|starte)\s+(?:die\s+)?übergabe(?:\s+an\s+([a-zA-Z0-9\-_]+))?\b")
_RE_IDEE = re.compile(        # #392: „mir ist zu OrbitDesk etwas eingefallen: …“, „neue Aufgabe für typeFREE: …“
    r"\b(?:(?:mir\s+ist|ich\s+hab(?:e)?)\s+(?:gerade\s+|noch\s+)*(?:zu|f(?:ü|u)r|bei)\s+(?:dem\s+)?(?:projekt\s+)?(?P<a>[\w-]+)\s+"
    r"(?:gerade\s+|noch\s+)*(?:(?:et)?was\s+eingefallen|eine\s+(?:neue\s+)?idee)"
    r"|(?:(?:leg|erstell)e?\s+)?(?:eine\s+)?neue\s+(?:aufgabe|idee)\s+(?:zu|f(?:ü|u)r|bei)\s+(?:dem\s+)?(?:projekt\s+)?(?P<b>[\w-]+)(?:\s+an\b)?)"
    r"[\s:,.–-]*(?P<text>.*)$", re.IGNORECASE | re.DOTALL)
_RE_NEUES_THEMA = re.compile(r"\b(?:lege\s+(?:ein\s+)?neues\s+thema\s+an|neues\s+thema\s+anlegen)\s+(?:namens|mit\s+titel)?\s*([a-zA-Z0-9\-_]+)(?:\s+(?:mit\s+auftrag|für)\s+(.+))?\b")
_RE_THEMA_LOESCHEN = re.compile(r"\b(?:lösche|entferne)\s+(?:das\s+)?thema\s+([a-z0-9\-]+)\b")
_RE_SYNC = re.compile(r"\b(?:synchronisiere|sync|abgleich|stände\s+abgleichen|stände\s+synchronisieren)\b")
_RE_GOAL_LOESCHEN = re.compile(r"\b(?:lösche|entferne)\s+(?:das\s+)?(?:goal|ziel)\s+(?:für\s+)?([a-z0-9\-]+)\b")
_RE_UEBERNAHME = re.compile(r"\b(übernimm|übernehme|registrier(e)?|importier(e)?)\s+.*(chat|thema)?\s*([a-z0-9-]+)")
_RE_MASTER = re.compile(r"\b(setze|schalte|ändere)\s+.*master\s+(für|von|bei)\s+([a-z0-9-]+)\s+auf\s+([a-z0-9]+)\b")
_RE_WORKER = re.compile(r"\b(setze|schalte|ändere)\s+.*(worker|ausführer)\s+(für|von|bei)\s+([a-z0-9-]+)\s+auf\s+([a-z0-9]+)\b")
_RE_PRUEFER = re.compile(r"\b(setze|schalte|ändere)\s+.*prüfer\s+(für|von|bei)\s+([a-z0-9-]+)\s+auf\s+([a-z0-9]+)\b")
_RE_ARBEITSWEISE = re.compile(r"\b(setze|schalte|ändere)\s+.*arbeitsweise\s+(für|von|bei)\s+([a-z0-9-]+)\s+auf\s+([a-z]+)\b")
_RE_NAECHSTER_SCHRITT = re.compile(r"\b(?:nächster|naechster)\s+schritt\s+(für|von|bei)\s+([a-zA-Z0-9-]+)\s+(ist|auf)\s+(.+)$", re.IGNORECASE)
_RE_ZIEL_SETZEN = re.compile(r"\b(?:setze|neues?)\s+(?:ziel|goal)\s+(?:für|von|bei)\s+([a-zA-Z0-9-]+)(?:\s+(?:auf|ist|:)|:)\s*:?\s*(.+)$", re.IGNORECASE)
_RE_MASTER_ABGLEICH = re.compile(
    r"\b(?:mach(?:e)?|starte|f(?:ü|ue)hre)\s+(?:einen\s+)?master[- ]?abgleich\b|"
    r"(?:gleiche|zieh(?:e)?)\s+(?:den\s+master|die\s+master|die\s+rollen)\s+(?:ab|an|nach|richtig)\b",
    re.IGNORECASE)
_RE_CHAT_ANWEISEN = re.compile(
    r"\b(?:sag|schreib|antworte|schick|melde)(?:\s+(?:dem|an\s+(?:den|das)))?(?:\s+(?:chat|thema))?\s+([a-zA-Z0-9\-_]+)\s*(?:[:,]|dass)?\s+(.+)$",
    re.IGNORECASE,
)


def _roh(_name: str, /, **args: Any) -> dict[str, Any]:
    return {"werkzeug": _name, "args": args}


def _erkenne_frueh(s: str, befehl: str) -> dict[str, Any] | None:
    m = _RE_IDEE.search(befehl)
    if m:
        inhalt = m["text"].strip()
        satz = re.split(r"(?<=[.!?])\s", inhalt, maxsplit=1)[0].strip(" .!?")
        titel = satz if len(satz) <= 80 else satz[:80].rsplit(" ", 1)[0]
        return _roh("aufgabe_anlegen", thema=m["a"] or m["b"], titel=titel, text=inhalt if inhalt.strip(" .!?") != titel else "")
    m = _RE_CHAT_ANWEISEN.search(befehl)
    if m:
        return _roh("chat_anweisen", thema=m.group(1).strip(), nachricht=m.group(2).strip())
    m = _RE_UMBENENNEN.search(s)
    if m:
        return _roh("thema_umbenennen", alt=m.group(1).strip(), neu=m.group(2).strip())
    m = _RE_UEBERGEBEN.search(s)
    if m:
        return _roh("thema_uebergeben", thema=(m.group(2) or "").strip(), ziel=m.group(3).strip(), anstossen=False)
    m = _RE_UEBERGABE_MACHEN.search(s)
    if m:
        return _roh("thema_uebergeben", thema="", ziel=(m.group(1) or "").strip(), anstossen=False)
    m = _RE_NEUES_THEMA.search(s)
    if m:
        titel = m.group(1).strip()
        auftrag = m.group(2).strip() if m.group(2) else f"Aufgabe für {titel}"
        return _roh("thema_anlegen", titel=titel, auftrag=auftrag)
    m = _RE_THEMA_LOESCHEN.search(s)
    if m:
        return _roh("thema_loeschen", thema=m.group(1).strip())
    # Muss VOR dem Sync-Zweig stehen: _RE_SYNC trifft auch das Wort „abgleich“ im Master-Abgleich
    if _RE_MASTER_ABGLEICH.search(befehl):
        return _roh("master_abgleichen")
    if _RE_SYNC.search(s):
        return _roh("staende_synchronisieren")
    m = _RE_GOAL_LOESCHEN.search(s)
    if m:
        return _roh("goal_loeschen", thema=m.group(1).strip())
    return None


def _erkenne_mitte(s: str, befehl: str) -> dict[str, Any] | None:
    if _RE_UEBERNAHME.search(s):
        # Das Ziel ist das LETZTE Wort (der Alt-Zweig griff durch die Gruppenzählung daneben).
        woerter = re.findall(r"[a-z0-9-]+", s)
        ziel_id = woerter[-1] if woerter else ""
        return _roh("chat_uebernehmen", werkzeug="", thema=ziel_id)
    return None


def _erkenne_spaet(s: str, befehl: str) -> dict[str, Any] | None:
    m = _RE_MASTER.search(s)
    if m:
        return _roh("master_setzen", thema=m.group(3), rolle=m.group(4))
    m = _RE_WORKER.search(s)
    if m:
        return _roh("worker_setzen", thema=m.group(4), rolle=m.group(5))
    m = _RE_PRUEFER.search(s)
    if m:
        return _roh("pruefer_setzen", thema=m.group(3), wert=m.group(4))
    m = _RE_ARBEITSWEISE.search(s)
    if m:
        return _roh("arbeitsweise_setzen", thema=m.group(3), wert=m.group(4))
    m = _RE_ZIEL_SETZEN.search(befehl)
    if m:
        return _roh("ziel_setzen", thema=m.group(1).lower(), text=m.group(2).strip())
    m = _RE_NAECHSTER_SCHRITT.search(befehl)
    if m:
        return _roh("goal_schritt_setzen", thema=m.group(2).lower(), text=m.group(4).strip())
    return None


_ERKENNER = {"frueh": _erkenne_frueh, "mitte": _erkenne_mitte, "spaet": _erkenne_spaet}


def _schreibzweig(befehl: str, stufe: str) -> dict[str, Any] | None:
    return _ERKENNER[stufe](befehl.strip().lower(), befehl)


def einzelschritt_erkennen(text: str) -> dict[str, Any] | None:
    """Erkennt per Regex einen schreibenden Einzelschritt als ROHEN Schritt (`{"werkzeug", "args"}`); führt nichts aus.

    Der rohe Schritt läuft danach durch `orbi_planer.validieren`. Es gibt höchstens einen Schritt je Satz.
    """
    if not text or not text.strip():
        return None
    for stufe in ("frueh", "mitte", "spaet"):
        roh = _schreibzweig(text, stufe)
        if roh is not None:
            return roh
    return None


_RE_LESE_CHAT_INHALT = re.compile(r"\b(?:inhalt\s+(?:des|dieses)\s+chats?|worum\s+geht\s+es\s+in\s+diesem\s+chat|was\s+macht\s+der\s+chat|chat\s+inhalt)(?:\s+(?:von|für|bei)?\s*([a-zA-Z0-9\-_]+))?\b")
_RE_LESE_AKTIVE_CHATS = re.compile(
    r"\b(?:welche\s+chats?|aktive\s+chats?|was\s+ist\s+gerade\s+los|woran\s+wird\s+gearbeitet|wer\s+arbeitet|"
    r"was\s+arbeitet|welche\s+chats?\s+(?:laufen|arbeiten)|was\s+(?:macht|machen)\s+die(?:\s+(?:denn|genau|gerade|da|so))?(?:\s+(?:chats|agenten))?|"
    r"was\s+(?:genau\s+|denn\s+|da\s+|jetzt\s+|so\s+)*passiert|woran\s+arbeitet(?:\s+(?:der|die|das|er|sie|es))?|"
    r"welche\s+(?:harness(?:e|es)?|harniss(?:e|es)?)|(?:harness(?:e|es)?|harniss(?:e|es)?)\s+(?:arbeiten|laufen|sind\s+aktiv)|"
    r"was\s+l(?:ä|a)uft\s+(?:gerade\s+)?(?:bei|so)|"
    r"was\s+macht\s+(?:gerade\s+)?(?:hermes|claude|codex|antigravity|chatgpt|gemini))\b")
_RE_LESE_LIMIT = re.compile(
    r"\b(?:welche[rs]?\s+chats?\s+h(?:ä|a)ngt|h(?:ä|a)ngt\s+(?:ein(?:en)?\s+)?chats?|"
    r"(?:ins|im|am)\s+limit|limit\s+gelaufen|wer\s+ist\s+im\s+limit|"
    r"welche[rs]?\s+(?:chat|harness|harniss)\w*\s+(?:h(?:ä|a)ngt|ist\s+im\s+limit))\b")
_RE_LESE_SPERREN = re.compile(
    r"\b(?:im\s+lock|h(?:ä|a)ngt\s+(?:da\s+|gerade\s+)?(?:noch\s+)?(?:etwas|was|jemand)|was\s+h(?:ä|a)ngt|"
    r"welche\s+sperren|gesperrte?\s+(?:arbeiten|themen|chats)|liegen\s+geblieben|verwaiste\s+sperren|"
    r"was\s+ist\s+gesperrt)\b")
_RE_LESE_NEUE_CHATS = re.compile(r"\b(neue\s+chats|chats\s+finden|neue\s+themen|ungemeldete\s+chats|harness)\b")   # nennt Chat-Titel
_RE_LESE_GEDANKEN = re.compile(r"\b(?:gedanken|reasoning|denkprozess|was\s+plant)\s+(?:von|bei|für)?\s*([a-zA-Z0-9\-_]+)?\b")
_RE_LESE_LAGE = re.compile(r"\b(?:lage|lagebericht|briefing|situation|überblick|morgenlage|wie\s+sieht\s+es\s+aus|wie\s+ist\s+der\s+stand)\b")
_RE_LESE_THEMEN = re.compile(r"\b(?:welche\s+themen|themenliste|meine\s+themen|was\s+sind\s+meine\s+themen|welche\s+projekte\s+habe\s+ich|wie\s+viele\s+themen)\b")
_RE_LESE_FEHLER = re.compile(r"\b(?:was\s+ist\s+kaputt|läuft\s+alles|gibt\s+es\s+fehler|fehler|probleme|messfehler|welche\s+messungen\s+fehlen|was\s+funktioniert\s+gerade\s+nicht)\b")
_RE_LESE_NEUIGKEITEN = re.compile(r"\b(?:was\s+ist\s+neu|neuigkeiten|letzte\s+commits|was\s+hat\s+sich\s+geändert|aktuelle\s+änderungen|was\s+wurde\s+zuletzt\s+gearbeitet)\b")
_RE_LESE_PROTOKOLL = re.compile(
    r"\b(?:was\s+hast\s+du\s+(?:zuletzt\s+|gerade\s+|eben\s+|alles\s+)*(?:ge(?:ä|a)ndert|gemacht|getan|angestellt|ausgef(?:ü|u)hrt)|"
    r"was\s+hast\s+du\s+f(?:ü|u)r\s+mich\s+getan|(?:dein|das)\s+protokoll|änderungsprotokoll|"
    r"welche\s+(?:änderungen|aktionen)\s+hast\s+du\s+(?:gemacht|ausgef(?:ü|u)hrt))\b")
_RE_LESE_WANN_FREI = re.compile(
    r"\b(?:wann\s+ist\s+das\s+limit|wie\s+lange\s+noch\s+bis\s+zum\s+reset|limit\s+timer|wann\s+wieder\s+frei|"
    r"wann\s+ist\s+(?:codex|chatgpt|claude|hermes|gemini|antigravity)\s+wieder\s+frei|"
    r"wann\s+sind\s+(?:codex|chatgpt|claude|hermes|gemini|antigravity)\s+wieder\s+frei|reset\s+von)\b")
_RE_LESE_MASTER_PASSUNG = re.compile(
    r"\b(?:welche[rs]?\s+master\s+(?:passt|passen|stimmt|stimmen)|"
    r"(?:passt|passen)\s+(?:der\s+|die\s+)?master|"
    r"(?:stimmt|stimmen)\s+(?:der\s+|die\s+)?master|"
    r"wirklichkeit\s+der\s+master)\b")
_RE_LESE_OFFENE_FRAGEN = re.compile(
    r"\b(?:offene\s+(?:chats?|fragen|rückfragen|meldungen)|welche\s+chats?\s+warten|"
    r"blaue[rn]?\s+punkt(?:e|en)?|wer\s+wartet\s+auf\s+feedback)\b"
)
_RE_LESE_CHAT_DETAIL = re.compile(
    r"\b(?:was\s+(?:fragt|will|schreibt)\s+(?:der\s+)?chat(?:\s+(?:von|bei|für|zu))?\s+([a-zA-Z0-9\-_]+)|"
    r"chat[- ]?detail(?:\s+(?:von|für|zu))?\s+([a-zA-Z0-9\-_]+))\b"
)


def ist_lokaler_lesebefehl(text: str) -> bool:
    """Wahr für Befehle, deren Antwort Chat-Inhalte/-Titel enthält (`chat_inhalt_bericht`, `aktive_chats_bericht`,
    `chat_gedanken_vorlesen`). Diese Antworten werden lokal direkt gesprochen und gehen nie ans Modell (G9)."""
    s = (text or "").strip().lower()
    if not s:
        return False
    if _RE_LESE_OFFENE_FRAGEN.search(s) or _RE_LESE_CHAT_DETAIL.search(s):
        return True
    if _RE_LESE_CHAT_INHALT.search(s) or "inhalt des chats" in s or "inhalt dieses chats" in s:
        return True
    if _RE_LESE_AKTIVE_CHATS.search(s) or _RE_LESE_NEUE_CHATS.search(s):
        return True
    if _RE_LESE_SPERREN.search(s):
        return True
    if _RE_LESE_LIMIT.search(s):
        return True
    if _RE_LESE_LAGE.search(s) or _RE_LESE_THEMEN.search(s):
        return True
    if _RE_LESE_FEHLER.search(s) or _RE_LESE_NEUIGKEITEN.search(s):
        return True
    if _RE_LESE_PROTOKOLL.search(s):
        return True
    if _RE_LESE_WANN_FREI.search(s):
        return True
    if _RE_LESE_MASTER_PASSUNG.search(s):
        return True
    if _RE_LESE_GEDANKEN.search(s) or any(w in s for w in ("gedanken", "reasoning", "was plant", "denkprozess")):
        return True
    return False


def lesebefehl_name(text: str) -> str:
    """Kurzname des Lesebefehls, den `ist_lokaler_lesebefehl` für `text` trifft, sonst `"-"`.

    Gleiche Prüfreihenfolge und gleiche Muster wie `ist_lokaler_lesebefehl`; der Name ist ein festes
    Kennwort (für `orbi.log`), nie ein Teil des Wortlauts.
    """
    s = (text or "").strip().lower()
    if not s:
        return "-"
    if _RE_LESE_OFFENE_FRAGEN.search(s):
        return "offene_fragen"
    if _RE_LESE_CHAT_DETAIL.search(s):
        return "chat_detail"
    if _RE_LESE_CHAT_INHALT.search(s) or "inhalt des chats" in s or "inhalt dieses chats" in s:
        return "chat_inhalt"
    if _RE_LESE_AKTIVE_CHATS.search(s):
        return "aktive_chats"
    if _RE_LESE_NEUE_CHATS.search(s):
        return "neue_chats"
    if _RE_LESE_SPERREN.search(s):
        return "sperren"
    if _RE_LESE_LIMIT.search(s):
        return "limit"
    if _RE_LESE_LAGE.search(s):
        return "lage"
    if _RE_LESE_THEMEN.search(s):
        return "themen"
    if _RE_LESE_FEHLER.search(s):
        return "fehler"
    if _RE_LESE_NEUIGKEITEN.search(s):
        return "neuigkeiten"
    if _RE_LESE_PROTOKOLL.search(s):
        return "protokoll"
    if _RE_LESE_WANN_FREI.search(s):
        return "wann_frei"
    if _RE_LESE_MASTER_PASSUNG.search(s):
        return "master_passung"
    if _RE_LESE_GEDANKEN.search(s) or any(w in s for w in ("gedanken", "reasoning", "was plant", "denkprozess")):
        return "gedanken"
    return "-"


def kontingente_bericht() -> str:
    """Sprachbericht über Kontingente und Verbräuche (inkl. Antigravity)."""
    limits = signale.alle_limits_lesen()
    texte = []
    for lim in limits:
        titel = lim.titel
        if lim.fehler:
            texte.append(f"{titel}: {lim.fehler}.")
            continue
        fenster_str = ", ".join(
            f"{f.name}: neu, nicht gemessen" if f.zurueckgesetzt else f"{f.name}: {round(f.prozent)} %"
            for f in lim.fenster if f.prozent is not None
        )
        texte.append(f"{titel}: {fenster_str or 'aktiv'}.")
    return "Hier sind deine aktuellen Verbräuche: " + " ".join(texte)


def befehl_verarbeiten(befehl: str, on_ergebnis: Optional[Callable[[str], None]] = None) -> str:
    """Verarbeitet natürliche Sprach- und Textbefehle für OrbitDesk (nur lesend und bedienend).

    Liefert die Antwort als formatierten Text, der direkt von Klaus gesprochen werden kann. Schreibende Befehle
    (Thema/Rollen/Goals/Sync/Übergabe/Löschen/Neues Thema/Chat übernehmen) ändern hier NICHTS mehr: sie laufen über
    `einzelschritt_erkennen` bzw. den Planer der Orbi-Sitzung und brauchen Robins Bestätigung.
    `on_ergebnis` ist der Ausgabekanal für später eintreffende Recherche-Ergebnisse (siehe `recherche_mit_ack`).
    """
    s = befehl.strip().lower()
    if not s:
        return "Hallo Robin, ich habe dich leider nicht verstanden. Was soll ich tun?"

    # Schreibende Zweige (Thema umbenennen, Übergabe, neues Thema, löschen, Sync, Goal löschen): keine Ausführung.
    if _schreibzweig(befehl, "frueh") is not None:
        return BESTAETIGUNG_NOETIG

    # 1. Begrüßung / Identität
    if re.search(r"\b(hallo|hi|guten\s+tag|wer\s+bist\s+du|bist\s+du\s+da|orbi|jarvis)\b", s):
        return (
            "Hallo Robin! Ich bin Orbi, dein übergeordneter Co-Pilot und Chefsekretär in OrbitDesk. "
            "Ich steuere deine Oberfläche, verwalte alle Modelle, Themen und Quoten und habe die Vogelperspektive über alle Harnesse. "
            "Was möchtest du tun?"
        )

    # 2. Was läuft wo?
    if re.search(r"\b(was\s+läuft\s+wo|was\s+geht|status\s+aller|übersicht|was\s+machen\s+die\s+agenten)\b", s):
        return sprach_zentrale.was_laeuft_wo()

    # 2a. Lage / Briefing (gebündelte Momentaufnahme aus echten Daten)
    if _RE_LESE_LAGE.search(s):
        return sprach_zentrale.lage_bericht()

    # 2a2. Themenliste mit Master
    if _RE_LESE_THEMEN.search(s):
        return sprach_zentrale.themen_bericht()

    # 2b. Aktive / letzte Projekte & Aktivitäten
    if re.search(r"\b(letzte(n)?\s+projekte|kürzlich\s+aktiv|aktive\s+projekte|was\s+war\s+aktiv|welche\s+projekte\s+waren\s+aktiv|welche\s+waren\s+die\s+letzten)\b", s):
        if any(w in s for w in ("schau", "guck", "recherchier", "hintergrund", "prüf")):
            return recherche_mit_ack(s, sprach_zentrale.aktive_projekte_uebersicht, on_ergebnis)
        return sprach_zentrale.aktive_projekte_uebersicht()

    # 2c. Was wurde bei Thema X zuletzt bearbeitet / was ist zu tun?
    if re.search(r"\b(was\s+wurde\s+(?:da\s+)?zuletzt\s+bearbeitet|was\s+ist\s+(?:da\s+)?grad\s+zu\s+tun|stand\s+(?:von|bei))\b", s):
        th = sprach_zentrale.normalisiere_themaname(s)
        if any(w in s for w in ("schau", "guck", "recherchier", "hintergrund", "prüf")):
            return recherche_mit_ack(s, lambda: sprach_zentrale.projekt_aktivitaet_und_stand(th), on_ergebnis)
        return sprach_zentrale.projekt_aktivitaet_und_stand(th)

    # 2d. Explizite Recherche / Subagenten-Auftrag
    if re.search(r"\b(recherche|recherchier|schau\s+nach|guck\s+nach|hintergrund|prüfe\s+im\s+hintergrund|finde\s+heraus)\b", s):
        def _recherchieren():
            th = sprach_zentrale.normalisiere_themaname(s)
            if th:
                return sprach_zentrale.projekt_aktivitaet_und_stand(th)
            return sprach_zentrale.aktive_projekte_uebersicht()
        return recherche_mit_ack(s, _recherchieren, on_ergebnis)

    # 2e. Wer rechnet gerade? (Echte Live-Ausführung)
    if re.search(r"\b(wer\s+rechnet|welche\s+agenten\s+(?:führen|rechnen)|wer\s+ist\s+gerade\s+am\s+ausführen|wer\s+rechnet\s+gerade)\b", s):
        return sprach_zentrale.wer_arbeitet_gerade_bericht()

    # 2e2. Offene Chat-Rückfragen („Blauer Punkt“) & Detailabfrage
    if _RE_LESE_OFFENE_FRAGEN.search(s):
        return sprach_zentrale.offene_chats_fragen_bericht()
    m_detail = _RE_LESE_CHAT_DETAIL.search(s)
    if m_detail:
        th = (m_detail.group(1) or m_detail.group(2) or "").strip()
        return sprach_zentrale.chat_detail_bericht(th)

    # 2f. Chat-Inhalt (Was macht der Chat / Inhalt des Chats)
    m_inhalt = re.search(r"\b(?:inhalt\s+(?:des|dieses)\s+chats?|worum\s+geht\s+es\s+in\s+diesem\s+chat|was\s+macht\s+der\s+chat|chat\s+inhalt)(?:\s+(?:von|für|bei)?\s*([a-zA-Z0-9\-_]+))?\b", s)
    if m_inhalt or "inhalt des chats" in s or "inhalt dieses chats" in s:
        th = ""
        if m_inhalt and m_inhalt.group(1):
            th = m_inhalt.group(1).strip()
        return sprach_zentrale.chat_inhalt_bericht(th)

    # 2g. Aktive Chats aller Harnesse (ehrliche Live-Fassung seit v0.7.6)
    if _RE_LESE_AKTIVE_CHATS.search(s):
        return sprach_zentrale.aktive_chats_bericht()

    # 2g2. Hängende Arbeiten und liegen gebliebene Sperren
    if _RE_LESE_SPERREN.search(s):
        return sprach_zentrale.haengende_arbeiten_bericht()

    # 2g3. Chat im Limit / „Welcher Chat hängt bei ChatGPT/Codex?"
    if _RE_LESE_LIMIT.search(s):
        return sprach_zentrale.chat_haengt_bericht(befehl)

    # 2f. Gedanken / Reasoning vorlesen
    m_gedanken = re.search(r"\b(?:gedanken|reasoning|denkprozess|was\s+plant)\s+(?:von|bei|für)?\s*([a-zA-Z0-9\-_]+)?\b", s)
    if m_gedanken or any(w in s for w in ("gedanken", "reasoning", "was plant", "denkprozess")):
        th = ""
        if m_gedanken and m_gedanken.group(1):
            th = sprach_zentrale.normalisiere_themaname(m_gedanken.group(1))
        return sprach_zentrale.chat_gedanken_vorlesen(th)

    # 2g. Fenster nach vorne holen
    m_fenster = re.search(r"\b(?:hol(?:e)?|bring(?:e)?|zeig(?:e)?)\s+(?:das\s+)?(?:fenster\s+)?([a-zA-Z0-9\-_]+)\s+nach\s+vorne\b", s)
    if m_fenster or (("nach vorne" in s or "in den vordergrund" in s) and any(app in s for app in ("antigravity", "hermes", "chatgpt", "gemini", "claude", "terminal", "orbitdesk"))):
        app = m_fenster.group(1) if m_fenster else s
        return sprach_zentrale.fenster_nach_vorne_holen(app)

    # 2h. 4-Ecken-Terminals starten / kacheln
    if re.search(r"\b((?:öffne|starte)\s+terminals?|terminals?\s+(?:öffnen|starten)|quadranten|4\s+ecken|vier\s+ecken)\b", s):
        return sprach_zentrale.vier_ecken_terminals_starten(s)

    # 3. Blocker & Prüfungen
    if re.search(r"\b(blocker|prüfungen|was\s+steht\s+an|offene\s+arbeiten|wartegründe)\b", s):
        return sprach_zentrale.offene_pruefungen_und_blocker()

    # 4. Fragen an Robin (was muss ich tun?)
    if re.search(r"\b(fragen\s+an\s+mich|was\s+muss\s+ich\s+entscheiden|entscheidungen|meine\s+aufgaben|was\s+muss\s+ich\s+tun|was\s+liegt\s+bei\s+mir|brauchst\s+du\s+(?:et)?was\s+von\s+mir|was\s+hast\s+du\s+für\s+mich)\b", s):
        return sprach_zentrale.fragen_an_robin()

    # 4b. Fehler und fehlende Messungen (ehrlich vorlesen)
    if _RE_LESE_FEHLER.search(s):
        return sprach_zentrale.fehler_bericht()

    # 4c. Neuigkeiten: die letzten Commits
    if _RE_LESE_NEUIGKEITEN.search(s):
        return sprach_zentrale.neuigkeiten_bericht()

    # 4c2. Was hat Orbi selbst zuletzt geändert? (Entscheidungsprotokoll, lokal)
    if _RE_LESE_PROTOKOLL.search(s):
        return sprach_zentrale.protokoll_bericht()

    # 4d. Passen die Master zu den registrierten Chats?
    if _RE_LESE_MASTER_PASSUNG.search(s):
        return sprach_zentrale.master_wirklichkeit_bericht()

    # 5a. Limit-Timer & Wann wieder frei (bei genanntem Harness mit Fenstern und Reset-Zeiten)
    if _RE_LESE_WANN_FREI.search(s):
        if any(h in s for h in ("codex", "chatgpt", "claude", "hermes", "gemini", "antigravity")):
            return sprach_zentrale.wann_frei_bericht(befehl)
        return sprach_zentrale.limit_reset_bericht()

    # 5b. Wartende Tasks auf Limits
    if re.search(r"\b(welche\s+tasks\s+warten|wartende\s+chats|wer\s+wartet\s+auf\s+limit|wartende\s+tasks)\b", s):
        return sprach_zentrale.wartende_limit_tasks_bericht()

    # 5c. Kontingente & Verbräuche (inkl. Antigravity)
    if re.search(r"\b(kontingent|quoten|verbrauch|verbräuche|limits|wie\s+stehen\s+die\s+abos|antigravity|argon)\b", s):
        return kontingente_bericht()

    # 6. Budgets & Kosten
    if re.search(r"\b(budget|kosten|ausgaben|openrouter\s+kosten|foundry\s+kosten|was\s+kostet)\b", s):
        return kosten_budget.kosten_uebersicht()

    # 7. Neue Chats erkennen & auflisten
    if re.search(r"\b(neue\s+chats|chats\s+finden|neue\s+themen|ungemeldete\s+chats|harness)\b", s):
        bestehend = {p.thema for p in paare.lesen()}
        vorschlaege = chat_discovery.neue_themen_vorschlaege(bestehend)
        if not vorschlaege:
            return "Aktuell gibt es keine neuen unregistrierten Chats. Alle Harnesses sind synchronisiert."
        berichte = [f"{v.quelle.upper()}-Chat: {v.titel} (Vorschlag: {v.thema})" for v in vorschlaege[:5]]
        return f"Ich habe {len(vorschlaege)} neue Sitzungen gefunden: " + "; ".join(berichte) + ". Möchtest du einen davon übernehmen?"

    # 8. Neuen Chat übernehmen (schreibend: nur Bestätigungshinweis, Ausführung über Planer/Sitzung)
    if _schreibzweig(befehl, "mitte") is not None:
        return BESTAETIGUNG_NOETIG

    # 9./10a. Rollen, Arbeitsweise, Goals (schreibend: nur Bestätigungshinweis)
    if _schreibzweig(befehl, "spaet") is not None:
        return BESTAETIGUNG_NOETIG

    # 10b. Goal abfragen für Thema: z. B. "Was ist das Goal von typeFREE?"
    m_goal_abfrage = re.search(r"\b(goal|ziel|status)\s+(für|von|bei)\s+([a-z0-9-]+)\b", s)
    if m_goal_abfrage:
        thema = m_goal_abfrage.group(3)
        return sprach_zentrale.thema_ansage(thema)

    # 11. Allgemeines Einzelthema
    themen = [p.thema for p in paare.lesen()]
    for t in themen:
        norm_t = t.replace("-", " ")
        norm_no_hyphen = t.replace("-", "")
        if t in s or norm_t in s or norm_no_hyphen in s:
            if "bearbeitet" in s or "zu tun" in s or "aktiv" in s or "stand" in s:
                return sprach_zentrale.projekt_aktivitaet_und_stand(t)
            return sprach_zentrale.thema_ansage(t)
    if "personal" in s and ("agent" in s or "ai" in s):
        return sprach_zentrale.projekt_aktivitaet_und_stand("personal-ai-agent")

    # 12. Unbekannter Befehl: Hilfestellung geben
    return (
        f"Ich habe den Befehl verstanden, Robin. Du kannst mich fragen: "
        f"'Lage?', 'Welche Harnesse arbeiten?', 'Wann ist Codex wieder frei?', 'Welche Themen?', "
        f"'Was ist neu?', 'Gibt es Fehler?', 'Budgets?', 'Was hast du zuletzt geändert?', oder schreibend: "
        f"'Setze Ziel für typeFREE auf …', 'Setze Master bei typeFREE auf Codex'."
    )


# ─────────────────────────────────────────────────────────────────────────────
# Live-Anruf Zustandsautomat (Duplex Jarvis Session)
# ─────────────────────────────────────────────────────────────────────────────

class LiveAnrufZustand:
    BEREIT = "bereit"
    VERBINDEN = "verbinden"
    VERBUNDEN = "verbunden"
    HOEREN = "hoeren"
    DENKEN = "denken"
    SPRECHEN = "sprechen"
    AUFGELEGT = "aufgelegt"
    UNTERBROCHEN = "unterbrochen"


class JarvisLiveSession:
    """Repräsentiert eine interaktive Vollduplex-Sitzung mit Klaus."""

    def __init__(
        self,
        callback_zustand: Optional[Callable[[str, str], None]] = None,
        callback_pegel: Optional[Callable[[float], None]] = None,
        callback_transkript: Optional[Callable[[str, str], None]] = None,
        fokus_thema: str | None = None,
        fokus_provider: Optional[Callable[[], str | None]] = None,
    ) -> None:
        self.zustand: str = LiveAnrufZustand.BEREIT
        self.session_id: str = str(uuid.uuid4())[:8]
        self.callback_zustand: Optional[Callable[[str, str], None]] = callback_zustand
        self.callback_pegel: Optional[Callable[[float], None]] = callback_pegel
        self.callback_transkript: Optional[Callable[[str, str], None]] = callback_transkript
        self.fokus_thema: str | None = fokus_thema
        self.fokus_provider = fokus_provider
        self._aktiv: bool = False
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self.pipeline: FullDuplexVoicePipeline | None = None
        self.board_fn: Callable[[], dict] | None = None
        self._mic_stream = None

    def setze_fokus_thema(self, thema: str | None) -> None:
        self.fokus_thema = thema
        if self.pipeline is not None:
            self.pipeline.setze_fokus_thema(thema)

    def _setze_zustand(self, neuer_zustand: str, info: str = "") -> None:
        self.zustand = neuer_zustand
        if self.callback_zustand:
            try:
                self.callback_zustand(neuer_zustand, info)
            except Exception:
                pass

    def anruf_starten(self) -> str:
        """Startet den Live-Anruf mit Klaus."""
        self._aktiv = True
        self._setze_zustand(LiveAnrufZustand.VERBINDEN, "Verbindung wird aufgebaut …")
        threading.Thread(target=orbi_brain.vorwaermen, daemon=True).start()   # #391: erste Antwort ohne Startzeit

        # Pipeline im Event-Loop-Thread starten
        bereit_event = threading.Event()

        def _loop_runner() -> None:
            self._loop = asyncio.new_event_loop()
            asyncio.set_event_loop(self._loop)
            self.pipeline = FullDuplexVoicePipeline(
                loop=self._loop,
                klaus_engine_inst=klaus_engine,
                on_zustand_wechsel=self._setze_zustand,
                on_pegel=self.callback_pegel,
                on_transkript=self.callback_transkript,
                fokus_thema=self.fokus_thema,
                fokus_provider=self.fokus_provider,
            )
            self.pipeline.board_fn = self.board_fn
            self.pipeline.start()
            bereit_event.set()
            try:
                self._loop.run_forever()
            finally:
                self._loop.close()

        self._thread = threading.Thread(target=_loop_runner, daemon=True)
        self._thread.start()
        bereit_event.wait(timeout=2.0)

        # Optionales Audio-Eingabegerät öffnen
        if audio_laden():
            try:
                def _audio_callback(indata, frames, time_info, status):
                    pcm = bytes(indata)
                    pegel = berechne_rms_pegel(pcm)
                    if self.callback_pegel:
                        try:
                            self.callback_pegel(pegel)
                        except Exception:
                            pass
                    if self.pipeline:
                        self.pipeline.enqueue_mic_from_thread(pcm)

                self._mic_stream = sd.RawInputStream(
                    samplerate=16000,
                    channels=1,
                    dtype="int16",
                    blocksize=320,
                    callback=_audio_callback,
                )
                self._mic_stream.start()
            except Exception as err:
                logger.info("Audio-Input konnte nicht geöffnet werden (%s). Text-Modus aktiv.", err)
                self._mic_stream = None

        begruessung = (
            "Hallo Robin! Hier ist Orbi (vormals Jarvis). Dein OrbitDesk Voice Assistant ist live geschaltet. "
            "Ich habe alle 4 Harnesses im Blick. Was kann ich für dich tun?"
        )
        self._setze_zustand(LiveAnrufZustand.SPRECHEN, "Orbi spricht …")
        if self.pipeline is not None:
            self.pipeline.begruessung_beginnt()   # der Pegel der Begrüßung fließt nicht in die Ruhepegel-Eichung ein
        klaus_engine.sprechen(begruessung, async_play=True)
        self._setze_zustand(LiveAnrufZustand.HOEREN, "Orbi hört zu …")
        return begruessung

    def anruf_beenden(self) -> str:
        """Beendet den Live-Anruf und stoppt Audio sofort."""
        self._aktiv = False
        if self._mic_stream:
            try:
                self._mic_stream.stop()
                self._mic_stream.close()
            except Exception:
                pass
            self._mic_stream = None

        klaus_engine.stoppen()
        try:
            from . import orbi_sitzung
            orbi_sitzung.anruf_beenden()   # ausstehender Plan verfällt mit dem Anruf
        except Exception:
            pass
        threading.Thread(target=orbi_harness.auflegen, daemon=True).start()
        if self.pipeline:
            self.pipeline.stop()

        if self._loop and self._loop.is_running():
            self._loop.call_soon_threadsafe(self._loop.stop)

        self._setze_zustand(LiveAnrufZustand.AUFGELEGT, "Anruf beendet.")
        return "Anruf mit Orbi beendet."

    def eingabe_senden(self, text: str) -> str:
        """Verarbeitet eine gesprochene oder getippte Anweisung während des Anrufs.

        Läuft über den einen Eingang `orbi_sitzung.antworten` (Bestätigung, Planer, Gedächtnis). Hinweis: Die
        Oberfläche nutzt diesen Weg derzeit nicht (Live-Anruf: `_text_input_loop`, Textfeld: `uebersicht`); er bleibt
        trotzdem über die Sitzung abgesichert.
        """
        if not text.strip():
            return ""

        # Barge-In falls Klaus gerade noch redet
        klaus_engine.stoppen()
        self._setze_zustand(LiveAnrufZustand.DENKEN, "Orbi denkt nach …")

        from . import orbi_sitzung   # später Import: orbi_sitzung importiert dieses Modul

        saetze: list[str] = []
        antwort = orbi_sitzung.antworten(text, saetze.append, None)
        lokal = any(isinstance(s, NurLokal) for s in saetze)
        antwort = " ".join(saetze) or antwort
        antwort = NurLokal(antwort) if lokal else antwort

        self._setze_zustand(LiveAnrufZustand.SPRECHEN, "Orbi antwortet …")
        klaus_engine.sprechen(antwort, async_play=True)
        self._setze_zustand(LiveAnrufZustand.HOEREN, "Orbi hört zu …")
        return antwort
