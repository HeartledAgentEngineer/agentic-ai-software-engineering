"""#423: Wer wartet, bleibt stehen. Wer versetzt wird, fliegt eine waagerechte Kehre mit dem Dach nach oben."""
from __future__ import annotations

import json
import subprocess

import pytest
from test_leitwarte_fluglage import _node, pytestmark  # noqa: F401

from orbitdesk import leitwarte_ui

MESSEN = """
// Fliegt bis zum Ende und noch 60 Bilder weiter; misst Dach, Drehung je Bild und Nase gegen Flugrichtung.
function messen(s, alle, umlenken) {
  var e = { dach: 1, dreh: 0, auslauf: 0, nase: 1, sprung: 0, bilder: 0, tief: 0, hinten: 0 }, jetzt = 1000, nach = 0, vorher = null;
  szene3dZeichnen(jetzt, FB, alle, 1); var z0 = szene3d.teile[s.kennung].zuletzt.z;
  for (var i = 0; i < 900 && nach < 60; i++) {
    if (umlenken && umlenken[i] !== undefined) { orbitZielSetzen(s, umlenken[i]); }
    var teil = szene3d.teile[s.kennung], q0 = teil.gruppe.quaternion.clone(), p0 = teil.zuletzt.clone(), aktiv = orbitAnflugAktiv(s.orbit);
    orbitSchritt(s, 0.033, false); jetzt += 33; szene3dZeichnen(jetzt, FB, alle, 1);
    var q = teil.gruppe.quaternion, weg = teil.zuletzt.clone().sub(p0), dreh = q.angleTo(q0);
    e.dach = Math.min(e.dach, new THREE.Vector3(0, 1, 0).applyQuaternion(q).y);
    e.dreh = Math.max(e.dreh, dreh); e.sprung = Math.max(e.sprung, weg.length());
    e.tief = Math.max(e.tief, s.orbit.tiefe); e.hinten = Math.max(e.hinten, z0 - teil.zuletzt.z);
    var flach = Math.hypot(weg.x, weg.z);
    if (flach > 0.004) { var n = nase(teil); e.nase = Math.min(e.nase, (n.x * weg.x + n.z * weg.z) / flach / Math.hypot(n.x, n.z)); }
    if (aktiv) { e.bilder++; } else { nach++; e.auslauf = Math.max(e.auslauf, dreh); }
  }
  e.ende = s.fort; e.fertig = nach >= 60;
  return e;
}
"""


def _flug(code: str):
    return _node(MESSEN + code, mit_szene=True)


def _pruefen(e, ziel):
    assert e["fertig"] and e["ende"] == pytest.approx(ziel), e
    assert e["dach"] > 0.3, ("das Dach bleibt oben", e)
    assert e["dreh"] < 0.2, ("keine ruckartige Drehung", e)
    assert e["nase"] > 0.97, ("die Nase folgt der Kurve", e)
    assert e["auslauf"] < 0.02, ("kein Nachdrehen am Ziel", e)
    assert e["sprung"] < 0.25, ("kein Sprung", e)


@pytest.mark.parametrize("bahn", [0.1, 0.5, 0.9])
def test_kehre_nach_links_haelt_das_dach_oben(bahn):
    e = _flug(f"""var s = schiff("a", {bahn}, 0.74); orbitZielSetzen(s, 0.25); console.log(JSON.stringify(messen(s, [s])));""")
    _pruefen(e, 0.25)
    assert e["hinten"] > 0.4, "die Kehre führt sichtbar in die Tiefe"
    assert e["tief"] > 0.95 and e["bilder"] < 240


@pytest.mark.parametrize("bild", [5, 20, 38, 60, 90, 125, 140])
@pytest.mark.parametrize("ziel", [0.18, 0.5, 0.8])
def test_erneuter_klick_mitten_im_flug(bild, ziel):
    e = _flug(f"""var s = schiff("a", 0.4, 0.74); orbitZielSetzen(s, 0.25); console.log(JSON.stringify(messen(s, [s], {{ {bild}: {ziel} }})));""")
    _pruefen(e, ziel)


def test_viele_klicks_hintereinander():
    e = _flug("""var s = schiff("a", 0.4, 0.74); orbitZielSetzen(s, 0.25);
      console.log(JSON.stringify(messen(s, [s], { 10: 0.7, 25: 0.2, 50: 0.6, 70: 0.3, 100: 0.8, 120: 0.4, 150: 0.2 })));""")
    _pruefen(e, 0.2)


def test_runde_ist_ein_waagerechter_kreis():
    e = _flug("""var s = schiff("a", 0.4, 0.5); if (!orbitRunde(s)) { throw Error("startet nicht"); } console.log(JSON.stringify(messen(s, [s])));""")
    _pruefen(e, 0.5)
    assert e["hinten"] > 0.4 and e["tief"] == 0


def test_nach_rechts_dreht_nichts():
    e = _flug("""var s = schiff("a", 0.4, 0.3); orbitZielSetzen(s, 0.75); console.log(JSON.stringify(messen(s, [s])));""")
    _pruefen(e, 0.75)
    assert e["hinten"] < 0.4 and e["dreh"] < 0.05


def test_ohne_bewegung_steht_das_schiff_ganz_still():
    e = _flug("""globalThis.matchMedia = function () { return { matches: true }; };
      var s = schiff("a", 0.4, 0.5), orte = new Set();
      for (var i = 0; i < 100; i++) { orbitSchritt(s, 0.033, false); szene3dZeichnen(1000 + i * 33, FB, [s], 1);
        orte.add(szene3d.teile.a.gruppe.position.toArray().concat(szene3d.teile.a.gruppe.quaternion.toArray()).join()); }
      console.log(JSON.stringify({ orte: orte.size }));""")
    assert e["orte"] == 1


def test_abschalten_mitten_im_flug_bringt_das_schiff_ans_ziel():
    e = _flug("""var s = schiff("a", 0.4, 0.74); orbitZielSetzen(s, 0.25); for (var i = 0; i < 40; i++) { orbitSchritt(s, 0.033, false); }
      globalThis.matchMedia = function () { return { matches: true }; }; orbitSchritt(s, 0.033, false);
      console.log(JSON.stringify({ fort: s.fort, aktiv: orbitAnflugAktiv(s.orbit) }));""")
    assert e == {"fort": 0.25, "aktiv": False}


def _takt(aufbau: str, code: str):
    """Der echte Haupttakt: der Teil von zeichnen(), der die Schiffe weiterbewegt."""
    js = leitwarte_ui.render_js()
    a = js.index("    shuttles.forEach(function (sh) {\n      var leer = ")
    takt = js[a:js.index("    if (hangarFotoBereit) {", a)]
    physik = js[js.index("// --- Orbit-Physik (#170"):js.index("// ende orbitPhysik")]
    kopf = """var FELD_AUS = 0.12, FELD_EIN = 0.88, IM_HANGAR = 0.95, START_DAUER = 2800, blitz = 0, betrieb = false, shuttles = [];
function weich(t) { t = Math.max(0, Math.min(1, t)); return t * t * (3 - 2 * t); }
function startRuhe() { return false; } function ohneTreibstoff(h) { return h === "leer"; } function lichtFarbe(s) { return ohneTreibstoff(s.harness) ? '' : '#46d17a'; }
"""
    lauf = f"""function takt(jetzt) {{ var dtS = 0.05, echtS = 0.05; {takt} }}
function sh(ci, fort, ziel, mehr) {{ return Object.assign({{ kennung: ci + fort, zustand: "schild", state: "APPROACH_RIGHT", ci: ci, pr: {{ ci: ci }}, harness: "",
  fort: fort, ziel: ziel, phase: fort * 9, startZeit: null, orbit: orbitNeu(0.4, fort) }}, mehr || {{}}); }}
"""
    erg = subprocess.run(["node", "-"], input=kopf + physik + lauf + aufbau + code, capture_output=True, encoding="utf-8", timeout=60)
    assert erg.returncode == 0, erg.stderr[-1500:]
    return json.loads(erg.stdout)


def test_wartende_schiffe_halten_ihren_platz():
    weg = _takt("""shuttles = [sh("rot", 0.8, 0.8), sh("laeuft", 0.8, 0.8), sh("gruen", 0.86, 0.86), sh("rot", 0.86, 0.8),
      sh("", 0.4, 0.4, { zustand: "orbit", state: "IN_ORBIT", pr: null }), sh("rot", 0.8, 0.8, { harness: "leer" })];""", """
      var vorher = shuttles.map(function (s) { return s.fort; }), max = 0;
      for (var i = 0; i < 2400; i++) { takt(1000 + i * 50); shuttles.forEach(function (s, n) { max = Math.max(max, Math.abs(s.fort - vorher[n])); }); }
      console.log(JSON.stringify(max));""")
    assert weg == 0


def test_gruene_pruefung_rueckt_einmal_vor_und_nie_zurueck():
    e = _takt("""shuttles = [sh("gruen", 0.8, 0.86)];""", """
      var s = shuttles[0], zurueck = 0, alt = s.fort;
      for (var i = 0; i < 1500; i++) { if (i === 700) { s.ziel = 0.8; s.ci = "rot"; } takt(1000 + i * 50); zurueck = Math.max(zurueck, alt - s.fort); alt = s.fort; }
      console.log(JSON.stringify([zurueck, s.fort]));""")
    assert e[0] == 0 and e[1] == pytest.approx(0.86, abs=0.001)


def test_ohne_auswahl_fliegt_nichts_und_ziehen_wirkt_erst_nach_dem_loslassen():
    js = leitwarte_ui.render_js()
    wahl = js[js.index("  function orbitZielAuswahl() {"):js.index("  szene3d = szene3dBauen();")]
    assert "return probe || null;" in wahl and "IN_ORBIT" not in wahl
    bewegen = js[js.index('window.addEventListener("mousemove", function (e) {\n    if (ziehWeg'):js.index('window.addEventListener("click", function (e) {\n    if (e.target && e.target.closest && e.target.closest("#konsole')]
    assert "orbitZielSetzen" not in bewegen


def test_fensterrahmen_schneidet_3d_und_2d_an_derselben_kante():
    js = leitwarte_ui.render_js()
    assert js.count("fensterKante(fb)") == 3      # Funktion, 3D-Zuschnitt, 2D-Zuschnitt
    kante = js[js.index("  function fensterKante(fb) {"):js.index("  function szene3dZeichnen(")]
    lauf = subprocess.run(["node", "-"], input=kante + "console.log(JSON.stringify(fensterKante({ x: 50, y: 9, w: 1000, h: 300 })));",
                          capture_output=True, encoding="utf-8", timeout=30)
    ecken = json.loads(lauf.stdout)
    assert all(0 <= x <= 1000 and 0 <= y <= 300 for x, y in ecken)      # relativ zum Fenster, passend für clip-path
    assert ecken[0] == [70, 0] and ecken[5] == [0, 216]                  # links oben schräge Strebe
    zuschnitt = js[js.index("      cv3.style.clipPath = "):js.index("      szene3d.renderer.setPixelRatio")]
    assert "hangarFotoBereit" in zuschnitt and "/ dpr" in zuschnitt and '"none"' in zuschnitt
