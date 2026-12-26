"""Tests: Flugbahn ist eine durchgehend gerundete Kurve (#194)."""
import json
import subprocess


def _js():
    from orbitdesk import leitwarte_ui
    return leitwarte_ui.render_js()


def test_bahn_ist_eine_catmull_rom_kurve():
    js = _js()
    assert "Catmull-Rom durch alle Wegpunkte" in js
    assert "var P = [A, B1, B2, L0, L1, C1, C2, C3, D];" in js


def test_keine_stueckel_geraden_mehr():
    js = _js()
    assert "mische(B, L0" not in js
    assert "mische(L1, C" not in js


def test_bahn_hat_keine_knicke():
    js = _js()
    block = js[js.index("function catmullPunkt"):js.index("var blitz = 0;")]
    messung = """
var FELD_AUS = 0.12, FELD_EIN = 0.88;
""" + block + """
var b = {x:0,y:0,w:1000,h:500,start:{x:0,y:350,w:150,h:150},lande:{x:850,y:350,w:150,h:150}};
var punkte = [];
for (var i = 0; i <= 240; i++) { var p = bahnPunkt(b, {bahn: 0.5}, i / 240); punkte.push([p.x, p.y]); }
var max = 0;
for (var j = 2; j < punkte.length; j++) {
  var a1 = Math.atan2(punkte[j-1][1]-punkte[j-2][1], punkte[j-1][0]-punkte[j-2][0]);
  var a2 = Math.atan2(punkte[j][1]-punkte[j-1][1], punkte[j][0]-punkte[j-1][0]);
  var d = Math.abs(a2 - a1); if (d > Math.PI) { d = 2 * Math.PI - d; }
  if (d > max) { max = d; }
}
console.log(JSON.stringify({grad: max * 180 / Math.PI}));
"""
    lauf = subprocess.run(["node", "-e", messung], capture_output=True, text=True, timeout=30)
    assert lauf.returncode == 0, lauf.stderr
    grad = json.loads(lauf.stdout)["grad"]
    assert grad < 12.0, f"Knick von {grad:.1f} Grad in der Bahn"
