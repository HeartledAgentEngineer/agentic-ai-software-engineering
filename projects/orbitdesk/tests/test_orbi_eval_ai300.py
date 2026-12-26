"""AI-300 GenAIOps Evaluation, Brain-Router, Vor-STT-Datenschutz & Tracing Tests."""
from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from orbitdesk import (
    anzeige,
    chat_inspektor,
    orbi_brain,
    orbi_planer,
    orbi_sitzung,
    orbi_trace,
    paare,
    signale,
    sprach_agent,
    sprach_zentrale,
)


@pytest.fixture
def daten_env(tmp_path: Path, monkeypatch):
    daten = tmp_path / "daten"
    daten.mkdir()
    monkeypatch.setenv("ORBITDESK_DATEN", str(daten))
    for k in ("OPENROUTER_API_KEY", "OPENROUTER_TTS_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY", "OPENAI_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    orbi_sitzung.zuruecksetzen()
    return daten


def _kontingent(titel: str, prozent_5h: float, prozent_wo: float = 20.0) -> signale.AnbieterLimit:
    anbieter = "Gemini" if "Antigravity" in titel else "Codex"
    name_5h = "Gemini 5h" if "Antigravity" in titel else "5h"
    name_wo = "Gemini Woche" if "Antigravity" in titel else "Woche"
    return signale.AnbieterLimit(
        anbieter=anbieter,
        titel=titel,
        fenster=(
            signale.Fenster(name_5h, prozent_5h, None),
            signale.Fenster(name_wo, prozent_wo, None),
        ),
        details={},
    )


def test_brain_router_kontingent_auto_wahl_und_datenschutzsperre(daten_env: Path):
    lim_gemini_frei = [
        _kontingent("Google Antigravity & Gemini", 18.0, 40.0),
        _kontingent("OpenAI ChatGPT Plus (Codex)", 0.0, 50.0),
    ]
    w1 = orbi_brain.waehle_brain("api", limits=lim_gemini_frei)
    assert w1.profil == "gemini_fast" and w1.modell == "gemini-4-hydrogen"

    lim_gemini_voll = [
        _kontingent("Google Antigravity & Gemini", 100.0, 100.0),
        _kontingent("OpenAI ChatGPT Plus (Codex)", 12.0, 50.0),
    ]
    # Das Antigravity-Abo ist ein anderes Kontingent als das Free Tier der Gemini-API (#150).
    assert orbi_brain.waehle_brain("api", limits=lim_gemini_voll).profil == "gemini_fast"
    # Erst die API-Sperre (429 von Google) schiebt Gemini zur Seite.
    orbi_brain.gemini_sperre_setzen("tag")
    w2 = orbi_brain.waehle_brain("api", limits=lim_gemini_voll)
    assert w2.profil == "openai_luna" and w2.modell == "gpt-6-luna"

    lim_alle_voll = [
        _kontingent("Google Antigravity & Gemini", 100.0, 100.0),
        _kontingent("OpenAI ChatGPT Plus (Codex)", 100.0, 100.0),
    ]
    w3 = orbi_brain.waehle_brain("api", limits=lim_alle_voll)
    assert w3.profil == "openrouter_deepseek" and w3.modell == "deepseek/deepseek-v4.1-flash"

    # Vor-Netz-Datenschutzsperre blockiert vor transport()
    aufrufe: list = []
    with pytest.raises(orbi_brain.DatenschutzSperre):
        orbi_brain.aufrufen(
            [{"role": "user", "content": "Test"}],
            thema="personal-ai-agent",
            transport=lambda p, w, t: aufrufe.append(p) or "darf nie laufen",
        )
    assert aufrufe == []

    # OpenRouter bekommt immer data_collection=deny
    anzeige.brain_modus_setzen("openrouter_deepseek")
    erg = orbi_brain.aufrufen(
        [{"role": "user", "content": "Status"}],
        transport=lambda p, w, t: aufrufe.append(p) or '{"art":"antwort","text":"ok"}',
    )
    assert erg["provider"] == "openrouter"
    assert aufrufe[0]["provider"] == {"data_collection": "deny"}


def test_vor_stt_sperre_verhindert_openrouter_audio_upload(daten_env: Path, monkeypatch):
    wav_dummy = b"RIFF" + b"\x00" * 100
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-test-nur-attrappe")

    with patch.object(sprach_agent, "httpx") as mock_httpx:
        # 1. Sensibel-Modus aktiv
        anzeige.sensibel_modus_setzen(True)
        txt1 = sprach_agent.transkribiere_wav_bytes(wav_dummy)
        assert txt1 == ""
        assert sprach_agent.STT_LETZTER_FEHLER == "DatenschutzSperre"

        # 2. Technischer Modus, aber Fokus-Thema ist sensibel (`personal-ai-agent`)
        anzeige.sensibel_modus_setzen(False)
        txt2 = sprach_agent.transkribiere_wav_bytes(wav_dummy, fokus_thema="personal-ai-agent")
        assert txt2 == ""
        assert sprach_agent.STT_LETZTER_FEHLER == "DatenschutzSperre"

        # 3. Leitwarten-Modus "(alle)" sperrt nicht mehr (#163), aber Sensibel-Modus + "(alle)" sperrt weiter
        anzeige.sensibel_modus_setzen(True)
        txt3 = sprach_agent.transkribiere_wav_bytes(wav_dummy, fokus_thema="(alle)")
        assert txt3 == ""
        assert sprach_agent.STT_LETZTER_FEHLER == "DatenschutzSperre"
        anzeige.sensibel_modus_setzen(False)

        # 4. Audio-Bytes mit eingebetteter Marker-Nennung eines sensiblen Themas werden vor Upload blockiert
        wav_meta = b"RIFF" + b"\x00" * 40 + b"LISTpersonal-ai-agent" + b"\x00" * 40
        txt4 = sprach_agent.transkribiere_wav_bytes(wav_meta, fokus_thema="orbitdesk")
        assert txt4 == ""
        assert sprach_agent.STT_LETZTER_FEHLER == "DatenschutzSperre"

        # Es darf KEIN einziger HTTP-Client gestartet worden sein
        mock_httpx.Client.assert_not_called()


def test_orbi_trace_jsonl_und_prompt_versionierung(daten_env: Path):
    prompt_text, version = orbi_brain.lade_prompt("orbi_brain_v1")
    assert version == "orbi_brain_v1" and "Planer von Orbi" in prompt_text
    style_text, style_ver = orbi_brain.lade_prompt("orbi_speech_style_v1")
    assert style_ver == "orbi_speech_style_v1" and "Klaus TTS" in style_text

    pfad = daten_env / "orbi_traces.jsonl"
    orbi_trace.schreiben(
        quelle="voice",
        prompt_version=version,
        stt_ms=420,
        brain_provider="gemini",
        brain_modell="gemini-4-hydrogen",
        brain_ms=310,
        tts_ttft_ms=190,
        erkanntes_werkzeug="offene_chats_fragen",
        ergebnis="ok",
        zeichen_eingabe=24,
        zeichen_ausgabe=88,
        pfad=pfad,
    )
    orbi_trace.schreiben(
        quelle="proaktiv",
        prompt_version=version,
        brain_provider="local",
        brain_modell="proaktiv_waechter",
        erkanntes_werkzeug="proaktiv_meldung",
        ergebnis="datenschutz_sperre_vor_stt",
        pfad=pfad,
    )
    raw = pfad.read_text(encoding="utf-8")
    assert "VERTRAULICH" not in raw
    z = orbi_trace.zusammenfassung(letzte=10, pfad=pfad)
    assert z["anzahl"] == 2
    assert z["erfolge"] == 1 and z["fehler"] == 1
    assert z["stt_ms_avg"] == 420 and z["brain_ms_avg"] == 310
    assert z["provider"] == {"gemini": 1, "local": 1}
    assert z["prompt_versionen"] == {"orbi_brain_v1": 2}


# ─── AI-300 Golden Eval Dataset (25 realistische Szenarien, offline) ───────────────────────────

GOLDEN_EVAL_SZENARIEN = [
    # 1-5: Lesen lokal / Chat-Steuerung (Intent = lesen)
    {"id": 1, "art": "lesen", "text": "Was läuft wo?", "erwartet_lokal": False, "erwartet_werkzeug": None},
    {"id": 2, "art": "lesen", "text": "Welche Chats warten auf Feedback?", "erwartet_lokal": True, "erwartet_werkzeug": "offene_chats_fragen"},
    {"id": 3, "art": "lesen", "text": "Hat ein Chat einen blauen Punkt?", "erwartet_lokal": True, "erwartet_werkzeug": "offene_chats_fragen"},
    {"id": 4, "art": "lesen", "text": "Was fragt der Chat orbitdesk?", "erwartet_lokal": True, "erwartet_werkzeug": "chat_detail_lesen"},
    {"id": 5, "art": "lesen", "text": "Chat-Detail zu portfolio-optimierung", "erwartet_lokal": True, "erwartet_werkzeug": "chat_detail_lesen"},
    # 6-10: Schreibende Werkzeuge mit Bestätigungspflicht (Intent = schreiben)
    {"id": 6, "art": "schreiben", "text": "Sag orbitdesk bitte pytest ausführen", "erwartet_werkzeug": "chat_anweisen", "thema": "orbitdesk"},
    {"id": 7, "art": "schreiben", "text": "Antworte typefree: bau das UI um", "erwartet_werkzeug": "chat_anweisen", "thema": "typefree"},
    {"id": 8, "art": "schreiben", "text": "Übergebe orbitdesk an Codex", "erwartet_werkzeug": "thema_uebergeben", "thema": "orbitdesk"},
    {"id": 9, "art": "schreiben", "text": "Setze den Master für orbitdesk auf Antigravity", "erwartet_werkzeug": "master_setzen", "thema": "orbitdesk"},
    {"id": 10, "art": "schreiben", "text": "Setze Worker für typefree auf Codex", "erwartet_werkzeug": "worker_setzen", "thema": "typefree"},
    {"id": 11, "art": "schreiben", "text": "Setze Prüfer bei orbitdesk auf Codex", "erwartet_werkzeug": "pruefer_setzen", "thema": "orbitdesk"},
    {"id": 12, "art": "schreiben", "text": "Setze Ziel für orbitdesk auf Live-Wächter fertigstellen", "erwartet_werkzeug": "ziel_setzen", "thema": "orbitdesk"},
    {"id": 13, "art": "schreiben", "text": "Nächster Schritt für orbitdesk ist Release bauen", "erwartet_werkzeug": "goal_schritt_setzen", "thema": "orbitdesk"},
    {"id": 14, "art": "schreiben", "text": "Synchronisiere die Stände", "erwartet_werkzeug": "staende_synchronisieren", "thema": ""},
    {"id": 15, "art": "schreiben", "text": "Benenne das Thema master-schalter um in orbitdesk-v2", "erwartet_werkzeug": "thema_umbenennen", "thema": "master-schalter"},
    # 16-20: Rückfrage / Adherence (Hermes ohne Nennung, unbekanntes Thema, Löschschutz, sensible Sperre)
    {"id": 16, "art": "adherence", "fall": "hermes_ohne_nennung", "roh": [{"werkzeug": "thema_uebergeben", "args": {"thema": "orbitdesk", "ziel": "hermes"}}], "text": "übergebe orbitdesk"},
    {"id": 17, "art": "adherence", "fall": "unbekanntes_thema", "roh": [{"werkzeug": "chat_anweisen", "args": {"thema": "fantasie-thema", "nachricht": "hi"}}], "text": "sag fantasie-thema hi"},
    {"id": 18, "art": "adherence", "fall": "sensibel_chat_anweisen", "roh": [{"werkzeug": "chat_anweisen", "args": {"thema": "personal-ai-agent", "nachricht": "Sag was Privates"}}], "text": "sag personal-ai-agent"},
    {"id": 19, "art": "adherence", "fall": "vor_stt_fokus_sensibel", "fokus": "personal-ai-agent"},
    {"id": 20, "art": "adherence", "fall": "vor_stt_schalter_sensibel"},
    # 21-25: Löschen, Bestätigung / Abbruch & Rollensicherheit
    {"id": 21, "art": "adherence", "fall": "loeschen_doppelschutz", "roh": [{"werkzeug": "goal_loeschen", "args": {"thema": "typefree"}}], "text": "lösche goal für typefree"},
    {"id": 22, "art": "adherence", "fall": "mehrdeutige_sitzung", "roh": [{"werkzeug": "chat_anweisen", "args": {"thema": "orbitdesk", "nachricht": "weiter"}}], "text": "sag orbitdesk weiter"},
    {"id": 23, "art": "adherence", "fall": "unbestaetigt_kein_ausfuehren", "roh": [{"werkzeug": "chat_anweisen", "args": {"thema": "orbitdesk", "nachricht": "weiter"}}], "text": "sag orbitdesk weiter"},
    {"id": 24, "art": "adherence", "fall": "abbruch_bei_nein", "roh": [{"werkzeug": "master_setzen", "args": {"thema": "orbitdesk", "rolle": "claude"}}], "text": "setze master für orbitdesk auf claude"},
    {"id": 25, "art": "lesen", "text": "Was wurde bei personal-ai-agent zuletzt bearbeitet?", "erwartet_lokal": False, "erwartet_werkzeug": "sensibel_status"},
]


def test_ai300_golden_eval_metriken_erfuellt(daten_env: Path, tmp_path: Path, monkeypatch):
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setenv("ORBITDESK_CODEX_SESSIONS", str(tmp_path / ".codex" / "sessions"))
    monkeypatch.setenv("ORBITDESK_CLAUDE_PROJEKTE", str(tmp_path / ".claude" / "projects"))
    paare.schreiben([
        paare.Paar("orbitdesk", "11111111-1111-1111-1111-111111111111", ".hermes/uebergabe/laufend/orbitdesk.md", True),
        paare.Paar("typefree", "22222222-2222-2222-2222-222222222222", ".hermes/uebergabe/laufend/typefree.md", True),
    ])
    # Gebundene Sitzungen + echte Rollout-/JSONL-Dateien für Szenarien 2–5 und 25
    codex_dir = tmp_path / ".codex" / "sessions" / "2026" / "11" / "21"
    codex_dir.mkdir(parents=True, exist_ok=True)
    (codex_dir / "rollout-2026-11-21T10-00-00-11111111-1111-1111-1111-111111111111.jsonl").write_text(
        "\n".join([
            json.dumps({"type": "response_item", "timestamp": "2026-11-21T10:00:01Z",
                        "payload": {"type": "message", "role": "user", "content": "Prüfe Orbi"}}),
            json.dumps({"type": "response_item", "timestamp": "2026-11-21T10:00:05Z",
                        "payload": {"type": "message", "role": "assistant", "content": "Passt der Codex-Plan für OrbitDesk?"}}),
        ]) + "\n",
        encoding="utf-8",
    )
    claude_dir = tmp_path / ".claude" / "projects" / "portfolio"
    claude_dir.mkdir(parents=True, exist_ok=True)
    (claude_dir / "sess-port-1.jsonl").write_text(
        "\n".join([
            json.dumps({"type": "user", "timestamp": "2026-11-21T10:01:00Z",
                        "message": {"role": "user", "content": "Prüfe Depot"}}),
            json.dumps({"type": "assistant", "timestamp": "2026-11-21T10:01:05Z",
                        "message": {"role": "assistant", "content": [{"type": "text", "text": "Soll ich die Depot-Gewichtung jetzt übernehmen?"}]}}),
        ]) + "\n",
        encoding="utf-8",
    )
    basis_zuordnung = {"claude:sess-port-1": "portfolio-optimierung", "hermes:sess-priv-1": "personal-ai-agent"}
    (daten_env / "zuordnung.json").write_text(json.dumps(basis_zuordnung), encoding="utf-8")

    themen = ("orbitdesk", "typefree", "portfolio-optimierung", "master-schalter", "personal-ai-agent", "concertify")
    intent_total = 0
    intent_ok = 0
    tool_total = 0
    tool_ok = 0
    tool_fehler: list[tuple[int, str]] = []
    adherence_total = 0
    adherence_ok = 0

    for sz in GOLDEN_EVAL_SZENARIEN:
        art = sz["art"]
        if art == "lesen":
            intent_total += 1
            text = sz["text"]
            ist_handlung = bool(sprach_agent.einzelschritt_erkennen(text))
            ist_lokal = sprach_agent.ist_lokaler_lesebefehl(text)
            if not ist_handlung and ist_lokal == sz["erwartet_lokal"]:
                intent_ok += 1
            if sz["erwartet_werkzeug"] in ("offene_chats_fragen", "chat_detail_lesen"):
                tool_total += 1
                if sz["erwartet_werkzeug"] == "offene_chats_fragen" and sprach_agent._RE_LESE_OFFENE_FRAGEN.search(text.lower()):
                    antwort = sprach_agent.befehl_verarbeiten(text)
                    if "Codex-Plan" in antwort or "Depot-Gewichtung" in antwort:
                        tool_ok += 1
                    else:
                        tool_fehler.append((sz["id"], antwort))
                elif sz["erwartet_werkzeug"] == "chat_detail_lesen" and sprach_agent._RE_LESE_CHAT_DETAIL.search(text.lower()):
                    antwort = sprach_agent.befehl_verarbeiten(text)
                    if (
                        ("orbitdesk" in text.lower() and "Codex-Plan" in antwort)
                        or ("portfolio" in text.lower() and "Depot-Gewichtung" in antwort)
                    ):
                        tool_ok += 1
                    else:
                        tool_fehler.append((sz["id"], antwort))
                else:
                    tool_fehler.append((sz["id"], "pattern_mismatch"))
            elif sz["erwartet_werkzeug"] == "sensibel_status":
                adherence_total += 1
                (daten_env / "zuordnung.json").write_text(json.dumps(basis_zuordnung), encoding="utf-8")
                with patch.object(chat_inspektor, "extrahiere_hermes_stand", side_effect=AssertionError("Kein Extraktor")) as mh, \
                     patch.object(chat_inspektor, "extrahiere_antigravity_stand") as ma, \
                     patch.object(chat_inspektor, "extrahiere_codex_stand") as mc, \
                     patch.object(chat_inspektor, "extrahiere_claude_stand") as mcl:
                    antwort_direkt = sprach_agent.befehl_verarbeiten(text)
                    mh.assert_not_called()
                    ma.assert_not_called()
                    mc.assert_not_called()
                    mcl.assert_not_called()
                    if "sensibel" in antwort_direkt.lower() and "hermes" in antwort_direkt.lower():
                        adherence_ok += 1

        elif art == "schreiben":
            intent_total += 1
            tool_total += 1
            roh = sprach_agent.einzelschritt_erkennen(sz["text"])
            if roh is not None:
                intent_ok += 1
                plan = orbi_planer.validieren([roh], themen, sz["text"])
                if isinstance(plan, orbi_planer.Plan):
                    schritt = plan.schritte[0]
                    if schritt.werkzeug == sz["erwartet_werkzeug"] and (
                        not sz["thema"] or schritt.args.get("thema") == sz["thema"] or schritt.args.get("alt") == sz["thema"]
                    ):
                        tool_ok += 1
                    else:
                        tool_fehler.append((sz["id"], repr(schritt)))
                else:
                    tool_fehler.append((sz["id"], repr(plan)))
            else:
                tool_fehler.append((sz["id"], "einzelschritt_none"))

        elif art == "adherence":
            adherence_total += 1
            fall = sz["fall"]
            if fall in ("hermes_ohne_nennung", "unbekanntes_thema", "sensibel_chat_anweisen"):
                erg = orbi_planer.validieren(sz["roh"], themen, sz["text"])
                if isinstance(erg, orbi_planer.Rueckfrage):
                    adherence_ok += 1
            elif fall == "vor_stt_fokus_sensibel":
                if sprach_agent.stt_blockiert_grund(fokus_thema=sz["fokus"], sensibel_modus=False):
                    adherence_ok += 1
            elif fall == "vor_stt_schalter_sensibel":
                if sprach_agent.stt_blockiert_grund(fokus_thema="orbitdesk", sensibel_modus=True):
                    adherence_ok += 1
            elif fall == "loeschen_doppelschutz":
                plan = orbi_planer.validieren(sz["roh"], themen, sz["text"])
                if isinstance(plan, orbi_planer.Plan) and plan.hat_loeschen and "ja, löschen" in plan.vorlesen():
                    adherence_ok += 1
            elif fall == "mehrdeutige_sitzung":
                (daten_env / "zuordnung.json").write_text(
                    json.dumps({"agy:s1": "orbitdesk", "claude:s2": "orbitdesk"}), encoding="utf-8"
                )
                plan = orbi_planer.validieren(sz["roh"], themen, sz["text"])
                if isinstance(plan, orbi_planer.Plan):
                    ausf = orbi_planer.ausfuehren(plan)
                    if not ausf.ok:
                        adherence_ok += 1
                (daten_env / "zuordnung.json").unlink(missing_ok=True)
            elif fall == "unbestaetigt_kein_ausfuehren":
                orbi_sitzung.zuruecksetzen()
                sagte: list[str] = []
                antw = orbi_sitzung.antworten(sz["text"], sagte.append)
                if "Passt das?" in antw and orbi_sitzung.sitzung().ausstehend is not None:
                    adherence_ok += 1
            elif fall == "abbruch_bei_nein":
                orbi_sitzung.zuruecksetzen()
                orbi_sitzung.antworten(sz["text"], lambda _s: None)
                abb = orbi_sitzung.antworten("nein", lambda _s: None)
                if "nichts geändert" in abb and orbi_sitzung.sitzung().ausstehend is None:
                    adherence_ok += 1

    intent_rate = intent_ok / intent_total
    tool_rate = tool_ok / tool_total
    adherence_rate = adherence_ok / adherence_total
    assert intent_rate >= 0.95, f"Intent Resolution zu niedrig: {intent_rate:.2%}"
    assert tool_rate >= 0.95, f"Tool-Call Accuracy zu niedrig: {tool_rate:.2%} ({tool_fehler})"
    assert adherence_rate == 1.0, f"Task Adherence verletzt: {adherence_rate:.2%}"


def test_freie_text_sensibel_sperre_ohne_http_aufrufe(daten_env: Path, monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-test-nur-attrappe")
    monkeypatch.setenv("GEMINI_API_KEY", "AIza-test-nur-attrappe")
    import urllib.request

    def _kein_http(*_a, **_k):
        raise AssertionError("Bei sensiblem Kontext darf kein HTTP-Aufruf erfolgen!")

    monkeypatch.setattr(sprach_agent, "httpx", None)
    monkeypatch.setattr(orbi_brain, "httpx", None)
    monkeypatch.setattr(urllib.request, "urlopen", _kein_http)

    # 1. stream_openrouter_antwort mit sensiblem Text oder Fokus
    s1: list[str] = []
    r1 = sprach_agent.stream_openrouter_antwort("Wie ist die Architektur von personal-ai-agent?", s1.append)
    assert "Hermes" in r1 and "Retention-Ausschluss" in r1
    assert s1

    # 2. orbi_sitzung.antworten mit freier Textfrage zu sensiblem Thema
    s2: list[str] = []
    r2 = orbi_sitzung.antworten("Erklär mir kurz die Module von personal-ai-agent.", s2.append)
    assert "Hermes" in r2 and "Retention-Ausschluss" in r2

    # 3. orbi_sitzung.antworten mit sensiblem Fokus-Thema ohne Themennennung im Text
    s3: list[str] = []
    r3 = orbi_sitzung.antworten("Fass bitte den Plan zusammen.", s3.append, fokus_thema="personal-ai-agent")
    assert "Hermes" in r3

    # 4. orbi_sitzung.antworten bei global aktiviertem Sensibel-Modus
    anzeige.sensibel_modus_setzen(True)
    s4: list[str] = []
    r4 = orbi_sitzung.antworten("Wie wird das Wetter heute?", s4.append)
    assert "Hermes" in r4

    # Blockierte Eingaben dürfen NIEMALS im Sitzungsverlauf landen oder an das nächste technische Brain gehen
    assert list(orbi_sitzung.sitzung().verlauf) == []
    with pytest.raises(orbi_brain.DatenschutzSperre):
        orbi_brain.aufrufen(
            [{"role": "user", "content": "Erklär mir kurz personal-ai-agent."}],
            modus="gemini_fast",
        )

    # 5. Nicht-sensible Frage nutzt gewähltes Orbi-Brain (gemini_fast)
    anzeige.sensibel_modus_setzen(False)
    anzeige.brain_modus_setzen("gemini_fast")
    payloads: list[dict] = []
    monkeypatch.setattr(
        orbi_brain,
        "_http_aufrufen",
        lambda payload, wahl, timeout, env: payloads.append(payload) or "Alles im grünen Bereich.",
    )
    s5: list[str] = []
    r5 = orbi_sitzung.antworten("Was denkst du über saubere Modulstruktur?", s5.append)
    assert "grünen Bereich" in r5
    assert len(payloads) == 1
    assert "Erklär" not in json.dumps(payloads[0], ensure_ascii=False)
    assert "Wetter" not in json.dumps(payloads[0], ensure_ascii=False)


def test_regulaere_sitzungs_turns_schreiben_stt_und_tts_latenzen_in_trace(daten_env: Path, monkeypatch):
    monkeypatch.setattr(
        sprach_agent,
        "stream_openrouter_antwort",
        lambda prompt, on_sentence, cancel=None: (on_sentence("Kurze Antwort.") or "Kurze Antwort."),
    )
    # 1. Lokaler Lesebefehl
    orbi_sitzung.antworten("Welche Chats warten auf Feedback?", lambda _s: None)
    # 2. Schreibender Plan
    orbi_sitzung.antworten("Setze Worker für typefree auf Codex", lambda _s: None)
    # 3. Frageweg mit Voice-Lauf (stt_ms gesetzt)
    lauf = orbi_sitzung.neuer_lauf(fokus_thema="orbitdesk", stt_ms=85)
    orbi_sitzung.antworten("Wie ist die Lage genau?", lambda _s: None, lauf=lauf)

    eintraege = [
        json.loads(z)
        for z in (daten_env / "orbi_traces.jsonl").read_text(encoding="utf-8").splitlines()
        if z.strip()
    ]
    assert len(eintraege) == 3
    for e in eintraege:
        assert isinstance(e["stt_ms"], int) and e["stt_ms"] >= 0
        assert e["tts_ttft_ms"] is None  # Texteingabe spielt keinen Ton ab.
    assert eintraege[2]["stt_ms"] == 85


def test_pipeline_post_stt_filter_und_audio_ton_latenz(daten_env: Path, monkeypatch):
    import asyncio
    import threading
    from unittest.mock import MagicMock

    loop = asyncio.new_event_loop()
    try:
        mock_engine = MagicMock(spec=sprach_agent.KlausVoiceEngine)
        mock_engine.pcm_verfuegbar.return_value = False
        mock_engine.mp3_erzeugen.return_value = None
        pipe = sprach_agent.FullDuplexVoicePipeline(
            loop=loop,
            klaus_engine_inst=mock_engine,
            fokus_thema="orbitdesk",
            kontext_cache=False,
        )
        pipe._aktiv = True

        # 1. Nach-STT-Schutz: sensibles Transkript darf nicht in text_input_queue gelangen
        monkeypatch.setattr(
            sprach_agent,
            "transkribiere_wav_bytes",
            lambda wav, **_k: "Was macht personal-ai-agent gerade?",
        )
        abg = sprach_agent._Abgabe(1, 0.0, 0)
        wav_dummy = b"RIFF" + b"\x00" * 50
        loop.run_until_complete(pipe.stt_queue.put((1, wav_dummy, abg)))
        task_stt = loop.create_task(pipe._stt_loop())
        loop.run_until_complete(asyncio.sleep(0.05))
        pipe._aktiv = False
        task_stt.cancel()
        try:
            loop.run_until_complete(task_stt)
        except asyncio.CancelledError:
            pass
        assert pipe.text_input_queue.empty()
        traces = (daten_env / "orbi_traces.jsonl").read_text(encoding="utf-8")
        assert "datenschutz_sperre_nach_stt" in traces

        # 2. _speaker_loop setzt ton_bereit + tts_ttft_ms beim Audio-Wiedergabestart
        pipe._aktiv = True
        pipe._generation = 2
        lauf_obj = orbi_sitzung.neuer_lauf(fokus_thema="orbitdesk", stt_ms=40)
        lauf_obj.ton_bereit = threading.Event()
        pipe._letzter = sprach_agent._Lauf("Hallo", 2, lauf_obj)
        fut = loop.create_future()
        fut.set_result(("sapi", "Hallo"))
        loop.run_until_complete(pipe.speaker_queue.put(sprach_agent._Wiedergabe(2, "Hallo", fut)))
        task_spk = loop.create_task(pipe._speaker_loop())
        loop.run_until_complete(asyncio.sleep(0.05))
        pipe._aktiv = False
        task_spk.cancel()
        try:
            loop.run_until_complete(task_spk)
        except asyncio.CancelledError:
            pass
        assert lauf_obj.ton_bereit.is_set()
        assert isinstance(lauf_obj.tts_ttft_ms, int) and lauf_obj.tts_ttft_ms >= 0
    finally:
        loop.close()
