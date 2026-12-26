"""Tests: Pult mittig, damit Shuttles links und rechts sichtbar bleiben (#194)."""


def _html():
    from orbitdesk import leitwarte_ui
    return leitwarte_ui.render_html()


def test_pult_haelt_abstand_zu_den_raendern():
    html = _html()
    assert "width:min(1560px, calc(100vw - 300px))" in html
    assert "width:92vw" not in html


def test_schmaler_bildschirm_bekommt_das_breitere_pult():
    assert "@media (max-width: 980px) { #konsole { width:96vw; } }" in _html()
