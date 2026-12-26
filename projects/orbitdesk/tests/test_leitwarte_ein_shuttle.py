"""#424: Pro Projekt fliegt höchstens ein Auftrag. Alte Pull Requests ohne Arbeitsordner warten sichtbar, fliegen aber nicht."""
from __future__ import annotations

import pytest
from test_leitwarte_angefangenes import _node, pytestmark  # noqa: F401

VORLAUF = """
function projektKey(p) { return String(p || "").toLowerCase().replace(/[^a-z0-9]/g, ""); }
var alt = "2026-01-02T10:00:00Z", neu = new Date().toISOString();
function p(nr, projekt, branch, mehr) { return Object.assign({ nummer: nr, projekt: projekt, branch: branch, titel: "T" + nr, ci: "gruen", merge: "bereit", aktualisiert: neu }, mehr || {}); }
function datum(iso) { return iso ? iso.slice(0, 10) : ""; }
function fliegt() { shuttlesBauen(); return shuttles.map(s => s.name).sort(); }
board.worktrees = [w("wt-o", "OrbitDesk", "detached", leer)];
board.prs = [p(280, "OrbitDesk", "fix/orbitdesk-quoten-37", { entwurf: true, merge: "konflikt" }),
  p(260, "OrbitDesk", "feat/orbitdesk-schau-193", { merge: "konflikt", ci: "rot" }), p(213, "OrbitDesk", "chore/orbitdesk-name-212", { merge: "konflikt", ci: "rot" })];
"""


def _erg(code: str):
    return _node(VORLAUF + "console.log(JSON.stringify((function () {" + code + "})()));")


def test_freier_arbeitsbaum_und_drei_alte_konflikte_heisst_kein_flug():
    assert _erg("return fliegt();") == []


def test_ein_auftrag_plus_altlasten_ist_genau_ein_flug():
    assert _erg("""board.worktrees[0].branch = "fix/orbitdesk-neu-11"; return fliegt();""") == ["wt-o"]


def test_andere_projekte_bleiben_unabhaengig():
    assert _erg("""board.worktrees[0].branch = "fix/orbitdesk-neu-11"; board.worktrees.push(w("wt-x", "beta", "feat/beta-12", leer));
      return fliegt();""") == ["wt-o", "wt-x"]


@pytest.mark.parametrize("mehr, erwartet", [
    ("{}", ["pr-9"]), ("{ aktualisiert: alt }", []), ("{ entwurf: true }", []), ("{ merge: 'konflikt' }", []), ("{ aktualisiert: '' }", []),
])
def test_arbeit_ohne_ordner_fliegt_nur_mit_frischem_beleg(mehr, erwartet):
    assert _erg(f"""board.prs.push(p(9, "OrbitDesk", "claude/orbitdesk-13", {mehr})); return fliegt();""") == erwartet


def test_automatische_updates_sind_keine_arbeit():
    assert _erg("""board.prs = [p(5, "gamma", "dependabot/pip/x")]; return fliegt();""") == []


def test_der_ordner_mit_arbeitendem_chat_geht_vor():
    assert _erg("""board.worktrees = [w("wt-1", "alpha", "feat/alpha-12", leer), w("wt-a", "alpha", "feat/alpha-neu-11", leer)];
      return fliegt();""") == ["wt-a"]


def test_neuladen_wechselt_das_shuttle_nicht():
    assert _erg("""board.belegungen = {}; board.worktrees = [w("wt-1", "eta", "feat/eta-12", leer), w("wt-2", "eta", "feat/eta-13", leer)];
      var a = fliegt(); board.worktrees.reverse(); return [a, fliegt()];""") == [["wt-1"], ["wt-1"]]


def test_landung_neben_neuem_auftrag_bleibt_zu_sehen():
    assert _erg("""board.worktrees[0].branch = "fix/orbitdesk-neu-11"; landungenGesehen = [];
      board.gelandet = [{ nummer: 7, projekt: "OrbitDesk", branch: "fix/orbitdesk-fertig-10", titel: "x", gemergt: neu }];
      var a = fliegt(); kranFertig[flugKennung(shuttles.find(s => s.landung))] = true; landungenGesehen = [7]; return [a, fliegt()];""") == [
        ["landung-7", "wt-o"], ["wt-o"]]


def test_gerade_aufgeraeumter_ordner_wartet_kurz_auf_die_merge_meldung():
    assert _erg("""board.worktrees[0].branch = "fix/orbitdesk-neu-11"; board.prs = [p(9, "OrbitDesk", "fix/orbitdesk-neu-11", { aktualisiert: alt })];
      var uhr = 1000; performance.now = function () { return uhr; };
      var a = fliegt(); board.worktrees[0].branch = "detached"; var b = fliegt(); uhr += WARTE_AUF_MERGE + 1; return [a, b, fliegt()];""") == [["wt-o"], ["wt-o"], []]


def test_wartender_pull_request_nennt_seinen_grund():
    gruende = _erg("return board.prs.concat(p(5, 'g', 'dependabot/x', { merge: 'nachziehen' }), p(6, 'g', 'feat/g')).map(parkGrund);")
    assert gruende[0].startswith("Entwurf · Konflikt mit main · zuletzt geändert ")
    assert gruende[1].startswith("Konflikt mit main · Prüfung rot · zuletzt geändert ")
    assert gruende[3].startswith("Automatisches Update · main fehlt · zuletzt geändert ")
    assert gruende[4].startswith("Im Projekt läuft gerade etwas anderes · zuletzt geändert ")


def test_pult_buendelt_wartende_pull_requests():
    from orbitdesk import leitwarte_ui
    js = leitwarte_ui.render_js()
    dock = js[js.index("  function dockZeigen("):js.index('  [["ge-offen", "offen"]')]
    assert "Wartende Pull Requests (" in dock and "parkGrund(p)" in dock
    assert '"In Arbeit (" + (flug.length + startend.length) + ")"' in dock
