"""Tests: 3D-Durchstich mit Three.js (#154, Schritt 5)."""
from pathlib import Path


def test_three_js_liegt_lokal_im_paket():
    from orbitdesk import mobile_server
    roh = mobile_server.three_js_bytes()
    assert roh is not None and len(roh) > 100_000
    text = roh.decode("utf-8", errors="ignore")
    assert "Three.js Authors" in text and "SPDX-License-Identifier: MIT" in text


def test_html_laedt_three_vor_leitwarte_js_und_hat_ebene():
    from orbitdesk import leitwarte_ui
    html = leitwarte_ui.render_html()
    assert '<canvas id="orbit3d"' in html
    assert html.index("/three.min.js") < html.index("/leitwarte.js")


def test_js_baut_3d_ebene_mit_rueckfall_ohne_cdn():
    from orbitdesk import leitwarte_ui
    js = leitwarte_ui.render_js()
    for teil in ("function szene3dBauen", "new THREE.WebGLRenderer", "function szene3dZeichnen",
                 "if (!window.THREE || !window.WebGLRenderingContext) { return null; }",
                 "&& !szene3d", "szene3dZeichnen(jetzt, fb || b, alle, dpr)"):
        assert teil in js, teil
    assert "unpkg.com" not in js and "cdn.jsdelivr" not in js and "threejs.org" not in js


def test_csp_bleibt_self_ohne_unsafe_script():
    from orbitdesk import mobile_server
    csp = mobile_server._CSP_HEADER
    assert "script-src 'self'" in csp
    assert "unsafe-eval" not in csp
    skript_teil = csp.split("script-src")[1].split(";")[0]
    assert "unsafe-inline" not in skript_teil


def test_fallback_ohne_webgl_nutzt_die_2d_ansicht():
    """Ohne THREE/WebGL bleibt szene3d null; die 2D-Zeichnung wird dann nicht uebersprungen."""
    from orbitdesk import leitwarte_ui
    js = leitwarte_ui.render_js()
    assert "szene3d = szene3dBauen();" in js
    # Beide Shuttle-Malpfade sind an !szene3d gebunden (Foto- und Vektor-Halle).
    assert js.count("&& !szene3d) { shuttleMalen(") == 2
