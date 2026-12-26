"""Tests: Farbe folgt dem arbeitenden Harness, keine Bahnlinien im Bild (#194)."""


def _js():
    from orbitdesk import leitwarte_ui
    return leitwarte_ui.render_js()


def test_shuttle_farbe_kommt_vom_aktiven_harness():
    js = _js()
    assert "var taet = taetigkeitVon(w.projekt, w.name);" in js
    assert "|| taetigkeitVon(w.projekt, null)" not in js
    assert "treffer.length === 1" in js and 'a.status === "aktiv"' in js
    assert "var aktiverHarness = (taet && harnessSchluessel(taet.harness)) || \"\";" in js
    assert "harnessVon(w.projekt);" not in js
    assert "harness: aktiverHarness" in js


def test_gestrichelte_bahn_nur_bei_hover():
    js = _js()
    assert "gestrichelte Gesamtbahn nur bei Hover" in js
    assert "if (istHover) {\n      cx.setLineDash" in js


def test_pult_laesst_sich_groesser_ziehen():
    assert "window.innerHeight * 0.94" in _js()
