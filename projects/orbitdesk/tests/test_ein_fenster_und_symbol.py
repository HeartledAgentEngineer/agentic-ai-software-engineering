"""#372: Zweimal öffnen ergibt ein Fenster; eigenes Symbol in allen üblichen Größen."""
import io
import threading
import urllib.request

import pytest

from orbitdesk import leitwarte_start as ls, leitwarte_ui, mobile_server, programmsymbol


def test_offenes_fenster_kommt_nach_vorn_statt_eines_zweiten(monkeypatch):
    gestartet, vorn = [], []
    monkeypatch.setattr("subprocess.Popen", lambda *a, **k: gestartet.append(a))
    monkeypatch.setattr(ls, "_app_browser", lambda: "C:/x/msedge.exe")
    monkeypatch.setattr(ls, "offenes_fenster", lambda: 4711)
    monkeypatch.setattr(ls, "nach_vorn", lambda hwnd: vorn.append(hwnd) or True)
    ls.app_fenster_oeffnen("http://127.0.0.1:8765/leitwarte#code=x")
    assert vorn == [4711] and gestartet == []


@pytest.mark.parametrize("fenster, geht", [(None, True), (4711, False)])
def test_ohne_brauchbares_fenster_entsteht_eines(monkeypatch, fenster, geht):
    gestartet = []
    monkeypatch.setattr("subprocess.Popen", lambda *a, **k: gestartet.append(a))
    monkeypatch.setattr(ls, "_app_browser", lambda: "C:/x/msedge.exe")
    monkeypatch.setattr(ls, "offenes_fenster", lambda: fenster)
    monkeypatch.setattr(ls, "nach_vorn", lambda hwnd: geht)
    ls.app_fenster_oeffnen("http://127.0.0.1:8765/leitwarte#code=x")
    assert len(gestartet) == 1


@pytest.mark.parametrize("titel, klasse, passt", [
    ("OrbitDesk 0.10.68", "Chrome_WidgetWin_1", True),
    ("OrbitDesk 0.10.68 – Persönlich – Microsoft Edge", "Chrome_WidgetWin_1", False),       # Tab in einem normalen Fenster
    ("OrbitDesk – Anmeldung nötig", "Chrome_WidgetWin_1", False),                            # braucht den frischen Code
    ("OrbitDesk 0.10.68", "TkTopLevel", False), ("OrbitDesk Mobile · Decision Deck", "Chrome_WidgetWin_1", False),
])
def test_nur_das_angemeldete_app_fenster_zaehlt(titel, klasse, passt):
    assert ls.ist_app_fenster(titel, klasse) is passt


def test_seite_nennt_fehlende_anmeldung_im_titel():
    js = leitwarte_ui.render_js()
    assert 'document.title = "OrbitDesk – Anmeldung nötig"' in js
    assert 'el("anmelden").classList.remove("hidden")' in js[js.index("function anmeldungZeigen("):][:400]
    assert js.count('el("anmelden").classList') == 2, "sichtbar und verborgen nur über anmeldungZeigen"


def test_symbol_enthaelt_alle_groessen_und_entspricht_dem_entwurf():
    from PIL import Image, ImageChops
    with Image.open(io.BytesIO(programmsymbol.ico_bytes())) as ico:
        assert {g for g, _ in ico.info["sizes"]} == set(programmsymbol.GROESSEN)
        for g in programmsymbol.GROESSEN:
            ist = ico.ico.getimage((g, g)).convert("RGBA")
            assert ist.size == (g, g)
            assert max(m for _, m in ImageChops.difference(ist, programmsymbol.zeichnen(g)).getextrema()) <= 8, g


def test_server_liefert_symbol_und_seite_verweist_darauf():
    assert '<link rel="icon" href="/orbitdesk.ico" sizes="any">' in leitwarte_ui.render_html()
    srv = mobile_server.server_erstellen("127.0.0.1", 0, token="t" * 40, board_fn=dict, hinweise_fn=list)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        for pfad in ("/orbitdesk.ico", "/favicon.ico"):
            with urllib.request.urlopen(f"http://127.0.0.1:{srv.server_address[1]}{pfad}", timeout=5) as r:
                assert r.headers["Content-Type"] == "image/x-icon" and r.read() == programmsymbol.ico_bytes()
    finally:
        srv.shutdown()
        srv.server_close()
