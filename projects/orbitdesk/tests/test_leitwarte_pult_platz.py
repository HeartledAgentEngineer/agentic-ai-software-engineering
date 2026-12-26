"""Pult bleibt unter den Kontingentkarten (#476), Tablet quer (#481)."""
from __future__ import annotations

import json
import subprocess

from orbitdesk import leitwarte_ui


def _platz(pult: dict, karten: list[dict]) -> int:
    js = leitwarte_ui.render_js()
    block = js[js.index("  function pultPlatz("):js.index("  function pultPlatzMessen(")]
    lauf = subprocess.run(["node", "-"], input=f"var PULT_KLEIN_AB = 170;{block}console.log(pultPlatz({json.dumps(pult)}, {json.dumps(karten)}))",
                          capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert lauf.returncode == 0, lauf.stderr
    return int(lauf.stdout)


def _karte(links, rechts, unten, hoehe=110):
    return {"left": links, "right": rechts, "bottom": unten, "height": hoehe}


PULT = {"left": 150, "right": 1130, "bottom": 680}


def test_unterste_karte_ueber_dem_pult_bestimmt_die_hoehe():
    assert _platz(PULT, [_karte(12, 311, 120), _karte(12, 311, 266)]) == 680 - 266 - 34


def test_karten_neben_dem_pult_und_leere_zaehlen_nicht():
    assert _platz(PULT, [_karte(0, 140, 500), _karte(1140, 1270, 500), _karte(200, 300, 400, hoehe=0)]) == 646


def test_pult_bleibt_bedienbar_wenn_kein_platz_ist():
    assert _platz(PULT, [_karte(12, 311, 660)]) == 170


def test_grenze_gilt_auch_fuer_gezogene_hoehe_und_karten_stehen_flach_nebeneinander():
    html = leitwarte_ui.render_html()
    assert "max-height:min(94vh, var(--pult-max, 94vh))" in html
    assert "@media (max-height:820px), (max-width:1180px)" in html
