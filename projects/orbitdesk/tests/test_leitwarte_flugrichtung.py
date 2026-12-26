"""Tests: Flugrichtung aus der Bahn, Schaufenster-Kasten zu (#194)."""


def _js():
    from orbitdesk import leitwarte_ui
    return leitwarte_ui.render_js()


def _html():
    from orbitdesk import leitwarte_ui
    return leitwarte_ui.render_html()


def test_richtung_kommt_aus_zwei_bahnpunkten():
    js = _js()
    assert "var vorne = bahnPunkt(b, s, Math.min(s.fort + 0.01, 2));" in js
    assert "var hinten = bahnPunkt(b, s, Math.max(0, s.fort - 0.01));" in js
    assert "s.fort >= 0.999 ? Math.PI" not in js


def test_schaufenster_kasten_ist_ausgeblendet():
    html = _html()
    assert 'id="schaufenster-box"' in html
    zeile = [z for z in html.splitlines() if 'id="schaufenster-box"' in z][0]
    assert "hidden" in zeile
