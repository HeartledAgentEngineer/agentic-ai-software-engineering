"""#367: Ein alter Stand sperrt den Start nicht mehr; ein belegter oder unprüfbarer Arbeitsbaum schon."""
from types import SimpleNamespace

import pytest

from orbitdesk import leitwarte_bindung as lb, leitwarte_daten, leitwarte_orbi as lo, leitwarte_ui, mobile_server


def board(**mehr):
    return {"themen": [{"thema": "alpha"}], "worktrees": [dict(name="wt-alpha", branch="", projekt="")], "fehler": [],
            "issues": [{"nummer": 5, "titel": "Fünf", "labels": ["projekt:alpha"], "url": ""}], **mehr}


def karte(b):
    return lb.issue_stand(b)["karten"]["5"]


def starten(b, harness="codex"):
    aufrufe = []

    def vorschlag(aeusserung, roh, satz):
        aufrufe.append(roh[0]["args"]["nachricht"])
        return {"antwort": "Soll ich?", "wartet": True}
    return lo.starten(5, harness, board=b, vorschlagen_fn=vorschlag), aufrufe


@pytest.mark.parametrize("alt", [dict(fehler=["issues: TimeoutExpired"]), dict(fehler=["Reihenfolge: unklar"]), dict(stand_alter_s=300)])
def test_alter_stand_ist_hinweis_statt_sperre(alt):
    k = karte(board(**alt))
    assert k["startklar"] and not k["grund"] and "Starten geht trotzdem" in k["hinweis"]
    erg, aufrufe = starten(board(**alt))
    assert erg["wartet"] and len(aufrufe) == 1              # gesendet wird weiter erst nach „Ja“
    assert erg["antwort"].startswith(k["hinweis"])


def test_frischer_stand_ohne_hinweis():
    assert karte(board())["startklar"] and not karte(board())["hinweis"]
    assert starten(board())[0]["antwort"] == "Soll ich?"


@pytest.mark.parametrize("sperre", [
    dict(worktrees=[dict(name="wt-alpha", branch="feat/alpha-x-4", projekt="alpha")]),
    dict(fehler=["worktrees: OSError"]),
    dict(folgestarts={"alpha": {}}),
])
def test_belegt_oder_nicht_pruefbar_bleibt_gesperrt(sperre):
    b = board(stand_alter_s=300, **sperre)
    k = karte(b)
    assert not k["startklar"] and k["grund"] and not k["hinweis"]
    with pytest.raises(lo.FrageFehler):
        starten(b)


@pytest.mark.parametrize("harness", ["auto", "codex"])
def test_auftrag_beginnt_mit_der_bestandspruefung(harness):
    text = starten(board(), harness)[1][0]
    assert text.index("starte sofort den Branch") < text.index("Prüfe dann den Bestand") < text.index("Prüfbefehl grün")
    for teil in ("noch offen", "schon erledigt", "Restarbeit", "neues Issue"):
        assert teil in text


def test_frisch_gelesene_arbeitsbaeume_heben_nur_diesen_fehler_auf(monkeypatch):
    baeume = [dict(name="wt-alpha", branch="", projekt="")]
    monkeypatch.setattr(leitwarte_daten, "worktrees_lesen", lambda *a, **k: baeume)
    server = SimpleNamespace(signale=None, board_vorhalter=object(),
                             board_fn=lambda: board(fehler=["worktrees: OSError", "issues: TimeoutExpired"]))
    stand = mobile_server._OrbitDeskHandler._auftragsstand(SimpleNamespace(server=server))
    assert stand["fehler"] == ["issues: TimeoutExpired"] and karte(stand)["startklar"]


def test_karte_zeigt_den_hinweis_ueber_dem_startknopf():
    js = leitwarte_ui.render_js()
    assert "if (frei.s.hinweis) { knoten(\"div\", frei.s.hinweis, k, \"starthinweis\"); }" in js
    assert ".starthinweis" in leitwarte_ui.render_html()
