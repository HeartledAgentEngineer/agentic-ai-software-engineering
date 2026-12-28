"""#525: Nachricht vom Tablet sprechen. Ohne Mikrofon, ohne Netz, mit erzeugten Tönen."""
from __future__ import annotations

import http.client
import io
import json
import threading
import wave

import pytest

from orbitdesk import leitwarte_ui, mobile_server, orbi_diktat as od, sprach_agent, tablet_zugang as tz

TOKEN = "t" * 40   # pii-schranke: erlaubt (synthetisches Test-Token)


def ton(sekunden=1.0, rate=16000, kanaele=1):
    puffer = io.BytesIO()
    with wave.open(puffer, "wb") as w:
        w.setnchannels(kanaele)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x10\x00" * int(sekunden * rate) * kanaele)
    return puffer.getvalue()


@pytest.fixture(autouse=True)
def offen(monkeypatch):
    monkeypatch.setattr(sprach_agent, "stt_blockiert_grund", lambda **_: None)
    monkeypatch.setattr(sprach_agent, "STT_LETZTER_FEHLER", None)


def test_aufnahme_wird_text():
    assert od.umwandeln(ton(), stt=lambda b: "Was ist offen?") == "Was ist offen?"
    assert len(ton(od.HOECHSTENS_S)) <= od.MAX_BYTES


@pytest.mark.parametrize("aufnahme, status", [(b"kein ton", 400), (ton(rate=8000), 400), (ton(kanaele=2), 400), (ton(63), 413), (ton(0.1), 422)])
def test_ungueltiges_erreicht_den_dienst_nie(aufnahme, status):
    with pytest.raises(od.DiktatFehler) as f:
        od.umwandeln(aufnahme, stt=lambda b: pytest.fail("darf nicht gerufen werden"))
    assert f.value.status == status


def test_sensibel_modus_sperrt_vor_dem_senden(monkeypatch):
    monkeypatch.setattr(sprach_agent, "stt_blockiert_grund", lambda **_: "gesperrt")
    with pytest.raises(od.DiktatFehler) as f:
        od.umwandeln(ton(), stt=lambda b: pytest.fail("darf nicht gerufen werden"))
    assert f.value.status == 403


def test_stille_und_ausfall_sind_verschiedene_saetze(monkeypatch):
    monkeypatch.setattr(sprach_agent, "transkribiere_wav_bytes", lambda b: "")
    with pytest.raises(od.DiktatFehler, match="nichts gehört"):
        od.umwandeln(ton())
    monkeypatch.setattr(sprach_agent, "STT_LETZTER_FEHLER", "HTTP500")
    with pytest.raises(od.DiktatFehler, match="klappt gerade nicht"):
        od.umwandeln(ton())
    assert not od._EINE_ZUR_ZEIT.locked()


def test_weg_vom_tablet_bis_zum_text(monkeypatch, tmp_path):
    monkeypatch.setattr(sprach_agent, "transkribiere_wav_bytes", lambda b: "Hallo Orbi")
    gefragt = []
    pc = mobile_server.OrbitDeskWebServer("127.0.0.1", 0, token=TOKEN, status_fn=lambda: {"themen": []}, orbi_frage_fn=lambda t, *a: gefragt.append(t) or {})
    pfad = tmp_path / "tablet.json"
    tablet = tz.TabletZugang("100.64.0.7", 0, ziel_port=pc.server_address[1], pfad=pfad, ziel_token_fn=lambda: TOKEN, steuern=True)
    for s in (pc, tablet):
        threading.Thread(target=s.serve_forever, daemon=True).start()
    kopf = {"X-Forwarded-For": "100.64.0.7", "Authorization": "Bearer " + tz.schluessel_anlegen(pfad), "Content-Type": "audio/wav"}

    def ruf(inhalt, **mehr):
        v = http.client.HTTPConnection("127.0.0.1", tablet.server_address[1], timeout=5)
        v.request("POST", "/api/orbi/diktat", body=inhalt, headers=dict(kopf, **mehr))
        a = v.getresponse()
        ergebnis = a.status, json.loads(a.read())
        v.close()
        return ergebnis
    try:
        assert ruf(ton(5)) == (200, {"text": "Hallo Orbi"}), "größer als andere Anfragen des Tablets"
        assert ruf(b"x" * 500)[0] == 400
        assert ruf(b"", **{"Content-Length": str(od.MAX_BYTES + 1)})[0] == 413
        assert ruf(ton(), **{"Content-Type": "text/plain"})[0] == 415
        assert ruf(ton(), Authorization="Bearer falsch")[0] == 401
        assert gefragt == [], "Umwandeln sendet nichts an Orbi"
    finally:
        for s in (tablet, pc):
            s.shutdown()
            s.server_close()


def test_oberflaeche_sendet_nie_von_selbst():
    js = leitwarte_ui.render_js()
    fertig = js[js.index("async function diktatFertig"):js.index('el("diktat").addEventListener')]
    assert "fragen(" not in fertig and "submit" not in fertig and "feld.value" in fertig
    assert "!diktat) { location.reload()" in js, "ein Neuladen bricht keine Aufnahme ab"
    html = leitwarte_ui.render_html()
    assert 'id="diktat"' in html and 'id="vorlesen"' in html
