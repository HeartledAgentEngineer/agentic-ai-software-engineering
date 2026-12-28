"""#426: Rechte Spalte einklappen, Hinweise wegklicken, „Angekommen“ nach aufgeräumt trennen."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from orbitdesk import leitwarte_daten as ld, leitwarte_ui


def _node(code: str):
    node = shutil.which("node")
    if not node:
        pytest.skip("node fehlt")
    r = subprocess.run([node, "-"], input=code, capture_output=True, encoding="utf-8", timeout=20)
    assert r.returncode == 0, r.stderr[-1500:]
    return json.loads(r.stdout)


def _js(von: str, bis: str) -> str:
    js = leitwarte_ui.render_js()
    return js[js.index(von):js.index(bis)]


SPEICHER = """var speicher = {}, localStorage = { getItem: k => k in speicher ? speicher[k] : null,
  setItem: (k, v) => { speicher[k] = String(v); }, removeItem: k => { delete speicher[k]; } };
"""


def test_rechte_spalte_klappt_samt_trenner_ein_und_merkt_ihre_breite():
    erg = _node(SPEICHER + """
speicher.orbitdesk_spalten = "[30,50,20]"; var fenster = {};
function teil() { return { style: {}, h: {}, a: {}, setAttribute(n, w) { this.a[n] = w; }, addEventListener(n, f) { this.h[n] = f; } }; }
var spalten = [teil(), teil(), teil()], knopf = teil(), kern, document = { createElement: teil };
var window = { addEventListener: (n, f) => { fenster[n] = f; }, removeEventListener: n => { delete fenster[n]; } };
function el(id) { return id === "gelandet-toggle" ? knopf : kern; }
function neu() { knopf = teil(); kern = { children: spalten.slice(), getBoundingClientRect: () => ({ width: 1000 }), insertBefore(g, vor) { this.children.splice(this.children.indexOf(vor), 0, g); } }; layoutRegler(); }
function bild() { return kern.children.map(k => k.style.display === "none" ? "zu" : k.style.flex || "|"); }
""" + _js("  function layoutRegler(", "  // #368: Angeklickte Plätze") + """
var e = []; neu(); e.push(bild()); knopf.h.click(); e.push(bild(), knopf.textContent, knopf.a["aria-expanded"]);
var griff = kern.children[1]; griff.h.mousedown({ clientX: 0, preventDefault() {} }); fenster.mousemove({ clientX: 100 }); fenster.mouseup(); e.push(bild());
neu(); e.push(bild()); knopf.h.click(); e.push(bild(), "orbitdesk_rechts_zu" in speicher);
console.log(JSON.stringify(e));""")
    def calc(p, a=14):
        return f"0 0 calc({p:.2f}% - {a}px)"
    offen = [calc(30), "|", calc(50), "|", calc(20, 0)]
    assert erg[0] == offen
    assert erg[1:4] == [[calc(37.5), "|", calc(62.5, 0), "zu", "zu"], "Angekommen einblenden", "false"]
    gezogen = [calc(47.5), "|", calc(52.5, 0), "zu", "zu"]      # 100 von 1000 px sind 10 % der sichtbaren Breite
    assert erg[4] == gezogen and erg[5] == gezogen              # gilt auch nach dem Neuladen
    assert erg[6] == [calc(38), "|", calc(42), "|", calc(20, 0)] and erg[7] is False


def test_weggeklickter_hinweis_kommt_erst_bei_neuer_lage_wieder():
    erg = _node(SPEICHER + """
var kinder = []; function leeren() { kinder = []; } function el() { return {}; }
function knoten(art, text) { var k = { text, setAttribute() {}, addEventListener(n, f) { this.klick = f; } }; kinder.push(k); return k; }
""" + _js("  var hinweisZu = {};", "  // „Selbst wählen“ (#426)") + """
function da(text, lage) { fehlerZeigen(text, lage); return kinder.length > 0; }
var e = [da("Stand von 14:05", true)]; kinder[1].klick(); e.push(kinder.length > 0, da("Stand von 14:06", true), da("Quelle fehlt: prs", true));
fehlerZeigen("Stand von 14:07", true); e.push(kinder.length > 0); fehlerZeigen("", true); e.push(da("Stand von 14:08", true));
fehlerZeigen("Nicht gespeichert"); kinder[1].klick(); e.push(da("Nicht gespeichert")); console.log(JSON.stringify(e));""")
    #      erscheint, weg, nur neue Uhrzeit, andere Lage, weiter weggeklickt, nach Entwarnung neu, Antwort auf Klick immer
    assert erg == [True, False, False, True, False, True, True]


def test_angekommen_trennt_aufgeraeumt_von_offen():
    ld._cache.clear()
    pr = [{"number": n, "title": "T", "headRefName": b, "mergedAt": "2026-12-24T08:00:00Z", "url": ""}
          for n, b in ((1, "feat/a-1"), (2, "feat/b-2"), (3, "feat/c-3"))]

    def runner(befehl, cwd):
        if befehl[:2] == ["git", "worktree"]:
            return "worktree C:/x/wt-a\nbranch refs/heads/feat/a-1\n"
        if befehl[:2] == ["git", "for-each-ref"]:
            return "main\nfeat/b-2\n"
        return json.dumps(pr if "merged" in befehl else [])

    board = ld.board_daten(Path("."), runner=runner, themen_fn=lambda: [], gelandet=True)
    ld._cache.clear()
    assert {p["nummer"]: p["aufzuraeumen"] for p in board["gelandet"]} == {1: True, 2: True, 3: False}


def test_limithinweis_bleibt_bei_messluecken_und_teilantwort_ruhig():
    """#565: LIMIT -> x -> UNBEKANNT/leer/Teilantwort/Reload -> gleiches LIMIT bleibt zu; Entwarnung/neues Fenster/Mehrfachlimit öffnet."""
    erg = _node(SPEICHER + """
var NAME = { claude: "Claude Code", codex: "Codex", agy: "Antigravity" };
var limitAbgelehnt = {};
var zustandBox, kinder = [];
function resetDom() {
  kinder = [];
  var klassen = new Set(["hidden"]);
  zustandBox = {
    title: "",
    classList: {
      add: c => klassen.add(c),
      remove: c => klassen.delete(c),
      contains: c => klassen.has(c),
    },
  };
}
function el() { return zustandBox; }
function leeren() { kinder = []; }
function knoten(art, text) {
  var k = { art, text, setAttribute() {}, addEventListener(n, f) { if (n === "click") this.klick = f; } };
  kinder.push(k);
  return k;
}
function steuerKnopf(eltern, text, fn) { return knoten("button", text); }
function selbstWaehlen() {}
function steuerAktion() {}
function uhrzeit(iso) { return String(iso || "").slice(11, 16); }
var steuer = null, board = null;
""" + _js("  var hinweisZu = {};", "  // --- Karten & Spalten in GitHub-Sprache") + """
function sichtbar() { return !zustandBox.classList.contains("hidden"); }
function schliessen() { kinder[kinder.length - 1].klick(); }
function thema(name, wechselt, ziel, grund) {
  return { thema: name, aussicht: { von: "codex", wechselt, ziel, grund } };
}
var res = [];
resetDom();
steuer = { automatik: true, themen: [thema("alpha", false, "", "fester Master Codex")] };
board = { kontingente: [{ harness: "codex", zustand: "LIMIT", reset: "2026-12-27T18:00:00+00:00" }] };
limitFrage(); res.push(sichtbar());                                          // 0: erscheint initial
schliessen(); res.push(sichtbar());                                          // 1: nach × weg
// Messlücke UNBEKANNT -> gleiches LIMIT
board = { kontingente: [{ harness: "codex", zustand: "UNBEKANNT", reset: "" }] };
limitFrage();
board = { kontingente: [{ harness: "codex", zustand: "LIMIT", reset: "2026-12-27T18:01:00+00:00" }] };
limitFrage(); res.push(sichtbar());                                          // 2: bleibt trotz UNBEKANNT + 1-Min-Drift zu
// Leere Messung [] -> gleiches LIMIT
board = { kontingente: [] };
limitFrage();
board = { kontingente: [{ harness: "codex", zustand: "LIMIT", reset: "2026-12-27T18:00:00+00:00" }] };
limitFrage(); res.push(sichtbar());                                          // 3: bleibt trotz leerer Messung zu
// Teilantwort: Steuerung kurz ohne aussicht
steuer = { automatik: true, themen: [] };
limitFrage(); res.push(sichtbar());                                          // 4: bleibt bei Teilantwort zu
steuer = { automatik: true, themen: [thema("alpha", false, "", "Auto-Freigabe aus")] };
limitFrage(); res.push(sichtbar());                                          // 5: dauerhafte Sperre bleibt ruhig
// Neuladen aus localStorage (keine privaten Daten enthalten)
hinweisZu = JSON.parse(speicher.orbitdesk_hinweis_zu);
limitFrage(); res.push(sichtbar());                                          // 6: nach Neuladen weiter zu
// Mehrfachlimit: zweites Harness neu im LIMIT -> erscheint wieder
board = { kontingente: [
  { harness: "codex", zustand: "LIMIT", reset: "2026-12-27T18:00:00+00:00" },
  { harness: "claude", zustand: "LIMIT", reset: "2026-12-27T19:00:00+00:00" }
] };
limitFrage(); res.push(sichtbar());                                          // 7: Mehrfachlimit sichtbar
schliessen(); res.push(sichtbar());                                          // 8: Mehrfachlimit geschlossen
// Bestätigte Entwarnung nur für eins (anderes UNBEKANNT) -> noch kein Reset
board = { kontingente: [
  { harness: "codex", zustand: "FREI", reset: "" },
  { harness: "claude", zustand: "UNBEKANNT", reset: "" }
] };
limitFrage();
board = { kontingente: [
  { harness: "codex", zustand: "LIMIT", reset: "2026-12-27T18:00:00+00:00" },
  { harness: "claude", zustand: "LIMIT", reset: "2026-12-27T19:00:00+00:00" }
] };
limitFrage(); res.push(sichtbar());                                          // 9: Teil-Entwarnung reicht nicht
// Bestätigte Entwarnung für alle -> Reset -> nächstes LIMIT sichtbar
board = { kontingente: [
  { harness: "codex", zustand: "FREI", reset: "" },
  { harness: "claude", zustand: "FREI", reset: "" }
] };
limitFrage();
board = { kontingente: [{ harness: "codex", zustand: "LIMIT", reset: "2026-12-27T18:00:00+00:00" }] };
limitFrage(); res.push(sichtbar());                                          // 10: nach bestätigter Entwarnung wieder sichtbar
schliessen();
// Nachweislich neues Limitfenster (5h später) -> sichtbar
board = { kontingente: [{ harness: "codex", zustand: "LIMIT", reset: "2026-12-27T23:00:00+00:00" }] };
limitFrage(); res.push(sichtbar());                                          // 11: neues Limitfenster sichtbar
console.log(JSON.stringify([res, speicher.orbitdesk_hinweis_zu]));""")
    ergebnisse, gespeichert = erg
    assert ergebnisse == [True, False, False, False, False, False, False, True, False, False, True, True]
    assert "fester Master" not in gespeichert and "Auto-Freigabe" not in gespeichert

