"""#370: Ein durchgehender Start vom Dock in den Orbit, runde Gondeln, das nächste Shuttle dockt von links hinten an."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from orbitdesk import leitwarte_ui


def _js() -> str:
    return leitwarte_ui.render_js()


def _node(probe: str):
    node = shutil.which("node")
    if not node:
        pytest.skip("node fehlt")
    js = _js()

    def stueck(von: str, bis: str) -> str:
        return js[js.index(von):js.index(bis)]

    quelle = "\n".join([
        "const THREE = require('./three.min.js'); var cx = null, hangarModell = null;",
        "THREE.WebGLRenderer = class { setSize(){} render(s,c){ c.updateMatrixWorld(); s.updateMatrixWorld(); } };",
        "function weich(t) { t = Math.max(0, Math.min(1, t)); return t*t*(3-2*t); }",
        "function orbitBanking() { return 0; }",
        "var FELD_AUS = 0.12, FELD_EIN = 0.88;",
        next(z for z in js.splitlines() if z.startswith("  var START_DAUER")),
        "var kamera = new THREE.PerspectiveCamera(38, 900/250, 0.1, 50); kamera.position.z = 2.9; kamera.updateMatrixWorld();",
        "var szene3d = { kamera: kamera, kurven: {} };",
        stueck("function shuttleModell(", "// Eigene Kamera"),
        stueck("  function hallenSpiegelung(", "  function hangarAnsicht("),
        stueck("  function orbitAnschluss(", "  function dockt("),
        stueck("  function szene3dBahnKurve(", "  function szene3dTeil("),
        stueck("  function hallenBild(", "  function hangarSchatten("),
        "var b = { x: 260, y: 40, w: 900, h: 250 }, cv = { width: 1500, height: 900 }, platz = hangarPlatz(null, 1, false), s = { bahn: 0.4 };",
        "var an = orbitAnschluss(b, s, 0.22, 1), park = parkFlug(platz);",
        probe,
    ])
    lauf = subprocess.run([node, "-"], input=quelle, cwd=Path(leitwarte_ui.__file__).parent / "vendor",
                          capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert lauf.returncode == 0, lauf.stderr[-1500:]
    return json.loads(lauf.stdout.strip().splitlines()[-1])


def test_flug_beginnt_am_dock_und_endet_genau_beim_kleinen_modell():
    erg = _node("""
      var a = startFlug(platz, an, 0), e = startFlug(platz, an, 1);
      console.log(JSON.stringify([Math.hypot(a.x-platz.x, a.y-platz.y), a.einheit - platz.breite*PARK_EINHEIT, a.lage.angleTo(park.lage),
        Math.hypot(e.x-an.x, e.y-an.y), e.einheit - an.einheit, e.lage.angleTo(raumAnschluss(platz, an).lage)]));""")
    assert max(abs(w) for w in erg) < 1e-3


def test_flug_springt_nirgends_und_wird_stetig_kleiner():
    erg = _node("""
      var vor = startFlug(platz, an, 0), weg = 0, dreh = 0, kleiner = true, n = 168;
      for (var i = 1; i <= n; i++) {
        var j = startFlug(platz, an, i/n);
        weg = Math.max(weg, Math.hypot(j.x-vor.x, j.y-vor.y)); dreh = Math.max(dreh, j.lage.angleTo(vor.lage));
        kleiner = kleiner && j.einheit < vor.einheit; vor = j;
      }
      console.log(JSON.stringify({ weg: weg, dreh: dreh, kleiner: kleiner }));""")
    assert erg["kleiner"] and erg["weg"] < 12 and erg["dreh"] < 0.05, erg


def test_groesse_und_lage_passen_zur_orbitkamera():
    """Bug und Heck des großen Modells liegen am Ende dort, wo die Orbitkamera sie zeigt."""
    erg = _node("""
      var kurve = szene3dBahnKurve(0.4, 900/250), t = 0.10/0.76, ort = szene3dWeltPunkt(kurve, s, t, 0);
      var r = kurve.getTangent(t).normalize(), lage = orbitLage(orbitKurs(r), Math.asin(r.y), 0);
      function orbit(p) { var n = p.clone().multiplyScalar(MODELL_KLEIN).applyQuaternion(lage).add(ort).project(kamera);
        return [b.x + (n.x+1)*b.w/2, b.y + (1-n.y)*b.h/2]; }
      function gross(p) { var q = p.clone().applyQuaternion(an.sicht); return [an.x + q.x*an.einheit, an.y - q.y*an.einheit]; }
      var weit = [[1,-0.15,0],[-0.95,0,0],[-1,DUESE_Y,DUESE_Z],[-1,DUESE_Y,-DUESE_Z]].map(function (p) {
        var v = new THREE.Vector3(p[0],p[1],p[2]), o = orbit(v), g = gross(v); return Math.hypot(o[0]-g[0], o[1]-g[1]); });
      console.log(JSON.stringify([Math.max.apply(null, weit), an.einheit]));""")
    assert erg[0] < erg[1] * 0.35      # Weitwinkel am Bildrand streckt etwas, sichtbar springt nichts


def test_grosses_modell_ist_in_keiner_lage_abgeschnitten():
    erg = _node("""
      var max = 0;
      hangarHolen();
      function pruefen(flug) {
        var a = raumKamera(flug);
        hangarModell.halle.updateMatrixWorld();
        hangarModell.halle.children[0].traverse(function (m) {
          if (!m.geometry) { return; }
          var pos = m.geometry.attributes.position;
          for (var i = 0; i < pos.count; i += 3) {
            var p = new THREE.Vector3().fromBufferAttribute(pos, i).applyMatrix4(m.matrixWorld).project(a.kamera);
            max = Math.max(max, Math.abs(p.x), Math.abs(p.y));
          }
        });
      }
      [0.05, 0.4, 0.95].forEach(function (bahn) {
        var ziel = orbitAnschluss(b, { bahn: bahn }, 0.22, 1);
        for (var i = 0; i <= 10; i++) { pruefen(startFlug(platz, ziel, i/10)); pruefen(landeFlug(hangarPlatz(null, 1, true), orbitAnschluss(b, { bahn: bahn }, 0.88, 1), i/10, 0)); }
      });
      console.log(JSON.stringify(max));""")
    assert 0.3 < erg < 1


def test_naechstes_shuttle_kommt_von_links_hinten():
    erg = _node("""
      var a = andockFlug(platz, 0), e = andockFlug(platz, 1);
      console.log(JSON.stringify([a.x + a.einheit / PARK_EINHEIT / 2 < 0, a.y > platz.y, a.einheit > 1.8 * e.einheit,      // #435: außerhalb, nah am Betrachter
       
        Math.abs(e.x - platz.x) + Math.abs(e.y - platz.y) + e.lage.angleTo(park.lage) < 1e-3]));""")
    assert erg == [True, True, True, True]


BUG = """
      // Winkel in Grad zwischen gezeigtem Bug und wirklicher Bewegung im Raum, dazu die Wege von Bild zu Bild.
      function bug(f) { return new THREE.Vector3(1,0,0).applyQuaternion(f.lage); }
      function messen(flug, n) {
        var schief = [], sprung = 0, dreh = 0;
        for (var i = 1; i <= n; i++) {
          var a = flug((i-1)/n), e = flug(i/n), weg = e.ort.clone().sub(a.ort);
          if (weg.length() > 1e-6) { schief.push(bug(e).angleTo(weg) * 180 / Math.PI); }
          dreh = Math.max(dreh, a.lage.angleTo(e.lage));
          if (e.x > 0 && e.x < cv.width) { sprung = Math.max(sprung, Math.hypot(e.x-a.x, e.y-a.y)); }
        }
        return { schief: schief, sprung: sprung, dreh: dreh };
      }"""


@pytest.mark.parametrize("breit, hoch", [(1160, 560), (725, 1000), (1920, 1080)])
def test_landung_und_abflug_folgen_der_nase(breit, hoch):
    erg = _node(BUG + f"""
      cv.width = {breit}; cv.height = {hoch}; b = {{ x: {breit} * 0.1, y: 20, w: {breit} * 0.8, h: {hoch} * 0.5 }};
      var rechts = hangarPlatz(null, 1, true), br = rechts.breite;
      var raus = orbitAnschluss(b, s, 0.88, 1), an0 = landeFlug(rechts, raus, 0, 0), da = landeFlug(rechts, raus, 1, 0), weg = landeFlug(rechts, raus, 1, 1);
      var rein = messen(function (t) {{ return landeFlug(rechts, raus, t, 0); }}, 200), fort = messen(function (t) {{ return landeFlug(rechts, raus, 1, Math.max(1e-4, t)); }}, 100);
      console.log(JSON.stringify({{ start: Math.hypot(an0.x-raus.x, an0.y-raus.y) + Math.abs(an0.einheit-raus.einheit) + an0.lage.angleTo(raumAnschluss(rechts, raus).lage),
        platz: Math.hypot(da.x-rechts.x, da.y-rechts.y) + Math.abs(da.tiefe - 1), naht: landeFlug(rechts, raus, 1, 1e-4).lage.angleTo(da.lage),
        rein: Math.max.apply(null, rein.schief.slice(24)), fort: Math.max.apply(null, fort.schief), dreh: rein.dreh,
        rolle: Math.max.apply(null, [0.5, 0.8, 0.83, 1].map(function (t) {{ var f = landeFlug(rechts, raus, t, 0);
          return Math.abs(new THREE.Vector3(0,0,1).applyQuaternion(f.lage).y); }})),
        links: weg.x - br / weg.tiefe / 2, breite: cv.width }}));""")
    assert erg["start"] < 1e-3 and erg["platz"] < 1e-3 and erg["naht"] < 0.02      # schließt an Orbit und Platz an
    assert erg["rein"] < 3 and erg["fort"] < 1 and erg["dreh"] < 0.2
    assert erg["rolle"] < 0.02                                                     # liegt gerade, auch beim Warten auf den Merge
    assert erg["links"] > erg["breite"]                                            # am Ende ganz aus dem Bild


def test_andocken_folgt_der_nase_und_endet_in_parklage():
    erg = _node(BUG + """
      var m = messen(function (t) { return andockFlug(platz, t); }, 200), e = andockFlug(platz, 1);
      console.log(JSON.stringify([Math.max.apply(null, m.schief), m.dreh, e.lage.angleTo(park.lage), bug(park).angleTo(new THREE.Vector3(0,0,-1))]));""")
    assert max(erg) < 1e-3      # geradeaus und parallel zu den Schienen
    start = _node(BUG + """
      console.log(JSON.stringify(Math.max.apply(null, messen(function (t) { return startFlug(platz, an, t); }, 200).schief.slice(0, 100))));""")
    assert start < 3


def test_gondeln_sind_rund_flach_und_laufen_gerade_aus():
    erg = _node("""
      var modell = shuttleModell(THREE, true), gondeln = modell.children.filter(function (m) { return m.name === "Gondel"; });
      console.log(JSON.stringify(gondeln.map(function (m) {
        var pos = m.geometry.attributes.position, ringe = {}, hoch = 0, breit = 0, schief = 0;
        for (var i = 0; i < pos.count; i++) { var x = pos.getX(i).toFixed(3); (ringe[x] = ringe[x] || []).push([pos.getY(i), pos.getZ(i)]); }
        Object.values(ringe).forEach(function (r) {
          var y = r.map(function (p) { return p[0]; }), z = r.map(function (p) { return p[1]; });
          hoch = Math.max(hoch, Math.max.apply(null, y) - Math.min.apply(null, y)); breit = Math.max(breit, Math.max.apply(null, z) - Math.min.apply(null, z));
          schief = Math.max(schief, Math.abs((Math.max.apply(null, y) + Math.min.apply(null, y)) / 2 - DUESE_Y));
        });
        return { ecken: Math.min.apply(null, Object.values(ringe).map(function (r) { return r.length; })), hoch: hoch, breit: breit, schief: schief };
      })));""")
    assert len(erg) == 2
    for gondel in erg:
        assert gondel["ecken"] >= 16 and gondel["schief"] < 1e-6 and 0.6 < gondel["hoch"] / gondel["breit"] < 0.85


def test_kein_doppeltes_shuttle_und_naechster_start_wartet_aufs_andocken():
    js = _js()
    assert "&& s.abflug == null;    // im Start zeigt es das große Modell" in js
    assert "startFrei = n.startZeit + START_DAUER + ANDOCK_DAUER;" in js
    assert "var schnell = anrufAktiv" in js and "klappeBewegt(jetzt) ||" in js


@pytest.mark.parametrize("breit, hoch", [(2000, 963), (1500, 900), (725, 1000)])
def test_parkendes_shuttle_hat_den_fluchtpunkt_des_hangarbilds(breit, hoch):
    """#491: Linien entlang des Rumpfs laufen wie die Schienen des Bilds in der Mitte auf 37,9 % der Bildhöhe zusammen."""
    erg = _node(f"""
      cv.width = {breit}; cv.height = {hoch}; platz = hangarPlatz(null, 1, false); var f = parkFlug(platz), a = raumKamera(f), bild = hallenBild();
      function px(x, y, z) {{ var n = new THREE.Vector3(x,y,z).project(a.kamera); return [a.x + (n.x+1)*a.b/2, a.y + (1-n.y)*a.h/2]; }}
      function schnitt(p, q, r, s) {{ var d = (p[0]-q[0])*(r[1]-s[1]) - (p[1]-q[1])*(r[0]-s[0]), e = p[0]*q[1]-p[1]*q[0], g = r[0]*s[1]-r[1]*s[0];
        return [(e*(r[0]-s[0]) - (p[0]-q[0])*g)/d, (e*(r[1]-s[1]) - (p[1]-q[1])*g)/d]; }}
      var v = schnitt(px(-1,0.3,-0.5), px(1,0.3,-0.5), px(-1,-0.3,0.5), px(1,-0.3,0.5)), hinten = px(-1,0,0.5)[0]-px(-1,0,-0.5)[0], vorn = px(1,0,0.5)[0]-px(1,0,-0.5)[0];
      console.log(JSON.stringify([Math.abs(v[0] - cv.width/2), Math.abs(v[1] - bild.h*0.379), vorn / hinten, px(0,0,0)[0] - f.x]));""")
    assert erg[0] < 1 and erg[1] < 1 and abs(erg[3]) < 0.5
    assert 0.5 < erg[2] < 0.85      # nach vorn sichtbar schmaler
