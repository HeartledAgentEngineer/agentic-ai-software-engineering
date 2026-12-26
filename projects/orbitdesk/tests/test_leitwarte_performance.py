"""Tests: Performance-Guardrails der Leinwand (#169)."""


def _js():
    from orbitdesk import leitwarte_ui
    return leitwarte_ui.render_js()


def test_pixel_ratio_ist_auf_1_5_gedeckelt():
    assert "Math.min(dpr, 1.5)" in _js()


def test_frame_pacing_30_und_60_bilder():
    js = _js()
    assert "zeichenPause = bildAbstand(schnell, sparWahl(), document.hasFocus(), bewegungRuhig());" in js
    assert "inBewegung(sh, jetzt)" in js and "maus.bewegt" in js
    assert "if (document.hidden) { return; }" in js


def test_meshes_werden_beim_entfernen_freigegeben():
    js = _js()
    assert "o.geometry.dispose()" in js
    assert "o.material.dispose()" in js


def test_shadow_map_ist_explizit_aus():
    assert "renderer.shadowMap.enabled = false" in _js()
