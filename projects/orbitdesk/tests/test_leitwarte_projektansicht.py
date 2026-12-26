"""#438: Projektansicht sortieren, Stufen der Pull Requests, Projekte bleiben an ihrem Platz."""
from __future__ import annotations

import json
import shutil
import subprocess

import pytest

from orbitdesk import issue_reihenfolge as ir, leitwarte_ui, projekt_folge as pf


@pytest.fixture(autouse=True)
def pfad(tmp_path, monkeypatch):
    monkeypatch.setattr(ir, "PFAD", tmp_path / "folge.sqlite")


def _js(code: str):
    node = shutil.which("node")
    if not node:
        pytest.skip("node fehlt")
    r = subprocess.run([node, "-"], input=code, capture_output=True, encoding="utf-8", timeout=20)
    assert r.returncode == 0, r.stderr[-1500:]
    return json.loads(r.stdout)


def _teil(von: str, bis: str) -> str:
    js = leitwarte_ui.render_js()
    return js[js.index(von):js.index(bis, js.index(von))]


def test_projekt_ohne_wartende_aufgabe_behaelt_seinen_platz():
    pf.aendern({"folge": ["alpha", "beta", "gamma", "delta"]})
    pf.aendern({"folge": ["delta", "gamma", "alpha"]})       # beta ist gerade ganz in Arbeit und fehlt in der Liste
    assert pf.lesen({})["folge"] == ["delta", "beta", "gamma", "alpha"]
    pf.aendern({"folge": ["neu", "delta", "gamma", "alpha"]})
    assert pf.lesen({})["folge"] == ["neu", "beta", "delta", "gamma", "alpha"]


def test_ziehen_rastet_ueber_den_aufgaben_ein_und_nie_auf_der_alten_stelle():
    e = _js("""var ziehen = null, gesendet = [], projekte = ["a", "b", "c"], issues = [1, 2, 3];
      function sichtbareProjekte() { return projekte; } function wartend() { return issues; } function dockZeigen() {}
      function projekteOrdnen(l) { gesendet.push(l); } function folgeSenden(p, d) { gesendet.push(d); }
      """ + _teil("  function anStelle(", "  function sichtbareProjekte(") + _teil("  function ziehbar(", "  function projekteOrdnen(") + """
      function el() { var h = {}; return { classList: { add() {}, remove() {} }, addEventListener(n, f) { (h[n] = h[n] || []).push(f); },
        los(n) { var ok = false; (h[n] || []).forEach(f => f({ preventDefault() { ok = true; }, stopPropagation() {}, dataTransfer: { setData() {} } })); return ok; } }; }
      function zug(art, von, nach, projekt) { var q = el(), z = el(); ziehbar(q, art, von, projekt || von); nimmtAn(z, art, nach, projekt || nach);
        q.los("dragstart"); var ok = z.los("dragover"); z.los("drop"); ziehen = null; return ok; }
      var ok = [zug("projekt", "a", "b"), zug("projekt", "a", "c"), zug("projekt", "c", "a"), zug("projekt", "a", "a"), zug("aufgabe", 1, 3, "p"), zug("aufgabe", 3, 2, "p")];
      console.log(JSON.stringify({ ok, gesendet }));""")
    assert e["ok"] == [True, True, True, False, True, True]
    assert e["gesendet"] == [["b", "a", "c"], ["b", "c", "a"], ["c", "a", "b"], {"nummer": 1, "vor": None}, {"nummer": 3, "vor": 2}]
    assert 'nimmtAn(k, "projekt", e.p, e.p)' in leitwarte_ui.render_js()


def test_stufen_der_pull_requests_gelten_auch_fuer_das_shuttle():
    e = _js(_teil("  var PR_STUFEN", "  // #343: GitHub-Phase") + _teil("  function pruefungBestanden(", "  // #435:") + """
      var f = (ci, merge, x) => { var pr = Object.assign({ ci, merge }, x); return [prStufe(pr), pruefungBestanden({ zustand: "schild", pr })]; };
      console.log(JSON.stringify([f("laeuft", "blockiert"), f(null, "unbekannt"), f("rot", "blockiert"), f("gruen", "konflikt"), f("laeuft", "konflikt"),
        f("gruen", "bereit", { entwurf: true }), f("gruen", "bereit"), f("gruen", "nachziehen"), f("gruen", "blockiert"), f("gruen", "bereit", { freigabe_fehlt: true })]));""")
    assert [x[0] for x in e] == ["laeuft", "laeuft", "loesen", "loesen", "loesen", "loesen", "bereit", "loesen", "loesen", "loesen"]
    assert all(tor == (stufe == "bereit") for stufe, tor in e)


def test_ansicht_hat_vier_spalten_und_die_gemeinsame_reihenfolge():
    teil = _teil("  function fokusBauen(", "  function fokusZeigen(")
    for text in ('"Was noch kommt"', '"In Arbeit"', '"Pull Requests · CI"', '"Abgeschlossen"', "sortierKnopf(k, e.p", 'ziehbar(k, "aufgabe"', "position(a) - position(b)"):
        assert text in teil
    dock = _teil("  function dockZeigen(", "    var ohne =")       # nach dem Sortieren zeichnet nur dockZeigen neu
    assert dock.index("if (ziehen) { return; }") < dock.index("fokusBauen(fokusProjekt)")
    js = leitwarte_ui.render_js()
    assert js.count("function nimmtAn(") == 1 and "var nimmtAn" not in js       # ein gleichnamiges `var` brach die Liste ab
