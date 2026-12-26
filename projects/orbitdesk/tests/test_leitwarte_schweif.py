"""Tests: keine waagerechte Spiegelung mehr, Schweif hinter dem Shuttle (#194)."""


def _js():
    from orbitdesk import leitwarte_ui
    return leitwarte_ui.render_js()


def test_nase_zeigt_in_flugrichtung_ohne_waagerechte_spiegelung():
    js = _js()
    assert "cx.scale(-1, 1)" not in js
    assert "cx.scale(1, -1)" in js
    assert "cx.rotate(winkel - Math.PI)" not in js


def test_schweif_reicht_bis_zum_shuttle():
    js = _js()
    # Beide Strahlen enden exakt an den in der 2D-Ansicht gezeichneten Düsen.
    assert "var dy = seite * 8.4*g" in js
    assert "cx.moveTo(-57*g,dy)" in js
    assert "cx.lineTo(-13.2*g,dy-1.6*g)" in js
    assert "cx.lineTo(-13.2*g,dy+1.6*g)" in js
    assert "ddx = p.x-s.letzterPunkt.x" in js
    assert "ddy = p.y-s.letzterPunkt.y" in js
    assert "cx.drawImage(shuttleBild" not in js
