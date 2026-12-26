"""Tests: Bewegungsschalter und Kartenverteilung (#194)."""


def _js():
    from orbitdesk import leitwarte_ui
    return leitwarte_ui.render_js()


def test_bewegungsschalter_mit_drei_stufen():
    js = _js()
    assert "function bewegungFaktor()" in js
    assert '"orbitdesk_bewegung"' in js
    assert "anzeigeWaehlen(inh);" in js      # war seit v0.10.7 nicht mehr erreichbar (#345)
    for stufe in ('{ wert: "aus", text: "aus" }', '{ wert: "langsam", text: "langsam" }', '{ wert: "normal", text: "normal" }'):
        assert stufe in js, stufe


def test_standard_ist_langsam():
    js = _js()
    assert '|| "langsam"' in js


def test_antigravity_steht_rechts_ueber_hermes():
    js = _js()
    assert '|| s.indexOf("agy") >= 0' in js
    assert 'return (s.indexOf("hermes") >= 0 || s.indexOf("agy") >= 0' in js
