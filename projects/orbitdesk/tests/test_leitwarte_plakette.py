"""#343: Plakette trennt Chat (aktiv / zuletzt / keiner) und GitHub-Phase – auch ohne Farbe eindeutig."""
from __future__ import annotations

import json
import shutil
import subprocess

import pytest

from orbitdesk import leitwarte_ui

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node fehlt")


def _lauf(code: str):
    js = leitwarte_ui.render_js()
    teile = [
        'var NAME = { codex: "Codex", claude: "Claude Code" }, board = null, FELD_EIN = 0.88, DRINNEN = 0.96;',
        'function harnessSchluessel(m) { m = String(m || "").toLowerCase();'
        ' return m.indexOf("codex") >= 0 ? "codex" : m.indexOf("claude") >= 0 ? "claude" : ""; }',
        js[js.index("  var TAETIG_ICON"):js.index("  function issueProjekt(")],
        js[js.index("  var CI_TEXT"):js.index("  function landePlatz(")],
        js[js.index("  function schwebt("):js.index("  function rampeRegeln(")],
        js[js.index("  function plakettenStand("):js.index("  function plakettenAuswahl(")],
        code,
    ]
    lauf = subprocess.run(["node", "-"], input="\n".join(teile), capture_output=True, text=True,
                          encoding="utf-8", timeout=60)
    assert lauf.returncode == 0, lauf.stderr
    return json.loads(lauf.stdout.strip().splitlines()[-1])


def test_github_phase_nur_aus_belegtem_zustand():
    erg = _lauf("""
        var f = function (merge, ci, extra) { return mergePhase(Object.assign({ merge: merge, ci: ci }, extra || {}), null); };
        console.log(JSON.stringify({
          bereit: f("bereit", "gruen"), bereitCiLaeuft: f("bereit", "laeuft"), veraltet: f("nachziehen", "gruen"),
          konflikt: f("konflikt", "gruen"), freigabe: f("blockiert", "gruen", { freigabe_fehlt: true }), checks: f("blockiert", "laeuft"), blockiert: f("blockiert", "gruen"), entwurf: f("bereit", "gruen", { entwurf: true }),
          entwurf2: f("entwurf", ""), unbekannt: f("unbekannt", "gruen"), ohne: f(undefined, "gruen"),
          eingabe: mergePhase({ merge: "bereit", ci: "gruen" }, { art: "wartet" }), keinPr: mergePhase(null, null) }));
    """)
    assert erg == {"bereit": "Wartet auf Merge", "bereitCiLaeuft": "Merge-Status offen", "veraltet": "Branch aktualisieren",
                   "konflikt": "Konflikt lösen", "freigabe": "Freigabe fehlt",
                   # Blockiert heißt oft nur: Pflicht-Checks laufen. Ohne GitHubs Freigabestatus nichts behaupten.
                   "checks": "Merge-Status offen", "blockiert": "Merge-Status offen", "entwurf": "Entwurf", "entwurf2": "Entwurf",
                   "unbekannt": "Merge-Status offen", "ohne": "Merge-Status offen", "eingabe": "Eingabe nötig",
                   "keinPr": ""}


def test_plakette_chat_aktiv_zuletzt_oder_offen_und_wechsel():
    erg = _lauf("""
        board = { stand_alter_s: 3, belegungen: { alpha: { branch: "fix/alpha-31", worktree: "wt-alpha", issue: 31,
          zuletzt: { harness: "Codex", zeit: "2026-03-15T12:23:41+00:00", ruht: true } },
          exam: { branch: "fix/exam-19", worktree: "wt-exam", issue: 19,
          zuletzt: { harness: "Codex", zeit: "2026-03-15T12:20:00+00:00", ruht: false, quelle: "weiterbildung" } } } };
        var pr = { nummer: 7, merge: "nachziehen", ci: "gruen" };
        var basis = { projekt: "alpha", name: "wt-alpha", branch: "fix/alpha-31", fort: 0.5, zustand: "schild", pr: pr, ci: "gruen" };
        var ruht = plakettenStand(basis, false);
        var aktiv = plakettenStand(Object.assign({}, basis, { harness: "claude",
          taetig: { harness: "Claude Code", art: "schreiben", text: "schreibt Code" } }), false);
        var fremd = plakettenStand({ projekt: "exam", name: "wt-exam", branch: "fix/exam-19", fort: 0.5, zustand: "orbit" }, false);
        var neuerZweig = plakettenStand(Object.assign({}, basis, { branch: "fix/alpha-neu-85" }), false);
        var ohne = plakettenStand({ projekt: "beta", name: "wt-beta", branch: "fix/beta-42", fort: 0.5, zustand: "orbit" }, false);
        var stufe = function (fort, ci, merge) { return plakettenStand(Object.assign({}, basis, { fort: fort, ci: ci, pr: { nummer: 7, merge: merge, ci: ci } }), false).github; };
        var stufen = [stufe(0.8, "laeuft", "blockiert"), stufe(0.8, "rot", "bereit"), stufe(0.8, "gruen", "konflikt"),
          stufe(0.98, "gruen", "bereit"), stufe(0.98, "laeuft", "blockiert"), stufe(0.98, "rot", "blockiert")];
        var gelandet = plakettenStand(Object.assign({}, basis, { zustand: "gelandet", fort: 1, worktreeVorhanden: true }), false);
        console.log(JSON.stringify({ ruht: ruht, aktiv: aktiv, fremd: fremd, neuerZweig: neuerZweig, ohne: ohne, gelandet: gelandet, stufen: stufen }));
    """)
    assert erg["stufen"] == ["Darf ich landen? · Prüfung läuft", "Pull Request · CI rot · Merge-Status offen",      # #431
                             "Pull Request · CI grün · Konflikt lösen", "Im Hangar · Wartet auf Merge",
                             "Im Hangar · Prüfung läuft erneut", "Im Hangar · Prüfung fehlgeschlagen"]      # #603
    r = erg["ruht"]
    assert r["agent"] == "" and r["historisch"] and r["randHarness"] == "codex"
    assert r["chat"].startswith("treibt · zuletzt Codex · ")
    assert r["github"] == "Darf ich landen? · Branch aktualisieren", "grüne CI, aber veralteter Branch ist nicht mergebereit"
    a = erg["aktiv"]
    assert a["agent"] == "Claude Code" and not a["historisch"] and "zuletzt" not in a["chat"] and "chreibt" in a["chat"]
    assert a["randHarness"] == "claude"
    f = erg["fremd"]
    assert f["chat"].startswith("treibt · zuletzt Codex · Chat weiterbildung · ") and f["github"] == ""
    for name in ("neuerZweig", "ohne"):   # Wechsel von Issue/Zweig oder keine Zuordnung: nichts vermuten
        o = erg[name]
        assert o["agent"] == "" and o["chat"] == "treibt · niemand arbeitet daran", name
        assert not o["historisch"] and o["randHarness"] == "", name
    assert erg["gelandet"]["chat"] == ""      # nach dem Merge zählt nur die letzte Station
    assert erg["gelandet"]["github"] == "✓ Gelandet · Worktree aufräumen"


def test_plakette_zeichnet_historisch_nur_dezent_und_ohne_alte_mischanzeige():
    js = leitwarte_ui.render_js()
    plakette = js[js.index("  function funkspruchPlakette("):js.index("  function shuttleZeichnen(")]
    assert "plakettenStand(s, imLimit)" in plakette
    assert "if (st.historisch && !imLimit) { cx.setLineDash(" in plakette
    assert "nicht bestätigt" not in plakette and "CI grün · bereit" not in js
    assert '"CI grün · bereit für Merge"' not in js
    # Landen bleibt an den nachgewiesenen Merge gebunden
    assert 'if ((b.gelandet || []).some(function (p) { return p.branch === w.branch; })) { return "gelandet"; }' in js


def test_freigabe_kommt_aus_githubs_freigabestatus(tmp_path):
    from orbitdesk import leitwarte_daten

    def runner(args, _cwd):
        assert "reviewDecision" in args[-1]
        return json.dumps([{"number": n, "headRefName": f"fix/alpha-{n}", "mergeStateStatus": "BLOCKED",
                            "reviewDecision": r} for n, r in ((1, ""), (2, "REVIEW_REQUIRED"),
                                                              (3, "CHANGES_REQUESTED"), (4, "APPROVED"), (5, None))])

    prs = leitwarte_daten.prs_lesen(tmp_path, runner=runner)
    assert [p["freigabe_fehlt"] for p in prs] == [False, True, True, False, False]
