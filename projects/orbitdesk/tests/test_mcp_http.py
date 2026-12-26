"""MCP über HTTP (`POST /api/mcp`, Issue #410): Allowlist für den Fernzugriff vom Handy."""
from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from orbitdesk import leitwarte_orbi, mcp_server, mobile_server

TOKEN = "m" * 40


@pytest.fixture()
def server(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr("orbitdesk.signale.daten_ordner", lambda: tmp_path)
    srv = mobile_server.server_erstellen(
        "127.0.0.1", 0, token=TOKEN, status_fn=lambda: {}, board_fn=lambda: {}, zustellen_async=False
    )
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}/api/mcp"
    srv.shutdown()
    srv.server_close()
    thread.join(timeout=2)


def _rpc(url: str, nachricht: dict, *, token: str | None = TOKEN) -> tuple[int, dict | None]:
    kopf = {"Content-Type": "application/json"}
    if token:
        kopf["Authorization"] = f"Bearer {token}"
    anfrage = urllib.request.Request(url, data=json.dumps(nachricht).encode(), headers=kopf, method="POST")
    oeffner = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with oeffner.open(anfrage, timeout=15) as antwort:
            roh = antwort.read()
            return antwort.status, (json.loads(roh) if roh else None)
    except urllib.error.HTTPError as fehler:
        return fehler.code, None


def test_ohne_token_kein_zugriff(server):
    assert _rpc(server, {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, token=None)[0] == 401


def test_tools_list_zeigt_nur_die_allowlist(server):
    status, antwort = _rpc(server, {"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    namen = {t["name"] for t in antwort["result"]["tools"]}
    assert status == 200 and namen == set(mcp_server.FERN_ERLAUBT)
    assert "orbitdesk_chat_wecken" not in namen and "orbitdesk_goal_aktualisieren" not in namen


def test_direkte_eingriffe_sind_ueber_http_gesperrt(server):
    for name in ("orbitdesk_chat_wecken", "orbitdesk_goal_aktualisieren"):
        _, antwort = _rpc(server, {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                                   "params": {"name": name, "arguments": {}}})
        assert antwort["error"]["code"] == -32601


def test_orbi_werkzeug_ueber_http(server, monkeypatch):
    monkeypatch.setattr(leitwarte_orbi, "frage", lambda text: {"antwort": f"Plan für: {text}", "weg": "planer",
                                                                "intent": "-", "schritte": []})
    _, antwort = _rpc(server, {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                               "params": {"name": "orbitdesk_orbi", "arguments": {"text": "Setz readfree auf Codex"}}})
    inhalt = json.loads(antwort["result"]["content"][0]["text"])
    assert inhalt["weg"] == "planer" and inhalt["antwort"] == "Plan für: Setz readfree auf Codex"


def test_initialize_und_notification(server):
    status, antwort = _rpc(server, {"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {}})
    assert status == 200 and antwort["result"]["serverInfo"]["name"] == "orbitdesk-mcp"
    assert _rpc(server, {"jsonrpc": "2.0", "method": "notifications/initialized"}) == (202, None)


def test_lokales_stdio_behaelt_alle_werkzeuge():
    antwort = mcp_server.handle_rpc_anfrage({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    namen = {t["name"] for t in antwort["result"]["tools"]}
    assert {"orbitdesk_chat_wecken", "orbitdesk_board", "orbitdesk_orbi"} <= namen


# --- #105 (W7): Auftrag vom Handy starten -----------------------------------------------------------
BOARD_START = {"themen": [{"thema": "orbitdesk"}],
               "worktrees": [{"name": "wt-orbitdesk", "branch": "", "projekt": ""}],
               "issues": [{"nummer": 21, "titel": "Probe", "labels": ["projekt:orbitdesk"], "url": ""},
                          {"nummer": 22, "titel": "feat(orbitdesk): Probe", "labels": []}]}


def test_auftrag_starten_ueber_http_legt_nur_einen_plan_an(server, monkeypatch):
    monkeypatch.setattr(leitwarte_orbi.issue_thema, "laden", lambda: {})
    vorschlaege = []

    def vorschlagen(aeusserung, roh, on_sentence):
        vorschlaege.append(roh)
        return {"antwort": "Ich würde starten. Soll ich?", "wartet": True, "schritte": []}
    monkeypatch.setattr(mcp_server, "tool_board", lambda _a: BOARD_START)
    echt = leitwarte_orbi.starten
    monkeypatch.setattr(leitwarte_orbi, "starten",
                        lambda n, h, board: echt(n, h, board=board, vorschlagen_fn=vorschlagen))
    status, antwort = _rpc(server, {"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {
        "name": "orbitdesk_auftrag_starten", "arguments": {"issue": "#21", "harness": "codex"}}})
    assert status == 200 and "error" not in antwort
    ergebnis = json.loads(antwort["result"]["content"][0]["text"])
    assert ergebnis["wartet"] is True and ergebnis["thema"] == "orbitdesk"
    assert vorschlaege[0][0]["werkzeug"] == "chat_anweisen" and vorschlaege[0][0]["args"]["harness"] == "codex"


def test_auftrag_starten_fehler_kommt_als_rpc_fehler(server, monkeypatch):
    monkeypatch.setattr(mcp_server, "tool_board", lambda _a: BOARD_START)
    status, antwort = _rpc(server, {"jsonrpc": "2.0", "id": 8, "method": "tools/call", "params": {
        "name": "orbitdesk_auftrag_starten", "arguments": {"issue": 99}}})
    assert status == 200 and "nicht auf dem Board" in antwort["error"]["message"]


def test_handy_titel_allein_erlaubt_keinen_start(server, monkeypatch):
    monkeypatch.setattr(leitwarte_orbi.issue_thema, "laden", lambda: {})
    monkeypatch.setattr(mcp_server, "tool_board", lambda _a: BOARD_START)
    status, antwort = _rpc(server, {"jsonrpc": "2.0", "id": 9, "method": "tools/call", "params": {
        "name": "orbitdesk_auftrag_starten", "arguments": {"issue": 22, "harness": "codex"}}})
    assert status == 200 and "Ohne Projekt" in antwort["error"]["message"]


def test_mcp_board_meldet_projektzahlen_und_sperre(monkeypatch):
    from orbitdesk import folgestart, leitwarte_daten
    monkeypatch.setattr(leitwarte_orbi.issue_thema, "laden", lambda: {})
    monkeypatch.setattr(leitwarte_daten, "repo_wurzel", lambda: None)
    monkeypatch.setattr(leitwarte_daten, "board_daten", lambda *a, **k: BOARD_START)
    monkeypatch.setattr(folgestart, "status", lambda: {"orbitdesk": {"phase": "offen"}})
    stand = mcp_server.tool_board({})["issue_stand"]
    assert stand["gesamt"] == 2 and stand["ohne"] == 1
    assert "Folgeauftrag" in stand["karten"]["21"]["grund"]
    assert not stand["karten"]["22"]["startklar"]
