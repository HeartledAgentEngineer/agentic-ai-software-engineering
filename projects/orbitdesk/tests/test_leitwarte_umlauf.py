"""Tests: geschlossener Umlauf - Rueckweg unten zurueck zum Start (#240)."""
import subprocess


def _js():
    from orbitdesk import leitwarte_ui
    return leitwarte_ui.render_js()


def _messung(bis):
    js = _js()
    block = js[js.index("function catmullPunkt"):js.index("var blitz = 0;")]
    skript = """
var FELD_AUS = 0.12, FELD_EIN = 0.88;
""" + block + """
var b = {x:0,y:0,w:1000,h:500,start:{x:0,y:350,w:150,h:150},lande:{x:850,y:350,w:150,h:150}};
var s = {bahn: 0.5};
var punkte = [];
for (var i = 0; i <= 400; i++) { punkte.push(bahnPunkt(b, s, i / 200)); }
var groesster = 0;
for (var i = 2; i < punkte.length; i++) {
  var a1 = Math.atan2(punkte[i-1].y - punkte[i-2].y, punkte[i-1].x - punkte[i-2].x);
  var a2 = Math.atan2(punkte[i].y - punkte[i-1].y, punkte[i].x - punkte[i-1].x);
  var d = Math.abs(a2 - a1); if (d > Math.PI) { d = 2 * Math.PI - d; }
  if (d > groesster) { groesster = d; }
}
var a = bahnPunkt(b, s, 0), z = bahnPunkt(b, s, 2);
console.log(JSON.stringify({grad: groesster * 180 / Math.PI,
  startGleich: Math.abs(a.x - z.x) < 1 && Math.abs(a.y - z.y) < 1}));
"""
    ergebnis = subprocess.run(["node", "-e", skript], capture_output=True, text=True, encoding="utf-8",
                              timeout=60, check=True)
    import json
    return json.loads(ergebnis.stdout)


def test_rueckweg_ist_durchgehend_gerundet():
    werte = _messung(2)
    assert werte["grad"] < 20, werte


def test_umlauf_schliesst_sich():
    assert _messung(2)["startGleich"] is True


def test_physik_kennt_den_umlauf():
    assert "kreist && sh.fort > 0.999" in _js()
