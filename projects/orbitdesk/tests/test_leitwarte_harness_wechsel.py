"""#124: Harness-Wechsel sichtbar – Antrieb runter, Farbwechsel, Antrieb hoch, Ticker."""
from __future__ import annotations

import shutil
import subprocess

import pytest

from orbitdesk import leitwarte_ui


def test_ticker_element_und_animation_vorhanden():
    html = leitwarte_ui.render_html()
    assert 'id="ticker"' in html and 'aria-live="polite"' in html
    assert "@keyframes ticker-lauf" in html


def test_js_erkennt_wechsel_und_zeichnet_uebergabe():
    js = leitwarte_ui.render_js()
    for teil in ("function uebergabenErkennen", "function uebergabeZustand", "function mischFarbe",
                 "function tickerZeigen", "uebergabenErkennen(b, performance.now())",
                 "var ue = s.bereit ? null : uebergabeZustand(s.projekt, t)", "Batterie leer",
                 "Übergabe läuft", "LAUFENDE_ENTSCHEIDUNGEN"):
        assert teil in js, teil


@pytest.mark.skipif(shutil.which("node") is None, reason="node fehlt")
def test_uebergabe_phasen_in_node():
    """Die Phasenlogik läuft isoliert in node: runter (Antrieb fällt), Wechsel (Mischfarbe), hoch (Antrieb steigt)."""
    js = leitwarte_ui.render_js()
    start = js.index("  var UEBERGABE_MS")
    ende = js.index("  function uebergabeZustand")
    ende = js.index("\n  }\n", ende) + 4
    harness = """
var NAME = { claude: "Claude Code", codex: "Codex" }, FARBE = { claude: "#f0905f", codex: "#46d17a" };
function farbe(k) { return FARBE[k] || "#8b97a8"; }
function harnessSchluessel(m) { m = String(m || "").toLowerCase(); return m.indexOf("codex") >= 0 ? "codex" : m.indexOf("claude") >= 0 ? "claude" : ""; }
var board = { themen: [{ thema: "orbitdesk", master: "claude" }] };
function themaZu(p) { return board.themen.filter(function (t) { return t.thema === p; })[0] || null; }
var tickerTexte = [];
function el() { return { classList: { add: function () {}, remove: function () {} } }; }
function leeren() {} function knoten(tag, text) { tickerTexte.push(text); }
""" + js[start:ende] + """
uebergabenErkennen({ themen: [{ thema: "orbitdesk", master: "claude" }], kontingente: [], wechsel: [] }, 0);
if (uebergabeZustand("orbitdesk", 10) !== null) { throw new Error("erster Stand darf nicht animieren"); }
uebergabenErkennen({ themen: [{ thema: "orbitdesk", master: "codex" }],
                    kontingente: [{ harness: "claude", zustand: "LIMIT" }], wechsel: [] }, 1000);
var a = uebergabeZustand("orbitdesk", 1800), b = uebergabeZustand("orbitdesk", 1000 + 1600 + 700),
    c = uebergabeZustand("orbitdesk", 1000 + 1600 + 1400 + 1700), d = uebergabeZustand("orbitdesk", 1000 + 9000);
if (!(a.farbe === "#f0905f" && a.antrieb < 1 && a.antrieb > 0)) { throw new Error("runter " + JSON.stringify(a)); }
if (!(b.farbe.indexOf("rgb(") === 0 && b.antrieb < 0.1)) { throw new Error("wechsel " + JSON.stringify(b)); }
if (!(c.farbe === "#46d17a" && c.antrieb > 1)) { throw new Error("hoch " + JSON.stringify(c)); }
if (d !== null) { throw new Error("nach Ende keine Animation"); }
if (!/orbitdesk: Claude Code im Limit – Batterie leer → Übergabe an Codex/.test(tickerTexte.join("|"))) {
  throw new Error("Ticker " + tickerTexte.join("|"));
}
uebergabenErkennen({ themen: [{ thema: "orbitdesk", master: "codex" }], kontingente: [],
                    wechsel: [{ thema: "orbitdesk", entscheidung: "kaskade_ausgeloest" }] }, 20000);
var e = uebergabeZustand("orbitdesk", 20100);
if (!(e && e.farbe === null && e.antrieb <= 0.85)) { throw new Error("laufender Wechsel " + JSON.stringify(e)); }
console.log("ok");
"""
    erg = subprocess.run(["node", "-e", harness], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert erg.returncode == 0 and erg.stdout.strip() == "ok", erg.stderr or erg.stdout
