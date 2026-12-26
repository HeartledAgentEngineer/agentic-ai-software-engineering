"""Orbi proaktiv (W6, Issue #421): Hinweise ohne Nachfrage, über HTTP und MCP."""
from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import pytest

from orbitdesk import mcp_server, mobile_server, orbi_proaktiv
from orbitdesk.kaskade import HarnessStand

TOKEN = "p" * 40


def _staende():
    reset = datetime(2026, 12, 14, 18, 0, tzinfo=timezone.utc)
    return ({
        "claude": HarnessStand("claude", "unbekannt", "Claude-Messung veraltet/fehlt"),
        "codex": HarnessStand("codex", "limit", max_prozent=100.0, reset=reset),
        "agy": HarnessStand("agy", "frei", max_prozent=85.0),
        "hermes": HarnessStand("hermes", "frei", max_prozent=0.0),
    }, 95.0)


def _prs():
    return [{"nummer": 7, "titel": "Fertig", "entwurf": False, "aktualisiert": "x", "url": "https://github.com/a/b/pull/7"},
            {"nummer": 8, "titel": "Entwurf", "entwurf": True, "aktualisiert": "y", "url": ""}]


def test_hinweise_aus_allen_quellen_wichtigste_zuerst():
    d = orbi_proaktiv.hinweise(staende_fn=_staende, wartende_fn=lambda: ["typefree (codex): bereit – fertig"],
                               prs_fn=_prs)
    arten = [h["art"] for h in d["hinweise"]]
    assert arten[:2] == ["messung", "limit"] or arten[:2] == ["limit", "messung"]
    assert set(arten) == {"messung", "limit", "limit_nah", "chat", "pr"}
    assert "Antigravity steht bei 85 %" in " ".join(h["text"] for h in d["hinweise"])
    assert [h for h in d["hinweise"] if h["art"] == "pr"][0]["link"].endswith("/pull/7")
    assert d["fehler"] == {}
    assert len({h["kennung"] for h in d["hinweise"]}) == len(d["hinweise"])


def test_kennung_stabil_fuer_gleichen_stand():
    a = orbi_proaktiv.hinweise(staende_fn=_staende, wartende_fn=list, prs_fn=_prs)
    b = orbi_proaktiv.hinweise(staende_fn=_staende, wartende_fn=list, prs_fn=_prs)
    assert [h["kennung"] for h in a["hinweise"]] == [h["kennung"] for h in b["hinweise"]]


def test_scheiternde_quelle_verdeckt_die_anderen_nicht():
    def kaputt():
        raise RuntimeError("gh fehlt")
    d = orbi_proaktiv.hinweise(staende_fn=_staende, wartende_fn=list, prs_fn=kaputt)
    assert d["fehler"] == {"prs": "RuntimeError"} and d["hinweise"]


def test_route_und_mcp(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr("orbitdesk.signale.daten_ordner", lambda: tmp_path)
    fest = {"hinweise": [{"art": "pr", "stufe": 1, "text": "PR #7", "kennung": "k1"}], "fehler": {}}
    srv = mobile_server.server_erstellen("127.0.0.1", 0, token=TOKEN, status_fn=lambda: {}, zustellen_async=False,
                                         hinweise_fn=lambda: fest)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    try:
        url = f"http://127.0.0.1:{srv.server_address[1]}/api/orbi/hinweise"
        oeffner = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        anfrage = urllib.request.Request(url, headers={"Authorization": f"Bearer {TOKEN}"})
        with oeffner.open(anfrage, timeout=5) as antwort:
            assert json.loads(antwort.read()) == fest
        with pytest.raises(urllib.error.HTTPError) as fehler:
            oeffner.open(urllib.request.Request(url), timeout=5)
        assert fehler.value.code == 401
    finally:
        srv.shutdown()
        srv.server_close()
        thread.join(timeout=2)
    assert "orbitdesk_hinweise" in mcp_server.FERN_ERLAUBT
    monkeypatch.setattr(orbi_proaktiv, "hinweise", lambda: fest)
    antwort = mcp_server.handle_rpc_anfrage({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                             "params": {"name": "orbitdesk_hinweise", "arguments": {}}},
                                            erlaubt=mcp_server.FERN_ERLAUBT)
    assert json.loads(antwort["result"]["content"][0]["text"]) == fest


def test_fremde_links_werden_verworfen():
    h = orbi_proaktiv.pr_hinweise([{"nummer": 1, "titel": "x", "url": "javascript:alert(1)"}])
    assert h[0]["link"] == ""
