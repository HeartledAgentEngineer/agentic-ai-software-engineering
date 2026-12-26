"""Tests für sitzungsgenaue Chat-Inspektion (Stufe 1), Sensibilitätssperre und Proaktiven Wächter."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from unittest.mock import patch

import pytest

from orbitdesk import (
    anzeige,
    chat_discovery,
    chat_inspektor,
    chat_zuordnung,
    paare,
    proaktiv_waechter,
    sprach_agent,
    sprach_zentrale,
)


@pytest.fixture
def daten_env(tmp_path: Path, monkeypatch):
    daten = tmp_path / "daten"
    daten.mkdir()
    monkeypatch.setenv("ORBITDESK_DATEN", str(daten))
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    return daten


def test_extrahiere_codex_stand_liest_richtigen_rollout(daten_env: Path):
    tid = "016bdcde-1234-7000-8000-000000000002"
    rdir = daten_env / "codex_sessions" / "2026" / "11" / "21"
    rdir.mkdir(parents=True)
    rollout = rdir / f"rollout-2026-11-21T09-00-00-{tid}.jsonl"
    zeilen = [
        json.dumps({"type": "response_item", "timestamp": "2026-11-21T09:00:01Z",
                    "payload": {"type": "message", "role": "user", "content": "Prüfe bitte die Tests."}}),
        json.dumps({"type": "response_item", "timestamp": "2026-11-21T09:00:10Z",
                    "payload": {"type": "message", "role": "assistant", "content": "Alle 58 Tests sind grün. Soll ich pushen?"}}),
    ]
    rollout.write_text("\n".join(zeilen), encoding="utf-8")

    stand = chat_inspektor.extrahiere_codex_stand(tid, ordner=daten_env / "codex_sessions")
    assert stand["gefunden"] is True
    assert stand["harness"] == "Codex"
    assert "Alle 58 Tests sind grün" in stand["content"]
    assert "Prüfe bitte die Tests" in stand["user_content"]


def test_extrahiere_claude_stand_und_blockiert_traversal(tmp_path: Path):
    sid = "sess-claude-42"
    proj = tmp_path / ".claude" / "projects" / "proj-a"
    proj.mkdir(parents=True)
    sfile = proj / f"{sid}.jsonl"
    zeilen = [
        json.dumps({"type": "user", "timestamp": "2026-11-21T09:05:00Z",
                    "message": {"role": "user", "content": "Bau den Hook fertig."}}),
        json.dumps({"type": "assistant", "timestamp": "2026-11-21T09:05:15Z",
                    "message": {"role": "assistant", "content": [
                        {"type": "thinking", "thinking": "Erst FileChanged-Zweig prüfen."},
                        {"type": "text", "text": "Der Hook ist eingebaut und getestet. Passt das?"}
                    ]}}),
    ]
    sfile.write_text("\n".join(zeilen), encoding="utf-8")

    stand = chat_inspektor.extrahiere_claude_stand(sid, ordner=tmp_path / ".claude" / "projects")
    assert stand["gefunden"] is True
    assert stand["harness"] == "Claude"
    assert "Hook ist eingebaut" in stand["content"]
    assert "FileChanged-Zweig" in stand["thinking"]

    ungueltig = chat_inspektor.extrahiere_claude_stand("../geheim", ordner=tmp_path / ".claude" / "projects")
    assert ungueltig["gefunden"] is False


def test_gebundene_sitzung_eindeutig_und_streng_bei_mehrdeutigkeit(daten_env: Path):
    z = {
        "agy:sess-agy-1": "orbitdesk",
        "claude:sess-claude-1": "typefree",
        "agy:sess-agy-2": "typefree",
    }
    p_liste = [
        paare.Paar("concertify", "11111111-1111-1111-1111-111111111111", ".hermes/uebergabe/laufend/concertify.md", True),
    ]
    assert chat_inspektor.gebundene_sitzung("Orbit Desk", zuordnung=z, paarliste=p_liste) == ("agy", "sess-agy-1")
    assert chat_inspektor.gebundene_sitzung("concertify", zuordnung=z, paarliste=p_liste) == (
        "codex", "11111111-1111-1111-1111-111111111111"
    )
    # Mehrdeutig (claude + agy für typefree ohne harness-Angabe) -> streng None!
    assert chat_inspektor.gebundene_sitzung("typefree", zuordnung=z, paarliste=p_liste) is None
    assert chat_inspektor.gebundene_sitzung("typefree", harness="claude", zuordnung=z, paarliste=p_liste) == (
        "claude", "sess-claude-1"
    )
    assert chat_inspektor.gebundene_sitzung("unbekannt", zuordnung=z, paarliste=p_liste) is None


def test_sensibilitaetssperre_greift_auf_allen_lesewegen_auch_aus_technischem_fokus(daten_env: Path, monkeypatch):
    # Sensible Hermes-DB anlegen, deren Inhalt NIEMALS gelesen werden darf!
    db_pfad = daten_env / "hermes_geheim.db"
    con = sqlite3.connect(db_pfad)
    con.execute("CREATE TABLE sessions (id TEXT PRIMARY KEY, last_activity_at REAL)")
    con.execute("CREATE TABLE messages (id INTEGER PRIMARY KEY, session_id TEXT, role TEXT, content TEXT, reasoning_content TEXT, timestamp TEXT)")
    con.execute("INSERT INTO sessions VALUES ('hermes-priv-1', 1700000000.0)")
    con.execute("INSERT INTO messages VALUES (1, 'hermes-priv-1', 'user', 'VERTRAULICHER_TEXT', '', '2026-11-21')")
    con.execute("INSERT INTO messages VALUES (2, 'hermes-priv-1', 'assistant', 'GEHEIME_ANTWORT', 'GEHEIMER_GEDANKE', '2026-11-21')")
    con.commit()
    con.close()

    (daten_env / "zuordnung.json").write_text(
        json.dumps({"hermes:hermes-priv-1": "personal-ai-agent"}), encoding="utf-8"
    )

    with patch.object(chat_inspektor, "extrahiere_hermes_stand") as mock_h, \
         patch.object(chat_inspektor, "extrahiere_antigravity_stand") as mock_a, \
         patch.object(chat_inspektor, "aktive_chats_aller_harnesse", return_value=[
             chat_discovery.ChatVorschlag("personal-ai-agent", "Geheim", "Hermes", "hermes-priv-1", "2026-11-21T09:00:00")
         ]):
        # 1. sitzung_letzter_stand
        st = chat_inspektor.sitzung_letzter_stand("hermes", "hermes-priv-1", thema="personal-ai-agent", db_pfad=db_pfad)
        assert st["sensibel"] is True
        assert "GEHEIM" not in st["content"] and "GEHEIM" not in st["status_text"]

        # 2. Alter Leseweg 1: chat_letzte_gedanken_und_stand / vorlese_text_gedanken
        ged = chat_inspektor.chat_letzte_gedanken_und_stand("personal-ai-agent")
        assert ged["sensibel"] is True
        vorl = chat_inspektor.vorlese_text_gedanken("personal-ai-agent")
        assert "sensibel" in vorl.lower() and "GEHEIM" not in vorl

        # 3. Alter Leseweg 2: sprach_zentrale.chat_inhalt_bericht -> chat_inhalt_zusammenfassung
        inh = sprach_zentrale.chat_inhalt_bericht("personal-ai-agent")
        assert "sensibel" in inh.lower() and "Hermes" in inh and "VERTRAULICH" not in inh

        mock_h.assert_not_called()
        mock_a.assert_not_called()


def test_einstellungen_proaktiv_brain_und_sensibel_persistenz(daten_env: Path):
    assert anzeige.proaktiv_modus_lesen() == "banner"
    assert anzeige.brain_modus_lesen() == "auto"
    assert anzeige.sensibel_modus_lesen() is False

    anzeige.proaktiv_modus_setzen("voice")
    anzeige.brain_modus_setzen("gemini_fast")
    anzeige.sensibel_modus_setzen(True)
    anzeige.sensible_themen_setzen(["bewerbungen-weiterbildung"])

    assert anzeige.proaktiv_modus_lesen() == "voice"
    assert anzeige.brain_modus_lesen() == "gemini_fast"
    assert anzeige.sensibel_modus_lesen() is True
    assert "personal-ai-agent" in anzeige.sensible_themen_lesen()
    assert "bewerbungen-weiterbildung" in anzeige.sensible_themen_lesen()

    assert chat_inspektor.ist_sensibles_thema("bewerbungen-weiterbildung") is True
    with pytest.raises(ValueError):
        anzeige.proaktiv_modus_setzen("ungueltig")


def test_proaktiv_waechter_einmal_pro_runde_kein_spam_und_voice_guard(daten_env: Path):
    waechter = proaktiv_waechter.ProaktivWaechter()
    bindungen = [
        ("orbitdesk", "agy", "agy-1"),
        ("personal-ai-agent", "hermes", "hermes-1"),
    ]
    phasen = {
        ("agy", "agy-1"): "rechnet",
        ("hermes", "hermes-1"): "rechnet",
    }

    def fake_status(harness: str, sid: str) -> dict:
        return {"status": phasen[(harness, sid)], "zeit": "2026-11-21T09:10:00Z"}

    stand_aufrufe: list[str] = []

    def fake_stand(harness: str, sid: str, *, thema: str | None = None) -> dict:
        stand_aufrufe.append(f"{thema}:{harness}:{sid}")
        return {
            "gefunden": True,
            "sensibel": False,
            "harness": "Antigravity",
            "hat_rueckfrage": True,
            "kurzfassung": "Soll ich den Push auf origin starten?",
        }

    # Runde 1: beide rechnen -> noch keine Meldung
    assert waechter.pruefen(bindungen, status_fn=fake_status, stand_fn=fake_stand) == []

    # Übergang rechnet -> bereit -> genau 1 Event je Chat, und personal-ai-agent ruft fake_stand NIEMALS auf!
    phasen[("agy", "agy-1")] = "bereit"
    phasen[("hermes", "hermes-1")] = "bereit"
    events = waechter.pruefen(bindungen, status_fn=fake_status, stand_fn=fake_stand)
    assert len(events) == 2
    assert stand_aufrufe == ["orbitdesk:agy:agy-1"]
    ev_orb, ev_pa = events
    assert ev_orb.hat_rueckfrage is True and "Soll ich den Push auf origin starten?" in ev_orb.meldung
    # Wunsch 09.12.: ungefragte Meldung sensibler Themen ruhig („fertig, wartet auf dich“), ohne Hermes-Vortrag
    assert ev_pa.sensibel is True and "wartet auf dich" in ev_pa.meldung and "Hermes" not in ev_pa.meldung

    # Zweiter Poll im selben Zustand -> KEIN Spam
    assert waechter.pruefen(bindungen, status_fn=fake_status, stand_fn=fake_stand) == []

    # Neue Runde startet (rechnet) und endet wieder (inaktiv) -> genau 1 neues Event für orbitdesk
    phasen[("agy", "agy-1")] = "rechnet"
    assert waechter.pruefen(bindungen, status_fn=fake_status, stand_fn=fake_stand) == []
    phasen[("agy", "agy-1")] = "inaktiv"
    events2 = waechter.pruefen(bindungen, status_fn=fake_status, stand_fn=fake_stand)
    assert [e.thema for e in events2] == ["orbitdesk"]

    # Voice-Regel: nie ins aktive Mikrofon oder während laufender Ausgabe sprechen
    assert proaktiv_waechter.soll_sprechen("voice", mikro_aktiv=False, spricht_gerade=False) is True
    assert proaktiv_waechter.soll_sprechen("voice", mikro_aktiv=True, spricht_gerade=False) is False
    assert proaktiv_waechter.soll_sprechen("voice", mikro_aktiv=False, spricht_gerade=True) is False
    assert proaktiv_waechter.soll_sprechen("banner", mikro_aktiv=False, spricht_gerade=False) is False


def test_status_leser_hermes_kein_content_und_agy_sensibel_kein_transkript(
    daten_env: Path, tmp_path: Path, monkeypatch
):
    import datetime as dt

    jetzt_ts = dt.datetime.now(dt.timezone.utc).timestamp()
    db_pfad = daten_env / "hermes_status.db"
    con = sqlite3.connect(db_pfad)
    con.execute("CREATE TABLE sessions (id TEXT PRIMARY KEY, last_activity_at REAL)")
    con.execute("CREATE TABLE messages (id INTEGER PRIMARY KEY, session_id TEXT, role TEXT, content TEXT)")
    con.execute("INSERT INTO sessions VALUES ('hermes-tech-1', ?)", (jetzt_ts,))
    con.execute("INSERT INTO messages VALUES (1, 'hermes-tech-1', 'assistant', 'SECRET_BODY_NICHT_LESEN')")
    con.commit()
    con.close()

    ausgefuehrtes_sql: list[str] = []
    orig_connect = chat_inspektor.sqlite3.connect

    class _CurWrap:
        def __init__(self, cur):
            self._cur = cur

        def execute(self, sql, params=()):
            ausgefuehrtes_sql.append(str(sql))
            return self._cur.execute(sql, params)

        def fetchone(self):
            return self._cur.fetchone()

        def fetchall(self):
            return self._cur.fetchall()

    class _ConWrap:
        def __init__(self, real_con):
            self._real = real_con

        def cursor(self):
            return _CurWrap(self._real.cursor())

        def close(self):
            self._real.close()

        def __getattr__(self, name):
            return getattr(self._real, name)

    monkeypatch.setattr(chat_inspektor.sqlite3, "connect", lambda *a, **k: _ConWrap(orig_connect(*a, **k)))
    st_hermes = chat_inspektor.agent_ausfuehrungs_status(
        "hermes", "hermes-tech-1", db_pfad=db_pfad, thema="orbitdesk"
    )
    assert st_hermes["status"] == "bereit"
    assert any("SELECT role FROM messages" in q for q in ausgefuehrtes_sql)
    assert all("content" not in q.lower() for q in ausgefuehrtes_sql)

    # Antigravity + sensibles Thema: transcript.jsonl darf NIEMALS geöffnet oder gelesen werden
    agy_basis = tmp_path / "agy_sens"
    log_dir = agy_basis / ".system_generated" / "logs"
    log_dir.mkdir(parents=True)
    transkript = log_dir / "transcript.jsonl"
    transkript.write_text('{"type":"ASSISTANT","content":"GEHEIMES_TRANSKRIPT"}\n', encoding="utf-8")

    orig_open = Path.open

    def _safe_open(self, *args, **kwargs):
        mode = str(kwargs.get("mode") if "mode" in kwargs else (args[0] if args else "r"))
        if Path(self) == transkript and "w" not in mode and "a" not in mode:
            raise AssertionError("transcript.jsonl darf bei sensiblem Thema nicht gelesen werden!")
        return orig_open(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", _safe_open)
    st_agy = chat_inspektor.agent_ausfuehrungs_status(
        "agy",
        "sess-sens-1",
        basis_ordner=agy_basis,
        db_pfad=tmp_path / "missing_agy.db",
        thema="personal-ai-agent",
    )
    assert st_agy["harness"] == "Antigravity"
    assert "GEHEIM" not in json.dumps(st_agy, ensure_ascii=False)

    # Globale Übersicht (`wer_rechnet_gerade`) ohne zuordnung.json darf sensibles Antigravity-Transkript nicht öffnen
    agy_db = tmp_path / "conv_summaries.db"
    c2 = orig_connect(agy_db)
    c2.execute(
        "CREATE TABLE conversation_summaries (conversation_id TEXT PRIMARY KEY, title TEXT, status TEXT, not_fully_idle INTEGER, last_modified_time TEXT)"
    )
    c2.execute(
        "INSERT INTO conversation_summaries VALUES ('sess-sens-1', 'Personal AI Agent Internals', 'CASCADE_RUN_STATUS_RUNNING', 1, '2099-01-01T00:00:00+00:00')"
    )
    c2.commit()
    c2.close()
    transkript.write_text('{"type":"USER_INPUT","content":"GEHEIMES_TRANSKRIPT"}\n', encoding="utf-8")
    with patch.object(chat_inspektor, "aktive_chats_aller_harnesse", return_value=[
        chat_discovery.ChatVorschlag("Personal AI Agent Internals", "Personal AI Agent Internals", "Antigravity", "sess-sens-1", "2099-01-01T00:00:00+00:00")
    ]):
        rechnend = chat_inspektor.wer_rechnet_gerade(db_datei=agy_db)
        assert isinstance(rechnend, list)
        # Auch ohne thema-Parameter erkennt agent_ausfuehrungs_status das sensible Thema über conversation_summaries.db
        st_ohne_thema = chat_inspektor.agent_ausfuehrungs_status("agy", "sess-sens-1", basis_ordner=agy_basis, db_pfad=agy_db)
        assert st_ohne_thema["harness"] == "Antigravity" and "GEHEIM" not in json.dumps(st_ohne_thema, ensure_ascii=False)


def test_alte_lesewege_keine_unscharfe_top20_suche_bei_fehlender_oder_mehrdeutiger_bindung(daten_env: Path):
    (daten_env / "zuordnung.json").write_text(
        json.dumps({"agy:s1": "typefree", "claude:s2": "typefree"}), encoding="utf-8"
    )
    with patch.object(
        chat_inspektor, "aktive_chats_aller_harnesse", side_effect=AssertionError("Keine Top-20-Suche erlaubt")
    ), patch.object(
        chat_inspektor, "extrahiere_antigravity_stand", side_effect=AssertionError("Kein unscharfes Extrahieren")
    ):
        ged_mehr = chat_inspektor.chat_letzte_gedanken_und_stand("typefree")
        assert ged_mehr["gefunden"] is False and ged_mehr.get("mehrdeutig") is True
        assert "mehrere" in chat_inspektor.chat_inhalt_zusammenfassung("typefree").lower()

        ged_leer = chat_inspektor.chat_letzte_gedanken_und_stand("orbitdesk")
        assert ged_leer["gefunden"] is False and ged_leer.get("mehrdeutig") is False
        assert "keine eindeutige" in chat_inspektor.chat_inhalt_zusammenfassung("orbitdesk").lower()
