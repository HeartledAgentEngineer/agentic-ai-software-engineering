"""#368: Ein Klick setzt das Shuttle an jede Stelle; die ganze Bahn verschiebt sich parallel."""
from __future__ import annotations

import pytest

from orbitdesk import leitwarte_ui
from test_leitwarte_fluglage import _node, pytestmark  # noqa: F401

ZIEL = """
var js_rect = { x: 0, y: 0, w: 1600, h: 520, dpr: 1 };
szene3dRect = js_rect; kamera.aspect = 1600 / 520; kamera.updateProjectionMatrix(); kamera.updateMatrixWorld();
function ort(s) { var k = szene3dBahnKurve(s.bahn, 1600 / 520);
  return szene3dWeltPunkt(k, s, (s.fort - FELD_AUS) / (FELD_EIN - FELD_AUS), 0); }
function pixel(s) { var n = ort(s).project(kamera); return [(n.x + 1) * 800, (1 - n.y) * 260]; }
function klick(s, x, y) { var z = orbitZielPunkt(x, y, s); orbitZielSetzen(s, z.fort, z.hoch, z.quer); return z; }
function fliegen(s) { var i = 0; for (; i < 900 && orbitAnflugAktiv(s.orbit); i++) { orbitSchritt(s, 0.033, false); } return i; }
"""


def _js_ziel() -> str:
    js = leitwarte_ui.render_js()
    return js[js.index("  function orbitZielPunkt("):js.index("  function orbitZielAuswahl() {")] + ZIEL


@pytest.mark.parametrize("bahn", [0.05, 0.5, 0.95])
def test_shuttle_landet_genau_unter_der_maus(bahn):
    erg = _node(_js_ziel() + f"""
        var ab = [[420, 80], [1200, 110], [500, 400], [1150, 430], [800, 250], [90, 200], [1540, 120]].map(function (z) {{
          var s = schiff("a", {bahn}, 0.5); klick(s, z[0], z[1]); fliegen(s);
          var p = pixel(s); return Math.hypot(p[0] - z[0], p[1] - z[1]); }});
        console.log(JSON.stringify(ab));""", mit_szene=True)
    assert max(erg) < 1.5, erg


def test_ganze_bahn_verschiebt_sich_parallel_und_nur_beim_gewaehlten():
    erg = _node(_js_ziel() + """
        var a = schiff("a", 0.5, 0.5), b = schiff("b", 0.5, 0.4), jetzt = 1000;
        szene3dZeichnen(jetzt, FB, [a, b], 1);
        function linie(k) { var p = szene3d.ringe[k].geometry.attributes.position, r = []; for (var i = 0; i < p.count; i++) { r.push(p.getY(i)); } return r; }
        var vorA = linie("a"), vorB = linie("b");
        klick(a, 800, 150); fliegen(a); szene3dZeichnen(jetzt + 33, FB, [a, b], 1);
        var d = linie("a").map(function (y, i) { return y - vorA[i]; });
        szene3dZeichnen(jetzt + 66, FB, [b], 1);
        console.log(JSON.stringify({ min: Math.min.apply(null, d), max: Math.max.apply(null, d),
          b: linie("b").every(function (y, i) { return y === vorB[i]; }), weg: !szene3d.ringe.a }));""", mit_szene=True)
    assert erg["min"] == pytest.approx(erg["max"], abs=1e-5) and abs(erg["min"]) > 0.05
    assert erg["b"] and erg["weg"], "fremde Bahn bleibt, Linie eines verschwundenen Shuttles wird entfernt"


def test_grenzen_fenster_oben_und_pult_unten_gelten_auf_der_ganzen_strecke():
    erg = _node(_js_ziel() + """
        var alle = [], seiten = [];
        [[330, 2], [330, 518], [800, 2], [800, 518], [1590, 2], [1590, 518], [5, 260]].forEach(function (z) {
          var s = schiff("a", 0.5, 0.5); klick(s, z[0], z[1]); fliegen(s);
          for (var f = 0.14; f <= 0.87; f += 0.01) { s.fort = f; var n = ort(s).project(kamera); alle.push(n.y); seiten.push(Math.abs(n.x)); } });
        console.log(JSON.stringify([Math.min.apply(null, alle), Math.max.apply(null, alle), orbitZielPunkt(800, 530, null), orbitZielPunkt(-5, 100, null), Math.max.apply(null, seiten)]));""",
                mit_szene=True)
    assert erg[0] >= -0.7201 and erg[1] <= 0.8201 and erg[4] <= 0.9301
    assert erg[2] is None and erg[3] is None, "außerhalb der Flugfläche passiert nichts"


def test_steigflug_ist_weich_ohne_senkrechte_nase():
    erg = _node(_js_ziel() + """
        var a = schiff("a", 0.5, 0.5), jetzt = 1000, steil = 0, sprung = 0, vor = null;
        for (var k = 0; k < 5; k++) { szene3dZeichnen(jetzt, FB, [a], 1); jetzt += 33; }
        var p = pixel(a); klick(a, p[0], 60);
        while (orbitAnflugAktiv(a.orbit)) { orbitSchritt(a, 0.033, false); szene3dZeichnen(jetzt, FB, [a], 1); jetzt += 33;
          steil = Math.max(steil, Math.abs(nase(szene3d.teile.a).y));
          if (vor) { sprung = Math.max(sprung, szene3d.teile.a.zuletzt.distanceTo(vor)); } vor = szene3d.teile.a.zuletzt.clone(); }
        console.log(JSON.stringify({ steil: steil, sprung: sprung }));""", mit_szene=True)
    assert 0.1 < erg["steil"] < 0.62 and erg["sprung"] < 0.05


def test_ohne_bewegung_springt_es_direkt():
    erg = _node(_js_ziel() + """
        bewegungFaktor = function () { return 0; };
        var s = schiff("a", 0.5, 0.5); klick(s, 1100, 90); var p = pixel(s);
        console.log(JSON.stringify({ aktiv: orbitAnflugAktiv(s.orbit), ab: Math.hypot(p[0] - 1100, p[1] - 90) }));""", mit_szene=True)
    assert erg["aktiv"] is False and erg["ab"] < 1.5


def test_gewaehlte_bahn_uebersteht_neuladen_und_kaputte_werte():
    erg = _node("""
        var lager = {}; var localStorage = { getItem: function (k) { return k in lager ? lager[k] : null; }, setItem: function (k, v) { lager[k] = v; } };
        var s = { fort: 0.5, ziel: 0.5, bahn: 0.4, state: "IN_ORBIT", orbit: orbitNeu(0.4, 0.5) };
        orbitZielSetzen(s, 0.3, 0.25, -0.4); platzMerken("wt-a|x-1", s.orbit);
        var neu = orbitNeu(0.4, 0.5, "wt-a|x-1"), fremd = orbitNeu(0.4, 0.5, "wt-b|x-2");
        for (var i = 0; i < 60; i++) { platzMerken("k" + i, s.orbit); }
        var zahl = Object.keys(JSON.parse(lager.orbitdesk_plaetze)).length;
        lager.orbitdesk_plaetze = '{"q":{"p":null,"h":"x"}}'; var q = orbitNeu(0.4, 0.5, "q");
        lager.orbitdesk_plaetze = "kaputt"; var k = orbitNeu(0.4, 0.5, "q");
        console.log(JSON.stringify({ neu: [neu.wunsch, neu.hoch, neu.quer, neu.hochZiel], fremd: [fremd.wunsch === undefined, fremd.hoch], zahl: zahl,
          kaputt: [q.wunsch === undefined, q.hoch, k.wunsch === undefined, k.hoch] }));""")
    assert erg["neu"] == [0.3, 0.25, -0.4, None] and erg["fremd"] == [True, 0]
    assert erg["zahl"] == 40 and erg["kaputt"] == [True, 0, True, 0]


def test_schild_verdeckt_kein_shuttle_auch_ganz_oben():
    js = leitwarte_ui.render_js()
    erg = _node(js[js.index("  function plakettenPlatz("):js.index("  function funkspruchPlakette(")] + """
        var document = { querySelectorAll: function () { return []; } };
        function imAktivenOrbit(s) { return s.orbit; }
        var alle = [{ px: 890, py: 38, orbit: true }, { px: 720, py: 158, orbit: true }, { px: 500, py: 100, orbit: false }];
        var h = plakettenHindernisse(1, alle), p = plakettenPlatz(812, 8, 62, 156, 58, 1280, 8, h);
        console.log(JSON.stringify({ zahl: h.length, p: p }));""")
    assert erg["zahl"] == 2 and erg["p"] == {"x": 812, "y": 62}, "oben ist kein Platz, also steht das Schild darunter"
