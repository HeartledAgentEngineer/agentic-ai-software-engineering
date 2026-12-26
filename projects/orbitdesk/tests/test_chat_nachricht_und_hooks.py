"""Tests für rollenneutrale Chat-Rückdelegation (`chat_nachricht.py`) und Claude-Hooks."""
from __future__ import annotations

import io
import json
from pathlib import Path

import pytest

from orbitdesk import chat_nachricht, claude_hook, claude_vorlauf, orbi_planer, paare, postfach


@pytest.fixture
def daten_env(tmp_path: Path, monkeypatch):
    daten = tmp_path / "daten"
    daten.mkdir()
    monkeypatch.setenv("ORBITDESK_DATEN", str(daten))
    return daten


def test_rollenneutraler_versand_agy_codex_hermes_beruehrt_keine_rollen_oder_postfach(daten_env: Path, tmp_path: Path):
    # Markendatei & themenmodi / vorgaenge dürfen von chat_nachricht.senden nie verändert werden
    master_datei = tmp_path / "orbitdesk.master"
    master_datei.write_text("agy 2026-11-21T09:00:00Z test\n", encoding="utf-8")
    tm = daten_env / "themenmodi.json"
    tm.write_text('{"orbitdesk":{"master":"agy"}}', encoding="utf-8")

    # 1. Antigravity
    agy_calls = []
    erg_agy = chat_nachricht.senden(
        "agy", "sess-agy-1", "orbitdesk", "Bitte zuerst Tests laufen lassen.",
        agy_fn=lambda k, txt, titel="": agy_calls.append((k, txt, titel)) or "ok",
    )
    assert erg_agy.ok and erg_agy.status == "zugestellt"
    assert agy_calls == [("sess-agy-1", "Bitte zuerst Tests laufen lassen.", "orbitdesk")]

    # 2. Codex (--resume ohne codex_senden / vorgaenge)
    codex_cmds = []
    erg_codex = chat_nachricht.senden(
        "codex", "016bdcde-1234-7000-8000-000000000002", "orbitdesk", "Fix anwenden.",
        transport=lambda cmd, timeout: codex_cmds.append(cmd) or 0,
    )
    assert erg_codex.ok and erg_codex.status == "eingereiht"
    assert codex_cmds[0][1:] == [
        "queue", "--thread", "016bdcde-1234-7000-8000-000000000002", "--message", "Fix anwenden.", "--resume"
    ]

    # 3. Hermes (ohne Besitzwechsel; ohne bestätigten neuen DB-Eintrag ehrlich "eingereiht")
    hermes_cmds = []
    erg_hermes = chat_nachricht.senden(
        "hermes", "sess-hermes-1", "concertify", "Prüfung freigeben.",
        transport=lambda cmd, timeout: hermes_cmds.append(cmd) or 0,
        hermes_db=daten_env / "nicht_vorhanden.db",
    )
    assert erg_hermes.ok and erg_hermes.status == "eingereiht"
    assert hermes_cmds[0][1:] == ["chat", "--resume", "sess-hermes-1", "-q", "Prüfung freigeben."]

    # Besitzdatei, themenmodi, vorgaenge und postfach blieben komplett unberührt
    assert master_datei.read_text(encoding="utf-8") == "agy 2026-11-21T09:00:00Z test\n"
    assert tm.read_text(encoding="utf-8") == '{"orbitdesk":{"master":"agy"}}'
    assert not (daten_env / "vorgaenge.json").exists()
    assert not postfach.ordner("claude", "sess-claude-1").exists()


def test_claude_sessionstart_filechanged_vollkette_rollen_und_automatik_unabhaengig(daten_env: Path, monkeypatch):
    sid = "sess-claude-orbit-1"
    # Gebundener Claude-Chat gehört NICHT claude (kein aktives Paar, Automatik AUS!)
    (daten_env / "zuordnung.json").write_text(json.dumps({f"claude:{sid}": "orbitdesk"}), encoding="utf-8")
    (daten_env / "einstellungen.json").write_text(json.dumps({"automatik": False}), encoding="utf-8")

    # 1. SessionStart -> claude_vorlauf_registrierung greift nicht, stattdessen chat_nachricht.claude_watch_registrieren
    start_in = json.dumps({"hook_event_name": "SessionStart", "session_id": sid, "source": "startup"}).encode("utf-8")
    stdout_buf: list[str] = []
    rc_start = claude_hook.verarbeiten(start_in, ausgabe=stdout_buf.append)
    assert rc_start is None
    assert len(stdout_buf) == 1
    paket = json.loads(stdout_buf[0])
    watch_paths = paket["hookSpecificOutput"]["watchPaths"]
    assert len(watch_paths) == 1
    wake_path = Path(watch_paths[0])
    assert wake_path.name == "wake.json" and wake_path.is_file()
    assert chat_nachricht.watch_pfad(sid).is_file()
    assert not (wake_path.parent / "registrierung.json").exists()

    # 2. chat_nachricht.senden legt Rückmeldung ab und löst wake.json aus
    erg = chat_nachricht.senden("claude", sid, "orbitdesk", "Bitte pytest für v0.7.16 neu starten.")
    assert erg.ok and erg.status == "eingereiht" and erg.nachricht_id

    # 3. FileChanged-Hook (ohne Vorlauf-State, bei Automatik=False) -> stderr, erledigt/, Exit-Code 2!
    fake_stderr = io.StringIO()
    monkeypatch.setattr(claude_hook.sys, "stderr", fake_stderr)
    fc_in = json.dumps({
        "hook_event_name": "FileChanged",
        "session_id": sid,
        "file_path": str(wake_path),
    }).encode("utf-8")
    rc_fc = claude_hook.verarbeiten(fc_in)
    assert rc_fc == 2
    assert "Rückmeldung zu orbitdesk: Bitte pytest für v0.7.16 neu starten." in fake_stderr.getvalue()
    assert chat_nachricht.ist_zugestellt(sid, erg.nachricht_id) is True
    assert chat_nachricht.vormerken("claude", sid) == []


def test_claude_ordnerwechsel_meldet_weckpfad_neu_an_ohne_zuzustellen(daten_env: Path):
    # Claude Code verwirft die watchPaths bei jedem Verzeichniswechsel (#323); ohne Neuanmeldung kein FileChanged.
    sid = "sess-claude-cd-1"
    (daten_env / "zuordnung.json").write_text(json.dumps({f"claude:{sid}": "orbitdesk"}), encoding="utf-8")

    def ereignis(name: str, sitzung: str = sid) -> list[str]:
        ausgabe: list[str] = []
        roh = json.dumps({"hook_event_name": name, "session_id": sitzung, "source": "startup"}).encode("utf-8")
        assert claude_hook.verarbeiten(roh, ausgabe=ausgabe.append) is None
        return ausgabe

    start = json.loads(ereignis("SessionStart")[0])["hookSpecificOutput"]
    assert start["hookEventName"] == "SessionStart"
    erg = chat_nachricht.senden("claude", sid, "orbitdesk", "Liegt noch im Postfach.")
    signal_vorher = Path(start["watchPaths"][0]).read_bytes()

    gewechselt = json.loads(ereignis("CwdChanged")[0])["hookSpecificOutput"]
    assert gewechselt == {"hookEventName": "CwdChanged", "watchPaths": start["watchPaths"]}
    assert Path(start["watchPaths"][0]).read_bytes() == signal_vorher       # Signal bleibt unberührt
    assert chat_nachricht.ist_zugestellt(sid, erg.nachricht_id) is False    # nur anmelden, nicht zustellen
    assert ereignis("CwdChanged", "sess-ungebunden") == []


def test_claude_stop_und_empfangen_und_alt_sitzung_ehrlicher_status(daten_env: Path):
    sid_alt = "sess-claude-alt-1"
    (daten_env / "zuordnung.json").write_text(json.dumps({f"claude:{sid_alt}": "orbitdesk"}), encoding="utf-8")

    # Alt-Sitzung ohne nachricht_watch.json / registrierung.json meldet ehrlich "wartet_auf_sitzungsaktivitaet"
    erg_alt = chat_nachricht.senden("claude", sid_alt, "orbitdesk", "Erste Nachricht im Stop-Hook.")
    assert erg_alt.ok and erg_alt.status == "wartet_auf_sitzungsaktivitaet"

    # Zustellung im Stop-Hook-Pfad -> decision: block + erledigt/
    out_stop: list[str] = []
    stop_in = json.dumps({"hook_event_name": "Stop", "session_id": sid_alt, "stop_hook_active": False}).encode("utf-8")
    claude_hook.verarbeiten(stop_in, ausgabe=out_stop.append)
    assert len(out_stop) == 1
    stop_obj = json.loads(out_stop[0])
    assert stop_obj["decision"] == "block"
    assert "Erste Nachricht im Stop-Hook." in stop_obj["reason"]
    assert chat_nachricht.ist_zugestellt(sid_alt, erg_alt.nachricht_id) is True

    # Zustellung im Standard-Hook (_empfangen / UserPromptSubmit)
    erg_turn = chat_nachricht.senden("claude", sid_alt, "orbitdesk", "Zweite Nachricht beim Prompt.")
    out_prompt: list[str] = []
    prompt_in = json.dumps({"hook_event_name": "UserPromptSubmit", "session_id": sid_alt}).encode("utf-8")
    claude_hook.verarbeiten(prompt_in, ausgabe=out_prompt.append)
    assert len(out_prompt) == 1
    ctx = json.loads(out_prompt[0])["hookSpecificOutput"]["additionalContext"]
    assert "Zweite Nachricht beim Prompt." in ctx
    assert chat_nachricht.ist_zugestellt(sid_alt, erg_turn.nachricht_id) is True


def test_chat_anweisen_sperrt_sensible_themen_und_unklare_bindung(daten_env: Path):
    themen = ("orbitdesk", "personal-ai-agent")
    # 1. Sensibles Zielthema wird bei chat_anweisen sofort abgewiesen
    res_sens = orbi_planer.validieren(
        [{"werkzeug": "chat_anweisen", "args": {"thema": "personal-ai-agent", "nachricht": "Mach weiter"}}],
        themen,
        "sag personal-ai-agent mach weiter",
    )
    assert isinstance(res_sens, orbi_planer.Rueckfrage)
    assert "sensibel" in res_sens.text.lower()

    # Direktaufruf auf chat_nachricht.senden sperrt ebenfalls
    erg_s = chat_nachricht.senden("hermes", "sess-1", "personal-ai-agent", "Geheim")
    assert not erg_s.ok and erg_s.status == "gesperrt"

    # 2. Gültiges technisches Thema braucht eindeutige Bindung (kein Blind-Senden bei fehlender Bindung)
    plan = orbi_planer.validieren(
        [{"werkzeug": "chat_anweisen", "args": {"thema": "orbitdesk", "nachricht": "Bitte committen"}}],
        themen,
        "sag orbitdesk bitte committen",
    )
    assert isinstance(plan, orbi_planer.Plan)
    assert not plan.nur_lesend and "Passt das?" in plan.vorlesen()
    ausf = orbi_planer.ausfuehren(plan)
    assert not ausf.ok
    assert "keine eindeutige" in ausf.ergebnisse[0][1].text.lower()


def test_hermes_state_db_und_codex_rollout_pruefung(daten_env: Path, tmp_path: Path):
    import sqlite3
    from datetime import datetime, timedelta, timezone

    # 1. Hermes: state.db Vorher/Nachher
    db = daten_env / "hermes_state.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE messages (id INTEGER PRIMARY KEY, session_id TEXT, role TEXT, content TEXT)")
    con.execute("INSERT INTO messages VALUES (1, 'sess-h-db', 'assistant', 'Alt')")
    con.commit()
    con.close()

    # Exit 0 ohne neuen DB-Eintrag -> "eingereiht"
    erg_ohne = chat_nachricht.senden(
        "hermes", "sess-h-db", "orbitdesk", "Prüfe DB.",
        transport=lambda cmd, timeout: 0,
        hermes_db=db,
    )
    assert erg_ohne.ok and erg_ohne.status == "eingereiht"

    # Exit 0 mit nur paralleler tool-Zeile oder abweichendem User-Text -> weiterhin "eingereiht"
    def _hermes_nur_tool(cmd, timeout):
        c = sqlite3.connect(db)
        c.execute("INSERT INTO messages (session_id, role, content) VALUES ('sess-h-db', 'tool', 'Tool-Ausgabe')")
        c.execute("INSERT INTO messages (session_id, role, content) VALUES ('sess-h-db', 'user', 'Andere Nachricht')")
        c.commit()
        c.close()
        return 0

    erg_tool = chat_nachricht.senden(
        "hermes", "sess-h-db", "orbitdesk", "Prüfe DB.",
        transport=_hermes_nur_tool,
        hermes_db=db,
    )
    assert erg_tool.ok and erg_tool.status == "eingereiht"

    # Eine frühere identische Eingabe darf einen späteren, unpassenden Turn nicht bestätigen.
    erg_duplikat_alt = chat_nachricht.senden(
        "hermes", "sess-h-db", "orbitdesk", "Prüfe DB.",
        transport=lambda cmd, timeout: 0,
        hermes_db=db,
    )
    assert erg_duplikat_alt.ok and erg_duplikat_alt.status == "eingereiht"

    # Exit 0 mit passender neuer User-Zeile -> "zugestellt"
    def _hermes_mit_db(cmd, timeout):
        c = sqlite3.connect(db)
        c.execute("INSERT INTO messages (session_id, role, content) VALUES ('sess-h-db', 'user', 'Prüfe DB.')")
        c.commit()
        c.close()
        return 0

    erg_mit = chat_nachricht.senden(
        "hermes", "sess-h-db", "orbitdesk", "Prüfe DB.",
        transport=_hermes_mit_db,
        hermes_db=db,
    )
    assert erg_mit.ok and erg_mit.status == "zugestellt"

    # 2. Codex: alte/ungültige Einträge und bloße Teiltreffer genügen NICHT; erst exakter User+Assistant-Turn mit Zeitstempel >= seit macht "zugestellt"
    tid = "016bdcde-1234-7000-8000-000000000003"
    rdir = tmp_path / "codex_sessions" / "2026" / "11" / "21"
    rdir.mkdir(parents=True)
    rollout = rdir / f"rollout-2026-11-21T08-00-00-{tid}.jsonl"
    rollout.write_text(
        "\n".join([
            json.dumps({"type": "response_item", "timestamp": "2026-11-21T08:00:01Z",
                        "payload": {"type": "message", "role": "user", "content": "Alter Auftrag"}}),
            json.dumps({"type": "response_item", "timestamp": "2026-11-21T08:00:10Z",
                        "payload": {"type": "message", "role": "assistant", "content": "Alte Antwort."}}),
            json.dumps({"type": "response_item",
                        "payload": {"type": "message", "role": "user", "content": "Fix B"}}),
            json.dumps({"type": "response_item",
                        "payload": {"type": "message", "role": "assistant", "content": "Ohne Zeitstempel."}}),
        ]) + "\n",
        encoding="utf-8",
    )

    erg_codex_alt = chat_nachricht.senden(
        "codex", tid, "orbitdesk", "Fix A",
        transport=lambda cmd, timeout: 0,
        codex_ordner=tmp_path / "codex_sessions",
    )
    assert erg_codex_alt.ok and erg_codex_alt.status == "eingereiht"

    def _codex_nur_teilmatch(cmd, timeout):
        ts_future = "2099-01-01T00:00:01Z"
        with rollout.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"type": "response_item", "timestamp": ts_future,
                                 "payload": {"type": "message", "role": "user", "content": "Bitte Fix B bald machen"}}) + "\n")
            fh.write(json.dumps({"type": "response_item", "timestamp": "2099-01-01T00:00:02Z",
                                 "payload": {"type": "message", "role": "assistant", "content": "Teilmatch-Antwort."}}) + "\n")
        return 0

    erg_codex_teil = chat_nachricht.senden(
        "codex", tid, "orbitdesk", "Fix B",
        transport=_codex_nur_teilmatch,
        codex_ordner=tmp_path / "codex_sessions",
    )
    assert erg_codex_teil.ok and erg_codex_teil.status == "eingereiht"

    # Exakter Text ohne gültigen oder wirklich frischen Zeitstempel ist kein Zustellbeleg.
    def _codex_ungueltige_zeit(cmd, timeout):
        with rollout.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"type": "response_item", "timestamp": "keine Zeit",
                                 "payload": {"type": "message", "role": "user", "content": "Fix B"}}) + "\n")
            fh.write(json.dumps({"type": "response_item", "timestamp": "2099-01-01T00:00:03Z",
                                 "payload": {"type": "message", "role": "assistant", "content": "Ungültige Zeit davor."}}) + "\n")
        return 0

    erg_codex_ungueltig = chat_nachricht.senden(
        "codex", tid, "orbitdesk", "Fix B",
        transport=_codex_ungueltige_zeit,
        codex_ordner=tmp_path / "codex_sessions",
    )
    assert erg_codex_ungueltig.ok and erg_codex_ungueltig.status == "eingereiht"

    # Ein anderer frischer Nutzereintrag verwirft den Kandidaten für den gesendeten Text.
    def _codex_falscher_turn(cmd, timeout):
        ts_u = "2099-01-01T00:00:04Z"
        ts_other = "2099-01-01T00:00:05Z"
        ts_a = "2099-01-01T00:00:06Z"
        with rollout.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"type": "response_item", "timestamp": ts_u,
                                 "payload": {"type": "message", "role": "user", "content": "Fix B"}}) + "\n")
            fh.write(json.dumps({"type": "response_item", "timestamp": ts_other,
                                 "payload": {"type": "message", "role": "user", "content": "Ein anderer Auftrag"}}) + "\n")
            fh.write(json.dumps({"type": "response_item", "timestamp": ts_a,
                                 "payload": {"type": "message", "role": "assistant", "content": "Antwort auf anderen Auftrag."}}) + "\n")
        return 0

    erg_codex_falscher_turn = chat_nachricht.senden(
        "codex", tid, "orbitdesk", "Fix B",
        transport=_codex_falscher_turn,
        codex_ordner=tmp_path / "codex_sessions",
    )
    assert erg_codex_falscher_turn.ok and erg_codex_falscher_turn.status == "eingereiht"

    def _codex_mit_rollout(cmd, timeout):
        ts_basis = datetime.now(timezone.utc) + timedelta(seconds=1)
        ts_u = ts_basis.isoformat().replace("+00:00", "Z")
        ts_a = (ts_basis + timedelta(seconds=1)).isoformat().replace("+00:00", "Z")
        with rollout.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"type": "response_item", "timestamp": ts_u,
                                 "payload": {"type": "message", "role": "user", "content": "Fix B"}}) + "\n")
            fh.write(json.dumps({"type": "response_item", "timestamp": ts_a,
                                 "payload": {"type": "message", "role": "assistant", "content": "Fix B erledigt."}}) + "\n")
        return 0

    erg_codex_neu = chat_nachricht.senden(
        "codex", tid, "orbitdesk", "Fix B",
        transport=_codex_mit_rollout,
        codex_ordner=tmp_path / "codex_sessions",
    )
    assert erg_codex_neu.ok and erg_codex_neu.status == "zugestellt"

    # Der direkte Rollout-Beleg braucht eine frische Bezugszeit und strikt gültige Turn-Zeiten.
    seit = datetime(2026, 11, 21, 9, 0, 0, tzinfo=timezone.utc)
    rollout.write_text(
        "\n".join([
            json.dumps({"type": "response_item", "timestamp": "2026-11-21T08:59:59Z",
                        "payload": {"type": "message", "role": "user", "content": "Exakt gesendet"}}),
            json.dumps({"type": "response_item", "timestamp": "2026-11-21T09:00:01Z",
                        "payload": {"type": "message", "role": "assistant", "content": "Alte Antwort"}}),
            json.dumps({"type": "response_item", "timestamp": "2026-11-21T08:59:58Z",
                        "payload": {"type": "message", "role": "user", "content": "Exakt gesendet"}}),
            json.dumps({"type": "response_item", "timestamp": "2026-11-21T08:59:59Z",
                        "payload": {"type": "message", "role": "assistant", "content": "Zukunftsantwort"}}),
            json.dumps({"type": "response_item", "timestamp": "2026-11-21T09:00:03Z",
                        "payload": {"type": "message", "role": "user", "content": "Exakt gesendet"}}),
            json.dumps({"type": "response_item", "timestamp": "ungültig",
                        "payload": {"type": "message", "role": "assistant", "content": "Antwort ohne gültige Zeit"}}),
        ]) + "\n",
        encoding="utf-8",
    )
    assert not chat_nachricht.codex_rollout_pruefen(
        tid, "Exakt gesendet", seit=seit, ordner=tmp_path / "codex_sessions"
    )
    assert not chat_nachricht.codex_rollout_pruefen(
        tid, "Exakt gesendet", ordner=tmp_path / "codex_sessions"
    )

    with rollout.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"type": "response_item", "timestamp": "2026-11-21T09:00:04Z",
                             "payload": {"type": "message", "role": "user", "content": "Exakt gesendet"}}) + "\n")
        fh.write(json.dumps({"type": "response_item", "timestamp": "2026-11-21T09:00:05Z",
                             "payload": {"type": "message", "role": "assistant", "content": "Frische Antwort"}}) + "\n")
    assert chat_nachricht.codex_rollout_pruefen(
        tid, "Exakt gesendet", seit=seit, ordner=tmp_path / "codex_sessions"
    )
