"""Tests: Shuttle-Zustandsmaschine und FIFO-Rampe (#168)."""


def _js():
    from orbitdesk import leitwarte_ui
    return leitwarte_ui.render_js()


def test_zustaende_und_zeiten_sind_definiert():
    js = _js()
    for teil in ("function zustandWeiter", "var KRAN_MS = 6000", "KRAN_DAUER = 2600",
                 "LOADING_LEFT", "IN_ORBIT", "APPROACH_RIGHT", "UNLOADING_RIGHT", "CRANE_EXIT",
                 "var ZUSTAND_TEXT"):
        assert teil in js, teil


def test_uebergaenge_nur_vorwaerts():
    js = _js()
    # Gelandet wird zu UNLOADING/CRANE und nie zurueck in den Orbit.
    assert 'if (s.state !== "UNLOADING_RIGHT" && s.state !== "CRANE_EXIT")' in js
    assert "jetzt - s.stateSeit >= KRAN_MS" in js


def test_fifo_rampe_haelt_weitere_shuttles_zurueck():
    js = _js()
    assert "function rampeRegeln" in js
    assert "if (sh === dran || schwebt(sh)) { sh.ziel = IM_HANGAR; }" in js      # #431: nur eins im Hangar
    assert 'alle.forEach(function (sh) { if (sh.kennung !== "probe") { zustandWeiter(sh, jetzt); } });' in js


def test_kran_raeumt_nach_der_landung_ab():
    js = _js()
    assert "kranFertig[flugKennung(sh)] = true" in js
    assert "delete kranFertig[k]" in js
    assert 'if (s.state === "CRANE_EXIT")' in js


def test_detailkarte_zeigt_den_zustand():
    js = _js()
    assert 'ZUSTAND_TEXT[treffer.state] || "-")' in js


def test_merge_landet_auch_wenn_der_worktree_schon_entfernt_wurde():
    js = _js()
    assert 'zustandVon(alt) === "gelandet"' in js
    assert "fluege.push(alt)" in js
    assert 'github = s.fort < 0.999 ? "Gemergt · im Landeanflug" :' in js
    assert 's.worktreeVorhanden ? "✓ Gelandet · Worktree aufräumen" : "✓ Gelandet"' in js


def test_neuer_flug_im_selben_arbeitsbaum():
    """#299: Browserlogik der echten Leitwarte mit synthetischen Borddaten."""
    import shutil
    import subprocess

    import pytest

    node = shutil.which("node")
    if not node:
        pytest.skip("Für die JavaScript-Zustandsfolge wird Node.js benötigt.")
    js = _js()

    def funktion(name):
        start = js.index("  function " + name + "(")
        return js[start:js.index("\n  }", start) + 4]

    # Gemeinsam mit den echten Zeitkonstanten und der Rampenlogik ausführen.
    code = js[js.index("  function prVon("):js.index("  function issueVon(")]
    code += funktion("gitStand") + funktion("shuttlesBauen") + funktion("imAktivenOrbit")
    code += funktion("externBelegt") + funktion("fluegeWaehlen") + funktion("externeFluege") + "const EXTERN_FRISCH = 1, projektKey = x => x;"
    code += """
const assert = require("node:assert/strict");
const sichtbar = () => true, hash = () => 0.5, startRuhe = () => false;
const hangarZeigen = () => {}, orbitNeu = () => ({}), landePlatz = () => null;
const taetigkeitVon = () => ({harness:"codex"}), harnessSchluessel = x => x;
const angefangen = w => w.branch === "fix/projekt-2", FELD_AUS = 0.15, FELD_EIN = 0.88;
let board, shuttles, bekannt, ersterBau, startFrei;
const START_DAUER = 2800, ANDOCK_DAUER = 1800, KLAPPE_DAUER = 0;
function laden(branch, landung=false, mitPr=true) {
  board = {worktrees:[{name:"wt-x", projekt:"projekt", branch, ungesichert:landung ? 3 : 0, ungepusht:1}],
           gelandet:landung ? [{branch, nummer:3}] : [],
           prs:!landung && mitPr ? [{branch, nummer:4, ci:"gruen"}] : []};
  shuttlesBauen();
}
for (const pause of [null, "detached", "", "main", "waehrend"]) {
  shuttles = []; bekannt = new Set(); kranFertig = {}; ersterBau = true; startFrei = 0;
  laden("feat/projekt-1", true);
  const a = shuttles[0];
  zustandWeiter(a, 0);
  assert.equal(a.state, "UNLOADING_RIGHT");
  if (pause !== "waehrend") {
    zustandWeiter(a, 6100);
    rampeRegeln(shuttles, 8800);
    laden(a.branch, true);
    assert.equal(shuttles.length, 0, "Landung darf sich nicht wiederholen");
    if (pause !== null) {
      laden(pause, false, false);
      assert.equal(shuttles.length, 0);
    }
  }
  laden("fix/projekt-2", false, false);
  assert.equal(shuttles.length, 1, "Neues Issue nach Landung: " + pause);
  const b = shuttles[0];
  assert.equal(a.git, "3 Dateien geändert · 1 Commit, nur auf dem PC");
  assert.equal(b.git, "1 Commit, nur auf dem PC");
  assert.equal(b.fort, 0);
  assert.ok(b.startZeit != null);
  assert.notEqual(b.orbit, a.orbit);
  laden(b.branch, false, false);
  assert.equal(shuttles[0].startZeit, b.startZeit);
  shuttles[0].startZeit = null;
  shuttles[0].fort = 0.86;
  laden(b.branch);
  const c = shuttles[0];
  assert.equal(shuttles.length, 1);
  assert.equal(c.startZeit, null);
  assert.equal(c.orbit, b.orbit);
  assert.equal(c.harness, "codex");
  assert.equal(zustandWeiter(c, 9000), "APPROACH_RIGHT");
  assert.ok(imAktivenOrbit(c));
}
"""
    result = subprocess.run([node, "-"], input=code, capture_output=True,
                            encoding="utf-8", timeout=10)
    assert result.returncode == 0, result.stderr
