"""#342: Ruhige Fluglage im Grundschweben und Rückflug nach links über einen unteren Bogen.

Physik (Kurs, Höhe, Zielpunkt, weicher Anflug, erneuter Klick, reduzierte Bewegung) läuft isoliert in node;
Lage, Bogenhöhe und Rückbahn laufen mit den echten Szenenfunktionen und dem mitgelieferten three.js.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from orbitdesk import leitwarte_ui

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node fehlt")


def _orbit_block(js: str) -> str:
    start = js.index("// --- Orbit-Physik (#170")
    return "var FELD_AUS = 0.12, FELD_EIN = 0.88;\n" + js[start:js.index("// ende orbitPhysik")]


def _node(code: str, *, mit_szene: bool = False) -> dict:
    js = leitwarte_ui.render_js()
    teile = [_orbit_block(js), "function weich(t) { t = Math.max(0, Math.min(1, t)); return t * t * (3 - 2 * t); }"]
    cwd = None
    if mit_szene:
        cwd = Path(leitwarte_ui.__file__).parent / "vendor"
        teile.insert(0, "const THREE = require('./three.min.js');")
        teile.append(js[js.index("function shuttleModell("):js.index("// Eigene Kamera")])
        teile.append(js[js.index("  function szene3dBahnKurve("):js.index("  function orbitZielPunkt(")])
        teile.append("""
var FARBE = { claude: "#f0905f", codex: "#46d17a" };
function farbe(k) { return FARBE[k] || "#8b97a8"; }
function el() { return { style: {} }; }
function ohneTreibstoff() { return false; } function lichtFarbe() { return '#46d17a'; }
var hoverShuttle = null, szene3dRect = null, hangarFotoBereit = false;
var kamera = new THREE.PerspectiveCamera(38, 1, 0.1, 50); kamera.position.z = 2.9;
var szene3d = { szene: new THREE.Scene(), kamera: kamera, ringe: {}, kurven: {}, teile: {},
  renderer: { setPixelRatio: function () {}, setSize: function () {}, render: function () {} } };
var FB = { x: 0, y: 0, w: 1600, h: 520 };
function ndcY(v) { kamera.updateMatrixWorld(); return v.clone().project(kamera).y; }
function nase(teil) { return new THREE.Vector3(1, 0, 0).applyQuaternion(teil.gruppe.quaternion); }
function schiff(kennung, bahn, fort) {
  return { kennung: kennung, harness: "claude", fort: fort, ziel: fort, bahn: bahn, phase: 1.3, bereit: false,
           state: "IN_ORBIT", orbit: orbitNeu(bahn, fort) };
}
""")
    lauf = subprocess.run(["node", "-"], input="\n".join(teile) + "\n" + code, capture_output=True, text=True,
                          encoding="utf-8", timeout=60, cwd=cwd)
    assert lauf.returncode == 0, lauf.stderr
    return json.loads(lauf.stdout.strip().splitlines()[-1])


def test_rueckflug_nach_links_unterer_bogen_weich_und_am_zielpunkt():
    erg = _node("""
        var s = { fort: 0.75, ziel: 0.75, bahn: 0.5, phase: 0, state: "IN_ORBIT", orbit: orbitNeu(0.5, 0.75) };
        orbitZielSetzen(s, 0.28);
        var man = s.orbit.maneuver, p = [s.orbit.progress], t = [0];
        for (var i = 0; i < 400 && orbitAnflugAktiv(s.orbit); i++) {
          orbitSchritt(s, 0.033, false); p.push(s.orbit.progress); t.push(s.orbit.tiefe);
        }
        var monoton = p.every(function (x, j) { return j === 0 || x <= p[j - 1] + 1e-9; });
        var schritte = p.slice(1).map(function (x, j) { return Math.abs(x - p[j]); });
        console.log(JSON.stringify({ man: man, monoton: monoton, tiefeMax: Math.max.apply(null, t),
          tiefeMin: Math.min.apply(null, t), erster: schritte[0], letzter: schritte[schritte.length - 1],
          maxSchritt: Math.max.apply(null, schritte), ende: s.orbit.progress, fort: s.fort,
          tiefeEnde: s.orbit.tiefe, manEnde: s.orbit.maneuver, ziel: s.orbit.targetProgress, bilder: p.length }));
    """)
    assert erg["man"] == "REPOSITION_LOOP"
    assert erg["monoton"], "kein Zurückpendeln über den Zielpunkt hinaus"
    assert erg["tiefeMax"] > 0.85 and erg["tiefeMin"] >= 0, "Bogen führt nach unten (Tiefe > 0), nie nach oben"
    assert erg["erster"] < 0.004 and erg["letzter"] < 0.002, "weich anfahren und abbremsen"
    assert erg["maxSchritt"] < 0.03
    assert erg["ende"] == erg["fort"] == 0.28 and erg["tiefeEnde"] == 0
    assert erg["manEnde"] == "CRUISE" and erg["ziel"] is None
    assert erg["bilder"] < 200, "Anflug endet in wenigen Sekunden"


def test_erneuter_klick_waehrend_des_anflugs_ohne_sprung():
    erg = _node("""
        function lauf(neuesZiel) {
          var s = { fort: 0.80, ziel: 0.80, bahn: 0.4, phase: 0, state: "IN_ORBIT", orbit: orbitNeu(0.4, 0.80) };
          orbitZielSetzen(s, 0.30);
          for (var i = 0; i < 25; i++) { orbitSchritt(s, 0.033, false); }
          var vorher = { p: s.orbit.progress, t: s.orbit.tiefe, v: s.orbit.vel };
          orbitZielSetzen(s, neuesZiel);
          var vNach = s.orbit.vel, pNach = s.orbit.progress, tNach = s.orbit.tiefe;
          orbitSchritt(s, 0.033, false);
          var sprung = Math.abs(s.orbit.progress - vorher.p), tsprung = Math.abs(s.orbit.tiefe - vorher.t);
          for (var j = 0; j < 400 && orbitAnflugAktiv(s.orbit); j++) { orbitSchritt(s, 0.033, false); }
          return { gleichVorher: pNach === vorher.p && tNach === vorher.t && vNach === vorher.v,
                   sprung: sprung, tsprung: tsprung, ende: s.orbit.progress, tiefe: s.orbit.tiefe };
        }
        console.log(JSON.stringify({ weiterLinks: lauf(0.18), zurueckRechts: lauf(0.62) }));
    """)
    for name, ziel in (("weiterLinks", 0.18), ("zurueckRechts", 0.62)):
        r = erg[name]
        assert r["gleichVorher"], name
        assert r["sprung"] < 0.03 and r["tsprung"] < 0.2, (name, r)
        assert r["ende"] == ziel and r["tiefe"] == 0, (name, r)


def test_bewegung_reduziert_setzt_direkt_ohne_flug():
    erg = _node("""
        globalThis.matchMedia = function (q) { return { matches: q.indexOf("reduce") >= 0 }; };
        var s = { fort: 0.70, ziel: 0.70, bahn: 0.4, phase: 0, state: "IN_ORBIT", orbit: orbitNeu(0.4, 0.70) };
        orbitZielSetzen(s, 0.30);
        console.log(JSON.stringify({ p: s.orbit.progress, fort: s.fort, aktiv: orbitAnflugAktiv(s.orbit),
                                     man: s.orbit.maneuver }));
    """)
    assert erg == {"p": 0.30, "fort": 0.30, "aktiv": False, "man": "CRUISE"}


def test_grundschweben_haelt_den_kurs_und_den_antrieb_ruhig():
    erg = _node("""
        var s = schiff("a", 0.4, 0.5), jetzt = 1000, lagen = [], hoehen = [], schub = [];
        for (var i = 0; i < 150; i++) {
          szene3dZeichnen(jetzt, FB, [s], 1); jetzt += 33;
          var teil = szene3d.teile.a; lagen.push(teil.gruppe.quaternion.clone());
          hoehen.push(teil.gruppe.position.y); schub.push(teil.duese.uniforms.staerke.value);
        }
        var maxDreh = 0;
        for (var j = 1; j < lagen.length; j++) { maxDreh = Math.max(maxDreh, lagen[j].angleTo(lagen[j - 1])); }
        var kurve = szene3dBahnKurve(0.4, FB.w / FB.h), tang = kurve.getTangent((0.5 - FELD_AUS) / (FELD_EIN - FELD_AUS));
        console.log(JSON.stringify({ maxDreh: maxDreh, kursDot: nase(szene3d.teile.a).dot(tang.normalize()),
          nasenHoehe: Math.abs(nase(szene3d.teile.a).y), schwebt: Math.max.apply(null, hoehen) - Math.min.apply(null, hoehen),
          schubMin: Math.min.apply(null, schub), schubMax: Math.max.apply(null, schub) }));
    """, mit_szene=True)
    assert erg["schwebt"] > 0.01, "das Grundschweben bleibt sichtbar"
    assert erg["maxDreh"] < 1e-3, "die Lage kippt im Stillstand nicht"
    assert erg["kursDot"] > 0.999 and erg["nasenHoehe"] < 0.2, "Nase folgt dem Bahnkurs, kein senkrechtes Aufrichten"
    assert erg["schubMin"] == erg["schubMax"] == 0.9, "kein flackernder Antrieb"


def test_rueckflug_bleibt_unter_den_bahnen_ueber_dem_rand_und_nur_das_gewaehlte_schiff_fliegt():
    erg = _node("""
        var aspekt = FB.w / FB.h, a = schiff("a", 0.15, 0.76), b = schiff("b", 0.55, 0.40), c = schiff("c", 0.9, 0.62);
        var alle = [a, b, c], jetzt = 1000;
        for (var k = 0; k < 5; k++) { szene3dZeichnen(jetzt, FB, alle, 1); jetzt += 33; }
        var bFest = szene3d.teile.b.zuletzt.clone(), cFest = szene3d.teile.c.zuletzt.clone();
        orbitZielSetzen(a, 0.22);
        var unterAllen = true, ueberRand = true, minNdc = 1, maxDreh = 0, linieGesehen = false, linieOk = true;
        var nasenDot = [], bilder = 0, tiefstUnterBahn = 1;
        while (orbitAnflugAktiv(a.orbit) && bilder < 400) {
          var q0 = szene3d.teile.a.gruppe.quaternion.clone(), p0 = szene3d.teile.a.zuletzt.clone();
          orbitSchritt(a, 0.033, false); szene3dZeichnen(jetzt, FB, alle, 1); jetzt += 33; bilder++;
          var teil = szene3d.teile.a, pos = teil.zuletzt, t = (a.fort - FELD_AUS) / (FELD_EIN - FELD_AUS);
          var y = ndcY(pos); minNdc = Math.min(minNdc, y); if (y < -0.80 - 1e-6) { ueberRand = false; }
          var bahnMin = Math.min.apply(null, [0.15, 0.55, 0.9].map(function (bb) {
            return ndcY(szene3dBahnKurve(bb, aspekt).getPoint(Math.max(0.001, Math.min(0.999, t)))); }));
          if (a.orbit.tiefe > 0.98) { tiefstUnterBahn = Math.min(tiefstUnterBahn, bahnMin - y); if (!(y < bahnMin)) { unterAllen = false; } }
          maxDreh = Math.max(maxDreh, teil.gruppe.quaternion.angleTo(q0));
          var weg = pos.clone().sub(p0); if (weg.length() > 0.004) { nasenDot.push(nase(teil).dot(weg.normalize())); }
          if (teil.rueckbahn && teil.rueckbahn.visible) {
            linieGesehen = true;
            var at = teil.rueckbahn.geometry.attributes.position;
            for (var i = 0; i < at.count; i++) {
              if (ndcY(new THREE.Vector3(at.getX(i), at.getY(i), at.getZ(i))) < -0.80 - 1e-6) { linieOk = false; }
            }
          }
        }
        nasenDot.sort(function (x, y2) { return x - y2; });
        console.log(JSON.stringify({ bilder: bilder, ende: a.fort, unterAllen: unterAllen, ueberRand: ueberRand,
          tiefstUnterBahn: tiefstUnterBahn, maxDreh: maxDreh, nasenMedian: nasenDot[Math.floor(nasenDot.length / 2)],
          linieGesehen: linieGesehen, linieOk: linieOk, linieWeg: !szene3d.teile.a.rueckbahn.visible,
          bRuht: szene3d.teile.b.zuletzt.distanceTo(bFest) < 1e-9, cRuht: szene3d.teile.c.zuletzt.distanceTo(cFest) < 1e-9,
          bAnflug: orbitAnflugAktiv(b.orbit), cAnflug: orbitAnflugAktiv(c.orbit) }));
    """, mit_szene=True)
    assert erg["ende"] == 0.22 and erg["bilder"] < 200
    assert erg["unterAllen"] and erg["tiefstUnterBahn"] >= 0.09, "tiefster Bogen unter allen regulären Bahnen"
    assert erg["ueberRand"], "Bogen bleibt über dem unteren Rand der Flugfläche (Horizont, Panels)"
    assert erg["linieGesehen"] and erg["linieOk"] and erg["linieWeg"], "Rückbahn dezent sichtbar, danach weg"
    assert erg["maxDreh"] < 0.35, "kein abruptes Umklappen"
    assert erg["nasenMedian"] > 0.9, "die Nase folgt der Flugrichtung"
    assert erg["bRuht"] and erg["cRuht"] and not erg["bAnflug"] and not erg["cAnflug"], "nur das gewählte Schiff fliegt"


def test_anflug_laeuft_mit_hoher_bildrate_ruhe_bleibt_sparsam():
    js = leitwarte_ui.render_js()
    schnell = js[js.index("var schnell = "):js.index("var dtS = ")]
    assert "inBewegung(sh, jetzt)" in schnell and "orbitAnflugAktiv(sh.orbit)" in js and "orbitAnflugAktiv(probe.orbit)" in schnell
    assert "zeichenPause = bildAbstand(schnell, sparWahl(), document.hasFocus(), bewegungRuhig());" in js


def test_erneuter_klick_kurz_vor_dem_schiff_schwingt_nicht_ueber():
    erg = _node("""
        var s = { fort: 0.80, ziel: 0.80, bahn: 0.4, phase: 0, state: "IN_ORBIT", orbit: orbitNeu(0.4, 0.80) };
        orbitZielSetzen(s, 0.20);
        for (var i = 0; i < 60; i++) { orbitSchritt(s, 0.033, false); }
        var v = s.orbit.vel, neu = s.orbit.progress - 0.03;          // schnell unterwegs, neues Ziel knapp voraus
        orbitZielSetzen(s, neu);
        var minP = s.orbit.progress;
        for (var j = 0; j < 400 && orbitAnflugAktiv(s.orbit); j++) { orbitSchritt(s, 0.033, false); minP = Math.min(minP, s.orbit.progress); }
        console.log(JSON.stringify({ v: v, neu: neu, minP: minP, ende: s.orbit.progress }));
    """)
    assert erg["v"] < -0.1, "Ausgangslage: Schiff fliegt zügig nach links"
    assert erg["minP"] >= erg["neu"] - 1e-9, "kein Überschwingen über den neuen Zielpunkt"
    assert abs(erg["ende"] - erg["neu"]) < 1e-9


def test_gewaehlter_platz_ueberlebt_das_neuladen_des_boards():
    """Das Board lädt alle 30 s neu und baut die Schiffe neu auf; der angeklickte Punkt muss bleiben."""
    js = leitwarte_ui.render_js()
    bauen = js[js.index("  function shuttlesBauen() {"):js.index("  // --- Orbit-Physik (#170")]
    e = _node(bauen + """
var performance = { now: function () { return 0; } };
var shuttles = [], ersterBau = true, bekannt = new Set(), startFrei = 0, kranFertig = {}, prStand = null;
var board = { worktrees: [{ name: "wt-a", branch: "feat/a-1", projekt: "a" }, { name: "wt-b", branch: "feat/b-2", projekt: "b" }] };
function flugKennung(w) { return w.name + "|" + w.branch; }
function prVon(w) { return w.name === "wt-a" ? prStand : null; }
function zustandVon(w) { return prVon(w) ? "schild" : "orbit"; }
function issueVon() { return {}; } function angefangen() { return true; } function sichtbar() { return true; } function taetigkeitVon() { return null; }
function gitStand() { return null; } function landePlatz() { return null; } function startRuhe() { return true; }
function projektKey(p) { return p; } function hangarZeigen() {} function hash(t) { return t.indexOf("a") >= 0 ? 0.4 : 0.7; }
function bewegungFaktor() { return 1; }
shuttlesBauen();
var standard = shuttles.map(function (s) { return s.ziel; });
orbitZielSetzen(shuttles[0], 0.2);
for (var i = 0; i < 300; i++) { orbitSchritt(shuttles[0], 0.033, false); }
shuttlesBauen(); shuttlesBauen();
var nachher = shuttles.map(function (s) { return s.ziel; }), platz = shuttles[0].fort;
prStand = { nummer: 5, ci: "gruen" }; shuttlesBauen();
console.log(JSON.stringify({ standard: standard, nachher: nachher, platz: platz, mitPr: shuttles[0].ziel }));
""")
    assert e["nachher"][0] == pytest.approx(0.2) and e["platz"] == pytest.approx(0.2)
    assert e["standard"][0] != pytest.approx(0.2)
    assert e["nachher"][1] == e["standard"][1]      # das andere Schiff behaelt seinen Platz
    assert e["mitPr"] == pytest.approx(0.86)        # mit Pull Request fuehrt wieder der Anflug
