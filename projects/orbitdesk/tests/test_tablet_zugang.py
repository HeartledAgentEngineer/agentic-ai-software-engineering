"""Zugang zum Ansehen für ein Gerät im privaten Netz (#481)."""
from __future__ import annotations

import http.client
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from orbitdesk import leitwarte_ui, tablet_zugang as tz

GERAET = "100.64.0.7"


@pytest.fixture
def aufbau(tmp_path):
    gesehen: list[tuple[str, str | None]] = []
    gesendet: list[tuple] = []

    class Ziel(BaseHTTPRequestHandler):
        def log_message(self, *a):
            return

        def do_GET(self):
            gesehen.append((self.path, self.headers.get("Authorization")))
            roh = leitwarte_ui.render_html().encode() if self.path == "/leitwarte" else b'{"ok": true}'
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(roh)))
            self.end_headers()
            self.wfile.write(roh)

        def do_POST(self):
            gesendet.append((self.path, self.headers.get("Authorization"), self.headers.get("Origin"),
                             self.rfile.read(int(self.headers["Content-Length"]))))
            self.do_GET()

    ziel = ThreadingHTTPServer(("127.0.0.1", 0), Ziel)
    pfad = tmp_path / "tablet.json"
    dienst = tz.TabletZugang(GERAET, 0, ziel_port=ziel.server_address[1], pfad=pfad, ziel_token_fn=lambda: "pc-token")
    for s in (ziel, dienst):
        threading.Thread(target=s.serve_forever, daemon=True).start()

    def ruf(weg, *, methode="GET", schluessel=None, von=GERAET, inhalt=None, mehr=None):
        kopf = dict(mehr or {})
        if von:
            kopf["X-Forwarded-For"] = von
        if schluessel is not None:
            kopf["Authorization"] = "Bearer " + schluessel
        v = http.client.HTTPConnection("127.0.0.1", dienst.server_address[1], timeout=5)
        v.request(methode, weg, body=inhalt, headers=kopf)
        a = v.getresponse()
        text = a.read().decode()
        v.close()
        return a.status, text

    ruf.dienst, ruf.gesendet = dienst, gesendet
    yield ruf, gesehen, pfad
    for s in (dienst, ziel):
        s.shutdown()
        s.server_close()


def test_daten_nur_mit_geraeteschluessel_und_pc_token_bleibt_innen(aufbau):
    ruf, gesehen, pfad = aufbau
    neu = tz.schluessel_anlegen(pfad)
    assert ruf("/api/board")[0] == 401
    assert ruf("/api/board", schluessel="falsch")[0] == 401
    assert ruf("/api/board", schluessel="pc-token")[0] == 401
    assert gesehen == []
    status, text = ruf("/api/board", schluessel=neu)
    assert status == 200 and "pc-token" not in text
    assert gesehen == [("/api/board", "Bearer pc-token")]
    assert neu not in pfad.read_text(encoding="utf-8")


@pytest.mark.parametrize("von", [None, "100.64.0.8", "127.0.0.1", GERAET + ", 100.64.0.8"])
def test_fremdes_geraet_bekommt_nichts(aufbau, von):
    ruf, gesehen, pfad = aufbau
    neu = tz.schluessel_anlegen(pfad)
    assert ruf("/leitwarte", von=von)[0] == 403
    assert ruf("/api/board", schluessel=neu, von=von)[0] == 403
    assert gesehen == []


@pytest.mark.parametrize("weg", ["/api/verwaltung", "/api/chat/mitlesen", "/api/hermes/kosten/alle", "/api/orbi/verlauf",
                                 "/api/steuerung", "/api/entscheidungen", "/api/terminal/0123456789ab", "/api/board/neu",
                                 "/api/board/", "/api/%62oard"])
def test_nicht_freigegebene_adressen_enden_hier(aufbau, weg):
    ruf, gesehen, pfad = aufbau
    assert ruf(weg, schluessel=tz.schluessel_anlegen(pfad))[0] == 403
    assert gesehen == []


@pytest.mark.parametrize("frage, weiter", [("?zeitraum=monat", "zeitraum=monat"), ("", "zeitraum=woche"), ("?zeitraum=x%26y=1&z=2", "zeitraum=woche"),
                                           ("?chat=0123456789ab", "chat=0123456789ab"), ("?chat=../board%26x=1", "zeitraum=woche")])
def test_kosten_je_chat_nur_mit_schluessel_und_bekanntem_zeitraum(aufbau, frage, weiter):
    ruf, gesehen, pfad = aufbau
    neu = tz.schluessel_anlegen(pfad)
    assert ruf("/api/hermes/kosten" + frage)[0] == 401 and gesehen == []
    assert ruf("/api/hermes/kosten" + frage, schluessel=neu)[0] == 200
    assert gesehen == [("/api/hermes/kosten?" + weiter, "Bearer pc-token")]


@pytest.mark.parametrize("methode", ["POST", "PUT", "PATCH", "DELETE"])
def test_bedienen_geht_nicht(aufbau, methode):
    ruf, gesehen, pfad = aufbau
    neu = tz.schluessel_anlegen(pfad)
    for weg in ("/api/board", "/api/anmelden", "/api/steuerung", "/api/orbi/frage", "/api/mcp"):
        assert ruf(weg, methode=methode, schluessel=neu)[0] == 403
    assert gesehen == []


def test_neuer_schluessel_und_sperre_wirken_sofort(aufbau):
    ruf, _, pfad = aufbau
    alt = tz.schluessel_anlegen(pfad)
    assert ruf("/api/version", schluessel=alt)[0] == 200
    neu = tz.schluessel_anlegen(pfad)
    assert ruf("/api/version", schluessel=alt)[0] == 401
    assert ruf("/api/version", schluessel=neu)[0] == 200
    tz.sperren(pfad)
    assert ruf("/api/version", schluessel=neu)[0] == 401


def test_raten_wird_gebremst(aufbau):
    ruf, _, pfad = aufbau
    neu = tz.schluessel_anlegen(pfad)
    for _ in range(tz.MAX_FEHLVERSUCHE):
        assert ruf("/api/version", schluessel="falsch")[0] == 401
    assert ruf("/api/version", schluessel="falsch")[0] == 429
    assert ruf("/api/version", schluessel=neu)[0] == 200      # der richtige bleibt frei


def test_seite_startet_und_nur_tailscale_adressen(aufbau):
    ruf, gesehen, _ = aufbau
    assert ruf("/")[0] == 302
    status, seite = ruf("/leitwarte?x=1")
    assert status == 200 and "<title>OrbitDesk" in seite
    assert "Geräteschlüssel für dieses Tablet" in seite and "--token-anzeigen" not in seite
    assert ruf("/assets/hangar.jpg")[0] == 200
    assert gesehen == [("/leitwarte", None), ("/assets/hangar.jpg", None)]      # dieselbe Seite wie am PC, ohne PC-Token
    for falsch in ("", "192.168.0.5", "8.8.8.8", "tablet"):
        with pytest.raises(ValueError):
            tz.geraet_pruefen(falsch)


def test_ohne_webserver_klare_meldung(tmp_path):
    dienst = tz.TabletZugang(GERAET, 0, ziel_port=1, pfad=tmp_path / "x.json", ziel_token_fn=lambda: "t")
    threading.Thread(target=dienst.serve_forever, daemon=True).start()
    v = http.client.HTTPConnection("127.0.0.1", dienst.server_address[1], timeout=10)
    v.request("GET", "/three.min.js", headers={"X-Forwarded-For": GERAET})
    a = v.getresponse()
    assert a.status == 502 and "antwortet" in json.loads(a.read())["fehler"]
    dienst.shutdown()
    dienst.server_close()


HOST = {"Host": "pc.example.ts.net:8443", "Origin": "https://pc.example.ts.net:8443", "Content-Type": "application/json"}


def test_mit_steuern_kommen_orbi_chats_und_bedienung_durch(aufbau):
    ruf, gesehen, pfad = aufbau
    neu = tz.schluessel_anlegen(pfad)
    ruf.dienst.umfang_fn = lambda: "bedienen"
    for weg in tz.STEUERN_LESEN:
        assert ruf(weg)[0] == 401 and ruf(weg + "?a=1", schluessel=neu)[0] == 200
        assert gesehen[-1] == (weg + "?a=1", "Bearer pc-token")
    for weg in [*tz.STEUERN_SENDEN, "/api/entscheidungen/" + "a" * 32 + "/antworten"]:
        assert ruf(weg, methode="POST", inhalt=b"{}", mehr=HOST)[0] == 401
        assert ruf(weg, methode="POST", inhalt=b'{"art": "automatik"}', mehr=HOST, schluessel=neu)[0] == 200
        assert ruf.gesendet[-1] == (weg, "Bearer pc-token", None, b'{"art": "automatik"}')
    assert len(ruf.gesendet) == len(tz.STEUERN_SENDEN) + 1


@pytest.mark.parametrize("weg", ["/api/anmelden", "/api/mcp", "/api/orbi/anruf", "/api/terminal/start", "/api/terminal/0123456789ab/input",
                                 "/api/ansage/sortieren", "/api/board", "/api/entscheidungen/x/antworten", "/api/steuerung/"])
def test_auch_mit_steuern_bleiben_token_terminal_und_mikrofon_am_pc(aufbau, weg):
    ruf, gesehen, pfad = aufbau
    neu = tz.schluessel_anlegen(pfad)
    ruf.dienst.umfang_fn = lambda: "bedienen"
    assert ruf(weg, methode="POST", inhalt=b"{}", mehr=HOST, schluessel=neu)[0] == 403
    assert ruf("/api/terminal/0123456789ab", schluessel=neu)[0] == 403
    assert gesehen == [] and ruf.gesendet == []


def test_steuern_nur_vom_geraet_von_der_eigenen_seite_und_nicht_beliebig_gross(aufbau):
    ruf, gesehen, pfad = aufbau
    neu = tz.schluessel_anlegen(pfad)
    ruf.dienst.umfang_fn = lambda: "bedienen"
    sende = dict(methode="POST", schluessel=neu)
    assert ruf("/api/steuerung", inhalt=b"{}", mehr=HOST, von="100.64.0.8", **sende)[0] == 403
    assert ruf("/api/steuerung", inhalt=b"{}", mehr=dict(HOST, Origin="https://boese.example"), **sende)[0] == 403
    assert ruf("/api/steuerung", inhalt=b"{}", mehr=dict(HOST, Origin="null"), **sende)[0] == 403
    assert ruf("/api/steuerung", inhalt=None, mehr=dict(HOST, **{"Content-Length": str(tz.MAX_INHALT + 1)}), **sende)[0] == 413
    assert ruf("/api/steuerung", inhalt=None, mehr=dict(HOST, **{"Content-Length": "-1"}), **sende)[0] == 411
    assert gesehen == [] and ruf.gesendet == []
