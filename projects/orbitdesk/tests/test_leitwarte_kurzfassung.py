"""#395: Kurzfassung je Aufgabe – Ziel, Nutzen, Plan und Stand statt nur einer Überschrift."""
from __future__ import annotations

import json
import shutil
import subprocess

import pytest

from orbitdesk import issue_reihenfolge, leitwarte_daten as ld, leitwarte_ui

VOLL = """Vorrede

## Kurzfassung
**Worum geht es?** Das Shuttle startet **ohne** Bruch.
**Was hast du davon?** Du siehst einen durchgehenden Flug.
**Wie funktioniert es?** Eine Kurve statt zweier Teile.
**Plan**
- [x] Kurve festlegen
- [ ] Runde `Gondeln`

**Testkriterien**
- [ ] Kein Sprung im Bild

## Umfang
- [ ] gehört nicht dazu
"""


def test_vollstaendige_kurzfassung():
    assert ld.kurzfassung(VOLL.replace("\n", "\r\n")) == {
        "worum": "Das Shuttle startet ohne Bruch.", "davon": "Du siehst einen durchgehenden Flug.",
        "plan": [{"text": "Kurve festlegen", "fertig": True}, {"text": "Runde Gondeln", "fertig": False}],
        "wie": "Eine Kurve statt zweier Teile.", "test": [{"text": "Kein Sprung im Bild", "fertig": False}]}


def test_aufgabe_ohne_kurzfassung_nutzt_ziel_und_haken():
    kurz = ld.kurzfassung("**Heute:** alt\n\n**Ziel:** Das Tablet kann mit.\n\n- [x] Schlüssel\n\n## Testkriterien\n- [ ] Fremdes Gerät bekommt nichts\n")
    assert kurz["worum"] == "Das Tablet kann mit." and [s["text"] for s in kurz["plan"]] == ["Schlüssel"]
    assert [s["text"] for s in kurz["test"]] == ["Fremdes Gerät bekommt nichts"]


@pytest.mark.parametrize("text", [None, "", "Nur Text", "## Kurzfassung\n\n## Umfang\n**Worum geht es?** falsch"])
def test_fehlende_kurzfassung(text):
    assert ld.kurzfassung(text) is None


def test_teilweise_und_ueberlange_kurzfassung():
    kurz = ld.kurzfassung("### Kurzfassung\n**Worum geht es?** " + "lang " * 200 + "\n" + "- [ ] Schritt\n" * 20)
    assert kurz["davon"] == "" and len(kurz["plan"]) == 7
    assert len(kurz["worum"]) <= 280 and kurz["worum"].endswith("…")


def test_liste_reicht_nur_die_kurzfassung_weiter(tmp_path):
    antwort = json.dumps([{"number": 7, "title": "T", "body": VOLL, "labels": [], "url": ""}])
    eintrag = ld.issues_lesen(tmp_path, lambda args, cwd: antwort, uhr=lambda: 1.0)[0]
    assert eintrag["kurz"]["worum"].startswith("Das Shuttle") and "body" not in eintrag and "Vorrede" not in json.dumps(eintrag)


def _node(code: str):
    if shutil.which("node") is None:
        pytest.skip("node fehlt")
    js = leitwarte_ui.render_js()
    fn = js[js.index("  function issueNr("):js.index("  function detailZeigen(")]
    kurz_titel = next(z for z in js.splitlines() if z.startswith("  function kurzTitel("))
    lauf = subprocess.run(["node", "-"], input="""
      var texte = []; function knoten(tag, text, eltern, klasse) { if (text) { texte.push(text); } return { children: [] }; }
      var board = { issues: [{ nummer: 5, titel: "Alpha v0.1.5: Fünf" }, { nummer: 6, titel: "Alpha v0.1.6: Sechs" }, { nummer: 8, titel: "Acht" }] };
      function wartend() { return [5, 6, 8]; } function begonneneIssues() { return { 6: true }; }
    """ + fn + kurz_titel + code, capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert lauf.returncode == 0, lauf.stderr[-800:]
    return json.loads(lauf.stdout.strip().splitlines()[-1])


def test_karte_zeigt_ziel_plan_stand_und_naechstes():
    texte = _node("""
      kurzZeigen({}, { nummer: 5, kurz: { worum: "W", davon: "D", plan: [{ text: "a", fertig: true }, { text: "b", fertig: false }] } }, "alpha", "testet");
      console.log(JSON.stringify(texte));""")
    assert texte == ["Worum geht es?", "W", "Was hast du davon?", "D", "Plan · 1 von 2 erledigt", "✓ a", "○ b",
                     "Jetzt gerade", "testet", "Danach", "#8 Acht"]      # #6 läuft schon und kommt nicht als Nächstes


def test_ohne_kurzfassung_steht_es_da_und_der_stand_bleibt():
    texte = _node("""kurzZeigen({}, { nummer: 8, kurz: null }, "alpha", "Wartet"); console.log(JSON.stringify(texte));""")
    assert texte == ["Für diese Aufgabe gibt es noch keine Kurzfassung.", "Jetzt gerade", "Wartet"]


def test_karte_bleibt_im_fenster_und_ist_scrollbar():
    html = leitwarte_ui.render_html()
    regel = html[html.index("    #detailkarte {"):]
    regel = regel[:regel.index("}")]
    assert "bottom:10px" in regel and "max-height:calc(100vh - 150px)" in regel and "overflow:auto" in regel


def test_ohne_eigene_sortierung_gilt_die_geplante_version(tmp_path, monkeypatch):
    monkeypatch.setattr(issue_reihenfolge.issue_thema, "laden", lambda *a: {})
    titel = {5: "Alpha: ohne Version", 6: "Alpha v0.10.9: B", 7: "Alpha v0.9.0: A", 8: "Alpha v0.10.10: C"}
    board = {"themen": [{"thema": "alpha"}], "worktrees": [],
             "issues": [{"nummer": n, "titel": t, "labels": ["projekt:alpha"]} for n, t in titel.items()]}
    pfad = tmp_path / "folge.sqlite"
    assert issue_reihenfolge.lesen(board, pfad) == {"alpha": [7, 6, 8, 5]}
    assert issue_reihenfolge.tauschen(board, 6, 8, pfad) == {"alpha": [7, 8, 6, 5]}     # eigene Sortierung gewinnt
    assert issue_reihenfolge.lesen(board, pfad) == {"alpha": [7, 8, 6, 5]}
