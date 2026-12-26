"""Tests: Orbi-Bereich kompakt (#186)."""


def _html():
    from orbitdesk import leitwarte_ui
    return leitwarte_ui.render_html()


def test_gehirn_sitzt_in_der_anrufzeile():
    html = _html()
    assert 'for="orbi-brain"' in html
    assert 'id="orbi-brain"' in html
    assert 'id="orbi-gehirn"' not in html


def test_ueberschrift_ist_kurz():
    html = _html()
    assert ">Orbi<" in html
    assert "Orbi (Superagent)</span>" not in html


def test_schnellfragen_kleiner():
    html = _html()
    assert "#orbi .schnell button { font-size:.66rem" in html
    assert "#orbi-brain { flex:0 1 118px" in html
