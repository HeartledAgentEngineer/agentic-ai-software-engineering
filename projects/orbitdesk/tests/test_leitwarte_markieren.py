"""#494: Der erste Klick markiert ein Shuttle, erst der zweite öffnet das große Fenster. Textkästen lassen sich ausblenden."""
import json
import shutil
import subprocess

import pytest

from orbitdesk import leitwarte_ui

AUFBAU = """
var speicher = {}, localStorage = { getItem: k => k in speicher ? speicher[k] : null, setItem: (k, v) => { speicher[k] = v; }, removeItem: k => { delete speicher[k]; } };
var teile = {}, innerWidth = 1160, innerHeight = 560, horcher = {};
function element() { return { kinder: [], klassen: new Set(), style: {}, offsetWidth: 300, offsetHeight: 120, textContent: "", addEventListener(a, f) { this.klick = f; },
  setAttribute() {}, classList: { add(k) { this.k.add(k); }, remove(k) { this.k.delete(k); }, k: new Set() } }; }
function el(id) { return teile[id] || (teile[id] = element()); }
function leeren(e) { e.kinder = []; }
function knoten(art, text, e) { if (e && e.kinder) { e.kinder.push(text); } return element(); }
const window = { addEventListener(art, f) { horcher[art] = f; } }, document = { querySelector: () => null };
const pixelDichte = () => 1, arbeitName = s => s.kennung, issueVon = () => null, landePlatz = () => null, imAktivenOrbit = s => !!s.orbitAktiv, schwebt = () => false;
const ohneTreibstoff = () => false, plakettenStand = () => ({ agent: "Codex", chat: "schreibt Code", github: "CI läuft" }), dockZeigen = () => {};
const shuttleGetroffen = (s, x, y) => s.orbitAktiv && Math.hypot(s.px - x, s.py - y) < 26, orbitZielAuswahl = () => null, orbitZielPunkt = () => null;
const imHangar = () => false, ZUSTAND_TEXT = {}, arbeitDetail = () => ({ zeilen: [] });
var hervor = null, probe = null, maus = {}, geoeffnet = [], detailZeigen = d => geoeffnet.push(1);
var shuttles = [{ kennung: "a", px: 200, py: 200, orbitAktiv: true, zustand: "schild" }, { kennung: "b", px: 1100, py: 300, orbitAktiv: true, zustand: "schild" }];
function klick(x, y) { const e = { clientX: x, clientY: y, target: null }; horcher.mousedown(e); horcher.mousemove(e); horcher.click(e); }
const karte = () => !el("kurzinfo").classList.k.has("hidden");
"""


def _lauf(code):
    node = shutil.which("node")
    if not node:
        pytest.skip("node fehlt")
    js = leitwarte_ui.render_js()

    def stueck(von, bis):
        return js[js.index(von):js.index(bis, js.index(von))]
    quelle = AUFBAU + stueck("  function plakettenAuswahl(", "    kandidaten.sort(") + "return kandidaten; }\n" + stueck("  function commitText(", "  // --- 3D-Ebene")
    quelle += stueck("  var orbitZiehen = null;", "  // --- Orbi (Superagent)")
    r = subprocess.run([node, "-"], input=quelle + code, capture_output=True, encoding="utf-8", timeout=20)
    assert r.returncode == 0, r.stderr[-1500:]
    return json.loads(r.stdout)


def test_erster_klick_markiert_zweiter_oeffnet():
    assert _lauf("""
const aus = []; const stand = () => aus.push([geoeffnet.length, markiert, karte()]);
klick(200, 200); stand(); klick(1100, 300); stand(); klick(1100, 300); stand(); klick(1100, 300); stand(); klick(600, 50); stand();
console.log(JSON.stringify(aus));""") == [[0, "a", True], [0, "b", True], [1, None, False], [1, "b", True], [1, None, False]]


def test_karte_bleibt_beim_markierten_shuttle_und_im_bild():
    links, rechts, weg = _lauf("""
klick(200, 200); horcher.mousemove({ clientX: 700, clientY: 500, target: null }); const a = [karte(), parseFloat(el("kurzinfo").style.left)];
klick(1100, 300); const b = parseFloat(el("kurzinfo").style.left) + 300;
shuttles.pop(); hoverShuttle = null; kurzinfoAktualisieren(); console.log(JSON.stringify([a, b, karte()]));""")
    assert links[0] is True and 200 < links[1] < 300 and rechts <= 1100 and weg is False


def test_texte_ausblenden_bleibt_gespeichert_und_die_karte_nennt_den_stand():
    assert _lauf("""
shuttles[0].plakette = { x: 1 }; const an = plakettenAuswahl(shuttles).length; el("texte-toggle").klick();
klick(200, 200); console.log(JSON.stringify([an, plakettenAuswahl(shuttles).length, shuttles[0].plakette, speicher.orbitdesk_texte_aus,
  el("texte-toggle").textContent, el("kurzinfo").kinder.includes("schreibt Code")]));""") == [2, 0, None, "1", "Texte einblenden", True]
