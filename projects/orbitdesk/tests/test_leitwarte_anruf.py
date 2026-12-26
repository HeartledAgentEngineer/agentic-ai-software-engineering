"""#101: Live-Anruf mit Orbi aus OrbitDesk Web (Steuerung, Routen, Oberfläche)."""
from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from datetime import datetime, timezone

import pytest

from orbitdesk import leitwarte_anruf, leitwarte_ui, mobile_server

TOKEN = "t" * 40   # pii-schranke: erlaubt (synthetisches Test-Token)


class FalscheSitzung:
    """Steht für sprach_agent.JarvisLiveSession: kein Mikrofon, nur Aufrufe zählen."""

    def __init__(self, **kwargs):
        self.kwargs = kwargs
        self.starts = 0
        self.enden = 0

    def anruf_starten(self):
        self.starts += 1
        self.kwargs["callback_zustand"]("hoeren", "Orbi hört zu …")
        return "Hallo"

    def anruf_beenden(self):
        self.enden += 1
        return "Ende"


def _anruf():
    gebaut = []

    def fabrik(**kwargs):
        gebaut.append(FalscheSitzung(**kwargs))
        return gebaut[-1]
    uhr = lambda: datetime(2026, 12, 16, 9, 30, tzinfo=timezone.utc)   # noqa: E731
    return leitwarte_anruf.Anruf(fabrik, faden=lambda ziel: ziel(), uhr=uhr), gebaut


def test_starten_baut_eine_sitzung_und_startet_einmal():
    anruf, gebaut = _anruf()
    stand = anruf.starten()
    assert len(gebaut) == 1 and gebaut[0].starts == 1
    assert stand["aktiv"] is True and stand["zustand"] == "hoeren"
    anruf.starten()                                     # zweiter Klick startet keinen zweiten Anruf
    assert gebaut[0].starts == 1


def test_gespraechszeilen_mit_wer_zeit_und_ab_filter():
    anruf, gebaut = _anruf()
    anruf.starten()
    rueckruf = gebaut[0].kwargs["callback_transkript"]
    rueckruf("Nutzer", "Welche Missionen laufen?")
    rueckruf("Klaus", "Drei Shuttles sind unterwegs.")
    rueckruf("Klaus", "   ")                           # leere Sätze kommen nicht an
    alle = anruf.stand()["zeilen"]
    assert [(z["nr"], z["wer"]) for z in alle] == [(1, "du"), (2, "orbi")]
    assert alle[0]["zeit"].startswith("2026-12-16T09:30")
    assert [z["nr"] for z in anruf.stand(ab=1)["zeilen"]] == [2]


def test_beenden_legt_auf_und_ohne_anruf_passiert_nichts():
    anruf, gebaut = _anruf()
    assert anruf.beenden()["aktiv"] is False and gebaut == []
    anruf.starten()
    stand = anruf.beenden()
    assert gebaut[0].enden == 1 and stand["aktiv"] is False and stand["zustand"] == "aufgelegt"
    anruf.starten()                                     # erneuter Anruf nutzt dieselbe Sitzung
    assert len(gebaut) == 1 and gebaut[0].starts == 2


@pytest.fixture()
def server():
    anruf, gebaut = _anruf()
    srv = mobile_server.OrbitDeskWebServer("127.0.0.1", 0, token=TOKEN, status_fn=lambda: {"themen": []},
                                           board_fn=lambda: {}, anruf=anruf)
    faden = threading.Thread(target=srv.serve_forever, daemon=True)
    faden.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", srv, gebaut
    srv.shutdown()
    srv.server_close()


def _rufen(url, methode="GET", body=None, token: str | None = TOKEN, kopf=None):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    if body is not None:
        headers["Content-Type"] = "application/json"
    headers.update(kopf or {})
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None,
                                 headers=headers, method=methode)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=5) as antwort:
            return antwort.status, json.loads(antwort.read() or b"{}")
    except urllib.error.HTTPError as fehler:
        return fehler.code, json.loads(fehler.read() or b"{}")


def test_routen_starten_abholen_beenden(server):
    basis, _srv, gebaut = server
    code, stand = _rufen(basis + "/api/orbi/anruf", "POST", {"aktion": "start"})
    assert code == 200 and stand["aktiv"] is True and gebaut[0].starts == 1
    gebaut[0].kwargs["callback_transkript"]("Nutzer", "Hallo Orbi")
    code, stand = _rufen(basis + "/api/orbi/anruf?ab=0")
    assert code == 200 and stand["zeilen"][0]["text"] == "Hallo Orbi"
    assert _rufen(basis + "/api/orbi/anruf?ab=1")[1]["zeilen"] == []
    code, stand = _rufen(basis + "/api/orbi/anruf", "POST", {"aktion": "ende"})
    assert code == 200 and stand["aktiv"] is False and gebaut[0].enden == 1


def test_routen_schuetzen_token_origin_und_aktion(server):
    basis, _srv, gebaut = server
    assert _rufen(basis + "/api/orbi/anruf", token=None)[0] == 401
    assert _rufen(basis + "/api/orbi/anruf", "POST", {"aktion": "start"}, token="x" * 40)[0] == 401
    assert _rufen(basis + "/api/orbi/anruf", "POST", {"aktion": "start"},
                  kopf={"Origin": "http://fremd.example"})[0] == 403
    assert _rufen(basis + "/api/orbi/anruf", "POST", {"aktion": "lauschen"})[0] == 400
    assert gebaut == []                                # nichts davon hat das Mikrofon geöffnet


def test_anruf_nur_vom_pc_selbst(server, monkeypatch):
    basis, _srv, gebaut = server
    monkeypatch.setattr(mobile_server._OrbitDeskHandler, "_vom_pc", lambda self: False)   # z. B. Handy im Netz
    assert _rufen(basis + "/api/orbi/anruf")[0] == 403
    assert _rufen(basis + "/api/orbi/anruf", "POST", {"aktion": "start"})[0] == 403
    assert gebaut == []


def test_oberflaeche_hat_anrufknopf_und_holt_zeilen():
    html, js = leitwarte_ui.render_html(), leitwarte_ui.render_js()
    assert 'id="anruf"' in html and 'id="anruf-stand"' in html
    assert "/api/orbi/anruf" in js and "anrufAbholen" in js and "hört sich dabei nicht selbst" in js
