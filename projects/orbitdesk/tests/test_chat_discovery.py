"""Tests für automatische Erkennung aktiver Chats (Antigravity, Codex etc.)."""
import json
import sqlite3
from orbitdesk import chat_discovery as cd


def test_codex_chats_finden_liest_verschachtelte_rollouts(tmp_path):
    tief = tmp_path / "2026" / "11" / "11"
    tief.mkdir(parents=True)
    sub = tief / "rollout-2026-11-11T22-45-03-abc.jsonl"
    sub.write_text(json.dumps({
        "type": "session_meta",
        "payload": {"cwd": "C:/x", "source": {"subagent": {"thread_spawn": {"agent_path": "/root/cv_pruefung"}}}},
    }) + "\n", encoding="utf-8")
    haupt = tief / "rollout-2026-11-11T21-06-57-def.jsonl"
    haupt.write_text(
        json.dumps({"type": "session_meta", "payload": {"cwd": "C:/x"}}) + "\n"
        + json.dumps({"type": "response_item", "payload": {
            "role": "user", "content": [{"type": "input_text", "text": "# AGENTS.md instructions for x"}]}}) + "\n"
        + json.dumps({"type": "response_item", "payload": {
            "role": "user", "content": [{"type": "input_text", "text": "Portfolio-Optimierung bitte fortsetzen"}]}}) + "\n",
        encoding="utf-8")
    alt = tmp_path / "alt-session.json"
    alt.write_text("{}", encoding="utf-8")

    gefunden = cd.codex_chats_finden(tmp_path)
    titel = [c.titel for c in gefunden]
    assert any("Portfolio-Optimierung bitte fortsetzen" in t for t in titel)
    assert any("Codex-Agent cv_pruefung" in t for t in titel)
    assert "alt-session" in titel          # flache Alt-Ablage bleibt lesbar
    assert all(c.quelle == "Codex" for c in gefunden)


def test_thema_bereinigen_erzeugt_saubere_slugs():
    assert cd.thema_bereinigen("Thema: personal-ai-agent") == "personal-ai-agent"
    assert cd.thema_bereinigen("Azure AI App Development Course") == "azure-ai-app-development-course"
    assert cd.thema_bereinigen("Überblick über IT & OT!") == "ueberblick-ueber-it-ot"
    assert cd.thema_bereinigen("   ") == "neues-thema"


def test_antigravity_chats_finden_aus_sqlite_db(tmp_path):
    db_datei = tmp_path / "conv_test.db"
    con = sqlite3.connect(db_datei)
    con.execute("""
        CREATE TABLE conversation_summaries (
            conversation_id text PRIMARY KEY,
            title text NOT NULL,
            last_modified_time datetime NOT NULL
        )
    """)
    con.execute("INSERT INTO conversation_summaries VALUES ('c1', 'Thema: Mein Test', '2026-10-30 03:00:00')")
    con.execute("INSERT INTO conversation_summaries VALUES ('c2', '', '2026-10-30 02:00:00')")
    con.commit()
    con.close()

    chats = cd.antigravity_chats_finden(db_datei)
    assert len(chats) == 1
    assert chats[0].thema == "mein-test"
    assert chats[0].quelle == "Antigravity"
    assert chats[0].sitzung_id == "c1"


def test_neue_themen_vorschlaege_filtert_bestehende_themen(tmp_path):
    db_datei = tmp_path / "conv_test.db"
    con = sqlite3.connect(db_datei)
    con.execute("""
        CREATE TABLE conversation_summaries (
            conversation_id text PRIMARY KEY,
            title text NOT NULL,
            last_modified_time datetime NOT NULL
        )
    """)
    con.execute("INSERT INTO conversation_summaries VALUES ('c1', 'bestehendes-thema', '2026-10-30 03:00:00')")
    con.execute("INSERT INTO conversation_summaries VALUES ('c2', 'ganz-neu', '2026-10-30 02:00:00')")
    con.commit()
    con.close()

    bestehend = {"bestehendes-thema"}
    vorschlaege = cd.neue_themen_vorschlaege(bestehend, db_datei=db_datei, codex_ordner=tmp_path / "leer")
    assert len(vorschlaege) == 1
    assert vorschlaege[0].thema == "ganz-neu"


def test_claude_chats_finden_aus_status_ordner(tmp_path):
    status_ordner = tmp_path / "status"
    status_ordner.mkdir()
    (status_ordner / "claude-sess-alpha.json").write_text('{"zustand": "ruht"}', encoding="utf-8")
    (status_ordner / "claude-sess-beta.json").write_text('{"zustand": "arbeitet"}', encoding="utf-8")
    (status_ordner / "codex-sess-gamma.json").write_text('{"zustand": "ruht"}', encoding="utf-8")

    chats = cd.claude_chats_finden(status_ordner=status_ordner)
    assert len(chats) == 2
    themen = {c.thema for c in chats}
    assert "sess-alpha" in themen
    assert "sess-beta" in themen
    assert all(c.quelle == "Claude" for c in chats)

