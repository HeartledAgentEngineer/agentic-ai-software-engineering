"""Tests: Kopfzeile zeigt den Hangar-Stand (#194)."""


def _html():
    from orbitdesk import leitwarte_ui
    return leitwarte_ui.render_html()


def _js():
    from orbitdesk import leitwarte_ui
    return leitwarte_ui.render_js()


def test_kopfzeile_hat_hangar_zaehler_statt_leerer_ueberschrift():
    html = _html()
    assert 'id="hangar-zahl"' in html
    assert "OrbitDesk <span>Kontingente" not in html


def test_zaehler_wird_aus_dem_board_gefuellt():
    js = _js()
    assert "function hangarZeigen()" in js
    assert "Hangar · " in js
    assert "in Arbeit" in js and "ohne laufenden Chat" in js and "geparkt" not in js
    assert "hangarZeigen();" in js
