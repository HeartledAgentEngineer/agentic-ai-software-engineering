"""#360: Der laufende Chat eines Shuttles wird nur gelesen, nie gestartet oder beschrieben."""
import json
import os
import sqlite3
import urllib.error
import urllib.request
from threading import Thread

import pytest

from orbitdesk import chat_discovery, chat_inspektor, chat_mitlesen as cm, leitwarte_ui, mobile_server, terminal_backend

CLAUDE = "11111111-0000-4000-8000-000000000001"
CODEX = "22222222-0000-4000-8000-000000000002"
TOKEN = "mitlesen-test-token-0123456789abcdef"  # pii-schranke: erlaubt


def _zeilen(pfad, *objekte):
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_text("".join(json.dumps(o, ensure_ascii=False) + "\n" for o in objekte), encoding="utf-8")


def _claude(rolle, *bloecke, **mehr):
    return {"type": rolle, "timestamp": "2026-12-22T11:00:00Z", "message": {"role": rolle, "content": list(bloecke)}, **mehr}


@pytest.fixture
def heim(tmp_path, monkeypatch):
    monkeypatch.setattr(cm.Path, "home", lambda: tmp_path)
    monkeypatch.setattr(chat_inspektor, "agent_ausfuehrungs_status", lambda *a, **k: {"status": "rechnet"})
    monkeypatch.setattr(terminal_backend, "starte", lambda *a, **k: pytest.fail("Prozess gestartet"))
    monkeypatch.setattr(cm, "_PFADE", {})
    bindungen = []
    monkeypatch.setattr(chat_inspektor, "gebundene_sitzungen",
                        lambda thema=None, *, harness=None, **k: [b for b in bindungen if b[0] == thema and harness in (None, b[1])])
    return tmp_path, bindungen


def test_claude_text_und_werkzeuge_ohne_systemtexte_und_ausgaben(heim):
    basis, bindungen = heim
    bindungen.append(("probe", "claude", CLAUDE))
    _zeilen(basis / ".claude" / "projects" / "p" / f"{CLAUDE}.jsonl",
            _claude("user", {"type": "text", "text": "Bitte bauen <system-reminder>intern</system-reminder>"}),
            _claude("assistant", {"type": "thinking", "thinking": "erst denken"}, {"type": "tool_use", "name": "Bash", "input": {"command": "GEHEIM=1"}}),
            _claude("user", {"type": "tool_result", "content": "AUSGABE"}),
            _claude("assistant", {"type": "tool_use", "name": "Edit", "input": {}}),
            _claude("user", {"type": "text", "text": "Meta"}, isMeta=True),
            _claude("assistant", {"type": "text", "text": "Unteragent"}, isSidechain=True),
            _claude("assistant", {"type": "text", "text": "Fertig ü"}))
    d = cm.stand("probe")
    assert (d["harness"], d["sitzung"], d["status"]) == ("claude", CLAUDE, "rechnet")
    assert [(b["rolle"], b["text"]) for b in d["beitraege"]] == [
        ("nutzer", "Bitte bauen"), ("gedanke", "erst denken"), ("werkzeug", "Bash, Edit"), ("agent", "Fertig ü")]
    assert not any(w in json.dumps(d) for w in ("GEHEIM", "AUSGABE", "intern"))


def test_nachricht_waehrend_der_arbeit_erscheint_automatisches_nicht(heim):
    basis, bindungen = heim
    bindungen.append(("probe", "claude", CLAUDE))

    def anhang(**a):
        return {"type": "attachment", "timestamp": "2026-12-22T11:00:01Z", "attachment": {"type": "queued_command", "commandMode": "prompt", **a}}
    _zeilen(basis / ".claude" / "projects" / "p" / f"{CLAUDE}.jsonl",
            _claude("assistant", {"type": "tool_use", "name": "Bash", "input": {}}),
            anhang(prompt="Noch ein Wunsch", origin={"kind": "human"}),
            anhang(prompt=[{"type": "text", "text": "Schau hier"}, {"type": "image", "source": {"data": "ROHBILD"}}], origin={"kind": "human"}),
            anhang(prompt="AUTOMATISCH", commandMode="task-notification"),
            anhang(prompt="FREMDER CHAT", origin={"kind": "peer"}),
            {"type": "attachment", "attachment": {"type": "file", "content": "DATEI"}},
            _claude("assistant", {"type": "text", "text": "Mache ich"}))
    d = cm.stand("probe")
    assert [(b["rolle"], b["text"]) for b in d["beitraege"]] == [
        ("werkzeug", "Bash"), ("nutzer", "Noch ein Wunsch"), ("nutzer", "Schau hier"), ("nutzer", cm.BILD), ("agent", "Mache ich")]
    assert not any(w in json.dumps(d) for w in ("AUTOMATISCH", "FREMDER", "ROHBILD", "DATEI"))


def test_nachladen_haelt_aufgeklapptes_und_leseposition():
    js = leitwarte_ui.render_js()
    zeigen = js[js.index("  function mitlesenZeigen("):js.index("  // #371: Enter sendet")]
    assert 'knoten("details"' in zeigen and "g.open = !!offen[id]" in zeigen and "liste.scrollTop = z.offsetTop - versatz" in zeigen
    start = js[js.index("  async function mitlesenStart("):js.index("  function mitlesenStop(")]
    assert '"rechnet" ? 1500 : 4000' in start and "!document.hidden" in start


def test_codex_antigravity_und_hermes(heim, monkeypatch):
    basis, bindungen = heim
    bindungen += [("c", "codex", CODEX), ("a", "agy", "agy-0001"), ("h", "hermes", "hermes-0001")]
    def cx(**p):
        return {"type": "response_item", "timestamp": "2026-12-22T11:00:00Z", "payload": p}
    _zeilen(basis / ".codex" / "sessions" / "2026" / f"rollout-x-{CODEX}.jsonl",
            cx(type="message", role="user", content=[{"type": "input_text", "text": "<environment_context>x</environment_context>"}]),
            cx(type="message", role="user", content=[{"type": "input_text", "text": "Prüfe"}]),
            cx(type="reasoning", summary=[{"type": "summary_text", "text": "Plan"}], encrypted_content="ROH"),
            cx(type="function_call", name="shell", arguments="{}"),
            cx(type="message", role="assistant", content=[{"type": "output_text", "text": "Geprüft"}]))
    assert [(b["rolle"], b["text"]) for b in cm.stand("c")["beitraege"]] == [
        ("nutzer", "Prüfe"), ("gedanke", "Plan"), ("werkzeug", "shell"), ("agent", "Geprüft")]
    _zeilen(basis / ".gemini" / "antigravity" / "brain" / "agy-0001" / ".system_generated" / "logs" / "transcript.jsonl",
            {"type": "USER_INPUT", "content": "Los"}, {"type": "PLANNER_RESPONSE", "content": "Mache ich", "tool_calls": [{"name": "run"}]})
    assert [(b["rolle"], b["text"]) for b in cm.stand("a")["beitraege"]] == [("nutzer", "Los"), ("agent", "Mache ich"), ("werkzeug", "run")]
    db = basis / "state.db"
    con = sqlite3.connect(db)
    con.execute("create table messages (id integer primary key, session_id text, role text, content text, timestamp real)")
    con.executemany("insert into messages (session_id, role, content, timestamp) values (?,?,?,?)",
                    [("hermes-0001", "user", "Hallo", 1.0), ("hermes-0001", "tool", "ROH", 2.0), ("hermes-0001", "assistant", "Ja", 3.0), ("fremd", "assistant", "FREMD", 4.0)])
    con.commit(); con.close()
    monkeypatch.setattr(chat_discovery, "hermes_db_pfad", lambda: db)
    assert [(b["rolle"], b["text"]) for b in cm.stand("h")["beitraege"]] == [("nutzer", "Hallo"), ("agent", "Ja")]


def test_sensibel_unbekannt_und_neueste_sitzung(heim, monkeypatch):
    basis, bindungen = heim
    assert cm.stand("leer")["beitraege"] == [] and "Kein Chat" in cm.stand("leer")["grund"]
    bindungen += [("probe", "claude", CLAUDE), ("probe", "codex", CODEX)]
    alt = basis / ".claude" / "projects" / "p" / f"{CLAUDE}.jsonl"
    neu = basis / ".codex" / "sessions" / f"rollout-{CODEX}.jsonl"
    _zeilen(alt, _claude("assistant", {"type": "text", "text": "alt"}))
    _zeilen(neu, {"type": "response_item", "payload": {"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": "neu"}]}})
    os.utime(alt, (1, 1))
    assert cm.stand("probe")["harness"] == "codex"
    assert cm.stand("probe", "claude")["beitraege"][-1]["text"] == "alt"
    monkeypatch.setattr(chat_inspektor, "ist_sensibles_thema", lambda t: t == "probe")
    gesperrt = cm.stand("probe")
    assert gesperrt["beitraege"] == [] and gesperrt["sitzung"] == "" and "Hermes" in gesperrt["grund"]


def test_unveraenderter_stand_wird_nicht_erneut_gesendet(heim):
    basis, bindungen = heim
    bindungen.append(("probe", "claude", CLAUDE))
    _zeilen(basis / ".claude" / "projects" / "p" / f"{CLAUDE}.jsonl", _claude("assistant", {"type": "text", "text": "x" * 9000}))
    erst = cm.stand("probe")
    assert len(erst["beitraege"][0]["text"]) <= cm.TEXT_MAX + 2
    zweit = cm.stand("probe", marke=erst["marke"])
    assert zweit["unveraendert"] and "beitraege" not in zweit


def test_route_verlangt_token_und_nimmt_keine_sitzungs_id(heim):
    basis, bindungen = heim
    bindungen.append(("probe", "claude", CLAUDE))
    _zeilen(basis / ".claude" / "projects" / "p" / f"{CLAUDE}.jsonl", _claude("assistant", {"type": "text", "text": "Hallo"}))
    srv = mobile_server.server_erstellen("127.0.0.1", 0, token=TOKEN, board_fn=lambda: {})
    Thread(target=srv.serve_forever, daemon=True).start()
    try:
        def ruf(frage, token=TOKEN):
            r = urllib.request.Request(f"http://127.0.0.1:{srv.server_address[1]}/api/chat/mitlesen?{frage}",
                                       headers={"Authorization": f"Bearer {token}"} if token else {})
            try:
                with urllib.request.urlopen(r, timeout=5) as a:
                    return a.status, json.loads(a.read())
            except urllib.error.HTTPError as e:
                return e.code, {}
        assert ruf("thema=probe", token=None)[0] == 401
        assert ruf("thema=probe")[1]["beitraege"][0]["text"] == "Hallo"
        assert ruf(f"thema=fremd&sitzung={CLAUDE}")[1]["beitraege"] == []
    finally:
        srv.shutdown(); srv.server_close()


def test_detailansicht_liest_mit_statt_eine_zweite_sitzung_zu_oeffnen():
    js = leitwarte_ui.render_js()
    fokus = js[js.index("function fokusZeigen("):js.index("function fokusSchliessen(")]
    assert "mitlesenStart(projekt, harness)" in fokus and "terminalMitResume" not in fokus
    assert "mitlesenStop()" in js[js.index("function fokusSchliessen("):js.index('el("fokus-zu")')]
    assert "Chat fortsetzen (Terminal)" in js                       # ausdrücklicher Klick bleibt möglich
    assert 'id="mitlesen"' in leitwarte_ui.render_html()


def test_nur_echter_text_wird_gezeigt(heim):
    """Fremdprüfung #360: Listen oder Objekte statt Text dürfen nicht als Ganzes in der Anzeige landen."""
    basis, bindungen = heim
    bindungen += [("a", "agy", "agy-0001"), ("probe", "claude", CLAUDE)]
    _zeilen(basis / ".gemini" / "antigravity" / "brain" / "agy-0001" / ".system_generated" / "logs" / "transcript.jsonl",
            {"type": "PLANNER_RESPONSE", "content": [{"args": "GEHEIM"}]}, {"type": "PLANNER_RESPONSE", "content": "ok"})
    _zeilen(basis / ".claude" / "projects" / "p" / f"{CLAUDE}.jsonl", _claude("assistant", {"type": "text", "text": {"x": "GEHEIM"}}))
    assert [b["text"] for b in cm.stand("a")["beitraege"]] == ["ok"]
    assert cm.stand("probe")["beitraege"] == []
