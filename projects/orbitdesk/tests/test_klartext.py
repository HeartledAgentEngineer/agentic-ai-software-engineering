"""#526: Jede bekannte Meldung hat einen verständlichen Satz."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from orbitdesk import klartext, landung, leitwarte_ui, orbi_ueberblick, zusammenhang

PAKET = Path(klartext.__file__).parent
INTERN = re.compile(r"quittung|quittiert|zielchat|quellchat|bindung|sitzungsaktivität|weckung|postfach|commit|worktree|prüfbeleg|arbeitskopie|\bACK\b", re.I)


def _wartegruende():
    for datei in PAKET.glob("*.py"):
        for text in re.findall(r"""\bWarten\(\s*"([^"]+)\"""", datei.read_text(encoding="utf-8")):
            yield from ((datei.name, teil) for teil in text.split(" · "))


def test_jeder_wartegrund_im_quelltext_hat_einen_satz():
    gruende = list(_wartegruende())
    assert len(gruende) > 25, "die Suche findet die Wartegründe nicht mehr"
    assert [g for g in gruende if not klartext.bekannt(g[1])] == []


def test_zustaende_der_landung_und_uebergabe_haben_einen_satz():
    assert [t for t in landung.ANZEIGE.values() if not klartext.bekannt(t)] == []
    assert [s for s in set(zusammenhang.STUFEN.values()) | {"arbeitet"} if not klartext.bekannt(f"Übergabe an Codex: {s}")] == []
    quelle = (PAKET / "zusammenhang.py").read_text(encoding="utf-8")
    gruende = re.findall(r'(?m)^        +return "([A-ZÄÖÜ][^"]+)"$', quelle)
    assert len(gruende) > 6 and [g for g in gruende if not klartext.bekannt(g)] == []


def test_keine_internen_begriffe_und_ganze_saetze():
    saetze = [*klartext.SAETZE.values(), *(s for _, s in klartext._MUSTER)]
    assert [s for s in saetze if INTERN.search(s)] == []
    assert [s for s in saetze if not s.endswith(".")] == []


def test_zusammengesetzte_meldungen():
    s = klartext.satz("Prüfung grün · wartet: Der Chat arbeitet gerade")
    assert s.startswith("Alle Prüfungen auf GitHub sind bestanden. Der Chat arbeitet gerade.") and s.endswith(klartext.NICHTS)
    assert "aufgebraucht" in klartext.satz("Codex ist im Limit")
    assert klartext.satz("Übergabe wartet: Der alte Chat meldet noch Arbeit").startswith("Die Übergabe an ein anderes Programm ist noch nicht möglich. Der bisherige")
    offen = klartext.satz("Chat meldet sich nicht · Wartet auf Weckung.")
    assert klartext.NICHTS not in offen and "Öffne ihn" in offen
    assert klartext.satz("Prüfung rot · etwas Neues") == "Eine Prüfung auf GitHub ist fehlgeschlagen und muss repariert werden. Etwas Neues.", "Unbekanntes bleibt stehen"
    quelle = (PAKET / "weiter_wenn_frei.py").read_text(encoding="utf-8")
    frei = [x.replace("{name}", "Codex") for x in re.findall(r'f"((?:\w+ )*\{name\}[^"{]*|macht weiter[^"]*)"', quelle)]
    assert len(frei) >= 6 and [x for x in frei if not all(klartext.bekannt(y) for y in x.split(" · "))] == []
    assert klartext.satz("") == "" and klartext.satz(None) == ""


def test_kurze_meldung_bleibt_fuer_ablaeufe():
    vorher = {"orbitdesk": {"phase": "versand", "text": "Eingereiht · wartet auf Quittung"}, "b": {"phase": "offen"}}
    nachher = klartext.ergaenzen(vorher)
    assert nachher["orbitdesk"]["text"] == vorher["orbitdesk"]["text"] and "satz" not in vorher["orbitdesk"]
    assert "bereit" in nachher["orbitdesk"]["satz"] and nachher["b"] == {"phase": "offen"}


def test_orbi_spricht_den_satz():
    board = {"prs": [{"nummer": 5, "branch": "fix/orbitdesk-x-4", "projekt": "orbitdesk", "landung": {"stand": ["Prüfung läuft"], "schritt": "Prüfung abwarten"}}],
             "landungen": {"5": {"text": "Prüfung grün · Claude ist informiert"}}}
    assert "weiß Bescheid" in orbi_ueberblick._landung(board, 4).text


def test_oberflaeche_nennt_lage_und_leeren_orbit():
    node = shutil.which("node")
    if node is None:
        pytest.skip("node fehlt")
    js = leitwarte_ui.render_js()
    code = js[js.index("  function lageSatz("):js.index("  function ohneTreibstoff(")] + """
var NAME = {claude:"Claude"}, pr = null, ta = null, lage = {wort:"TREIBT"}, board = {};
function arbeitsLage() { return lage; } function prVon() { return pr; } function taetigkeitVon() { return ta; }
function harnessSchluessel(h) { return h.toLowerCase(); }
var w = {projekt:"orbitdesk", name:"wt-orbitdesk"}, aus = [];
aus.push(lageSatz(w));
["konflikt","nachziehen","blockiert","bereit","entwurf","gelandet","unbekannt"].forEach(function (m) { pr = {merge:m, ci:"gruen"}; aus.push(lageSatz(w)); });
["rot","laeuft"].forEach(function (c) { pr = {merge:"blockiert", ci:c}; aus.push(lageSatz(w)); });
ta = {harness:"Claude"};
["STAND ALT","PRÜFT","IM LIMIT","WARTET AUF DICH","ARBEITET"].forEach(function (x) { lage = {wort:x}; aus.push(lageSatz(w)); });
aus.push(leerSatz(null), leerSatz({}), leerSatz({reihenfolge:{a:[], orbitdesk:[526, 520]}}));
console.log(JSON.stringify(aus));"""
    r = subprocess.run([node, "-"], input=code, capture_output=True, encoding="utf-8", timeout=20)
    assert r.returncode == 0, r.stderr[-500:]
    saetze = json.loads(r.stdout)
    assert len(set(saetze)) == len(saetze) == 18, "jede Lage hat ihren eigenen Satz"
    assert all(s.endswith(".") and "undefined" not in s and not INTERN.search(s) for s in saetze)
    assert saetze[-1] == "Keine Aufgabe ist gestartet. Als Nächstes steht #526 in orbitdesk an."
