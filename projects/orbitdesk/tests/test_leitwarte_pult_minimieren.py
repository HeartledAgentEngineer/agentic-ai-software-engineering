"""#352: Pult auf die Überschriften minimieren, unten verankert ziehen, Originalgröße wiederherstellen."""
from __future__ import annotations

import json
import shutil
import subprocess

import pytest

from orbitdesk import leitwarte_ui


def test_knoepfe_und_verankerung():
    html = leitwarte_ui.render_html()
    pult = html[html.index('<div id="konsole">'):html.index('<div id="konsole-kern">')]
    assert 'id="pult-klein" aria-expanded="true" aria-controls="konsole-kern"' in pult
    assert 'id="pult-original"' in pult
    assert 'id="pult-griff" role="separator" aria-orientation="horizontal" tabindex="0"' in pult
    # Ohne align-self:end blieb beim Ziehen die Oberkante stehen und das Pult schrumpfte unten weg (gemessen)
    assert "#konsole { align-self:end; height:100%; max-height:94vh; }" in html
    # Feste Rasterzeile: ein hohes Pult waechst nach oben, statt unten aus dem Fenster zu ragen (gemessen)
    assert "grid-template-rows:clamp(290px, 45vh, 560px) minmax(0,1fr);" in html
    assert "grid-template-rows:24vh minmax(0,1fr);" in html
    assert "#konsole.klein { height:auto !important; }" in html
    assert "#konsole.klein #orbi { min-height:0 !important; }" in html


GERUEST = """
var speicher = START, localStorage = { getItem: function (k) { return k in speicher ? speicher[k] : null; },
  setItem: function (k, v) { speicher[k] = String(v); }, removeItem: function (k) { delete speicher[k]; } };
function teil() { var h = {}, a = {}; return { h: h, a: a, textContent: "", addEventListener: function (n, f) { h[n] = f; },
  setAttribute: function (n, w) { a[n] = w; }, setPointerCapture: function () {}, focus: function () {} }; }
var teile = { "pult-griff": teil(), "pult-klein": teil(), "pult-original": teil(), "pult-rand-links": teil(),
  "pult-rand-rechts": teil() }, klassen = new Set(), fenster = {};
var pult = { style: { width: "", height: "" }, parentElement: { clientWidth: 1420 },
  classList: { toggle: function (n, an) { if (an) { klassen.add(n); } else { klassen.delete(n); } },
               contains: function (n) { return klassen.has(n); } },
  getBoundingClientRect: function () { return { width: parseFloat(this.style.width) || 1100,
    height: klassen.has("klein") ? 90 : parseFloat(this.style.height) || 480 }; } };
function el(id) { return id === "konsole" ? pult : teile[id]; }
var window = { innerHeight: 900, addEventListener: function (n, f) { (fenster[n] = fenster[n] || []).push(f); } };
function getComputedStyle() { return { paddingLeft: "10px", paddingRight: "10px" }; }
"""

ABLAUF = """
function stand() { return [klassen.has("klein"), pult.style.height, pult.style.width]; }
function melde(n, y) { (fenster[n] || []).forEach(function (f) { f({ clientY: y }); }); }
function ziehen(von, nach) { teile["pult-griff"].h.mousedown({ clientY: von, preventDefault: function () {} });
  nach.forEach(function (y) { melde("mousemove", y); }); melde("mouseup", 0); return stand(); }
function symbole() { return [teile["pult-klein"], teile["pult-original"]].map(function (k) { return k.textContent + " " + k.a["aria-label"]; }); }
"""


def _lauf(code: str, start: str = "{}"):
    js = leitwarte_ui.render_js()
    block = js[js.index("  // #199: Pulthöhe ziehen."):js.index("  function knoten(")]
    lauf = subprocess.run(["node", "-"], input=GERUEST.replace("START", start) + block + ABLAUF + code,
                          capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert lauf.returncode == 0, lauf.stderr
    return json.loads(lauf.stdout)


@pytest.mark.skipif(shutil.which("node") is None, reason="node fehlt")
def test_minimieren_ziehen_wiederherstellen_und_originalgroesse():
    e = _lauf("""
var e = {}; e.start = stand();
e.gezogen = ziehen(400, [450, 500]);
teile["pult-klein"].h.click(); e.minimiert = stand(); e.text = teile["pult-klein"].textContent;
e.aria = teile["pult-klein"].a["aria-expanded"]; e.merkt = speicher.orbitdesk_pult_klein;
teile["pult-klein"].h.click(); e.zurueck = stand(); e.merktNicht = "orbitdesk_pult_klein" in speicher;
e.ganzRunter = ziehen(400, [500, 600, 700, 780]);
teile["pult-klein"].h.click(); e.nachZug = stand();
teile["pult-klein"].h.click(); e.hoch = ziehen(800, [500]);
teile["pult-rand-rechts"].h.keydown({ key: "ArrowLeft", preventDefault: function () {} }); e.schmal = stand();
teile["pult-klein"].h.click(); teile["pult-original"].h.click(); e.original = stand(); e.speicher = Object.keys(speicher);
console.log(JSON.stringify(e));
""")
    assert e == {
        "start": [False, "", ""], "gezogen": [False, "380px", ""],
        "minimiert": [True, "380px", ""], "text": "□", "aria": "false", "merkt": "1",
        "zurueck": [False, "380px", ""], "merktNicht": False,
        "ganzRunter": [True, "380px", ""],      # ganz nach unten gezogen: eingerastet, Größe vor dem Zug gemerkt
        "nachZug": [False, "380px", ""],
        "hoch": [False, "390px", ""],           # aus dem minimierten Zustand wieder hochgezogen
        "schmal": [False, "390px", "1060px"],
        "original": [False, "", ""], "speicher": []}


@pytest.mark.skipif(shutil.which("node") is None, reason="node fehlt")
def test_zustand_gilt_nach_neuladen():
    e = _lauf("console.log(JSON.stringify(stand()));",
              '{ orbitdesk_pult_klein: "1", orbitdesk_pult_hoehe: "400", orbitdesk_pult_breite: "900" }')
    assert e == [True, "400px", "900px"]


@pytest.mark.skipif(shutil.which("node") is None, reason="node fehlt")
def test_symbole_zeigen_was_der_klick_bewirkt():
    e = _lauf("""
var e = [symbole()]; teile["pult-original"].h.click(); e.push(symbole(), pult.style.height);
teile["pult-klein"].h.click(); e.push(symbole()); teile["pult-original"].h.click(); e.push(symbole(), stand());
console.log(JSON.stringify(e));""")
    normal, offen = ["─ Minimieren", "□ Vergrößern"], ["─ Minimieren", "❐ Originalgröße"]
    assert e == [normal, offen, "730px", ["□ Vergrößern", "❐ Originalgröße"], normal, [False, "", ""]]
