"""Tests: Antigravity rechts, Spalten ohne Ueberlauf, kein Shuttle im Hangar (#194)."""


def _js():
    from orbitdesk import leitwarte_ui
    return leitwarte_ui.render_js()


def test_abo_karten_nutzen_harness_als_rueckfall():
    js = _js()
    assert "zielFuer(abo.master || abo.harness || abo.name)" in js


def test_spalten_ziehen_rechnet_die_trenner_ab():
    js = _js()
    assert 'sp.style.flex = "0 0 calc(" + (breiten[i] * 100 / voll).toFixed(2) + "% - " + abzug + "px)";' in js
    assert 'var abzug = i < letzte ? 14 : 0;' in js


def test_kein_shuttle_im_hangar():
    js = _js()
    assert 'if (s.state !== "CRANE_EXIT" && s.fort <= FELD_AUS + 0.001)' in js
