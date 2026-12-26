"""#345: Sparmodus – seltener zeichnen, wenn niemand hinsieht, ohne Start, Landung oder Anruf zu bremsen."""
from __future__ import annotations

import json
import shutil
import subprocess

import pytest

from orbitdesk import leitwarte_ui


def _js() -> str:
    return leitwarte_ui.render_js()


def _abstand(*faelle):
    if shutil.which("node") is None:
        pytest.skip("node fehlt")
    js = _js()
    fn = js[js.index("  function bildAbstand("):js.index("  function sparAnwenden(")]
    lauf = subprocess.run(["node", "-e", fn + f"console.log(JSON.stringify({json.dumps(faelle)}.map(function (f) {{ return bildAbstand.apply(null, f); }})))"],
                          capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert lauf.returncode == 0, lauf.stderr[-600:]
    return json.loads(lauf.stdout)


def test_automatisch_spart_nur_im_hintergrund():
    # schnell, Wahl, im Vordergrund, Bewegung aus
    assert _abstand([False, "auto", True, False], [False, "auto", False, False], [True, "auto", False, False]) == [50, 100, 16]


def test_an_spart_immer_und_aus_bleibt_wie_frueher():
    assert _abstand([False, "an", True, False], [True, "an", True, False]) == [100, 33]
    assert _abstand([False, "aus", False, True], [True, "aus", False, False]) == [33, 16]


def test_ohne_bewegung_wird_kaum_gezeichnet():
    assert _abstand([False, "auto", True, True], [True, "auto", True, True]) == [250, 16]


def test_anruf_gilt_als_schnell_und_die_schleife_schlaeft_wirklich():
    js = _js()
    assert "var schnell = anrufAktiv || (jetzt" in js
    assert "setTimeout(function () { requestAnimationFrame(zeichnen); }, zeichenPause - 20);" in js


def test_aufloesung_kanten_und_unschaerfe_haengen_am_schalter():
    js, html = _js(), leitwarte_ui.render_html()
    assert "window.devicePixelRatio" in js and js.count("window.devicePixelRatio") == 1      # nur in pixelDichte
    assert 'antialias: sparWahl() !== "an"' in js
    assert ".sparen #konsole { backdrop-filter:none;" in html
    assert "\n  sparAnwenden();\n" in js


def test_beide_schalter_stehen_in_der_steuerung():
    js = _js()
    oeffnen = js[js.index("  function steuerungOeffnen("):]
    assert oeffnen.index('einstAbschnitt(inh, "Darstellung")') < oeffnen.index("anzeigeWaehlen(inh);")
    assert '"Bewegung der Shuttles"' in js and '"Sparmodus (weniger Last für den PC)"' in js


def test_wartender_pull_request_haelt_die_seite_nicht_auf_hoher_bildrate():
    if shutil.which("node") is None:
        pytest.skip("node fehlt")
    js = _js()
    fn = js[js.index("  function inBewegung("):js.index("  var zeichenPause")]
    lauf = subprocess.run(["node", "-e", """
      var kranFertig = { fertig: true };
      function flugKennung(s) { return s.name; }
      function orbitAnflugAktiv(o) { return !!o && o.targetProgress !== null; }
      function bewegungRuhig() { return false; }
    """ + fn + """
      var ruhig = { targetProgress: null }, offen = { state: "APPROACH_RIGHT", zustand: "pr", orbit: ruhig };
      console.log(JSON.stringify([
        Object.assign({}, offen, { stateSeit: 1000 }),       // wartet auf CI oder Merge
        Object.assign({}, offen, { stateSeit: 95000 }),      // fliegt gerade hin
        { name: "a", state: "APPROACH_RIGHT", zustand: "gelandet", fort: 0.9, ziel: 1, orbit: ruhig },
        { name: "a", state: "CRANE_EXIT", zustand: "gelandet", fort: 1, ziel: 1, orbit: ruhig },
        { name: "fertig", state: "CRANE_EXIT", zustand: "gelandet", fort: 1, ziel: 1, orbit: ruhig },
        { state: "IN_ORBIT", fort: 0.3, ziel: 0.3, orbit: ruhig },
        { state: "IN_ORBIT", fort: 0.3, ziel: 0.3, orbit: { targetProgress: 0.6 } },
        { state: "LOADING_LEFT", startZeit: 5, orbit: ruhig }].map(function (sh) { return inBewegung(sh, 100000); })));"""],
                          capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert lauf.returncode == 0, lauf.stderr[-600:]
    assert json.loads(lauf.stdout) == [False, True, True, True, False, False, True, True]
    assert "shuttles.some(function (sh) { return inBewegung(sh, jetzt); })" in js
