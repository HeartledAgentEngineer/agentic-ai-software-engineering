"""Knopf „🌐 OrbitDesk Web“ (Issue #440): Einmal-Code, Serverstart, Anmeldung per /api/anmelden."""
from __future__ import annotations

import json
import re
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from orbitdesk import __version__, leitwarte_start, leitwarte_ui, mobile_server

TOKEN = "w" * 40


@pytest.fixture(autouse=True)
def daten(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr("orbitdesk.signale.daten_ordner", lambda: tmp_path)
    return tmp_path


def test_code_gilt_genau_einmal():
    code = leitwarte_start.code_erzeugen()
    assert re.fullmatch(r"[0-9a-f]{32}", code)
    assert leitwarte_start.code_einloesen(code) is True
    assert leitwarte_start.code_einloesen(code) is False


def test_falscher_code_verbraucht_den_echten(daten: Path):
    code = leitwarte_start.code_erzeugen()
    assert code not in (daten / "leitwarte-code.json").read_text(encoding="utf-8")   # nur der Hash liegt im Ordner
    assert leitwarte_start.code_einloesen("0" * 32) is False
    assert leitwarte_start.code_einloesen(code) is False


def test_abgelaufener_code():
    code = leitwarte_start.code_erzeugen(uhr=lambda: 1000.0)
    assert leitwarte_start.code_einloesen(code, uhr=lambda: 1000.0 + leitwarte_start.CODE_GUELTIG_S + 1) is False


def test_oeffnen_startet_server_und_oeffnet_mit_code():
    zustand = {"laeuft": False, "gestartet": 0}
    urls: list[str] = []

    def starten():
        zustand["gestartet"] += 1
        zustand["laeuft"] = True

    erg = leitwarte_start.oeffnen(port=8765, laeuft=lambda p: zustand["laeuft"], starten=starten,
                                  browser=urls.append, schlaf=lambda s: None)
    assert erg.ok and zustand["gestartet"] == 1
    assert re.fullmatch(r"http://127\.0\.0\.1:8765/leitwarte#code=[0-9a-f]{32}", urls[0])


def test_oeffnen_meldet_wenn_server_nicht_antwortet():
    urls: list[str] = []
    erg = leitwarte_start.oeffnen(port=8765, laeuft=lambda p: False, starten=lambda: None, browser=urls.append,
                                  warten_s=1.0, schlaf=lambda s: None)
    assert not erg.ok and "8765" in erg.text and urls == []


@pytest.fixture()
def server():
    srv = mobile_server.server_erstellen("127.0.0.1", 0, token=TOKEN, status_fn=lambda: {}, zustellen_async=False)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()
    srv.server_close()
    thread.join(timeout=2)


def _post(url: str, body: dict, kopf: dict | None = None) -> tuple[int, dict]:
    anfrage = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                     headers={"Content-Type": "application/json", **(kopf or {})})
    oeffner = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with oeffner.open(anfrage, timeout=5) as antwort:
            return antwort.status, json.loads(antwort.read())
    except urllib.error.HTTPError as fehler:
        return fehler.code, {}


def test_anmelden_tauscht_code_gegen_token(server):
    code = leitwarte_start.code_erzeugen()
    assert _post(server + "/api/anmelden", {"code": code}) == (200, {"token": TOKEN})
    assert _post(server + "/api/anmelden", {"code": code})[0] == 401


def test_anmelden_mit_fremdem_origin_gesperrt(server):
    code = leitwarte_start.code_erzeugen()
    assert _post(server + "/api/anmelden", {"code": code}, {"Origin": "https://boese.example"})[0] == 403


def test_seite_heisst_orbitdesk_mit_version():
    html = leitwarte_ui.render_html()
    assert f"<title>OrbitDesk {__version__}</title>" in html and "__VERSION__" not in html
    assert 'fetch("/api/anmelden"' in leitwarte_ui.render_js()


def test_app_fenster_nutzt_edge_oder_chrome_mit_app_schalter(monkeypatch):
    gestartet = []
    monkeypatch.setattr(leitwarte_start, "_app_browser", lambda: "C:/x/msedge.exe")
    monkeypatch.setattr(leitwarte_start, "offenes_fenster", lambda: None)      # sonst käme das echte Fenster nach vorn
    monkeypatch.setattr("subprocess.Popen", lambda cmd, **kw: gestartet.append(cmd))
    leitwarte_start.app_fenster_oeffnen("http://127.0.0.1:8765/leitwarte#code=" + "a" * 32)
    assert gestartet == [["C:/x/msedge.exe", "--app=http://127.0.0.1:8765/leitwarte#code=" + "a" * 32]]


def test_app_fenster_rueckfall_standardbrowser(monkeypatch):
    geoeffnet = []
    monkeypatch.setattr(leitwarte_start, "_app_browser", lambda: None)
    monkeypatch.setattr(leitwarte_start.webbrowser, "open", geoeffnet.append)
    leitwarte_start.app_fenster_oeffnen("http://127.0.0.1:8765/leitwarte")
    assert geoeffnet == ["http://127.0.0.1:8765/leitwarte"]


def test_gleichzeitiges_einloesen_gelingt_hoechstens_einmal(tmp_path, monkeypatch):
    # Befund critic 15.12.: Lesen und Löschen waren nicht atomar. Hier lesen alle Faeden, bevor einer löscht.
    import threading
    datei = tmp_path / "code.json"
    code = leitwarte_start.code_erzeugen(datei=datei)
    n = 8
    schranke = threading.Barrier(n)
    original = type(datei).read_text

    def langsam_lesen(self, *a, **kw):
        text = original(self, *a, **kw)
        try:
            schranke.wait(timeout=0.5)        # alle warten, bis jeder gelesen hat (oder Zeitgrenze)
        except threading.BrokenBarrierError:
            pass
        return text
    monkeypatch.setattr(type(datei), "read_text", langsam_lesen)
    ergebnisse = []
    faeden = [threading.Thread(target=lambda: ergebnisse.append(leitwarte_start.code_einloesen(code, datei=datei)))
              for _ in range(n)]
    for f in faeden:
        f.start()
    for f in faeden:
        f.join()
    assert ergebnisse.count(True) == 1


def test_einloesen_unter_echter_gleichzeitigkeit_genau_ein_gewinner(tmp_path):
    """#134: Unter Windows wanderte code.json bei gleichzeitigem os.replace von Name zu Name; der letzte Halter
    konnte nicht lesen (0 Gewinner) – gemessen in 10 von 300 Runden. Ohne künstliche Verzögerung, viele Runden."""
    import threading
    for runde in range(200):
        datei = tmp_path / f"r{runde}" / "code.json"
        datei.parent.mkdir()
        code = leitwarte_start.code_erzeugen(datei=datei)
        ergebnisse = []
        faeden = [threading.Thread(target=lambda: ergebnisse.append(leitwarte_start.code_einloesen(code, datei=datei)))
                  for _ in range(8)]
        for f in faeden:
            f.start()
        for f in faeden:
            f.join()
        assert ergebnisse.count(True) == 1, f"Runde {runde}: {ergebnisse}"
        assert not datei.exists() and list(datei.parent.iterdir()) == []
