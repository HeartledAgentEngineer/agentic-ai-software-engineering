"""Landungen gingen verloren: Der Arbeitsplatz ist nach dem Merge sofort frei, GitHub meldet den Merge erst später."""
import shutil
import subprocess

import pytest

from orbitdesk import leitwarte_ui

AUFBAU = """
const assert = require("node:assert/strict");
let sichtbar = () => true; const hash = () => 0.5, startRuhe = () => false, ticker = [];
const hangarZeigen = () => {}, orbitNeu = () => ({}), landePlatz = () => null, tickerZeigen = t => ticker.push(t);
const taetigkeitVon = () => null, harnessSchluessel = x => x, FELD_AUS = 0.15, FELD_EIN = 0.88;
const angefangen = w => /-1$/.test(w.branch);
var speicher = {}, localStorage = { getItem: k => k in speicher ? speicher[k] : null, setItem: (k, v) => { speicher[k] = String(v); } };
var document = { hidden: false }, uhr = 1000, performance = { now: () => uhr };
let board, shuttles = [], bekannt = new Set(), ersterBau = true, startFrei = 0;
const START_DAUER = 2800, ANDOCK_DAUER = 1800, KLAPPE_DAUER = 0;
const A = "feat/x-1", pr = (n, branch, min = 5) => ({ nummer: n, branch, projekt: "x", titel: "T" + n, gemergt: new Date(Date.now() - min * 60000).toISOString() });
function laden(branch, gelandet = [], prs = []) {
  board = { worktrees: [{ name: "wt-x", projekt: "x", branch }], gelandet, prs };
  shuttlesBauen();
}
function neuGeladen() { shuttles = []; bekannt = new Set(); ersterBau = true; kranFertig = {}; landungenGesehen = null; }
function landen(s) {
  zustandWeiter(s, uhr); assert.equal(s.state, "APPROACH_RIGHT"); s.fort = 1;
  zustandWeiter(s, uhr); uhr += 6100; zustandWeiter(s, uhr); assert.equal(s.state, "CRANE_EXIT"); uhr += 2700; rampeRegeln(shuttles, uhr);
}
laden("detached", [pr(1, "feat/alt-9")]);          // erster Start ueberhaupt: Altbestand gilt als gezeigt
assert.equal(shuttles.length, 0);
"""


def _lauf(code):
    node = shutil.which("node")
    if not node:
        pytest.skip("node fehlt")
    js = leitwarte_ui.render_js()

    def funktion(name):
        start = js.index("  function " + name + "(")
        return js[start:js.index("\n  }", start) + 4]
    quelle = js[js.index("  function prVon("):js.index("  function issueVon(")] + funktion("gitStand") + funktion("shuttlesBauen")
    quelle += "".join(funktion(n) for n in ("externBelegt", "fluegeWaehlen", "externeFluege")) + "const EXTERN_FRISCH = 1, projektKey = x => x;"
    r = subprocess.run([node, "-"], input=quelle + AUFBAU + code, capture_output=True, encoding="utf-8", timeout=20)
    assert r.returncode == 0, r.stderr[-1500:]


def test_shuttle_wartet_bis_github_die_landung_meldet():
    _lauf("""
laden(A, [], [{ nummer: 2, branch: A, ci: "gruen" }]);
assert.equal(shuttles.length, 1); shuttles[0].fort = 0.86;
laden("detached");                                  // aufgeraeumt, Merge noch unbekannt
assert.equal(shuttles.length, 1, "Shuttle darf nicht verschwinden");
laden("detached", [pr(2, A)]);
assert.equal(shuttles.length, 1); assert.equal(shuttles[0].zustand, "gelandet"); assert.equal(shuttles[0].fort, 0.86);
landen(shuttles[0]);
laden("detached", [pr(2, A)]); assert.equal(shuttles.length, 0, "keine zweite Landung");
neuGeladen(); laden("detached", [pr(2, A)]); assert.equal(shuttles.length, 0, "auch nicht nach dem Neuladen");
""")


def test_abgebrochene_arbeit_verschwindet_nach_der_wartezeit():
    _lauf("""
laden(A); assert.equal(shuttles.length, 1);
laden("detached"); assert.equal(shuttles.length, 1);
uhr += 181000; laden("detached"); assert.equal(shuttles.length, 0);
""")


def test_neue_arbeit_und_wartendes_shuttle_haben_eigene_kennung():
    _lauf("""
laden(A, [], [{ nummer: 2, branch: A, ci: "gruen" }]);
laden("feat/neu-1");
assert.equal(shuttles.length, 2); assert.notEqual(shuttles[0].kennung, shuttles[1].kennung);
assert.equal(shuttles.find(s => s.branch === "feat/neu-1").kennung, "wwt-x");
""")


def test_verpasste_landungen_werden_nacheinander_nachgeholt():
    _lauf("""
const offen = [pr(5, "feat/x-5", 3), pr(4, "feat/x-4", 20), pr(3, "feat/x-3", 60 * 13)];
neuGeladen(); laden("detached", offen);
assert.equal(shuttles.length, 1); assert.equal(shuttles[0].pr.nummer, 4, "aelteste zuerst, nichts von gestern");
assert.ok(shuttles[0].fort < 0.5, "sichtbarer Anflug"); assert.ok(ticker[0].includes("#4"));
document.hidden = true; landen(shuttles[0]);        // Fenster verdeckt: gilt nicht als gezeigt
neuGeladen(); document.hidden = false; laden("detached", offen);
assert.equal(shuttles[0].pr.nummer, 4);
laden("detached", offen); assert.equal(shuttles.length, 1, "immer nur eine"); assert.equal(ticker.length, 2);
landen(shuttles[0]); laden("detached", offen);
assert.equal(shuttles.length, 1); assert.equal(shuttles[0].pr.nummer, 5);
""")


def test_landung_laesst_sich_erneut_ansehen():
    _lauf("""
laden("detached", [pr(1, "feat/alt-9", 60 * 30)]); assert.equal(shuttles.length, 0);
landungZeigen(1);
assert.equal(shuttles.length, 1); assert.ok(shuttles[0].fort < 0.5);
landen(shuttles[0]); laden("detached", board.gelandet); assert.equal(shuttles.length, 0);
""")
    js = leitwarte_ui.render_js()
    assert "Landung ansehen" in js and "landung: p.nummer" in js


def test_ohne_speicher_laeuft_die_leitwarte_weiter():
    _lauf("""
localStorage = { getItem() { throw Error("gesperrt"); }, setItem() { throw Error("gesperrt"); } };
neuGeladen(); laden("detached", [pr(7, "feat/x-7")]); laden("detached", [pr(7, "feat/x-7"), pr(8, "feat/x-8")]);
assert.equal(shuttles.length, 1); assert.equal(shuttles[0].pr.nummer, 8);
""")


def test_wartendes_shuttle_bleibt_am_platz_und_die_landung_wird_angesagt():
    _lauf("""
laden(A, [], [{ nummer: 2, branch: A, ci: "gruen" }]); const platz = shuttles[0].ziel;
laden("detached"); assert.equal(shuttles[0].ziel, platz, "treibt nicht zurueck"); assert.equal(ticker.length, 0);
laden("detached", [pr(2, A)]); assert.deepEqual(ticker, ["Landung: #2 T2"]);
laden("detached", [pr(2, A)]); assert.equal(ticker.length, 1);
""")
    assert 's.vermisst ? "Arbeitsplatz frei · Merge wird geprüft" :' in leitwarte_ui.render_js()


@pytest.mark.parametrize("bilder", [60, 10, 2])
def test_landung_dauert_auch_bei_wenigen_bildern_gleich_lang(bilder):
    js = leitwarte_ui.render_js()
    zeit = next(z for z in js.splitlines() if "var echtS = " in z)
    weg = next(z for z in js.splitlines() if "sh.fort = startRuhe() ? 1" in z)
    node = shutil.which("node")
    if not node:
        pytest.skip("node fehlt")
    code = f"""
const FELD_EIN = 0.88, startRuhe = () => false; let letztes = 1000, jetzt = 1000; const sh = {{ fort: 0.3 }}, bis = 1;
while (sh.fort < 1) {{ jetzt += 1000 / {bilder};
{zeit}
letztes = jetzt;
{weg}
}}
console.log((jetzt - 1000) / 1000);"""
    r = subprocess.run([node, "-"], input=code, capture_output=True, encoding="utf-8", timeout=20)
    assert r.returncode == 0, r.stderr[-800:]
    assert 7.5 < float(r.stdout) < 9.5


def test_ausgeblendetes_projekt_blockiert_keine_andere_landung():
    _lauf("""
neuGeladen(); const fremd = Object.assign(pr(4, "feat/y-4", 20), { projekt: "y" });
sichtbar = p => p !== "y"; laden("detached", [pr(5, "feat/x-5"), fremd]);
assert.equal(shuttles.length, 1); assert.equal(shuttles[0].pr.nummer, 5); assert.deepEqual(ticker, ["Landung: #5 T5"]);
board.worktrees.push({ name: "wt-y", projekt: "y", branch: "feat/y-4" }); shuttles = []; shuttlesBauen();
assert.equal(shuttles.length, 1, "ausgeblendeter Arbeitsplatz blockiert nicht");
""")


def test_zweig_mit_mehreren_pull_requests_merkt_den_richtigen():
    _lauf("""
neuGeladen(); const beide = [pr(6, "feat/x-6", 3), pr(5, "feat/x-6", 9)];
laden("detached", beide); assert.equal(shuttles[0].pr.nummer, 5); landen(shuttles[0]);
laden("detached", beide); assert.equal(shuttles[0].pr.nummer, 6); landen(shuttles[0]);
laden("detached", beide); assert.equal(shuttles.length, 0); assert.equal(ticker.length, 2);
neuGeladen(); laden("detached", [pr(8, "feat/x-8")], [{ nummer: 9, branch: "feat/x-8", ci: "gruen" }]);
assert.equal(shuttles[0].pr.nummer, 8, "schon ein neuer PR offen: trotzdem landet der gemergte");
landen(shuttles[0]); laden("detached", board.gelandet, board.prs); assert.equal(shuttles.length, 0, "und nur einmal");
""")


def test_nach_dem_neuladen_fliegt_auch_ein_belegter_arbeitsplatz_sichtbar_an():
    _lauf("""
neuGeladen(); laden(A, [pr(2, A)]);
assert.equal(shuttles.length, 1); assert.ok(shuttles[0].fort < 0.5); landen(shuttles[0]);
laden(A, [pr(2, A)]); assert.equal(shuttles.length, 0);
neuGeladen(); laden(A, [pr(2, A)]); assert.equal(shuttles[0].fort, 1, "kein zweiter Anflug"); assert.equal(ticker.length, 1);
""")


def test_verdecktes_fenster_holt_die_landung_ohne_neuladen_nach_und_leeres_board_stoert_nicht():
    _lauf("""
neuGeladen(); laden("detached", [pr(5, "feat/x-5")]); document.hidden = true; landen(shuttles[0]);
document.hidden = false; laden("detached", [pr(5, "feat/x-5")]);
assert.equal(shuttles.length, 1, "wird wiederholt"); assert.ok(shuttles[0].fort < 0.5);
landen(shuttles[0]); laden("detached", board.gelandet); assert.equal(shuttles.length, 0);
laden(A); board = null; shuttlesBauen(); assert.equal(shuttles.length, 1);
""")
