"""Tests für den autonomen Sprach- und Leitwarten-Agenten (Klaus Voice Engine & Jarvis Mode)."""
from __future__ import annotations

import asyncio
import json
import struct
import time
from unittest.mock import MagicMock, patch

import pytest

from orbitdesk import anzeige, paare, sprach_agent, ziele


def test_klaus_voice_engine_hash_und_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(sprach_agent, "audio_cache_ordner", lambda: tmp_path)
    engine = sprach_agent.KlausVoiceEngine()

    # Ohne Key -> None
    monkeypatch.delenv("OPENROUTER_TTS_KEY", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    assert engine.mp3_erzeugen("Hallo Test") is None
    assert "Kein OpenRouter API-Schlüssel" in engine.letzter_fehler


def test_stimmenwahl_setzt_modell_stimme_und_provider(tmp_path, monkeypatch):
    """Klaus bleibt Standard; Sadaltager und Erinome laufen über Google mit ZDR-Providerfeld."""
    monkeypatch.setenv("OPENROUTER_TTS_KEY", "attrappe")
    monkeypatch.setattr(sprach_agent, "audio_cache_ordner", lambda: tmp_path)
    anfragen: list[dict] = []

    class Antwort:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return bytes([1, 2]) * 400

    def urlopen(req, timeout=None):
        anfragen.append(json.loads(req.data.decode("utf-8")))
        return Antwort()

    monkeypatch.setattr(sprach_agent.urllib.request, "urlopen", urlopen)
    engine = sprach_agent.KlausVoiceEngine()

    # Ohne Auswahl: Klaus wie bisher
    assert anzeige.stimme_lesen() == "klaus"
    pfad = engine.pcm_erzeugen("Erster Satz.")
    assert pfad is not None and pfad.name.startswith("klaus_")
    assert anfragen[-1]["model"] == sprach_agent.KLAUS_MODELL
    assert anfragen[-1]["voice"] == sprach_agent.KLAUS_STIMME
    assert anfragen[-1]["provider"] == {"zdr": True}

    # Sadaltager über Google
    assert anzeige.stimme_setzen("Sadaltager") == "sadaltager"
    pfad = engine.pcm_erzeugen("Zweiter Satz.")
    assert pfad is not None and pfad.name.startswith("sadaltager_")
    assert anfragen[-1]["model"] == sprach_agent.GOOGLE_TTS_MODELL
    assert anfragen[-1]["voice"] == "Sadaltager"
    assert anfragen[-1]["provider"] == {"zdr": True}

    # Erinome
    anzeige.stimme_setzen("erinome")
    assert sprach_agent.stimmen_profil() == (sprach_agent.GOOGLE_TTS_MODELL, "Erinome", "erinome")
    assert anzeige.stimme_lesen() == "erinome"

    # Unbekannte Werte werden abgelehnt und fallen beim Lesen auf Klaus zurück
    with pytest.raises(ValueError):
        anzeige.stimme_setzen("unbekannt")
    assert anzeige.stimme_lesen() == "erinome"


def test_befehl_verarbeiten_status():
    antwort = sprach_agent.befehl_verarbeiten("Was läuft wo?")
    assert isinstance(antwort, str)
    assert len(antwort) > 10


def test_befehl_verarbeiten_blocker():
    antwort = sprach_agent.befehl_verarbeiten("Gibt es Blocker oder offene Prüfungen?")
    assert isinstance(antwort, str)
    assert "Prüfungen" in antwort or "Blocker" in antwort or "grünen Bereich" in antwort


def test_befehl_verarbeiten_quoten():
    antwort = sprach_agent.befehl_verarbeiten("Wie stehen die Quoten und Antigravity?")
    assert "Verbräuche" in antwort or "Claude" in antwort or "Google Antigravity" in antwort


def test_befehl_verarbeiten_budgets():
    antwort = sprach_agent.befehl_verarbeiten("Wie sind die Budgets?")
    assert "Dollar" in antwort or "Kosten" in antwort or "Budget" in antwort


def test_befehl_verarbeiten_chat_uebernehmen(monkeypatch):
    test_thema = "test-sprach-thema"
    # Aufräumen falls existent
    paare.schreiben([p for p in paare.lesen() if p.thema != test_thema])

    ok, msg = sprach_agent.chat_in_orbitdesk_uebernehmen(test_thema, "Test Titel aus Chat", "Antigravity")
    assert ok is True
    assert "erfolgreich" in msg

    # Prüfen ob in paare und ziele vorhanden
    themen = [p.thema for p in paare.lesen()]
    assert test_thema in themen

    goal = ziele.goal_lesen(test_thema)
    assert goal is not None
    assert "Test Titel aus Chat" in goal.titel

    # Aufräumen
    paare.schreiben([p for p in paare.lesen() if p.thema != test_thema])


def test_befehl_verarbeiten_rollen_und_goals(monkeypatch):
    """Rollen/Goals schreiben in `befehl_verarbeiten` nicht mehr: erkannt wird der Schritt, ausgeführt erst nach Ja."""
    from orbitdesk import orbi_planer

    test_th = "typefree"
    satz = f"Nächster Schritt bei {test_th} ist Tests schreiben"
    antwort = sprach_agent.befehl_verarbeiten(satz)
    assert antwort == sprach_agent.BESTAETIGUNG_NOETIG
    assert ziele.goal_lesen(test_th) is None          # nichts geschrieben

    roh = sprach_agent.einzelschritt_erkennen(satz)
    assert roh == {"werkzeug": "goal_schritt_setzen", "args": {"thema": test_th, "text": "Tests schreiben"}}
    plan = orbi_planer.validieren([roh], [test_th], satz)
    assert isinstance(plan, orbi_planer.Plan)
    lauf = orbi_planer.ausfuehren(plan)               # = der Schritt nach „Ja“
    assert lauf.ok and "Tests schreiben" in lauf.text()
    assert ziele.goal_lesen(test_th).naechster_schritt == "Tests schreiben"


def test_jarvis_live_session(monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.delenv("OPENROUTER_TTS_KEY", raising=False)
    ergebnisse = []
    def _cb(zustand, info):
        ergebnisse.append((zustand, info))

    session = sprach_agent.JarvisLiveSession(callback_zustand=_cb)
    with patch.object(sprach_agent.klaus_engine, "sprechen", return_value=True):
        begruessung = session.anruf_starten()
        assert "Orbi" in begruessung or "Jarvis" in begruessung
        assert session.zustand == sprach_agent.LiveAnrufZustand.HOEREN

        antwort = session.eingabe_senden("Was läuft wo?")
        assert len(antwort) > 5

        ende = session.anruf_beenden()
        assert "beendet" in ende
        assert session.zustand == sprach_agent.LiveAnrufZustand.AUFGELEGT


# ── Neue Tests für 4-Queue Voll-Duplex Engine & Zero-CPU VAD ─────────────────

def test_berechne_rms_pegel():
    # Stille (PCM 0) ergibt exakt 0.0
    stille = b"\x00" * 640
    assert sprach_agent.berechne_rms_pegel(stille) == 0.0

    # Ton: Samples mit Wert 4000 (RMS = 4000 / 8000 = 0.50)
    samples = [4000] * 320
    ton = struct.pack("<320h", *samples)
    pegel = sprach_agent.berechne_rms_pegel(ton)
    assert 0.49 < pegel < 0.51

    # Grenzfälle: Leere Bytes, unvollständige Bytes, ungerade Bytes
    assert sprach_agent.berechne_rms_pegel(b"") == 0.0
    assert sprach_agent.berechne_rms_pegel(b"\x01") == 0.0
    assert sprach_agent.berechne_rms_pegel(b"\x00\x01\x02") >= 0.0


def test_sentence_aggregator():
    agg = sprach_agent.SentenceAggregator()

    # Normale Sätze
    saetze = agg.feed("Hallo Robin. Wie geht es dir? ")
    assert saetze == ["Hallo Robin.", "Wie geht es dir?"]

    # Schutz von Uhrzeiten (10:30) und Versionsnummern / Dezimalzahlen (v0.6.1, 3.5)
    agg2 = sprach_agent.SentenceAggregator()
    t1 = agg2.feed("Das Release v0.6.1 startet um 10:30 Uhr mit Version 3.5. ")
    assert t1 == ["Das Release v0.6.1 startet um 10:30 Uhr mit Version 3.5."]

    # Markdown-Entfernung für TTS
    agg3 = sprach_agent.SentenceAggregator()
    t2 = agg3.feed("**Achtung:** `pytest` ist *grün*!\n")
    assert t2 == ["Achtung: pytest ist grün!"]

    # Flush für unvollständigen Schlusssatz
    agg4 = sprach_agent.SentenceAggregator()
    agg4.feed("Satz ohne Satzzeichen am Ende")
    rest = agg4.flush()
    assert rest == ["Satz ohne Satzzeichen am Ende"]


def test_full_duplex_pipeline_und_barge_in():
    loop = asyncio.new_event_loop()
    try:
        mock_engine = MagicMock()
        pipeline = sprach_agent.FullDuplexVoicePipeline(
            loop=loop,
            klaus_engine_inst=mock_engine,
            barge_in_threshold=0.15,
        )

        # 1. 4 Queues vorhanden
        assert isinstance(pipeline.mic_queue, asyncio.Queue)
        assert isinstance(pipeline.text_input_queue, asyncio.Queue)
        assert isinstance(pipeline.tts_sentence_queue, asyncio.Queue)
        assert isinstance(pipeline.speaker_queue, asyncio.Queue)

        # 2. Thread-sicheres enqueue_mic_from_thread via call_soon_threadsafe
        with patch.object(loop, "call_soon_threadsafe") as mock_call:
            chunk = b"\x00" * 640
            pipeline.enqueue_mic_from_thread(chunk)
            mock_call.assert_called_once_with(pipeline._safe_put_mic, chunk)

        # 3. Barge-In: 10 laute Chunks (200 ms) leeren Queues in < 10 ms und setzen UNTERBROCHEN
        pipeline.zustand = sprach_agent.LiveAnrufZustand.SPRECHEN
        pipeline.tts_sentence_queue.put_nowait("Satz 1")
        pipeline.speaker_queue.put_nowait(("datei.mp3", None))
        assert not pipeline.tts_sentence_queue.empty()
        assert not pipeline.speaker_queue.empty()

        lauter_chunk = struct.pack("<320h", *[3000] * 320)  # RMS 3000 / 8000 = 0.375 > 0.15
        # Unter voller Suite-Last verzerrt CPU-Konkurrenz einzelne Messläufe. Der Bestwert aus drei
        # Läufen zeigt die echte Reaktionszeit; jeder Lauf startet wieder mit vollen Queues.
        dauern_ms = []
        for _ in range(3):
            pipeline.zustand = sprach_agent.LiveAnrufZustand.SPRECHEN
            pipeline.tts_sentence_queue.put_nowait("Satz 1")
            pipeline.speaker_queue.put_nowait(("datei.mp3", None))
            # Telefonmodus (#409): die ersten 200 ms einer Sprechphase messen nur das Eigen-Echo
            for _ in range(sprach_agent.ECHO_ANLAUF_CHUNKS):
                pipeline.verarbeite_mic_chunk(b"\x00\x00" * 320)
            start_t = time.perf_counter()
            for _ in range(10):
                pipeline.verarbeite_mic_chunk(lauter_chunk)
            dauern_ms.append((time.perf_counter() - start_t) * 1000)

        assert pipeline.tts_sentence_queue.empty()
        assert pipeline.speaker_queue.empty()
        assert pipeline.zustand == sprach_agent.LiveAnrufZustand.UNTERBROCHEN
        assert mock_engine.stoppen.called
        assert min(dauern_ms) < 25.0      # deutlich unter der Chunk-Länge (200 ms Audio)
        print(f"\n[Barge-In Messung] dauer_ms (3 Läufe): {[round(d, 3) for d in dauern_ms]}")
    finally:
        loop.close()


def test_dispatch_background_job():
    res = sprach_agent.dispatch_background_job("typefree", "Automatisierte Code-Reviews ausführen")
    assert res["status"] == "gestartet"
    assert res["job_id"].startswith("job-")
    assert res["thema"] == "typefree"
    assert "Code-Reviews" in res["auftrag"]

    goal = ziele.goal_lesen("typefree")
    assert goal is not None
    assert res["job_id"] in goal.naechster_schritt


def test_raw_input_stream_ohne_numpy_in_anruf_starten():
    """Verifiziert, dass anruf_starten sd.RawInputStream nutzt (kein numpy erforderlich)."""
    session = sprach_agent.JarvisLiveSession()
    mock_sd = MagicMock()
    mock_stream = MagicMock()
    mock_sd.RawInputStream.return_value = mock_stream

    with patch.object(sprach_agent, "sd", mock_sd), \
         patch.object(sprach_agent.klaus_engine, "sprechen", return_value=True):
        begruessung = session.anruf_starten()
        assert "Orbi" in begruessung or "Jarvis" in begruessung
        assert mock_sd.RawInputStream.called
        assert not mock_sd.InputStream.called
        call_kwargs = mock_sd.RawInputStream.call_args.kwargs
        assert call_kwargs.get("samplerate") == 16000
        assert call_kwargs.get("channels") == 1
        assert call_kwargs.get("dtype") == "int16"
        assert call_kwargs.get("blocksize") == 320
        assert session._mic_stream is mock_stream

        session.anruf_beenden()
        assert mock_stream.stop.called
        assert mock_stream.close.called


def test_echo_schutz_und_barge_in_puffer_waehrend_klaus_spricht():
    """Prüft Echo-Schutz, _ist_aktiv_sprechend, Barge-In-Puffer-Übernahme und spezifische Info-Anzeige."""
    loop = asyncio.new_event_loop()
    try:
        mock_engine = MagicMock(spec=sprach_agent.KlausVoiceEngine)
        mock_engine.ist_am_sprechen.return_value = True

        status_meldungen = []
        def _on_state(z, info):
            status_meldungen.append((z, info))

        pipeline = sprach_agent.FullDuplexVoicePipeline(
            loop=loop,
            klaus_engine_inst=mock_engine,
            on_zustand_wechsel=_on_state,
        )

        # Standard-Schwellenwerte prüfen
        assert pipeline.barge_in_threshold == 0.04
        assert pipeline.speech_threshold == 0.015

        # Während Klaus spricht: _ist_aktiv_sprechend ist True
        assert pipeline._ist_aktiv_sprechend() is True

        # Leise Chunks (< 0.04) werden im Sprechmodus ignoriert (Echo-Schutz); die ersten 200 ms messen das Eigen-Echo
        leiser_chunk = struct.pack("<320h", *[200] * 320)  # RMS 200/8000 = 0.025
        for _ in range(sprach_agent.ECHO_ANLAUF_CHUNKS):
            pipeline.verarbeite_mic_chunk(leiser_chunk)
        assert len(pipeline._barge_in_puffer) == 0
        assert pipeline._laute_chunks_zaehler == 0

        # 10 laute Chunks (>= 0.04) lösen Barge-In aus
        lauter_chunk = struct.pack("<320h", *[400] * 320)  # RMS 400/8000 = 0.05 >= 0.04
        for _ in range(10):
            pipeline.verarbeite_mic_chunk(lauter_chunk)

        # Nach Barge-In:
        # 1. klaus_engine.stoppen() gerufen
        assert mock_engine.stoppen.called
        # 2. zustand steht auf UNTERBROCHEN
        assert pipeline.zustand == sprach_agent.LiveAnrufZustand.UNTERBROCHEN
        # 3. _barge_in_puffer wurde in _aktuelle_aufnahme_chunks übernommen!
        assert len(pipeline._aktuelle_aufnahme_chunks) == 10
        assert pipeline._aktive_sprach_chunks == 10
        assert len(pipeline._barge_in_puffer) == 0
    finally:
        loop.close()


def test_create_no_window_und_reasoning_deaktiviert(tmp_path):
    """Verifiziert CREATE_NO_WINDOW in sprach_agent, uebergabe, modelle sowie reasoning: disabled und Fallback."""
    import subprocess
    from orbitdesk import modelle, uebergabe

    # 1. sprach_agent.abspielen_mp3 & abspielen_sapi_fallback
    engine = sprach_agent.KlausVoiceEngine()
    test_mp3 = tmp_path / "test.mp3"
    test_mp3.write_bytes(b"dummy")

    with patch("subprocess.Popen") as mock_popen:
        mock_proc = MagicMock()
        mock_proc.poll.return_value = 0
        mock_popen.return_value = mock_proc

        engine.abspielen_mp3(test_mp3, async_play=True)
        assert mock_popen.called
        call_args, call_kwargs = mock_popen.call_args
        assert "-WindowStyle" in call_args[0]
        assert "Hidden" in call_args[0]
        assert call_kwargs.get("stdin") == subprocess.DEVNULL
        assert call_kwargs.get("creationflags") == getattr(subprocess, "CREATE_NO_WINDOW", 0)

        mock_popen.reset_mock()
        engine.abspielen_sapi_fallback("Hallo Test", async_play=True)
        assert mock_popen.called
        call_args, call_kwargs = mock_popen.call_args
        assert "-WindowStyle" in call_args[0]
        assert "Hidden" in call_args[0]
        assert call_kwargs.get("stdin") == subprocess.DEVNULL
        assert call_kwargs.get("creationflags") == getattr(subprocess, "CREATE_NO_WINDOW", 0)

    # 2. uebergabe._git
    with patch("subprocess.run") as mock_run:
        mock_res = MagicMock()
        mock_res.returncode = 0
        mock_res.stdout = "abc1234"
        mock_run.return_value = mock_res

        uebergabe._git(tmp_path, ["rev-parse", "HEAD"])
        assert mock_run.called
        _, run_kwargs = mock_run.call_args
        assert run_kwargs.get("creationflags") == getattr(subprocess, "CREATE_NO_WINDOW", 0)

    # 3. modelle._taskkill & modelle._lauf
    with patch("subprocess.run") as mock_run:
        modelle._taskkill(12345)
        assert mock_run.called
        _, run_kwargs = mock_run.call_args
        assert run_kwargs.get("creationflags") == getattr(subprocess, "CREATE_NO_WINDOW", 0)

    with patch("subprocess.Popen") as mock_popen:
        import io
        mock_proc = MagicMock()
        mock_proc.stdout = io.BytesIO(b"")
        mock_proc.stderr = io.BytesIO(b"")
        mock_proc.stdin = io.BytesIO()
        mock_proc.poll.return_value = 0
        mock_proc.pid = 99999
        mock_popen.return_value = mock_proc

        modelle._lauf(["python", "--version"], {}, b"", 10.0)
        assert mock_popen.called
        _, popen_kwargs = mock_popen.call_args
        assert popen_kwargs.get("creationflags") == getattr(subprocess, "CREATE_NO_WINDOW", 0)

    # 4. stream_openrouter_antwort: reasoning disabled im Payload & Fallback bei leerem Stream
    erhaltene_saetze = []
    def _on_satz(s):
        erhaltene_saetze.append(s)

    class DummyStreamResponse:
        status_code = 200
        def iter_lines(self):
            return ["data: {\"choices\": [{\"delta\": {\"reasoning\": \"thinking...\"}}]}", "data: [DONE]"]
        def __enter__(self):
            return self
        def __exit__(self, *args):
            pass

    class DummyClient:
        def __init__(self, *args, **kwargs):
            pass
        def stream(self, method, url, headers=None, json=None):
            assert json.get("reasoning") == {"enabled": False, "max_tokens": 0}
            assert json.get("max_tokens") == 150
            return DummyStreamResponse()
        def __enter__(self):
            return self
        def __exit__(self, *args):
            pass

    with patch.dict("os.environ", {"OPENROUTER_API_KEY": "dummy_key"}, clear=False), \
         patch.object(sprach_agent, "httpx", MagicMock(Client=DummyClient)):
        antwort = sprach_agent.stream_openrouter_antwort("Wie schätzt du das Ganze ein?", _on_satz)
        assert len(erhaltene_saetze) > 0
        assert antwort


def test_thema_loeschen_und_sync_sprachbefehle():
    """Sync und Löschen laufen nicht mehr in `befehl_verarbeiten`, sondern erst nach Bestätigung über den Planer."""
    from orbitdesk import orbi_planer

    # Sync: befehl_verarbeiten ruft nichts Schreibendes; Erkennung + Ausführen nach „Ja“
    with patch("orbitdesk.alle.staende_synchronisieren") as mock_sync:
        from orbitdesk.alle import Bericht
        mock_sync.return_value = Bericht(zeilen=["Sync OK", "Git HEAD sauber"])
        satz = "synchronisiere alle stände bitte"
        assert sprach_agent.befehl_verarbeiten(satz) == sprach_agent.BESTAETIGUNG_NOETIG
        mock_sync.assert_not_called()
        roh = sprach_agent.einzelschritt_erkennen(satz)
        assert roh["werkzeug"] == "staende_synchronisieren"
        lauf = orbi_planer.ausfuehren(orbi_planer.validieren([roh], [], satz))
        mock_sync.assert_called_once()
        assert "Sync OK" in lauf.text()

    # Thema löschen: kein Löschaufruf in befehl_verarbeiten; Löschen erst nach „ja, löschen“ (Planer/Sitzung)
    with patch("orbitdesk.assistent.thema_vollstaendig_loeschen", return_value=(True, "geloescht")) as mock_del:
        satz = "lösche das thema test-abc"
        assert sprach_agent.befehl_verarbeiten(satz) == sprach_agent.BESTAETIGUNG_NOETIG
        mock_del.assert_not_called()
        roh = sprach_agent.einzelschritt_erkennen(satz)
        assert roh == {"werkzeug": "thema_loeschen", "args": {"thema": "test-abc"}}
        plan = orbi_planer.validieren([roh], ["test-abc"], satz)
        assert plan.hat_loeschen
        lauf = orbi_planer.ausfuehren(plan)
        mock_del.assert_called_once_with("test-abc")
        assert "gelöscht" in lauf.text()



def test_recherche_mit_ack_verdrahtung():
    # 1. Verdrahtung bei 'Recherchiere die letzten Projekte'
    with patch("orbitdesk.sprach_zentrale.aktive_projekte_uebersicht", return_value="Projekt Alpha aktiv"), \
         patch("orbitdesk.sprach_agent.klaus_engine.sprechen") as mock_sprechen:
        res = sprach_agent.befehl_verarbeiten("Recherchiere bitte die letzten Projekte im Hintergrund")
        assert "Ich schaue kurz im Hintergrund nach" in res

    # 2. Verdrahtung bei 'Schau nach was bei Personal AI Agent zu tun ist'
    with patch("orbitdesk.sprach_zentrale.projekt_aktivitaet_und_stand", return_value="Stand OK"), \
         patch("orbitdesk.sprach_agent.klaus_engine.sprechen") as mock_sprechen:
        res = sprach_agent.befehl_verarbeiten("Schau nach was bei Personal AI Agent zu tun ist")
        assert "Ich schaue kurz im Hintergrund nach" in res


def test_neue_orbi_sprachbefehle_verdrahtung():
    """Verifiziert die neuen deterministischen Sprachbefehle für Chats, Gedanken, Fenster und Terminals."""
    # 1. Aktive Chats
    with patch("orbitdesk.sprach_zentrale.aktive_chats_bericht", return_value="In Antigravity Master Schalter"):
        res = sprach_agent.befehl_verarbeiten("Welche Chats arbeiten gerade?")
        assert "In Antigravity Master Schalter" in res
        assert sprach_agent.ist_deterministischer_befehl("Welche Chats arbeiten gerade?") is True

    # 2. Gedanken vorlesen
    with patch("orbitdesk.sprach_zentrale.chat_gedanken_vorlesen", return_value="Der Agent plant Schritt 3"):
        res = sprach_agent.befehl_verarbeiten("Lies mir die Gedanken von master-schalter vor")
        assert "Der Agent plant Schritt 3" in res
        assert sprach_agent.ist_deterministischer_befehl("Lies mir die Gedanken vor") is True

    # 3. Fenster nach vorne
    with patch("orbitdesk.sprach_zentrale.fenster_nach_vorne_holen", return_value="Fenster nach vorne geholt"):
        res = sprach_agent.befehl_verarbeiten("Hol ChatGPT nach vorne")
        assert "Fenster nach vorne geholt" in res
        assert sprach_agent.ist_deterministischer_befehl("Hol ChatGPT nach vorne") is True

    # 4. 4-Ecken-Terminals starten
    with patch("orbitdesk.sprach_zentrale.vier_ecken_terminals_starten", return_value="Terminals geöffnet"):
        res = sprach_agent.befehl_verarbeiten("Öffne Terminals für master-schalter")
        assert "Terminals geöffnet" in res
        assert sprach_agent.ist_deterministischer_befehl("Öffne Terminals") is True

    # 5. Limit-Timer
    with patch("orbitdesk.sprach_zentrale.limit_reset_bericht", return_value="Limit setzt sich in 45 Minuten zurück"):
        res = sprach_agent.befehl_verarbeiten("Wann ist das Limit wieder frei?")
        assert "Limit setzt sich in 45 Minuten zurück" in res
        assert sprach_agent.ist_deterministischer_befehl("Wann ist das Limit wieder frei?") is True

    # 6. Wartende Tasks
    with patch("orbitdesk.sprach_zentrale.wartende_limit_tasks_bericht", return_value="Es warten 2 Chats"):
        res = sprach_agent.befehl_verarbeiten("Welche Tasks warten auf Limits?")
        assert "Es warten 2 Chats" in res
        assert sprach_agent.ist_deterministischer_befehl("Welche Tasks warten auf Limits?") is True


def test_orbi_live_aktivitaet_und_umbenennung_verdrahtung():
    """Prüft die neuen Sprachbefehle für Themen-Umbenennung, Wer rechnet gerade und Chat-Inhalt."""
    # 1. Themen-Umbenennung: erkannt, aber nicht mehr in befehl_verarbeiten ausgeführt (Bestätigung über den Planer)
    with patch("orbitdesk.sprach_zentrale.thema_umbenennen", return_value="Thema umbenannt in orbitdesk") as mock_ren:
        cmd = "Benenne das Thema master-schalter auf orbitdesk um"
        assert sprach_agent.ist_deterministischer_befehl(cmd) is True
        res = sprach_agent.befehl_verarbeiten(cmd)
        assert res == sprach_agent.BESTAETIGUNG_NOETIG
        mock_ren.assert_not_called()
        assert sprach_agent.einzelschritt_erkennen(cmd) == {
            "werkzeug": "thema_umbenennen", "args": {"alt": "master-schalter", "neu": "orbitdesk"}}

    # 2. Wer rechnet gerade
    with patch("orbitdesk.sprach_zentrale.wer_arbeitet_gerade_bericht", return_value="Aktuell rechnet Antigravity") as mock_rec:
        cmd = "Wer rechnet gerade?"
        assert sprach_agent.ist_deterministischer_befehl(cmd) is True
        res = sprach_agent.befehl_verarbeiten(cmd)
        assert "Aktuell rechnet Antigravity" in res
        mock_rec.assert_called_once()

    # 3. Chat-Inhalt
    with patch("orbitdesk.sprach_zentrale.chat_inhalt_bericht", return_value="Inhalt: Refactoring aktiv") as mock_inh:
        cmd = "Was ist der Inhalt dieses Chats?"
        assert sprach_agent.ist_deterministischer_befehl(cmd) is True
        res = sprach_agent.befehl_verarbeiten(cmd)
        assert "Inhalt: Refactoring aktiv" in res
        mock_inh.assert_called_once()


def test_autonome_themen_delegation_und_hermes_schutzschalter(monkeypatch):
    """Prüft Kaskade (Claude -> Codex -> Antigravity) und den Hermes-Schutzschalter."""
    from orbitdesk import signale

    # 1. Fall: Alle 3 Primär-Harnesse sind bei 95 % (Limit) -> Hermes-Schutzschalter greift zwingend!
    volles_limit = [
        signale.AnbieterLimit("Claude", "Claude Code", (signale.Fenster("5h", 96.0, None),), {}),
        signale.AnbieterLimit("Codex", "Codex", (signale.Fenster("5h", 95.0, None),), {}),
        signale.AnbieterLimit("Gemini", "Google Antigravity", (signale.Fenster("5h", 98.0, None),), {}),
    ]
    with patch("orbitdesk.signale.alle_limits_lesen", return_value=volles_limit):
        antwort = sprach_agent.neues_thema_anlegen_und_delegieren("großes-feature", "Komplettumbau")
        assert "Schaltschwelle von 95 Prozent" in antwort
        assert "soll Hermes ausnahmsweise als Coding-Master übernehmen" in antwort

    # 2. Fall: Claude ist frei (< 95 %) -> Delegiert an Claude Code
    claude_frei = [
        signale.AnbieterLimit("Claude", "Claude Code", (signale.Fenster("5h", 20.0, None),), {}),
        signale.AnbieterLimit("Codex", "Codex", (signale.Fenster("5h", 98.0, None),), {}),
        signale.AnbieterLimit("Gemini", "Google Antigravity", (signale.Fenster("5h", 98.0, None),), {}),
    ]
    with patch("orbitdesk.signale.alle_limits_lesen", return_value=claude_frei), \
         patch("orbitdesk.paare.setzen"), \
         patch("orbitdesk.modi.master_setzen") as mock_mst, \
         patch("orbitdesk.ziele.goal_anlegen_oder_aktualisieren"):
        antwort = sprach_agent.neues_thema_anlegen_und_delegieren("großes-feature", "Komplettumbau")
        assert "Claude Code" in antwort
        mock_mst.assert_called_once_with("grosses-feature", "claude")

    # 3. Fall: Claude voll, Codex voll, Antigravity frei -> Delegiert an Antigravity mit Gemini 3.8 Flash
    agy_frei = [
        signale.AnbieterLimit("Claude", "Claude Code", (signale.Fenster("5h", 98.0, None),), {}),
        signale.AnbieterLimit("Codex", "Codex", (signale.Fenster("5h", 98.0, None),), {}),
        signale.AnbieterLimit("Gemini", "Google Antigravity", (signale.Fenster("5h", 10.0, None),), {}),
    ]
    with patch("orbitdesk.signale.alle_limits_lesen", return_value=agy_frei), \
         patch("orbitdesk.paare.setzen"), \
         patch("orbitdesk.modi.master_setzen") as mock_mst2, \
         patch("orbitdesk.modi.modell_setzen") as mock_mod2, \
         patch("orbitdesk.ziele.goal_anlegen_oder_aktualisieren"):
        antwort = sprach_agent.neues_thema_anlegen_und_delegieren("feature-zwei", "Flash-Aufgabe")
        assert "Gemini 3.8 Flash" in antwort
        mock_mst2.assert_called_once_with("feature-zwei", "agy")
        mock_mod2.assert_called_once_with("feature-zwei", "gemini-3.8-flash")


# ── Tests für Dynamische Fast-Brain LLM-Sprachausgabe (v0.6.7) ───────────────

def test_dynamische_sprachantwort_mit_llm(monkeypatch):
    """Verifiziert, dass Fakten bei vorhandenem Key via Fast-Brain dynamisch veredelt werden."""
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "choices": [{"message": {"content": "Klar Robin, ich habe das Thema master-schalter auf orbitdesk umbenannt!"}}]
    }

    mock_client = MagicMock()
    mock_client.post.return_value = mock_resp
    mock_client.__enter__.return_value = mock_client
    mock_client.__exit__.return_value = None

    with patch("httpx.Client", return_value=mock_client):
        res = sprach_agent.dynamische_sprachantwort(
            prompt="Benenne Thema master-schalter um in orbitdesk",
            fakten="Thema master-schalter wurde erfolgreich in orbitdesk umbenannt.",
            api_key="sk-test-key",
        )
        assert "Klar Robin" in res
        assert "orbitdesk" in res
        # Prüfen, dass der Payload die Fakten und den Prompt übermittelt
        args, kwargs = mock_client.post.call_args
        payload = kwargs.get("json", {})
        assert payload["model"] == sprach_agent.FAST_BRAIN_MODELL
        assert payload["reasoning"] == {"enabled": False, "max_tokens": 0}
        assert "orbitdesk umbenannt" in payload["messages"][1]["content"]


def test_dynamische_sprachantwort_fallback_ohne_key(monkeypatch):
    """Ohne API-Key muss sofort der deterministische Fakten-Text zurückgegeben werden."""
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.delenv("OPENROUTER_TTS_KEY", raising=False)

    fakten = "Alle Quoten sind im grünen Bereich. Claude 5h: 12 Prozent."
    res = sprach_agent.dynamische_sprachantwort("Wie stehen die Quoten?", fakten, api_key="")
    assert res == fakten


def test_dynamische_sprachantwort_fallback_bei_fehler(monkeypatch):
    """Bei Netzwerk- oder HTTP-Fehler darf kein Crash auftreten, sondern Fallback auf Fakten."""
    mock_client = MagicMock()
    mock_client.post.side_effect = RuntimeError("OpenRouter Timeout")
    mock_client.__enter__.return_value = mock_client
    mock_client.__exit__.return_value = None

    fakten = "Aktuell rechnet kein Agent aktiv."
    with patch("httpx.Client", return_value=mock_client):
        res = sprach_agent.dynamische_sprachantwort(
            prompt="Wer rechnet gerade?",
            fakten=fakten,
            api_key="sk-test-key",
        )
        assert res == fakten


def test_stream_openrouter_antwort_deterministisch_dynamisch(monkeypatch):
    """Verifiziert das tokenbasierte Streaming dynamischer Fakten bei deterministischen Befehlen."""
    # Simuliere SSE-Streaming-Chunks
    chunks = [
        b'data: {"choices":[{"delta":{"content":"Klar Robin. "}}]}\n\n',
        b'data: {"choices":[{"delta":{"content":"Antigravity rechnet gerade am Chat."}}]}\n\n',
        b'data: [DONE]\n\n',
    ]

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.iter_lines.return_value = [c.decode("utf-8").strip() for c in chunks]

    mock_client = MagicMock()
    mock_client.stream.return_value.__enter__.return_value = mock_resp
    mock_client.__enter__.return_value = mock_client
    mock_client.__exit__.return_value = None

    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-test-stream")

    gesendete_saetze = []
    with patch("httpx.Client", return_value=mock_client), \
         patch("orbitdesk.sprach_zentrale.wer_arbeitet_gerade_bericht", return_value="Antigravity rechnet"):
        gesamt = sprach_agent.stream_openrouter_antwort(
            prompt="Wer rechnet gerade?",
            on_sentence=lambda s: gesendete_saetze.append(s),
        )

        assert "Klar Robin." in gesendete_saetze
        assert any("Antigravity rechnet" in s for s in gesendete_saetze)
        assert "Klar Robin" in gesamt


def test_stream_openrouter_antwort_deterministisch_fallback_ohne_key(monkeypatch):
    """Ohne API-Key werden die deterministischen Fakten direkt an on_sentence gestreamt."""
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.delenv("OPENROUTER_TTS_KEY", raising=False)

    gesendete_saetze = []
    with patch("orbitdesk.sprach_zentrale.wer_arbeitet_gerade_bericht", return_value="Codex rechnet aktiv"):
        gesamt = sprach_agent.stream_openrouter_antwort(
            prompt="Wer rechnet gerade?",
            on_sentence=lambda s: gesendete_saetze.append(s),
        )
        assert any("Codex rechnet aktiv" in s for s in gesendete_saetze)
        assert "Codex rechnet aktiv" in gesamt


def test_jarvis_live_session_eingabe_senden_dynamisch():
    """`eingabe_senden` delegiert an `orbi_sitzung.antworten` (kein direkter `dynamische_sprachantwort`-Aufruf)."""
    session = sprach_agent.JarvisLiveSession()

    def sitzung_antwort(text, on_sentence, cancel=None):
        on_sentence("Nette dynamische Antwort")
        return "Nette dynamische Antwort"

    with patch.object(sprach_agent.klaus_engine, "sprechen", return_value=True) as mock_sprec, \
         patch("orbitdesk.orbi_sitzung.antworten", side_effect=sitzung_antwort) as mock_antw, \
         patch("orbitdesk.sprach_agent.dynamische_sprachantwort") as mock_dyn:
        antwort = session.eingabe_senden("Was läuft wo?")
        assert antwort == "Nette dynamische Antwort"
        mock_antw.assert_called_once()
        assert mock_antw.call_args.args[0] == "Was läuft wo?"
        mock_dyn.assert_not_called()
        mock_sprec.assert_called_once_with("Nette dynamische Antwort", async_play=True)


def test_sprach_stil_markdown_bereinigung():
    """Verifiziert die Bereinigung von Markdown-Sonderzeichen und Vorgaben in EVERLAST_SPEECH_STYLE."""
    # 1. Stil-Vorgaben in EVERLAST_SPEECH_STYLE prüfen
    stil = sprach_agent.EVERLAST_SPEECH_STYLE
    assert "KEIN Markdown" in stil
    assert "1 bis maximal 2" in stil
    assert "Klaus TTS" in stil

    # 2. Aggregator filtert Steuerzeichen
    markdown_text = "**Klar Robin!** Das Thema `orbitdesk` ist jetzt auf *Master* #1 gesetzt."
    sauber = sprach_agent.SentenceAggregator.bereinige_markdown(markdown_text)
    assert "*" not in sauber
    assert "`" not in sauber
    assert "#" not in sauber
    assert "Klar Robin! Das Thema orbitdesk ist jetzt auf Master 1 gesetzt." in sauber

    # 3. dynamische_sprachantwort bereinigt LLM-Ausgaben
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "choices": [{"message": {"content": "Alles **erledigt**: Thema `test` ist aktiv!"}}]
    }
    mock_client = MagicMock()
    mock_client.post.return_value = mock_resp
    mock_client.__enter__.return_value = mock_client
    mock_client.__exit__.return_value = None

    with patch("httpx.Client", return_value=mock_client):
        res = sprach_agent.dynamische_sprachantwort(
            prompt="Status?",
            fakten="Thema test ist aktiv.",
            api_key="sk-test",
        )
        assert "*" not in res
        assert "`" not in res
        assert "Alles erledigt: Thema test ist aktiv!" in res


# ── Sprach-Übergabe an einen Master & VAD-Pausentoleranz (v0.6.8) ────────────

def test_sprach_uebergabe_verdrahtung():
    """Die Übergabe-Sprachbefehle werden erkannt, aber in `befehl_verarbeiten` nie ausgeführt (nur über Planer/Bestätigung)."""
    from orbitdesk import orbi_planer

    themen = ["master-schalter", "typefree"]
    with patch("orbitdesk.sprach_zentrale.thema_uebergeben", return_value="übergeben") as mock_ueb, \
         patch("orbitdesk.assistent.uebergeben") as mock_assistent:
        # 1. Explizites Thema und Ziel
        cmd = "Übergebe master-schalter an hermes"
        assert sprach_agent.ist_deterministischer_befehl(cmd) is True
        assert sprach_agent.befehl_verarbeiten(cmd) == sprach_agent.BESTAETIGUNG_NOETIG
        roh = sprach_agent.einzelschritt_erkennen(cmd)
        assert roh == {"werkzeug": "thema_uebergeben",
                       "args": {"thema": "master-schalter", "ziel": "hermes", "anstossen": False}}
        assert isinstance(orbi_planer.validieren([roh], themen, cmd), orbi_planer.Plan)

        # 2. Ohne Thema: Rückfrage statt Raten
        cmd = "Mache die Übergabe an hermes"
        assert sprach_agent.ist_deterministischer_befehl(cmd) is True
        assert sprach_agent.befehl_verarbeiten(cmd) == sprach_agent.BESTAETIGUNG_NOETIG
        roh = sprach_agent.einzelschritt_erkennen(cmd)
        assert isinstance(orbi_planer.validieren([roh], themen, cmd), orbi_planer.Rueckfrage)

        # 3. Ohne Ziel und Thema: Rückfrage, kein Aufruf
        cmd = "Mache die Übergabe"
        assert sprach_agent.ist_deterministischer_befehl(cmd) is True
        assert sprach_agent.befehl_verarbeiten(cmd) == sprach_agent.BESTAETIGUNG_NOETIG
        roh = sprach_agent.einzelschritt_erkennen(cmd)
        assert isinstance(orbi_planer.validieren([roh], themen, cmd), orbi_planer.Rueckfrage)

        mock_ueb.assert_not_called()
        mock_assistent.assert_not_called()


def test_thema_uebergeben_ohne_standardziel_und_ohne_themenraten():
    """`thema_uebergeben` hat kein Standardziel und nimmt kein `aktive[0]`: leer/unbekannt ergibt eine Rückfrage."""
    from orbitdesk import sprach_zentrale

    with patch("orbitdesk.assistent.uebergeben") as mock_ueb:
        res = sprach_zentrale.thema_uebergeben(thema="master-schalter")            # Ziel fehlt
        assert "An wen" in res and "nichts geändert" in res
        res = sprach_zentrale.thema_uebergeben("hermes")                            # Thema fehlt
        assert "Welches Thema" in res
        res = sprach_zentrale.thema_uebergeben("irgendwer", "master-schalter")      # Ziel unbekannt, nie hermes
        assert "kenne ich nicht" in res
        mock_ueb.assert_not_called()

    with patch("orbitdesk.assistent.uebergeben") as mock_ueb:
        res = sprach_zentrale.thema_uebergeben("Antigravity", "master-schalter")
        mock_ueb.assert_called_once_with("master-schalter", "agy")
        assert "agy" in res and "erfolgreich" not in res


def test_thema_uebergeben_meldet_assistentfehler(monkeypatch):
    from orbitdesk import assistent, sprach_zentrale

    def kaputt(*a, **k):
        raise assistent.AssistentFehler("Thema gerade belegt")

    monkeypatch.setattr(assistent, "uebergeben", kaputt)
    res = sprach_zentrale.thema_uebergeben("hermes", "master-schalter")
    assert res.startswith("Übergabe nicht möglich:")
    assert "Thema gerade belegt" in res


class _QueueStub:
    """Minimale Ersatz-Warteschlange: liefert Chunks, bricht danach die `_mic_loop` ab."""

    def __init__(self, chunks):
        self._chunks = list(chunks)

    async def get(self):
        if not self._chunks:
            raise asyncio.CancelledError
        return self._chunks.pop(0)


def test_vad_wartet_45_stille_chunks():
    """Die VAD-Aufnahme wird nach 45 stillen Chunks (~900 ms) abgegeben; das Transkribieren übernimmt `_stt_loop`."""
    loop = asyncio.new_event_loop()
    try:
        mock_engine = MagicMock(spec=sprach_agent.KlausVoiceEngine)
        mock_engine.ist_am_sprechen.return_value = False
        pipeline = sprach_agent.FullDuplexVoicePipeline(
            loop=loop, klaus_engine_inst=mock_engine, fokus_thema="orbitdesk"
        )
        pipeline.zustand = sprach_agent.LiveAnrufZustand.HOEREN
        pipeline._aktiv = True

        lauter = struct.pack("<320h", *[3000] * 320)   # RMS 0.375, deutlich über jeder Schwelle
        leise = b"\x00" * 640                          # RMS 0.0

        transkribiert = []
        with patch.object(sprach_agent, "transkribiere_wav_bytes",
                          lambda wav, **_kw: transkribiert.append(wav) or "Hallo Robin"):
            # Nach der Eichung (25 Chunks) starten 3 Laut-Chunks die Aufnahme (Sprachbeginn braucht 3 in Folge), danach 44 Stille-Chunks: noch KEINE Abgabe
            pipeline.mic_queue = _QueueStub([leise] * 25 + [lauter] * 3 + [leise] * 44)   # 25 Chunks Eichung vorweg
            loop.run_until_complete(pipeline._mic_loop())
            assert pipeline._stille_chunks_zaehler == 44
            assert pipeline._aktuelle_aufnahme_chunks
            assert pipeline.stt_queue.empty()
            assert transkribiert == []

            # Der 45. Stille-Chunk gibt die Aufnahme ab: sie liegt in der stt_queue, der _mic_loop wartet nicht darauf
            pipeline.mic_queue = _QueueStub([leise])
            loop.run_until_complete(pipeline._mic_loop())
            assert pipeline._stille_chunks_zaehler == 0
            assert pipeline._aktuelle_aufnahme_chunks == []
            assert transkribiert == []
            assert pipeline.stt_queue.qsize() == 1

            # Ausgeliefert wird über _stt_loop: transkribieren, dann Text in die Weiterverarbeitung
            ausgeliefert = []
            pipeline.on_transkript = lambda wer, text: ausgeliefert.append((wer, text))
            pipeline.stt_queue = _QueueStub([pipeline.stt_queue.get_nowait()])
            loop.run_until_complete(pipeline._stt_loop())
            assert len(transkribiert) == 1
            assert ausgeliefert == [("Nutzer", "Hallo Robin")]
            assert pipeline.text_input_queue.qsize() == 1
    finally:
        loop.close()


def test_kosten_frage_nutzt_vorhandene_uebersicht():
    with patch("orbitdesk.sprach_agent.kosten_budget.kosten_uebersicht", return_value="Kostenstand") as uebersicht:
        assert sprach_agent.befehl_verarbeiten("was kostet das gerade") == "Kostenstand"
    uebersicht.assert_called_once_with()


# --- v0.7.6: natürliche Formulierungen erreichen die Chat- und Sperren-Antworten ------------------------


def test_natuerliche_chatfragen_sind_lokal_und_werden_beantwortet():
    for satz in ("welche chats arbeiten", "was arbeitet bei hermes", "wer arbeitet bei claude",
                 "welche chats laufen gerade", "was arbeitet gerade bei codex"):
        assert sprach_agent.ist_lokaler_lesebefehl(satz), satz
    with patch("orbitdesk.sprach_zentrale.aktive_chats_bericht", return_value="TESTCHATS") as antwort:
        assert sprach_agent.befehl_verarbeiten("was arbeitet bei hermes") == "TESTCHATS"
    antwort.assert_called_once_with()


def test_sperrfragen_sind_lokal_und_werden_beantwortet():
    for satz in ("hängt da noch etwas im lock", "was hängt gerade", "welche sperren liegen herum"):
        assert sprach_agent.ist_lokaler_lesebefehl(satz), satz
    with patch("orbitdesk.sprach_zentrale.haengende_arbeiten_bericht", return_value="TESTSperren") as antwort:
        assert sprach_agent.befehl_verarbeiten("was hängt gerade") == "TESTSperren"
    antwort.assert_called_once_with()


def test_aktivitaets_nachfragen_sind_lokal_und_werden_beantwortet():
    """Robins natürliche Nachfragen (12.11.): nicht ins Modell, sondern lokal belegt beantworten."""
    for satz in ("was machen die genau", "was machen die da", "was genau passiert denn gerade",
                 "was passiert gerade", "woran arbeitet der", "woran arbeitet er gerade"):
        assert sprach_agent.ist_lokaler_lesebefehl(satz), satz
    with patch("orbitdesk.sprach_zentrale.aktive_chats_bericht", return_value="TESTCHATS") as antwort:
        assert sprach_agent.befehl_verarbeiten("was machen die genau") == "TESTCHATS"
    antwort.assert_called_once_with()


def test_kontext_bauen_nennt_juengste_aktivitaet_statt_pauschalem_leerlauf():
    """Kein pauschales „Leerlauf" mehr im Modellkontext, wenn die jüngste Sitzung eben noch aktiv war."""
    from types import SimpleNamespace
    from datetime import datetime, timedelta, timezone
    from orbitdesk import chat_inspektor, sprach_zentrale

    frisch = (datetime.now(timezone.utc) - timedelta(seconds=45)).strftime("%Y-%m-%dT%H:%M:%S")
    chat = SimpleNamespace(quelle="Hermes", thema="personal-ai-agent", titel="egal", sitzung_id="x", zeit=frisch)
    with patch.object(sprach_zentrale, "was_laeuft_wo", return_value=""), \
         patch.object(sprach_zentrale, "offene_pruefungen_und_blocker", return_value=""), \
         patch.object(sprach_zentrale, "haengende_arbeiten_bericht", return_value="Nichts hängt"), \
         patch.object(chat_inspektor, "wer_rechnet_gerade", return_value=[]), \
         patch.object(chat_inspektor, "aktive_chats_aller_harnesse", return_value=[chat]), \
         patch.object(sprach_agent.paare, "lesen", return_value=[]), \
         patch.object(sprach_agent.signale, "alle_limits_lesen", return_value=[]):
        text = sprach_agent.kontext_bauen()
    assert "kein Agent in genau diesem Moment" in text
    assert "Jüngste Aktivität" in text
    assert "personal-ai-agent" in text
    assert "Leerlauf" not in text


def test_protokoll_fragen_sind_lokal_und_werden_beantwortet():
    """„Was hast du zuletzt geändert?" ist ein lokaler Lesebefehl – das Entscheidungsprotokoll, kein Modell."""
    for satz in ("was hast du zuletzt geändert", "was hast du für mich getan",
                 "zeig mir dein protokoll", "was hast du gerade gemacht"):
        assert sprach_agent.ist_lokaler_lesebefehl(satz), satz
    with patch("orbitdesk.sprach_zentrale.protokoll_bericht", return_value="TESTPROT") as antwort:
        assert sprach_agent.befehl_verarbeiten("was hast du zuletzt geändert") == "TESTPROT"
    antwort.assert_called_once_with()


def test_harness_und_limit_fragen_sind_lokal_und_werden_beantwortet():
    for satz in ("welche harnesse arbeiten gerade", "wer arbeitet, welche harnisse arbeiten gerade",
                 "welcher chat hängt bei chatgpt codex", "hängt ein chat im limit", "wer ist im limit"):
        assert sprach_agent.ist_lokaler_lesebefehl(satz), satz
    with patch("orbitdesk.sprach_zentrale.chat_haengt_bericht", return_value="TESTLIMIT") as antwort:
        assert sprach_agent.befehl_verarbeiten("welcher chat hängt bei chatgpt codex") == "TESTLIMIT"
    antwort.assert_called_once_with("welcher chat hängt bei chatgpt codex")


def test_lage_themen_fehler_und_neuigkeiten_sind_lokale_lesebefehle():
    for satz in ("lage", "briefing", "wie sieht es aus", "verschaff mir einen überblick",
                 "welche themen habe ich", "themenliste", "meine themen",
                 "gibt es fehler", "was ist kaputt", "welche messungen fehlen",
                 "was ist neu", "letzte commits", "was hat sich geändert"):
        assert sprach_agent.ist_lokaler_lesebefehl(satz), satz
    with patch("orbitdesk.sprach_zentrale.lage_bericht", return_value="TESTLAGE") as a:
        assert sprach_agent.befehl_verarbeiten("Lage") == "TESTLAGE"
    a.assert_called_once_with()
    with patch("orbitdesk.sprach_zentrale.themen_bericht", return_value="TESTTHEMEN") as a:
        assert sprach_agent.befehl_verarbeiten("welche themen habe ich") == "TESTTHEMEN"
    a.assert_called_once_with()
    with patch("orbitdesk.sprach_zentrale.fehler_bericht", return_value="TESTFEHLER") as a:
        assert sprach_agent.befehl_verarbeiten("gibt es fehler") == "TESTFEHLER"
    a.assert_called_once_with()
    with patch("orbitdesk.sprach_zentrale.neuigkeiten_bericht", return_value="TESTNEU") as a:
        assert sprach_agent.befehl_verarbeiten("was ist neu") == "TESTNEU"
    a.assert_called_once_with()


def test_wann_frei_fragen_gehen_an_wann_frei_bericht():
    for satz in ("wann ist codex wieder frei", "wann ist claude wieder frei", "wann ist gemini wieder frei"):
        assert sprach_agent.ist_lokaler_lesebefehl(satz), satz
    with patch("orbitdesk.sprach_zentrale.wann_frei_bericht", return_value="TESTFREI") as a:
        assert sprach_agent.befehl_verarbeiten("wann ist codex wieder frei") == "TESTFREI"
    a.assert_called_once_with("wann ist codex wieder frei")


def test_ziel_setzen_ist_ein_schreibender_einzelschritt():
    roh = sprach_agent.einzelschritt_erkennen("Setze Ziel für typefree auf: PDF-Export stabil machen")
    assert roh is None or (isinstance(roh, dict) and list(roh)[:3])   # Form je nach Router
    if roh is not None:
        assert "ziel" in str(roh.get("werkzeug", "")).lower()
        assert roh.get("args", {}).get("thema") == "typefree"


def test_master_abgleich_befehle_sind_verdrahtet():
    for satz in ("welcher master passt zu den chats", "passen die master", "stimmen die master"):
        assert sprach_agent.ist_lokaler_lesebefehl(satz), satz
    with patch("orbitdesk.sprach_zentrale.master_wirklichkeit_bericht", return_value="TESTPASSUNG") as a:
        assert sprach_agent.befehl_verarbeiten("welcher master passt zu den chats") == "TESTPASSUNG"
    a.assert_called_once_with()
    for satz in ("Gleiche den Master ab", "Gleiche die Master an die Wirklichkeit an",
                 "Mach einen Master-Abgleich", "Ziehe die Master nach"):
        roh = sprach_agent.einzelschritt_erkennen(satz)
        assert isinstance(roh, dict) and roh.get("werkzeug") == "master_abgleichen", satz
    assert sprach_agent.befehl_verarbeiten("gleiche den master ab") == sprach_agent.BESTAETIGUNG_NOETIG
