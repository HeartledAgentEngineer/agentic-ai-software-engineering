"""Tests: Orbi kompakter, Wellenform scharf, Schaufenster mini (#194)."""


def _html():
    from orbitdesk import leitwarte_ui
    return leitwarte_ui.render_html()


def test_wellenform_bleibt_klein_und_gibt_der_programmwahl_platz():
    html = _html()
    assert 'id="wellenform" width="240" height="36"' in html
    assert "#wellenform { flex:1 1 30px; width:30px; min-width:0; max-width:120px; height:18px" in html


def test_schaufenster_ist_kompakt():
    html = _html()
    assert "padding:6px 8px; border-radius:9px" in html
    assert "#schaufenster-box .sf-titel { font-size:.74rem" in html


def test_orbi_ueberschriften_kleiner():
    html = _html()
    assert "#orbi .kappe { font-size:.72rem; }" in html
    assert "#orbi .schnell button { font-size:.66rem" in html
