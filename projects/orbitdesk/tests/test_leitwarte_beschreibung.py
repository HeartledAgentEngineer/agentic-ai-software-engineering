"""#437: Beschreibung lesen und ändern, ohne fremde Änderungen zu überschreiben und ohne Text als Code auszuführen."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from orbitdesk import beschreibung as b, leitwarte_ui

REPO = Path(".")


class _GitHub:
    def __init__(self, titel="Alt", text="Zeile 1\r\nZeile 2"):
        self.titel, self.text, self.geschrieben = titel, text, []

    def __call__(self, befehl, cwd, eingabe=None):
        if befehl[2] == "view":
            return json.dumps(dict(number=int(befehl[3]), title=self.titel, body=self.text, updatedAt="2026-12-24T08:00:00Z",
                                   url="https://github.com/o/r/issues/7", state="OPEN"))
        assert befehl[:4] == ["gh", "issue", "edit", "7"] and befehl[-2:] == ["--body-file", "-"]
        self.titel, self.text = befehl[befehl.index("--title") + 1], eingabe
        self.geschrieben.append((self.titel, eingabe))
        return ""


def test_speichern_schreibt_nur_auf_den_gesehenen_stand():
    gh = _GitHub()
    d = b.lesen("issue", "7", repo=REPO, runner=gh)
    assert d["text"] == "Zeile 1\nZeile 2" and d["offen"] and not gh.geschrieben
    neu = b.speichern("issue", 7, titel=" Neuer  Titel ", text="Neu", fassung=d["fassung"], repo=REPO, runner=gh)
    assert gh.geschrieben == [("Neuer Titel", "Neu")] and neu["text"] == "Neu" and neu["fassung"] != d["fassung"]


def test_fremde_aenderung_wird_gezeigt_und_nicht_ueberschrieben():
    gh = _GitHub()
    d = b.lesen("issue", 7, repo=REPO, runner=gh)
    gh.text = "Von jemand anderem"
    with pytest.raises(b.Konflikt) as fehler:
        b.speichern("issue", 7, titel="Alt", text="Meins", fassung=d["fassung"], repo=REPO, runner=gh)
    assert fehler.value.stand["text"] == "Von jemand anderem" and not gh.geschrieben


def test_unveraendert_schreibt_nichts_und_falsche_eingaben_fragen_github_nicht():
    gh = _GitHub()
    d = b.lesen("issue", 7, repo=REPO, runner=gh)
    b.speichern("issue", 7, titel="Alt", text=d["text"], fassung=d["fassung"], repo=REPO, runner=gh)
    assert not gh.geschrieben

    def nie(*a, **k):
        raise AssertionError("darf GitHub nicht fragen")
    for art, nummer, titel, text, fassung in (("repo", 7, "Titel", "x", "f"), ("issue", "7; rm", "Titel", "x", "f"), ("issue", True, "Titel", "x", "f"),
                                              ("issue", 7, "x", "x", "f"), ("issue", 7, "Titel", "x" * 70000, "f"), ("issue", 7, "Titel", "x", "")):
        with pytest.raises(ValueError):
            b.speichern(art, nummer, titel=titel, text=text, fassung=fassung, repo=REPO, runner=nie)


def _bauen(text: str):
    node = shutil.which("node")
    if not node:
        pytest.skip("node fehlt")
    js = leitwarte_ui.render_js()
    teil = js[js.index("  function textTeile("):js.index("  var beschrEntwurf = {};")]
    code = """function knoten(art, text, eltern, klasse) { var k = { art, text: text || "", kinder: [], klasse: klasse || "", get lastChild() { return this.kinder[this.kinder.length - 1]; } };
      if (eltern) { eltern.kinder.push(k); } return k; }
    function flach(k) { return [k.art + (k.klasse ? "." + k.klasse : ""), k.text + k.kinder.map(function f(x) { return x.text + x.kinder.map(f).join(""); }).join("")]; }
    """ + teil + "var w = knoten('div'); textBauen(w, " + json.dumps(text) + """);
    function links(k) { return (k.href ? [k.href] : []).concat(...k.kinder.map(links)); }
    console.log(JSON.stringify({ bausteine: w.kinder.map(flach), punkte: [].concat(...w.kinder.filter(k => /l$/.test(k.art)).map(k => k.kinder.map(flach))), links: links(w) }));"""
    r = subprocess.run([node, "-"], input=code, capture_output=True, encoding="utf-8", timeout=20)
    assert r.returncode == 0, r.stderr[-1500:]
    return json.loads(r.stdout)


def test_lesbare_darstellung_mit_haekchen():
    e = _bauen("## Ziel\nErster **Satz**\nzweite Zeile\n\n- [x] fertig\n- [ ] offen\n  geht weiter\n\n1. eins\n\n```\n<b>roh</b>\n```\n> Zitat")
    assert [x[0] for x in e["bausteine"]] == ["h4", "p", "ul", "ol", "pre", "blockquote"]
    assert e["punkte"][:2] == [["li.haken fertig", "☑ fertig"], ["li.haken", "☐ offen geht weiter"]]
    assert e["bausteine"][4][1] == "<b>roh</b>"


def test_fremder_text_bleibt_text():
    e = _bauen("<script>alert(1)</script> [x](javascript:alert(1)) [gut](https://github.com/o/r) <img src=x onerror=y>")
    assert e["links"] == ["https://github.com/o/r"] and "<script>alert(1)</script>" in e["bausteine"][0][1]
    js = leitwarte_ui.render_js()
    teil = js[js.index("  function textTeile("):js.index("  function detailZeigen(daten)")]
    assert "innerHTML" not in teil and "insertAdjacentHTML" not in teil
