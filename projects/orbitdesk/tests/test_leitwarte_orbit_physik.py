"""Verhaltens- und Strukturtests für die 3D-Orbit-Physik & Interaktion (#170, Spec Abschnitt 7)."""
from __future__ import annotations

import json
import subprocess

from orbitdesk import leitwarte_ui


def _orbit_block() -> str:
    js = leitwarte_ui.render_js()
    start = js.index("// --- Orbit-Physik (#170")
    ende = js.index("// ende orbitPhysik")
    return ("var FELD_AUS = 0.12, FELD_EIN = 0.88;\nfunction weich(t) { t = Math.max(0, Math.min(1, t)); return t * t * (3 - 2 * t); }\n"
            + js[start:ende])


def _node_lauf(code: str) -> dict:
    skript = _orbit_block() + "\n" + code
    lauf = subprocess.run(["node", "-e", skript], capture_output=True, text=True, timeout=30)
    assert lauf.returncode == 0, lauf.stderr
    return json.loads(lauf.stdout)


def test_ziel_voraus_beschleunigt_sanft_vorwaerts_in_cruise():
    erg = _node_lauf("""
        var s = { fort: 0.30, ziel: 0.30, bahn: 0.4, phase: 0, state: "IN_ORBIT", orbit: orbitNeu(0.4, 0.30) };
        orbitZielSetzen(s, 0.72);
        var startManoever = s.orbit.maneuver;
        var verlauf = [s.orbit.progress];
        for (var i = 0; i < 400; i++) {
            orbitSchritt(s, 0.033, false);
            verlauf.push(s.orbit.progress);
        }
        var monoton = true;
        for (var j = 1; j < verlauf.length; j++) {
            if (verlauf[j] + 1e-9 < verlauf[j - 1]) { monoton = false; }
        }
        console.log(JSON.stringify({
            startManoever: startManoever,
            endeProgress: Number(s.orbit.progress.toFixed(3)),
            endeTarget: s.orbit.targetProgress,
            monoton: monoton
        }));
    """)
    assert erg["startManoever"] == "CRUISE"
    assert erg["monoton"] is True
    assert erg["endeProgress"] == 0.72
    assert erg["endeTarget"] is None


def test_ziel_zurueck_fliegt_vorwaerts_wendeschleife_reposition_loop():
    erg = _node_lauf("""
        var s = { fort: 0.75, ziel: 0.75, bahn: 0.5, phase: 0, state: "IN_ORBIT", orbit: orbitNeu(0.5, 0.75) };
        orbitZielSetzen(s, 0.28);
        var nachKlick = s.orbit.maneuver;
        orbitSchritt(s, 0.05, false);
        var bankMitte = orbitBanking(s, 1, 0);
        for (var i = 0; i < 200; i++) { orbitSchritt(s, 0.033, false); }
        console.log(JSON.stringify({
            nachKlick: nachKlick,
            bankMitte: bankMitte,
            endeManoever: s.orbit.maneuver,
            endeProgress: Number(s.orbit.progress.toFixed(3)),
            endeTarget: s.orbit.targetProgress
        }));
    """)
    assert erg["nachKlick"] == "REPOSITION_LOOP"
    assert erg["bankMitte"] != 0
    assert erg["endeManoever"] == "CRUISE"
    assert erg["endeProgress"] == 0.28
    assert erg["endeTarget"] is None


def test_runde_nur_auf_ausloesung_in_orbit_und_bricht_bei_klick_oder_state_wechsel_ab():
    erg = _node_lauf("""
        var s = { fort: 0.50, ziel: 0.50, bahn: 0.2, phase: 0, state: "IN_ORBIT", orbit: orbitNeu(0.2, 0.50) };
        for (var i = 0; i < 6000; i++) { orbitSchritt(s, 0.1, false); }      // zehn Minuten: nichts von allein (#368)
        var vonAllein = s.orbit.maneuver;
        orbitRunde(s);
        var startetHold = s.orbit.maneuver;
        orbitZielSetzen(s, 0.65);
        var nachKlick = s.orbit.maneuver;

        // #423: Kommt mittendrin ein Pull Request, fliegt es die Runde ohne Sprung zu Ende
        var s2 = { fort: 0.50, ziel: 0.50, bahn: 0.2, phase: 0, state: "IN_ORBIT", orbit: orbitNeu(0.2, 0.50) };
        orbitRunde(s2);
        for (i = 0; i < 20; i++) { orbitSchritt(s2, 0.033, false); }
        s2.state = "APPROACH_RIGHT"; orbitSchritt(s2, 0.033, false);
        var mittendrin = s2.orbit.maneuver;
        for (i = 0; i < 300; i++) { orbitSchritt(s2, 0.033, false); }

        // Ausserhalb IN_ORBIT startet kein HOLDING_LOOP
        var s3 = { fort: 0.50, ziel: 0.50, bahn: 0.2, phase: 0, state: "APPROACH_RIGHT", orbit: orbitNeu(0.2, 0.50) };
        orbitRunde(s3); orbitSchritt(s3, 0.05, false);

        console.log(JSON.stringify({
            vonAllein: vonAllein, startetHold: startetHold,
            nachKlick: nachKlick,
            mittendrin: mittendrin, nachStateWechsel: s2.orbit.maneuver,
            ausserhalbOrbit: s3.orbit.maneuver
        }));
    """)
    assert erg["vonAllein"] == "CRUISE"
    assert erg["startetHold"] == "HOLDING_LOOP"
    assert erg["nachKlick"] == "CRUISE"
    assert erg["mittendrin"] == "HOLDING_LOOP" and erg["nachStateWechsel"] == "CRUISE"
    assert erg["ausserhalbOrbit"] == "CRUISE"


def test_3d_kurve_raycaster_und_banking_im_skript_vorhanden():
    js = leitwarte_ui.render_js()
    for teil in ("CatmullRomCurve3", "orbitZielPunkt", "orbitBanking",
                 "REPOSITION_LOOP", "HOLDING_LOOP", "orbitZiehen"):
        assert teil in js, teil
