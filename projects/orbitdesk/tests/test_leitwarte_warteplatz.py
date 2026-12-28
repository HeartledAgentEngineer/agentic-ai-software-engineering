"""#546: Wer im Hangar länger auf den Merge wartet, gleitet nach links und gibt den Landeplatz frei."""
from __future__ import annotations

import shutil

import pytest

from orbitdesk import leitwarte_ui
from test_leitwarte_landestufen import _node

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node fehlt")


def test_kurz_ueber_dem_platz_dann_links_und_nach_dem_merge_zurueck():
    kurz, lang, hoechst, aufgesetzt, ende = _node("""var s = pr(1, 0.97, "gruen"); s.fort = 0.98; schritt([s], 10); var kurz = s.orbit.seite;
      warte = 0; function lauf(sek) { for (var i = 0; i < sek * 30; i++) { zeit = (typeof zeit === "undefined" ? 10000 : zeit) + 33; rampeRegeln([s], zeit); var rampe = rampenSchiff([s]);
        if (s.zustand === "gelandet" && s === rampe && s.orbit.seite <= 0.05 && s.fort < 1) { s.fort = Math.min(1, s.fort + 0.002); }
        if (s.fort >= 1 && s.orbit.seite > 0.05) { warte++; } } }
      var zeit = 10000; lauf(20); var lang = s.orbit.seite, fort = s.fort; s.zustand = "gelandet"; lauf(8);
      console.log(JSON.stringify([kurz, lang, fort, warte, s.orbit.seite]));""")
    assert kurz == 0 and lang == pytest.approx(1, abs=0.01)
    assert hoechst < 1 and aufgesetzt == 0 and ende == 0


def test_mehrere_wartende_stehen_nebeneinander_und_nie_mehr_als_zwei():
    plaetze, drin, frei = _node("""plaetze = { 1: 1, 2: 2, 3: 3, 4: 4 }; var alle = [pr(1, 0.8, "gruen"), pr(2, 0.7, "gruen"), pr(3, 0.66, "gruen")];
      for (var i = 0; i < 100 * 30; i++) { rampeRegeln(alle, i * 33); alle.forEach(function (s) { s.fort += Math.max(-0.002, Math.min(0.002, s.ziel - s.fort)); }); }
      console.log(JSON.stringify([alle.map(function (s) { return s.orbit.warteplatz; }), alle.filter(schwebt).length,
        alle.filter(function (s) { return schwebt(s) && !s.orbit.warteplatz; }).length]));""")
    assert sorted(plaetze) == [0, 1, 2] and drin == 2 and frei == 0, "zwei links, der Landeplatz ist frei, der dritte wartet draußen"


def test_setzt_ein_anderes_auf_macht_das_wartende_sofort_platz():
    seite, rampe = _node("""var a = pr(1, 0.98, "gruen"), b = pr(2, 0.95, "gruen"); b.zustand = "gelandet"; schritt([a, b], 5);
      console.log(JSON.stringify([a.orbit.seite, rampenSchiff([a, b]).name]));""")
    assert seite > 0.95 and rampe == "s2"


def test_steigt_nie_mehr_nach_oben():
    js = leitwarte_ui.render_js()
    assert "orbit.beiseite" not in js and "warteVersatz(b, dpr, park" in js


def test_erst_zurueck_ueber_den_platz_dann_aufsetzen():
    vorher, nachher = _node("""var s = pr(1, 0.98, "gruen"); s.zustand = "gelandet"; s.orbit.seite = 1; schritt([s], 0.5); var v = s.fort; schritt([s], 6);
      console.log(JSON.stringify([v, s.fort]));""")
    assert vorher == pytest.approx(0.98) and nachher == 1


@pytest.mark.parametrize("rechts, plaetze", [(1080, 2), (420, 1)])
def test_im_hochformat_wartet_nur_eins_links(rechts, plaetze):
    js = leitwarte_ui.render_js()
    versatz = js[js.index("  function warteVersatz("):js.index("  function landeFlug(")]
    anzahl, weit = _node(versatz + f"""function hangarPlatz() {{ return {{ x: 200 }}; }}
      var v = warteVersatz(null, 1, {{ x: {rechts}, breite: 200 }}, 1); console.log(JSON.stringify([WARTEPLAETZE, v.x]));""")
    assert anzahl == plaetze and 0 < weit * plaetze <= rechts - 200
