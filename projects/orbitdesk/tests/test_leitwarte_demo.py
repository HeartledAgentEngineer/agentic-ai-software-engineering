"""#517: Der Demo-Flug läuft vom Start bis zur Landung und berührt weder Liste noch Server."""
from __future__ import annotations

import json
import subprocess

from test_leitwarte_fluglage import pytestmark  # noqa: F401

from orbitdesk import leitwarte_ui


def _teil(js: str, von: str, bis: str) -> str:
    return js[js.index(von):js.index(bis, js.index(von))]


def _node(code: str):
    js = leitwarte_ui.render_js()
    demo = _teil(js, "  var demo = null, DEMO_FLUG", "  // Nur was sich")
    kopf = """
var KLAPPE_DAUER = 2000, START_DAUER = 2800, ANDOCK_DAUER = 2600, startFrei = 0, kranFertig = {}, shuttles = [], ruhe = false, texte = [];
var knopf = { attr: {}, setAttribute(n, w) { this.attr[n] = w; }, addEventListener(n, f) { this.klick = f; } };
function el() { return knopf; } function startRuhe() { return ruhe; } function tickerZeigen(t) { texte.push(t); }
function flugKennung(w) { return JSON.stringify([w.name, w.branch]); }
function orbitNeu() { return { aktiv: false }; } function orbitAnflugAktiv(o) { return o.aktiv; }
function kehreNeu(o) { o.aktiv = true; flug.push("kreis"); } function orbitZielSetzen(s, p) { s.orbit.aktiv = true; s.fort = p; flug.push(p); }
var flug = [], schritte = 0; function bewegungFaktor() { return 0.3; } function orbitSchritt(s, dt) { schritte += dt * 0.3; }
"""
    lauf = subprocess.run(["node", "-"], input=kopf + demo + code, capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert lauf.returncode == 0, lauf.stderr
    return json.loads(lauf.stdout)


def test_demo_fliegt_alle_figuren_und_raeumt_auf():
    aus = _node("""
demoStarten(1000); const an = knopf.textContent, start = demo.startZeit;
demoWeiter(1000); const vorher = flug.length; demo.startZeit = null;
for (let i = 0; i < 20 && demo.zustand !== "gelandet"; i++) { demoWeiter(1000 * i); demo.orbit.aktiv = false; }
const gelandet = demo.zustand; kranFertig[flugKennung(demo)] = true; demoWeiter(9000);
console.log(JSON.stringify([an, start, vorher, flug.filter(f => f === "kreis").length, gelandet, demo, knopf.textContent, kranFertig, shuttles.length]));""")
    assert aus == ["■ Demo beenden", 3000, 0, 2, "gelandet", None, "▶ Demo", {}, 0]


def test_demo_fliegt_auch_bei_langsamer_bewegung_in_vollem_tempo():
    fehlt = _node("""demoStarten(0); demo.startZeit = null; demo.orbit.aktiv = true;
for (let t = 0; t <= 1000; t += 20) { demoWeiter(t); } console.log(JSON.stringify(schritte));""")
    assert abs(fehlt - 0.7) < 0.01      # 0,3 kommen vom normalen Zeichnen, zusammen eine Sekunde Flug je Sekunde


def test_zweiter_klick_bricht_ab_und_ohne_bewegung_startet_nichts():
    assert _node("""demoStarten(0); demoStarten(10); const weg = demo; ruhe = true; demoStarten(20);
console.log(JSON.stringify([weg, demo, texte.length]));""") == [None, None, 3]


def test_demo_steht_nur_beim_zeichnen_in_der_liste_und_sendet_nichts():
    js = leitwarte_ui.render_js()
    assert "try { bildZeichnen(jetzt); } finally { shuttles = echte; }" in js
    demo = _teil(js, "  var demo = null, DEMO_FLUG", "  // Nur was sich")
    assert not [wort for wort in ("fetch", "api(", "post", "localStorage") if wort in demo]
