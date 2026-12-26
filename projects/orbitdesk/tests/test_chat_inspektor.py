"""Tests für das Modul chat_inspektor (Harness-übergreifende Chat- & Gedankenanalyse)."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from unittest.mock import patch

import pytest

from orbitdesk import chat_discovery
from orbitdesk import chat_inspektor


def test_aktive_chats_chronologisch_sortiert():
    """Prüft, dass Chats aus verschiedenen Quellen sauber nach ISO-Zeit sortiert werden."""
    mock_agy = [
        chat_discovery.ChatVorschlag(
            thema="master-schalter",
            titel="Master Schalter Chat",
            quelle="Antigravity",
            sitzung_id="agy-1",
            zeit="2026-11-07 21:58:00",
        )
    ]
    mock_hermes = [
        chat_discovery.ChatVorschlag(
            thema="personal-ai-agent",
            titel="Prüfrunde 7 Alltag-Schlaf",
            quelle="Hermes",
            sitzung_id="hermes-1",
            zeit="2026-11-07T21:38:00",
        )
    ]
    mock_claude = [
        chat_discovery.ChatVorschlag(
            thema="typefree",
            titel="Typefree Refactor",
            quelle="Claude",
            sitzung_id="claude-1",
            zeit="2026-11-07T20:15:00",
        )
    ]

    with patch.object(chat_discovery, "antigravity_chats_finden", return_value=mock_agy), \
         patch.object(chat_discovery, "hermes_chats_finden", return_value=mock_hermes), \
         patch.object(chat_discovery, "claude_chats_finden", return_value=mock_claude), \
         patch.object(chat_discovery, "codex_chats_finden", return_value=[]):
        
        chats = chat_inspektor.aktive_chats_aller_harnesse(limit=5)
        assert len(chats) == 3
        # Antigravity (21:58) muss vor Hermes (21:38) und Claude (20:15) stehen
        assert chats[0].quelle == "Antigravity"
        assert chats[1].quelle == "Hermes"
        assert chats[2].quelle == "Claude"

        text = chat_inspektor.aktive_chats_uebersicht(limit=3)
        assert "Antigravity" in text
        assert "Hermes" in text
        assert "Master Schalter" in text


def test_extrahiere_hermes_gedanken(tmp_path: Path):
    """Prüft die Extraktion von reasoning_content aus der Hermes state.db."""
    db_file = tmp_path / "state.db"
    con = sqlite3.connect(db_file)
    cur = con.cursor()
    cur.execute("""
        CREATE TABLE messages (
            id INTEGER PRIMARY KEY,
            session_id TEXT,
            role TEXT,
            content TEXT,
            reasoning_content TEXT,
            timestamp REAL
        )
    """)
    cur.execute("""
        INSERT INTO messages (session_id, role, content, reasoning_content, timestamp)
        VALUES ('sess-123', 'assistant', 'Plan ist freigegeben.', 'Alle Einwände sind behoben. Zeile 62 passt.', 1794089938.0)
    """)
    con.commit()
    con.close()

    stand = chat_inspektor.extrahiere_hermes_stand("sess-123", db_pfad=db_file)
    assert stand["gefunden"] is True
    assert "Plan ist freigegeben" in stand["content"]
    assert "Alle Einwände sind behoben" in stand["reasoning"]


def test_extrahiere_antigravity_gedanken(tmp_path: Path):
    """Prüft die Extraktion von thinking und content aus Antigravity transcript.jsonl."""
    log_file = tmp_path / "transcript.jsonl"
    lines = [
        json.dumps({"type": "USER_INPUT", "content": "Starte Refactoring"}),
        json.dumps({
            "type": "PLANNER_RESPONSE",
            "thinking": "Ich muss zuerst die Tests prüfen.",
            "content": "Ich habe die Tests geprüft und beginne mit der Umsetzung."
        })
    ]
    log_file.write_text("\n".join(lines), encoding="utf-8")

    stand = chat_inspektor.extrahiere_antigravity_stand_aus_datei(log_file)
    assert stand["gefunden"] is True
    assert "Tests prüfen" in stand["thinking"]
    assert "beginne mit der Umsetzung" in stand["content"]


def test_vorlese_text_gedanken():
    """Prüft, dass der Vorlesetext sauber für Klaus TTS formatiert ist."""
    stand = {
        "thema": "personal-ai-agent",
        "harness": "Hermes",
        "content": "Prüfung abgeschlossen.",
        "reasoning": "Die Zeilennummern stimmen jetzt alle.",
        "gefunden": True
    }
    vorlese = chat_inspektor.formatiere_vorlese_gedanken(stand)
    assert "Hermes" in vorlese
    assert "Die Zeilennummern stimmen jetzt alle" in vorlese
    assert not any(c in vorlese for c in ("*", "#", "`", "_"))


def test_agent_ausfuehrungs_status_antigravity(tmp_path: Path):
    """Prüft die Live-Statuserkennung für Antigravity-Transkripte."""
    log_dir = tmp_path / ".system_generated" / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    t_file = log_dir / "transcript.jsonl"

    # 1. Letzter Schritt ist USER_INPUT -> status: rechnet
    t_file.write_text(json.dumps({"type": "USER_INPUT", "content": "Starte Refactoring"}), encoding="utf-8")
    st = chat_inspektor.agent_ausfuehrungs_status("Antigravity", "sess-1", basis_ordner=tmp_path)
    assert st["status"] == "rechnet"
    assert st["aktiv"] is True

    # 2. Letzter Schritt ist PLANNER_RESPONSE mit tool_calls -> status: rechnet
    t_file.write_text(
        json.dumps({"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "run_command"}]}),
        encoding="utf-8",
    )
    st = chat_inspektor.agent_ausfuehrungs_status("Antigravity", "sess-1", basis_ordner=tmp_path)
    assert st["status"] == "rechnet"
    assert "run_command" in st["detail"]

    # 3. Letzter Schritt ist PLANNER_RESPONSE ohne tool_calls -> status: bereit
    t_file.write_text(
        json.dumps({"type": "PLANNER_RESPONSE", "content": "Alles fertig."}),
        encoding="utf-8",
    )
    st = chat_inspektor.agent_ausfuehrungs_status("Antigravity", "sess-1", basis_ordner=tmp_path)
    assert st["status"] == "bereit"
    assert st["aktiv"] is False


def test_agent_ausfuehrungs_status_hermes(tmp_path: Path):
    """Prüft die Live-Statuserkennung für Hermes state.db."""
    import time
    db_file = tmp_path / "hermes_state.db"
    con = sqlite3.connect(db_file)
    cur = con.cursor()
    cur.execute("CREATE TABLE sessions (id TEXT PRIMARY KEY, last_activity_at REAL)")
    cur.execute("CREATE TABLE messages (id INTEGER PRIMARY KEY, session_id TEXT, role TEXT, content TEXT)")
    
    jetzt = time.time()
    cur.execute("INSERT INTO sessions (id, last_activity_at) VALUES ('sess-h', ?)", (jetzt,))
    cur.execute("INSERT INTO messages (session_id, role, content) VALUES ('sess-h', 'user', 'Bitte prüfen')",)
    con.commit()
    con.close()

    st = chat_inspektor.agent_ausfuehrungs_status("Hermes", "sess-h", db_pfad=db_file)
    assert st["status"] == "rechnet"
    assert st["aktiv"] is True

    # Nach Assistant-Antwort -> bereit
    con = sqlite3.connect(db_file)
    con.execute("INSERT INTO messages (session_id, role, content) VALUES ('sess-h', 'assistant', 'Prüfung frei')")
    con.commit()
    con.close()

    st2 = chat_inspektor.agent_ausfuehrungs_status("Hermes", "sess-h", db_pfad=db_file)
    assert st2["status"] == "bereit"
    assert st2["aktiv"] is False


def test_wer_rechnet_gerade_filter():
    """Prüft, dass wer_rechnet_gerade nur aktive (rechnende) Agenten liefert."""
    mock_chats = [
        chat_discovery.ChatVorschlag("orbitdesk", "OrbitDesk", "Antigravity", "agy-1", "2026-11-08T07:00:00"),
        chat_discovery.ChatVorschlag("personal-ai", "Personal AI", "Hermes", "hermes-1", "2026-11-08T07:00:00"),
    ]
    with patch.object(chat_inspektor, "aktive_chats_aller_harnesse", return_value=mock_chats):
        with patch.object(chat_inspektor, "agent_ausfuehrungs_status") as mock_st:
            def side_effect(harness, session_id, **kwargs):
                if harness == "Antigravity":
                    return {"harness": "Antigravity", "session_id": session_id, "aktiv": True, "status": "rechnet", "detail": "Führt Tool aus"}
                return {"harness": "Hermes", "session_id": session_id, "aktiv": False, "status": "bereit", "detail": "Bereit"}
            mock_st.side_effect = side_effect

            aktive = chat_inspektor.wer_rechnet_gerade()
            assert len(aktive) == 1
            assert aktive[0]["harness"] == "Antigravity"
            assert aktive[0]["status"] == "rechnet"


def test_chat_inhalt_zusammenfassung(tmp_path: Path, monkeypatch):
    """Prüft die präzise 1-2-Satz-Zusammenfassung aus transcript.jsonl über eindeutige Sitzungsbindung."""
    log_dir = tmp_path / ".gemini" / "antigravity" / "brain" / "sess-chat" / ".system_generated" / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    t_file = log_dir / "transcript.jsonl"
    lines = [
        json.dumps({"type": "USER_INPUT", "content": "Bitte benenne das Thema master-schalter auf orbitdesk um."}),
        json.dumps({"type": "PLANNER_RESPONSE", "content": "Ich habe die Umbenennung in allen 16 Bereichen abgeschlossen."}),
    ]
    t_file.write_text("\n".join(lines), encoding="utf-8")

    daten = tmp_path / "daten"
    daten.mkdir(parents=True, exist_ok=True)
    (daten / "zuordnung.json").write_text(json.dumps({"agy:sess-chat": "orbitdesk"}), encoding="utf-8")
    monkeypatch.setenv("ORBITDESK_DATEN", str(daten))
    monkeypatch.setattr(Path, "home", lambda: tmp_path)

    zusammenfassung = chat_inspektor.chat_inhalt_zusammenfassung("orbitdesk")
    assert "orbitdesk" in zusammenfassung
    assert "master-schalter auf orbitdesk" in zusammenfassung
    assert "Antigravity meldet dazu: Ich habe die Umbenennung in allen 16 Bereichen abgeschlossen." in zusammenfassung

