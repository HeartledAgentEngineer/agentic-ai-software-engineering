from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

from orbitdesk import anzeige, chat_discovery, chat_inspektor, orbi_sitzung, sprach_agent


def test_leitwarten_modus_ohne_fokus_sperrt_nicht(monkeypatch):
    # Issue #163 (Entscheidung Robin 23.11.): ohne Thema bzw. mit „(alle)“ darf Orbi zuhören.
    with patch.object(anzeige, "sensibel_modus_lesen", return_value=False):
        assert sprach_agent.stt_blockiert_grund(audio_upload=True) is None
        assert sprach_agent.stt_blockiert_grund(fokus_thema="(alle)", audio_upload=True) is None
        assert sprach_agent.stt_blockiert_grund(fokus_thema="(alle)") is None
        assert sprach_agent.stt_blockiert_grund(fokus_thema="master-schalter", audio_upload=True) is None
        assert sprach_agent.stt_blockiert_grund(text="Erkläre Python", audio_upload=False) is None


def test_leitwarten_modus_sperrt_weiter_bei_sensiblem(monkeypatch):
    # Sensibel-Modus, sensibles Fokus-Thema und sensibler Text sperren auch im Leitwarten-Modus.
    assert sprach_agent.stt_blockiert_grund(fokus_thema="(alle)", sensibel_modus=True, audio_upload=True) is not None
    assert sprach_agent.stt_blockiert_grund(sensibel_modus=True, audio_upload=True) is not None
    assert sprach_agent.stt_blockiert_grund(fokus_thema="personal-ai-agent", sensibel_modus=False, audio_upload=True) is not None
    assert sprach_agent.stt_blockiert_grund(
        fokus_thema="(alle)", sensibel_modus=False, text="Was gibt es Neues im personal-ai-agent?"
    ) is not None
    with patch.object(anzeige, "sensibel_modus_lesen", return_value=True):
        with patch.object(sprach_agent, "httpx") as mock_httpx:
            assert sprach_agent.transkribiere_wav_bytes(b"x" * 44, fokus_thema="(alle)") == ""
            mock_httpx.Client.assert_not_called()
        assert sprach_agent.STT_LETZTER_FEHLER == "DatenschutzSperre"


def test_textsatz_ist_keine_tatsaechliche_tts_startzeit():
    lauf = orbi_sitzung.neuer_lauf()
    ausgabe = orbi_sitzung._Ausgabe(lambda _satz: None, None, {}, lauf)

    ausgabe.satz("Antwortsatz")

    assert lauf.tts_ttft_ms is None


def test_globale_uebersicht_schuetzt_ungebundenes_sensibles_antigravity_transkript(tmp_path, monkeypatch):
    chat = chat_discovery.ChatVorschlag(
        "Personal AI Agent intern", "Personal AI Agent intern", "Antigravity", "ungebunden-1", "jetzt"
    )
    transcript = tmp_path / ".gemini" / "antigravity" / "brain" / "ungebunden-1" / ".system_generated" / "logs" / "transcript.jsonl"
    transcript.parent.mkdir(parents=True)
    transcript.write_text('{"type":"USER_INPUT","content":"GEHEIM_R114"}\n', encoding="utf-8")
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setattr(chat_inspektor, "aktive_chats_aller_harnesse", lambda **kwargs: [chat])
    monkeypatch.setattr(chat_discovery, "antigravity_db_pfad", lambda: tmp_path / "missing.db")
    monkeypatch.setattr(chat_discovery, "antigravity_chats_finden", lambda *_a, **_k: [])
    gelesene_transkripte = []
    read_text = Path.read_text

    def track_read(path, *args, **kwargs):
        if path == transcript:
            gelesene_transkripte.append(path)
        return read_text(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", track_read)

    result = chat_inspektor.wer_rechnet_gerade()

    assert result and "geschützt" in result[0]["detail"].lower()
    assert result[0]["status"] == "rechnet"
    assert gelesene_transkripte == []


def test_blockierter_rohtext_bleibt_auch_ueber_zwei_planungszuege_lokal(monkeypatch):
    sitzung = orbi_sitzung.Sitzung()
    payloads = []

    def modell(payload, _key, _timeout):
        payloads.append(payload)
        return json.dumps({"art": "antwort", "text": "Okay", "schritte": []})

    monkeypatch.setattr(orbi_sitzung, "ist_handlung", lambda _text: True)
    monkeypatch.setattr(orbi_sitzung, "modell_aufruf", modell)
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")

    privat = "Ändere den Master bei personal-ai-agent; Kennwort GEHEIM_R114"
    sitzung.antworten(privat, lambda _satz: None, lauf=orbi_sitzung.neuer_lauf(fokus_thema="master-schalter"))
    assert not payloads
    assert all("GEHEIM_R114" not in json.dumps(e, ensure_ascii=False) for e in sitzung.verlauf)

    sitzung.antworten(
        "Ändere den Prüfschritt im master-schalter",
        lambda _satz: None,
        lauf=orbi_sitzung.neuer_lauf(fokus_thema="master-schalter"),
    )

    assert len(payloads) == 1
    serialized = json.dumps(payloads[0], ensure_ascii=False)
    assert "GEHEIM_R114" not in serialized
    assert privat not in serialized
