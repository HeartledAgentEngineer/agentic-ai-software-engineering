"""Der Demo-Server zeigt nur Erfundenes: jede Stufe der Beispielaufgabe, keine Schreibwege, keine Daten dieses PCs."""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import threading
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from orbitdesk import leitwarte_daten


@pytest.fixture
def fremdes_repo(tmp_path_factory, monkeypatch):
    """Ein Repository, auf das die Umgebung zeigt. Die Demo darf es nie anfassen."""
    for name in [n for n in os.environ if n.upper().startswith("GIT_")]:
        monkeypatch.delenv(name)       # schon das Anlegen darf keiner geerbten Umgebung folgen
    ordner = tmp_path_factory.mktemp("echt")
    subprocess.run(["git", "init", "-q", str(ordner)], check=True)
    monkeypatch.setenv("GIT_DIR", str(ordner / ".git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(ordner))
    return ordner


@pytest.fixture
def demo(tmp_path, monkeypatch, fremdes_repo):
    monkeypatch.setenv("ORBITDESK_DATEN", "")
    monkeypatch.setenv("ORBITDESK_REPO", "")
    monkeypatch.setattr(leitwarte_daten, "_ausfuehren", leitwarte_daten._ausfuehren)      # danach gilt wieder der echte Weg
    spec = importlib.util.spec_from_file_location("demo_server", Path(__file__).parents[1] / "scripts" / "demo_server.py")
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    server = modul.build_server(tmp_path, 0)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def anfrage(pfad, methode="GET", token=server.token, **kopf):
        r = urllib.request.Request(f"http://127.0.0.1:{server.server_address[1]}{pfad}", method=methode, data=b"{}" if methode == "POST" else None,
                                   headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json", **kopf})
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


def test_gruene_beispielaufgabe_gilt_als_frisch_und_hochgeladen(demo):
    """Ohne Commit und Abrufzeit meldet die Leitwarte „Stand veraltet“, und das Shuttle landet nie."""
    for _ in range(3):
        demo("/demo/next")
    board = demo("/api/board")[1]
    pr = next(p for p in board["prs"] if p["nummer"] == 23)
    baum = next(w for w in board["worktrees"] if w["name"] == "wt-weather")
    assert len(pr["pr_commit"]) == 7 and pr["merge"] == "bereit" and pr["landung"].get("frei") is not False
    assert datetime.now(timezone.utc) - datetime.fromisoformat(board["github_abruf"]) < timedelta(seconds=60)
    assert baum["ungepusht"] == 0


def test_demo_liest_diesen_pc_nicht_und_schreibt_nichts(demo):
    for pfad in ("/api/hermes/kosten", "/api/status", "/api/chat/mitlesen", "/"):
        assert demo(pfad)[0] == 404
    for pfad in ("/api/orbi/starten", "/api/orbi/frage", "/api/steuerung", "/api/mcp"):
        assert demo(pfad, "POST")[0] == 403
    for pfad in ("/api/board", "/api/aktivitaet", "/api/orbi/brain", "/demo/next"):
        assert demo(pfad, token="falsch")[0] == 401
    for pfad, methode in (("/demo/next", "GET"), ("/api/aktivitaet", "GET"), ("/api/board/neu", "POST")):
        assert demo(pfad, methode, Origin="https://fremd.example")[0] == 403
        assert demo(pfad, methode, Host="fremd.example")[0] == 403
    assert demo("/demo/next")[1]["stage"] == "coding"      # die abgelehnten Aufrufe haben nichts weitergeschaltet


def test_demo_laesst_ein_repository_aus_der_umgebung_in_ruhe(demo, fremdes_repo):
    assert [p.name for p in fremdes_repo.iterdir()] == [".git"]
    assert not (fremdes_repo / ".git" / "index").exists() and not list((fremdes_repo / ".git" / "refs" / "heads").iterdir())
