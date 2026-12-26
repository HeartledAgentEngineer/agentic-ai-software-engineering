"""#369: Alles Angefangene fliegt und steht genau einmal da. „Belegt“ und „unbekannt“ gibt es nicht mehr."""
from __future__ import annotations

import json
import shutil
import subprocess

import pytest

from orbitdesk import leitwarte_daten as ld, leitwarte_ui

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node fehlt")

BOARD = """
var NAME = { codex: "Codex", claude: "Claude Code" }, shuttles = [], bekannt = new Set(), ersterBau = true, startFrei = 0;
function harnessSchluessel(m) { m = String(m || "").toLowerCase(); return m.indexOf("codex") >= 0 ? "codex" : m ? "claude" : ""; }
function sichtbar() { return true; } function hash() { return 0.5; } function startRuhe() { return true; }
function hangarZeigen() {} function orbitNeu() { return {}; } function landePlatz() { return null; } function tickerZeigen() {}
var document = { hidden: false }, FELD_AUS = 0.15, FELD_EIN = 0.88;
var localStorage = { getItem: function () { return "[]"; }, setItem: function () {} };
function w(name, projekt, branch, mehr) { return Object.assign({ name: name, projekt: projekt, branch: branch }, mehr || {}); }
var leer = { ungesichert: 0, ungepusht: 0, eigene: 0 };
var board = { stand_alter_s: 2, gelandet: [], kontingente: [{ harness: "codex", zustand: "LIMIT" }],
  worktrees: [
    w("wt-a", "alpha", "feat/alpha-neu-11", leer), w("wt-b", "beta", "feat/beta-bild-gross", { ungesichert: 3, ungepusht: 0, eigene: 0 }),
    w("wt-c", "gamma", "fix/gamma-alt", leer), w("wt-d", "delta", "detached"), w("wt-e", "eps", "main"),
    w("wt-f", "zeta", "fix/zeta-zeit-14", { ungesichert: 1, ungepusht: 2, eigene: 2, git_zeit: "2026-03-15T12:23:41" })],
  prs: [{ nummer: 20, branch: "claude/eta-13", projekt: "eta", titel: "Eta v0.2.1: Cloud", ci: "gruen", merge: "bereit", aktualisiert: new Date().toISOString() }],
  issues: [11, 12, 13, 14].map(function (n) { return { nummer: n, titel: "Alpha v0.1.2: Thema " + n }; }),
  belegungen: { alpha: { status: "aktiv", thema: "alpha", worktree: "wt-a", branch: "feat/alpha-neu-11", harness: "claude", art: "schreiben", text: "schreibt Code" },
    zeta: { status: "unbekannt", worktree: "wt-f", branch: "fix/zeta-zeit-14", zuletzt: { harness: "Codex", zeit: "2026-03-15T12:23:41" } } } };
"""


def _node(code: str):
    js = leitwarte_ui.render_js()

    def teil(a: str, b: str) -> str:
        return js[js.index(a):js.index(b, js.index(a))]
    quelle = [teil("  var TAETIG_ICON", "  function issueProjekt("), teil("  var CI_TEXT", "  // Landewarteschlange"),
              teil("  function angefangen(", "  var CI_TEXT"), teil("  function prVon(", "  function hangarZeigen("),
              teil("  function shuttlesBauen(", "  // --- Orbit-Physik")]
    lauf = subprocess.run(["node", "-"], input="\n".join([BOARD, *quelle, code]), capture_output=True, text=True,
                          encoding="utf-8", timeout=60)
    assert lauf.returncode == 0, lauf.stderr[-1500:]
    return json.loads(lauf.stdout.strip().splitlines()[-1])


def test_alles_angefangene_fliegt_und_leere_ordner_nicht():
    fliegt = _node("shuttlesBauen(); console.log(JSON.stringify(shuttles.map(s => s.name).sort()));")
    # wt-b hat kein Issue, aber geänderte Dateien. wt-c ist leer und ohne Issue, wt-d und wt-e haben keinen eigenen Zweig.
    assert fliegt == ["pr-20", "wt-a", "wt-b", "wt-f"]


def test_jede_aufgabe_steht_genau_einmal_da():
    erg = _node("""var b = begonneneIssues(board);
      console.log(JSON.stringify({ links: board.issues.filter(i => !b[i.nummer]).map(i => i.nummer),
        arbeit: board.worktrees.filter(e => inArbeit(e) && !prVon(e)).map(e => e.name), prs: board.prs.map(p => p.nummer) }));""")
    assert erg == {"links": [12], "arbeit": ["wt-a", "wt-b", "wt-f"], "prs": [20]}


def test_abgebrochene_arbeit_kommt_zurueck_in_die_warteliste():
    assert _node("""board.worktrees[0].branch = "detached"; console.log(JSON.stringify(!begonneneIssues(board)[11]));""") is True


def test_gemergte_arbeit_ist_nicht_mehr_in_arbeit():
    assert _node("""board.gelandet = [{ branch: "feat/alpha-neu-11" }]; console.log(JSON.stringify(inArbeit(board.worktrees[0])));""") is False


def test_lage_sagt_arbeitet_oder_treibt():
    erg = _node("""console.log(JSON.stringify(["wt-a", "wt-b", "wt-f"].map(function (n) {
      var e = board.worktrees.find(x => x.name === n); return [arbeitsLage(e).wort, arbeitsLage(e).text, wasFehlt(e), arbeitName(e)]; })));""")
    assert erg[0][0] == "ARBEITET" and "chreibt Code" in erg[0][1]
    assert erg[0][2:] == ["noch nichts geändert", "alpha · #11 Thema 11"]
    assert erg[1] == ["TREIBT", "treibt · niemand arbeitet daran", "3 Dateien geändert", "beta · bild gross"]
    assert erg[2][:2] == ["TREIBT", "treibt · Codex ist im Limit"]
    assert erg[2][2].startswith("1 Datei geändert · 2 Commits, nur auf dem PC (Stand 15.")


def test_veralteter_stand_behauptet_kein_treiben():
    lage = _node("board.stand_alter_s = 90; console.log(JSON.stringify(arbeitsLage(board.worktrees[1])));")
    assert lage["wort"] == "STAND ALT" and "treibt" not in lage["text"]


def test_mehrere_chats_heisst_nicht_niemand():
    lage = _node("board.belegungen.alpha.status = 'mehrdeutig'; console.log(JSON.stringify(arbeitsLage(board.worktrees[0])));")
    assert lage["wort"] == "PRÜFT" and "mehrere Chats" in lage["text"]


def test_oberflaeche_kennt_belegt_und_git_stand_nicht_mehr():
    alles = leitwarte_ui.render_js() + leitwarte_ui.render_html()
    for alt in ('"BELEGT"', "Git-Stand unbekannt", "Letzter Chat unbekannt", "Kein Chat zugeordnet", "Orbit-Listen (0)", "Projekt belegt"):
        assert alt not in alles, alt


def test_zeitueberschreitung_zeigt_den_letzten_stand(tmp_path, monkeypatch):
    antworten = {"status": b"?? neu\0", "rev-list": b"2\n", "branch": b"fix/x-1\n", "log": b""}

    def lauf(args, **kw):
        return subprocess.CompletedProcess(args, 0, stdout=antworten[args[2]])
    monkeypatch.setattr(ld.subprocess, "run", lauf)
    assert ld.arbeitsstand(tmp_path, "fix/x-1") == {"ungesichert": 1, "ungepusht": 2, "eigene": 2, "geaendert": "", "commits": []}

    def haengt(args, **kw):
        raise subprocess.TimeoutExpired(args, kw["timeout"])
    monkeypatch.setattr(ld.subprocess, "run", haengt)
    alt = ld.arbeitsstand(tmp_path, "fix/x-1")
    assert alt["ungesichert"] == 1 and alt["git_zeit"]
    assert ld.arbeitsstand(tmp_path / "nie-gemessen", "fix/x-1") == {}


def test_plaketten_verdecken_sich_nicht():
    js = leitwarte_ui.render_js()
    fn = js[js.index("  function plakettenPlatz("):js.index("  function funkspruchPlakette(")]
    erg = subprocess.run(["node", "-e", fn + """
      var liste = [{ x: 12, y: 8, w: 358, h: 110 }];      // Kontingent-Karte; fünf Shuttles dicht nebeneinander
      [495, 540, 520, 500, 560].forEach(function (x) { var p = plakettenPlatz(x - 80, 50, 160, 160, 58, 1280, 8, liste);
        liste.push({ x: p.x, y: p.y, w: 160, h: 58 }); });
      console.log(JSON.stringify(liste));"""], capture_output=True, encoding="utf-8", check=True, timeout=30).stdout
    plaetze = json.loads(erg)
    for i, a in enumerate(plaetze):
        assert a["x"] >= 8 and a["y"] >= 8 and a["x"] + a["w"] <= 1272
        for b in plaetze[:i]:
            assert a["x"] + a["w"] < b["x"] or b["x"] + b["w"] < a["x"] or a["y"] + a["h"] < b["y"] or b["y"] + b["h"] < a["y"]
