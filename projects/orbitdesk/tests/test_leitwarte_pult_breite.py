"""#348: Griffe am linken und rechten Rand ziehen das ganze Pult, nicht eine einzelne Spalte."""
from __future__ import annotations

import json
import shutil
import subprocess

import pytest

from orbitdesk import leitwarte_ui


def test_beide_raender_haben_einen_griff_und_spalten_keinen_mehr():
    html = leitwarte_ui.render_html()
    pult = html[html.index('<div id="konsole">'):html.index('<div id="konsole-kern">')]
    for seite in ("links", "rechts"):
        assert f'id="pult-rand-{seite}" class="pult-rand" role="separator" aria-orientation="vertical" tabindex="0"' in pult
    assert "resize:horizontal" not in html
    # Gemerkte Breite groesser als das Fenster: beides zusammen haelt das Pult im Bild (bei 1006 px gemessen)
    assert "#konsole { max-width:100%; box-sizing:border-box; }" in html
    assert "#ui { grid-template-columns:minmax(0,1fr); }" in html


@pytest.mark.skipif(shutil.which("node") is None, reason="node fehlt")
def test_ziehen_merken_begrenzen_und_zuruecksetzen():
    js = leitwarte_ui.render_js()
    block = js[js.index("  var PULT_MIN = 640;"):js.index("  function knoten(")]
    # In einem sehr kleinen Fenster gemerkt (500 px): spaeter gilt trotzdem die Mindestbreite
    code = """
var speicher = { orbitdesk_pult_breite: "500" }, localStorage = { getItem: function (k) { return k in speicher ? speicher[k] : null; },
  setItem: function (k, v) { speicher[k] = v; }, removeItem: function (k) { delete speicher[k]; } };
function griff() { var h = {}, a = {}; return { h: h, a: a, addEventListener: function (n, f) { h[n] = f; },
  setAttribute: function (n, w) { a[n] = w; }, setPointerCapture: function () {}, focus: function () {} }; }
var links = griff(), rechts = griff(), pult = { style: { width: "" }, parentElement: { clientWidth: 1420 },
  getBoundingClientRect: function () { return { width: parseFloat(this.style.width) || 1100 }; } };
function el(id) { return { konsole: pult, "pult-rand-links": links, "pult-rand-rechts": rechts }[id]; }
var window = { addEventListener: function () {} }; function pultSymbole() {}
function getComputedStyle() { return { paddingLeft: "10px", paddingRight: "10px" }; }
""" + block + """
function ziehen(g, dx) { g.h.pointerdown({ button: 0, clientX: 500, pointerId: 1, preventDefault: function () {} });
  g.h.pointermove({ clientX: 500 + dx }); g.h.pointerup(); return pult.style.width; }
var e = { start: pult.style.width }; pult.style.width = "";
e.rechtsRein = ziehen(rechts, -100); e.gemerkt = speicher.orbitdesk_pult_breite; e.aria = rechts.a["aria-valuenow"];
rechts.h.pointermove({ clientX: 0 }); e.nachLoslassen = pult.style.width;
e.linksRaus = ziehen(links, -50); e.minimum = ziehen(rechts, -900); e.maximum = ziehen(rechts, 900);
rechts.h.keydown({ key: "ArrowLeft", preventDefault: function () {} }); e.taste = pult.style.width;
rechts.h.dblclick(); e.zurueck = [pult.style.width, "orbitdesk_pult_breite" in speicher];
e.klein = pultBreiteBegrenzen(900, 500);
console.log(JSON.stringify(e));
"""
    lauf = subprocess.run(["node", "-"], input=code, capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert lauf.returncode == 0, lauf.stderr
    assert json.loads(lauf.stdout) == {
        "start": "640px",
        "rechtsRein": "900px", "gemerkt": "900", "aria": "900", "nachLoslassen": "900px", "linksRaus": "1000px",
        "minimum": "640px", "maximum": "1400px", "taste": "1360px", "zurueck": ["", False], "klein": 500}
