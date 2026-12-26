"""#431: Pull Request fragt an, bestandene Prüfung öffnet das Schild, erst der Merge setzt auf."""
from __future__ import annotations

import json
import shutil
import subprocess

import pytest

from orbitdesk import leitwarte_ui

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node fehlt")


def _node(code: str):
    js = leitwarte_ui.render_js()
    teil = js[js.index("  var IM_HANGAR"):js.index("  function issueVon(")] + js[js.index("  function prStufe("):js.index("  // #343: GitHub-Phase")]
    flug = js[js.index('      var ziel = sh.zustand === "gelandet" ? 1 : Math.max('):js.index("      if ((vorher < FELD_AUS) !== (sh.fort")]
    kopf = """
    var FELD_AUS = 0.12, FELD_EIN = 0.88, KRAN_DAUER = 1600, kranFertig = {}, plaetze = {}, ruhe = false;
    function flugKennung(s) { return s.name; } function landungGezeigt() {} function startRuhe() { return ruhe; } function bewegungFaktor() { return 1; }
    function landePlatz(n) { return plaetze[n] ? { platz: plaetze[n] } : null; } function orbitAnflugAktiv() { return false; } function orbitSchritt() {}
    function pr(n, fort, ci, merge) { return { name: "s" + n, zustand: "schild", state: "APPROACH_RIGHT", fort: fort, ziel: 0.8, ci: ci, orbit: {},
      pr: { nummer: n, ci: ci, merge: merge || "bereit", entwurf: merge === "entwurf" } }; }
    function schritt(alle, sekunden) { for (var i = 0; i < sekunden * 30; i++) { rampeRegeln(alle, i * 33); var rampe = rampenSchiff(alle); alle.forEach(function (sh) {
      var echtS = 1 / 30, dtS = echtS, leer = !!sh.limit; """ + flug + """ }); } }
    function pruefung(s, ci) { s.ci = ci; s.pr.ci = ci; }
    """
    lauf = subprocess.run(["node", "-"], input=kopf + teil + code, capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert lauf.returncode == 0, lauf.stderr[-1500:]
    return json.loads(lauf.stdout.strip().splitlines()[-1])


def test_wartet_vor_dem_schild_und_fliegt_nach_gruen_genau_einmal_hindurch():
    werte, quer = _node("""var s = pr(1, 0.5, "laeuft"), w = [], quer = 0, vor = s.fort;
      function lauf(sek) { for (var i = 0; i < sek * 4; i++) { schritt([s], 0.25); if (vor < FELD_EIN !== s.fort < FELD_EIN) { quer++; }
        if (s.fort < vor - 1e-9) { quer = 99; } vor = s.fort; } w.push(s.fort); }
      lauf(20); pruefung(s, "gruen"); lauf(20); pruefung(s, "laeuft"); s.pr.merge = "nachziehen"; lauf(10);
      pruefung(s, "gruen"); s.pr.merge = "bereit"; lauf(5); console.log(JSON.stringify([w, quer]));""")
    assert werte[0] == pytest.approx(0.86, abs=0.002)            # vor dem Schild
    assert werte[1:] == pytest.approx([0.98] * 3, abs=0.002)      # im Hangar, auch wenn noch einmal geprüft wird
    assert quer == 1                                              # einmal durch das Schild, nie zurück


@pytest.mark.parametrize("ci,merge", [("rot", "bereit"), ("gruen", "konflikt"), ("gruen", "entwurf"), ("gruen", "blockiert"), ("gruen", "nachziehen"), ("gruen", "unbekannt"), ("", "unbekannt")])
def test_mit_hindernis_bleibt_es_vor_dem_schild(ci, merge):
    assert _node(f"var s = pr(1, 0.5, '{ci}', '{merge}'); schritt([s], 30); console.log(JSON.stringify(s.fort));") < 0.88


def test_nur_eins_im_hangar_und_jeder_mit_eigenem_platz():
    erst, waehrend, danach = _node("""plaetze = { 7: 1, 3: 2 };
      var alle = [pr(3, 0.6, "gruen"), pr(7, 0.4, "gruen"), pr(5, 0.5, "laeuft"), pr(9, 0.5, "rot")];
      schritt(alle, 40); var erst = alle.map(s => s.fort); alle[1].zustand = "gelandet"; schritt(alle, 5); var waehrend = alle[0].fort;
      kranFertig.s7 = true; schritt(alle.filter(s => s.name !== "s7"), 30); console.log(JSON.stringify([erst, waehrend, alle[0].fort]));""")
    assert erst[1] == pytest.approx(0.98, abs=0.002)              # Platz 1 der Landereihe zuerst
    draussen = sorted([erst[0], erst[2], erst[3]])
    assert draussen[-1] < 0.88 and all(b - a > 0.03 for a, b in zip(draussen, draussen[1:]))
    assert waehrend < 0.88 and danach == pytest.approx(0.98, abs=0.002)      # der Nächste erst, wenn der Platz frei ist


def test_rechts_landet_immer_nur_eins():
    beide, danach = _node("""var a = pr(1, 0.95, "gruen"), b = pr(2, 0.6, "gruen"); a.zustand = b.zustand = "gelandet"; var alle = [b, a];
      schritt(alle, 12); var beide = [a.fort, b.fort]; kranFertig.s1 = true; schritt([b], 12); console.log(JSON.stringify([beide, b.fort]));""")
    assert beide == [1, pytest.approx(0.86)] and danach == 1


def test_im_limit_und_ohne_bewegung():
    assert _node("var s = pr(1, 0.5, 'gruen'); s.limit = true; schritt([s], 30); console.log(JSON.stringify(s.fort));") == pytest.approx(0.98, abs=0.002)
    assert _node("ruhe = true; var s = pr(1, 0.5, 'gruen'); schritt([s], 0.1); console.log(JSON.stringify(s.fort));") == pytest.approx(0.98)


def test_plakette_sagt_was_der_flug_bedeutet():
    js = leitwarte_ui.render_js()
    for text in ("Darf ich landen? · Prüfung läuft", "wird noch einmal geprüft", "Im Hangar · setzt nach dem Merge auf"):
        assert text in js, text


def test_schild_und_bild_sagen_dasselbe():
    """#466: „Im Hangar“ steht erst da, wenn das Shuttle drinnen ist; „Branch aktualisieren“ wartet draußen."""
    js = leitwarte_ui.render_js()
    stand = js[js.index("  function plakettenStand("):js.index("  function plakettenAuswahl(")]
    stand += js[js.index("  function mergePhase("):js.index("  // Landewarteschlange (#121)")]
    texte = _node("""function letzterChatBeleg() { return null; } function arbeitsLage() { return { text: "" }; }
      """ + stand + """
      function text(fort, ci, merge) { return plakettenStand(Object.assign(pr(1, fort, ci, merge), { ci: ci }), false).github; }
      console.log(JSON.stringify([text(0.86, "gruen", "nachziehen"), text(0.9, "gruen"), text(0.98, "gruen"), text(0.98, "gruen", "nachziehen"), text(0.98, "laeuft")]));""")
    assert texte == ["Darf ich landen? · Branch aktualisieren", "Fliegt in den Hangar", "Im Hangar · Wartet auf Merge",
                     "Im Hangar · main ist weiter, neue Prüfung nötig", "Im Hangar · wird noch einmal geprüft"]
