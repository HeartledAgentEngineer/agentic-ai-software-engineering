"""Der Demo-Server zeigt nur Erfundenes: jede Stufe der Beispielaufgabe, keine Schreibwege, keine Daten dieses PCs."""
from __future__ import annotations

import importlib.util
import json
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from orbitdesk import leitwarte_daten


@pytest.fixture
def demo(tmp_path, monkeypatch):
    monkeypatch.setenv("ORBITDESK_DATEN", "")
    monkeypatch.setenv("ORBITDESK_REPO", "")
    monkeypatch.setattr(leitwarte_daten, "_ausfuehren", leitwarte_daten._ausfuehren)      # danach gilt wieder der echte Weg
    spec = importlib.util.spec_from_file_location("demo_server", Path(__file__).parents[1] / "scripts" / "demo_server.py")
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    server = modul.build_server(tmp_path, 0)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def anfrage(pfad, methode="GET", token=server.token):
        r = urllib.request.Request(f"http://127.0.0.1:{server.server_address[1]}{pfad}", method=methode, data=b"{}" if methode == "POST" else None,
                                   headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(r, timeout=60) as antwort:
                return antwort.status, json.loads(antwort.read())
        except urllib.error.HTTPError as fehler:
            return fehler.code, json.loads(fehler.read())

    yield anfrage
    server.shutdown()
    server.server_close()


def test_beispielaufgabe_geht_von_geplant_bis_gemergt(demo):
    def stand():
        board = demo("/api/board")[1]
        assert board["fehler"] == []
        prs = {p["nummer"]: p["ci"] for p in board["prs"]}
        return 12 in {i["nummer"] for i in board["issues"]}, prs.get(23), 23 in {g["nummer"] for g in board["gelandet"]}

    assert stand() == (True, None, False)
    folge = []
    for _ in range(4):
        folge.append((demo("/demo/next")[1]["stage"], *stand()[1:]))
    assert [f[0] for f in folge] == ["coding", "checks running", "ready to land", "merged"]
    assert folge[0][1:] == (None, False) and folge[2][1:] == ("gruen", False) and folge[3][1:] == (None, True)
    assert folge[1][1] not in (None, "gruen", "rot")


def test_demo_liest_diesen_pc_nicht_und_schreibt_nichts(demo):
    for pfad in ("/api/hermes/kosten", "/api/status", "/api/chat/mitlesen", "/"):
        assert demo(pfad)[0] == 404
    for pfad in ("/api/orbi/starten", "/api/orbi/frage", "/api/steuerung", "/api/mcp"):
        assert demo(pfad, "POST")[0] == 403
    for pfad in ("/api/board", "/api/aktivitaet", "/api/orbi/brain", "/demo/next"):
        assert demo(pfad, token="falsch")[0] == 401
