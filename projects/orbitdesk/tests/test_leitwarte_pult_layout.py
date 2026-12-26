"""Tests: Pult-Layout - ziehbare Trenner, keine Kopfbar, Scrollbalken (#194)."""


def _html():
    from orbitdesk import leitwarte_ui
    return leitwarte_ui.render_html()


def _js():
    from orbitdesk import leitwarte_ui
    return leitwarte_ui.render_js()


def test_kopfbar_ist_weg():
    assert "#energie { display:none !important; }" in _html()


def test_spalten_werden_am_trenner_gezogen():
    html = _html()
    js = _js()
    assert ".trenner { flex:0 0 14px; cursor:col-resize" in html
    assert '#konsole-kern { display:flex; gap:0; min-height:0; }' in html
    assert "function trennerNach(i)" in js
    assert "orbitdesk_spalten" in js
    assert "#spalten-regler" not in html


def test_scrollbalken_im_superagent_look():
    html = _html()
    assert "*::-webkit-scrollbar {" in html
    assert "*::-webkit-scrollbar-thumb { background:linear-gradient" in html


def test_antigravity_und_hermes_rechts():
    assert '|| s.indexOf("agy") >= 0' in _js()
