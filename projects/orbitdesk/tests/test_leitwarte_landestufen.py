"""#431: Pull Request fragt an, bestandene Prüfung öffnet das Schild, erst der Merge setzt auf."""
from __future__ import annotations

import json
import shutil
import subprocess

import pytest

from orbitdesk import leitwarte_ui

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node fehlt")


def _simulation(code: str):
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
    return kopf + teil + code


def _node(code: str):
    lauf = subprocess.run(["node", "-"], input=_simulation(code), capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert lauf.returncode == 0, lauf.stderr[-1500:]
    return json.loads(lauf.stdout.strip().splitlines()[-1])


def test_wartet_vor_dem_schild_und_bleibt_danach_im_hangar():
    """#603: läuft -> bereit -> läuft erneut -> rot -> bereit -> gemergt. Einmal drin, bleibt es drin."""
    erg = _node("""var s = pr(1, 0.5, "laeuft"), stufen = [];
      function lauf(sek) { schritt([s], sek); stufen.push([Number(s.fort.toFixed(3)), imHangar(s), !!s.rueckkehr]); }
      lauf(20);                                            // 0: läuft -> wartet vor dem Schild (0.86)
      pruefung(s, "gruen"); lauf(20);                      // 1: bereit -> fliegt in den Hangar (0.98)
      pruefung(s, "laeuft"); s.pr.merge = "nachziehen";    // erneuter Prüflauf: kein Rückflug
      rampeRegeln([s], 50000); var sofortDrin = imHangar(s), sofortRueck = !!s.rueckkehr;
      lauf(15);                                            // 2: schwebt weiter
      pruefung(s, "rot"); s.pr.merge = "bereit"; lauf(10); // 3: rot -> bleibt ebenfalls
      pruefung(s, "gruen"); lauf(20);                      // 4: erneut bereit
      s.zustand = "gelandet"; lauf(10);                    // 5: nach bestätigtem Merge aufgesetzt (1.0)
      console.log(JSON.stringify([stufen, sofortDrin, sofortRueck]));""")
    stufen, sofort_drin, sofort_rueck = erg
    assert stufen[0][0] == pytest.approx(0.86, abs=0.002) and stufen[0][1] is False
    assert stufen[1][0] == pytest.approx(0.98, abs=0.002) and stufen[1][1] is True
    assert sofort_drin is True and sofort_rueck is False
    assert stufen[2][0] == pytest.approx(0.98, abs=0.002) and stufen[2][1] is True
    assert stufen[3][0] == pytest.approx(0.98, abs=0.002) and stufen[3][1] is True
    assert stufen[4][0] == pytest.approx(0.98, abs=0.002) and stufen[4][1] is True
    assert stufen[5][0] == pytest.approx(1.0, abs=0.002)


def test_veraltet_neuer_commit_neuladen_und_zweites_projekt():
    """#558: Veraltete Messung, neuer Commit und Neuladen geben keine neue Einflugerlaubnis. #603: Wer drin ist, macht seitlich Platz."""
    erg = _node("""plaetze = { 1: 1, 2: 2 };
      var a = pr(1, 0.8, "gruen"), b = pr(2, 0.7, "gruen");
      a.pr.pr_commit = "aaaa111"; b.pr.pr_commit = "bbbb222";
      schritt([a, b], 16);  // vor dem regulären Wechsel auf den seitlichen Warteplatz nach 20 s
      var erst = [a.fort, imHangar(a), b.fort, imHangar(b)];
      // Neuer Commit auf PR #1 mit laufender Prüfung -> #1 gleitet auf den Warteplatz, #2 rückt nach
      a.pr.pr_commit = "cccc333"; pruefung(a, "laeuft");
      schritt([a, b], 16);
      var nachCommit = [a.fort, imHangar(a), b.fort, imHangar(b)];
      // Veraltete Messung -> niemand fliegt zurück
      b.veraltet = true;
      schritt([a, b], 20);
      var nachAlt = [imHangar(b), b.fort];
      // Neuladen mit laufender Prüfung startet draußen
      var neu = pr(3, 0.86, "laeuft");
      rampeRegeln([neu], 90000);
      console.log(JSON.stringify([erst, nachCommit, nachAlt, [neu.ziel, imHangar(neu)]]));""")
    erst, nach_commit, nach_alt, neu = erg
    assert erst[0] == pytest.approx(0.98, abs=0.002) and erst[1] is True and erst[2] < 0.88 and erst[3] is False
    assert nach_commit[0] == pytest.approx(0.98, abs=0.002) and nach_commit[1] is True and nach_commit[2] == pytest.approx(0.98, abs=0.002) and nach_commit[3] is True
    assert nach_alt[0] is True and nach_alt[1] == pytest.approx(0.98, abs=0.002)
    assert neu[0] == pytest.approx(0.86, abs=0.002) and neu[1] is False


@pytest.mark.parametrize("ci,merge", [("rot", "bereit"), ("gruen", "konflikt"), ("gruen", "entwurf"), ("gruen", "blockiert"), ("gruen", "nachziehen"), ("gruen", "unbekannt"), ("", "unbekannt")])
def test_mit_hindernis_bleibt_es_vor_dem_schild(ci, merge):
    assert _node(f"var s = pr(1, 0.5, '{ci}', '{merge}'); schritt([s], 30); console.log(JSON.stringify(s.fort));") < 0.88


def test_nur_eins_ueber_dem_landeplatz_und_jeder_mit_eigenem_platz():
    erst, waehrend, danach = _node("""plaetze = { 7: 1, 3: 2 };
      var alle = [pr(3, 0.6, "gruen"), pr(7, 0.4, "gruen"), pr(5, 0.5, "laeuft"), pr(9, 0.5, "rot")];
      schritt(alle, 28); var erst = alle.map(s => s.fort); alle[1].zustand = "gelandet"; schritt(alle, 5); var waehrend = alle[0].fort;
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
    for text in ("Darf ich landen? · Prüfung läuft", "Freigabe zurückgenommen · ", "Im Hangar · setzt nach dem Merge auf"):
        assert text in js, text


def test_schild_und_bild_sagen_dasselbe():
    """#466, #558: #603: Text und Bild zeigen denselben Ort; im Hangar nennt der Text, was gerade fehlt."""
    js = leitwarte_ui.render_js()
    stand = js[js.index("  function plakettenStand("):js.index("  function plakettenAuswahl(")]
    stand += js[js.index("  function mergePhase("):js.index("  // Landewarteschlange (#121)")]
    texte = _node("""function letzterChatBeleg() { return null; } function arbeitsLage() { return { text: "" }; }
      """ + stand + """
      function text(fort, ci, merge, extra) {
        var s = Object.assign(pr(1, fort, ci, merge), { ci: ci }, extra || {});
        rampeRegeln([s], 1000);
        return plakettenStand(s, false).github;
      }
      console.log(JSON.stringify([text(0.86, "gruen", "nachziehen"), text(0.9, "gruen"), text(0.98, "gruen"), text(0.98, "gruen", "nachziehen"), text(0.98, "laeuft"), text(0.86, "gruen", "bereit", { veraltet: true })]));""")
    assert texte == ["Darf ich landen? · Branch aktualisieren", "Fliegt in den Hangar", "Im Hangar · Wartet auf Merge",
                     "Im Hangar · main ist weiter, neue Prüfung nötig",
                     "Im Hangar · Prüfung läuft erneut",
                     "Vor dem Schild · Stand veraltet"]


def test_im_anflug_zaehlt_nur_ein_belegter_grund():
    """#603: Fehlende Daten drehen kein Shuttle um, ein echter Grund schon."""
    fall = """
      var board = { github_abruf: new Date().toISOString() }, s = pr(1, 0.8, "gruen"); s.pr.pr_commit = "aaa1111";
      rampeRegeln([s], 0); var start = [s.ziel, s.freigabeCommit]; %s rampeRegeln([s], 100);
      console.log(JSON.stringify([start, s.ziel, !!s.rueckkehr]));"""
    for harmlos in ('board.github_abruf = new Date(Date.now() - 200000).toISOString();', 'board.fehler = ["prs: TimeoutExpired"];',
                    'board.stand_alter_s = 400;', 's.pr.merge = "unbekannt";'):
        assert _node(fall % harmlos) == [[0.98, "aaa1111"], 0.98, False], harmlos
    for echt in ('pruefung(s, "rot");', 's.pr.merge = "konflikt";', 's.pr.pr_commit = "bbb2222";', 's.pr.landung = { frei: false };'):
        start, ziel, zurueck = _node(fall % echt)
        assert start == [0.98, "aaa1111"] and ziel < 0.88 and zurueck is True, echt


def test_im_hangar_fuehrt_nichts_wieder_hinaus():
    werte = _node("""
      var board = { github_abruf: new Date().toISOString() }, s = pr(1, 0.5, "gruen"), aus = []; s.pr.pr_commit = "aaa1111";
      schritt([s], 20);
      function pruefe() { schritt([s], 8); aus.push([imHangar(s), !!s.rueckkehr, s.fort > 0.97]); }
      s.pr.landung = { frei: false }; pruefe(); s.pr.landung = { frei: true };
      s.pr.merge = "konflikt"; pruefe(); s.pr.merge = "unbekannt"; pruefe(); s.pr.merge = "bereit";
      board.github_abruf = new Date(Date.now() - 200000).toISOString(); pruefe(); board.github_abruf = new Date().toISOString();
      pruefung(s, "rot"); pruefe(); pruefung(s, "gruen"); pruefe();
      console.log(JSON.stringify([aus, s.freigabeGrund, pruefungBestanden(s)]));""")
    assert werte == [[[True, False, True]] * 6, "", True]


@pytest.mark.nur_github      # #605: Chrome-Probe, läuft nicht im Kurztest vor dem Commit
def test_browser_erneute_pruefung_im_hangar_mit_zweitem_shuttle(tmp_path):
    """Echte JS-Kurve im isolierten Browser. Keine laufende Leitwarte, keine echten Aufträge."""
    import os
    from pathlib import Path

    chrome = shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chrome")
    if not chrome:
        kandidat = Path(os.environ.get("ProgramFiles", "")) / "Google/Chrome/Application/chrome.exe"
        if not kandidat.is_file():
            pytest.skip("Kein Chromium-Browser installiert")
        chrome = str(kandidat)
    js = leitwarte_ui.render_js()
    kurve = js[js.index("  var KEHRE_RADIUS"):js.index("  function orbitZielSetzen(")]
    tiefe = next(zeile for zeile in js.splitlines() if "TIEFE_VOLL =" in zeile)
    code = _simulation(tiefe + "\n" + kurve + """
      function weich(t) { return t * t * (3 - 2 * t); }
      function orbitSchritt(s, dt) { if (s.orbit.kehre) kehreSchritt(s, dt); }
      var a = pr(1, .6, "laeuft"), b = pr(2, .4, "laeuft"), alle = [a,b], r = [];
      function phase(ci) { pruefung(a,ci); schritt(alle,10); r.push(imHangar(a)); }
      phase("laeuft"); phase("gruen");
      pruefung(a,"laeuft"); pruefung(b,"gruen"); rampeRegeln(alle,11000);
      r.push(!a.orbit.kehre && imHangar(a)); phase("laeuft");
      r.push(a.fort>.97 && imHangar(b));
      phase("rot"); pruefung(b,"rot"); phase("gruen");
      a.zustand="gelandet"; schritt(alle,15); r.push(a.fort===1);
      document.title=JSON.stringify(r);
    """)
    seite = tmp_path / "landung.html"
    seite.write_text("<meta charset=utf-8><title>Test</title><script>window.onerror=m=>document.title=m;</script>"
                      "<script>" + code + "</script>", encoding="utf-8")
    lauf = subprocess.run([chrome, "--headless=new", "--disable-background-networking", "--no-first-run",
                           "--user-data-dir=" + str(tmp_path / "profil"), "--dump-dom", seite.as_uri()],
                          capture_output=True, timeout=40, check=True)
    assert b"<title>[false,true,true,true,true,true,true,true]</title>" in lauf.stdout, lauf.stdout[:200]


def test_neuer_commit_wartet_auf_neuen_abruf_auch_ohne_zweiten_pr():
    ergebnis = _node("""
      var board = { github_abruf: new Date(Date.now() - 15000).toISOString() };
      var s = pr(1, .6, "gruen"); s.pr.pr_commit = "aaa1111";
      schritt([s], 12); var vorher = imHangar(s);
      s.pr.pr_commit = "bbb2222";
      rampeRegeln([s], 12500);
      var grund = s.freigabeGrund;
      schritt([s], 15); var gilt = pruefungBestanden(s), drin = imHangar(s);
      board.github_abruf = new Date().toISOString();
      schritt([s], 15);
      console.log(JSON.stringify([vorher, grund, gilt, drin, pruefungBestanden(s)]));
    """)
    assert ergebnis == [True, "neuer Commit, wird neu geprüft", False, True, True]
