"""#488: Der Tablet-Zugang läuft im Webserver mit und wird in den Einstellungen geschaltet."""
import http.client
import json
import socket
import threading
import time
from types import SimpleNamespace

import pytest

from orbitdesk import anzeige, leitwarte_start, leitwarte_steuerung as ls, leitwarte_ui, tablet_dienst as td, tablet_zugang as tz

GERAET = "100.64.0.7"


@pytest.fixture(autouse=True)
def ordner(tmp_path, monkeypatch):
    monkeypatch.setattr(anzeige, "einstellungen_datei", lambda: tmp_path / "einstellungen.json")
    monkeypatch.setattr(tz, "datei", lambda: tmp_path / "tablet.json")
    monkeypatch.setattr(td, "_TAKT_S", 0.02)
    return tmp_path


def schalten(art, wert=None, ja=True):
    return ls.ausfuehren({"art": art, "wert": wert, **({"bestaetigt": True} if ja else {})}, lambda: SimpleNamespace())


def test_vorgabe_ist_aus_und_kaputtes_heisst_aus(ordner):
    assert td.lesen() == {"geraet": "", "umfang": "aus"}
    for roh in ({"umfang": "bedienen"}, {"geraet": "8.8.8.8", "umfang": "bedienen"}, {"geraet": GERAET, "umfang": "alles"}, {"geraet": GERAET, "umfang": ["bedienen"]},
                {"geraet": GERAET, "umfang": {}}, "x"):
        (ordner / "einstellungen.json").write_text(json.dumps({"tablet": roh}), encoding="utf-8")
        assert td.lesen()["umfang"] == "aus"


def test_schalten_erst_nach_ja_und_andere_einstellungen_bleiben(ordner):
    (ordner / "einstellungen.json").write_text('{"schwelle": 90}', encoding="utf-8")
    with pytest.raises(ls.SteuerFehler, match="Adresse"):
        schalten("tablet", "bedienen")
    with pytest.raises(ls.SteuerFehler, match="Tailscale"):
        schalten("tablet_geraet", "192.168.0.5")
    assert schalten("tablet_geraet", GERAET)["ok"]
    assert schalten("tablet", "bedienen", ja=False)["wartet"] and td.lesen()["umfang"] == "aus"
    assert schalten("tablet", "bedienen")["ok"] and td.lesen() == {"geraet": GERAET, "umfang": "bedienen"}
    assert json.loads((ordner / "einstellungen.json").read_text(encoding="utf-8"))["schwelle"] == 90


def test_neuer_schluessel_macht_den_alten_ungueltig():
    alt = tz.schluessel_anlegen()
    assert schalten("tablet_schluessel", ja=False)["wartet"] and tz.schluessel_gueltig(alt)
    neu = schalten("tablet_schluessel")["text"].split()[-1]
    assert tz.schluessel_gueltig(neu) and not tz.schluessel_gueltig(alt) and td.stand()["schluessel"] is True


def test_dienst_folgt_der_einstellung_und_aus_sperrt_sofort():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    schluessel = tz.schluessel_anlegen()

    def ruf(weg="/api/orbi/brain", inhalt=None):
        v = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        try:
            v.request("GET" if inhalt is None else "POST", weg, body=inhalt, headers={"X-Forwarded-For": GERAET, "Authorization": "Bearer " + schluessel})
            return v.getresponse().status
        except OSError:
            return None
        finally:
            v.close()

    def warten(soll):
        ende = time.monotonic() + 5
        while time.monotonic() < ende and ruf() != soll:
            time.sleep(0.02)
        assert ruf() == soll
    stop = threading.Event()
    wache = threading.Thread(target=td.beobachten, args=(stop, port), kwargs={"ziel_port": 1}, daemon=True)
    wache.start()
    try:
        assert ruf() is None
        td.setzen(geraet=GERAET, umfang="ansehen")
        warten(403)                                     # nur ansehen: Orbi bleibt zu
        td.setzen(umfang="bedienen")
        assert ruf() == 502                             # durchgelassen, der Webserver fehlt im Test
        for art in ("tablet", "tablet_geraet", "tablet_schluessel"):
            assert ruf("/api/steuerung", json.dumps({"art": art, "wert": "aus", "bestaetigt": True})) == 403
        assert ruf("/api/steuerung", "kein json") == 403 and ruf("/api/steuerung", '{"art": "automatik"}') == 502
        td.setzen(geraet="100.64.0.8")
        assert ruf() == 403                             # das bisherige Gerät ist mit dem Speichern draußen
        td.setzen(geraet=GERAET)
        assert ruf() == 502
        with socket.create_connection(("127.0.0.1", port), timeout=5) as halb:      # Anfrage läuft schon, dann „Aus“
            halb.sendall(f"POST /api/orbi/frage HTTP/1.1\r\nHost: x\r\nX-Forwarded-For: {GERAET}\r\nAuthorization: Bearer {schluessel}\r\n"
                         "Content-Length: 2\r\n\r\n".encode())
            time.sleep(0.3)
            td.setzen(umfang="aus")
            halb.sendall(b"{}")
            assert b" 403 " in halb.recv(200)
        assert ruf() in (403, None)                     # sofort, auch bevor der Dienst beendet ist
        warten(None)
    finally:
        stop.set()
        wache.join(5)
    assert not wache.is_alive()


@pytest.mark.parametrize("umfang, laeuft, starts", [("bedienen", False, 1), ("bedienen", True, 0), ("aus", False, 0)])
def test_symbol_startet_den_webserver_nur_mit_tablet(monkeypatch, umfang, laeuft, starts):
    leiste = pytest.importorskip("orbitdesk.leiste")      # das Symbol gibt es nur unter Windows
    gestartet = []
    td.setzen(geraet=GERAET, umfang=umfang)
    monkeypatch.setattr(leitwarte_start, "server_laeuft", lambda port: laeuft)
    monkeypatch.setattr(leitwarte_start, "server_starten", lambda: gestartet.append(1))
    leiste.Leiste._tablet_mitstarten(SimpleNamespace(_stopp=SimpleNamespace(wait=lambda s: False)))
    assert len(gestartet) == starts


def test_belegter_port_wird_nicht_geteilt():
    erster = tz.TabletZugang(GERAET, 0)
    try:
        with pytest.raises(OSError):
            tz.TabletZugang(GERAET, erster.server_address[1])
    finally:
        erster.server_close()


def test_kommandozeile_richtet_ein(capsys):
    assert tz.cli("einrichten", "8.8.8.8", 0) == 1
    assert tz.cli("einrichten", GERAET, 0, True) == 0 and td.lesen()["umfang"] == "bedienen"


def test_oberflaeche_zeigt_schalter_nur_am_pc_und_haelt_den_schluessel_aus_dem_verlauf():
    js = leitwarte_ui.render_js()
    assert r'if (d.tablet && /^(127\.0\.0\.1|localhost)$/.test(location.hostname))' in js
    assert 'art === "tablet_schluessel" && y.ok ? ": angelegt."' in js
