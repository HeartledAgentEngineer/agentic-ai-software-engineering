"""#200: Nach einem Merge die nächste Aufgabe starten, Reihenfolge der Programme je Projekt. Kein echter Chat, kein GitHub."""
from __future__ import annotations

import json
from dataclasses import replace

import pytest

from orbitdesk import folge_dienst as fd, folgestart as fs, issue_reihenfolge as ir, kaskade, leitwarte_bindung as lb
from orbitdesk import leitwarte_steuerung as ls, leitwarte_ui, matrix_konfiguration as mk, projekt_folge as pf
from orbitdesk import uebersicht_modell as um

ZIEL = ("claude", "chat-eins")


@pytest.fixture(autouse=True)
def ablage(tmp_path, monkeypatch):
    monkeypatch.setattr(ir, "PFAD", tmp_path / "folge.sqlite")
    monkeypatch.setattr(fs.chat_inspektor, "ist_sensibles_thema", lambda t: t == "geheim")


def _pr(nummer, issue, projekt="probe", zeit="2099-01-01T10:00:00Z", **kw):
    return {"number": nummer, "headRefName": f"feat/{projekt}-teil-{issue}", "headRefOid": "a" * 40, "mergedAt": zeit,
            "isCrossRepository": False, "closingIssuesReferences": [{"number": issue}], **kw}


def _merge(*prs):
    return fd.nach_merge(None, lambda *_: json.dumps(prs))


# --- Vormerken nach dem Merge ------------------------------------------------------------------------------

def test_ohne_schalter_kein_abruf_und_kein_auftrag():
    assert fd.nach_merge(None, lambda *_: pytest.fail("kein GitHub-Abruf")) == [] and not fs.status()


def test_merge_nach_dem_einschalten_merkt_genau_einmal_vor():
    pf.weiter_setzen("probe", True)
    assert _merge(_pr(8, 1)) == ["probe"] and _merge(_pr(8, 1)) == []
    f = fs.status()["probe"]
    assert (f["pr"], f["issue"], f["ziel"], f["phase"], f["auto"]) == (8, 1, None, "offen", True)
    assert not fs.sperrt(f) and fs.sperrt({"phase": "offen"}) and fs.sperrt({**f, "phase": "versand"}) and not fs.sperrt(None)


@pytest.mark.parametrize("pr", [_pr(8, 1, zeit="2020-01-01T10:00:00Z"), _pr(8, 1, projekt="andere"), _pr(8, 1, isCrossRepository=True),
                                _pr(8, 1, closingIssuesReferences=[]), _pr(8, 1, closingIssuesReferences=[{"number": 1}, {"number": 2}]),
                                _pr(8, 1, closingIssuesReferences=[{"number": 5}])])
def test_alte_fremde_und_unklare_merges_loesen_nichts_aus(pr):
    pf.weiter_setzen("probe", True)
    assert _merge(pr) == [] and not fs.status()


def test_neuerer_merge_ersetzt_den_wartenden_und_erledigt_den_unquittierten():
    pf.weiter_setzen("probe", True)
    _merge(_pr(8, 1))
    assert _merge(_pr(8, 1), _pr(9, 2, zeit="2099-01-02T10:00:00Z")) == ["probe"] and fs.status()["probe"]["pr"] == 9
    with fs._db() as db:
        db.execute("UPDATE folgestart SET phase='versand',ziel=3 WHERE pr=9")
    assert _merge(_pr(10, 7, zeit="2099-01-03T10:00:00Z")) == []          # fremde Aufgabe: der Versand bleibt offen
    assert _merge(_pr(11, 3, zeit="2099-01-04T10:00:00Z")) == ["probe"] and fs.status()["probe"]["pr"] == 11


def test_ausschalten_und_start_von_hand_nehmen_nur_wartendes_zurueck():
    pf.weiter_setzen("probe", True)
    _merge(_pr(8, 1))
    pf.weiter_setzen("probe", False)
    assert not fs.status() and pf.weiter() == {}
    pf.weiter_setzen("probe", True)
    assert _merge(_pr(8, 1)) == []                                         # derselbe Merge zählt nie zweimal
    _merge(_pr(9, 2, zeit="2099-01-02T10:00:00Z"))
    with fs._db() as db:
        db.execute("UPDATE folgestart SET phase='versand',ziel=3 WHERE pr=9")
    assert not fs.zuruecknehmen("probe") and fs.status()["probe"]["phase"] == "versand"


def test_manuelle_freigabe_bleibt_unberuehrt():
    fs.vormerken(projekt="probe", pr=7, issue=1, stand="a" * 40, autoren=["gpt-6-sol"], pruefer="deepseek-v4.1-flash", urteil="FREI", erlaubt=[2])
    pf.weiter_setzen("probe", True)
    assert _merge(_pr(8, 1)) == [] and fs.status()["probe"]["pr"] == 7 and "auto" not in fs.status()["probe"]
    assert not fs.zuruecknehmen("probe")


# --- Reservieren und Senden --------------------------------------------------------------------------------

def _board(**kw):
    return {"issues": [{"nummer": n, "labels": ["projekt:probe"]} for n in (2, 3)], "aktivitaet": [],
            "worktrees": [{"name": "wt-probe", "branch": "", "projekt": ""}],
            "gelandet": [{"nummer": 8, "projekt": "probe", "branch": "feat/probe-teil-1"}], **kw}


def _takt(board, gesendet):
    def stand(r):
        r["bindung"] = ZIEL
        return board
    fs.takt(stand, lambda r, nr: gesendet.append(nr) or "zugestellt")


def test_oberste_aufgabe_wird_einmal_gesendet():
    pf.weiter_setzen("probe", True)
    _merge(_pr(8, 1))
    ir.verschieben(_board(), 3, 2)
    gesendet = []
    for _ in range(3):
        _takt(_board(), gesendet)
    assert gesendet == [3] and fs.status()["probe"]["ziel"] == 3


def test_volle_grenze_wartet_und_laeuft_danach_weiter():
    pf.weiter_setzen("probe", True)
    pf.aendern({"grenze": 1})
    _merge(_pr(8, 1))
    gesendet = []
    _takt(_board(aktivitaet=[{"thema": "andere", "harness": "Codex"}]), gesendet)
    assert not gesendet and "genug Projekte" in fs.status()["probe"]["text"]
    _takt(_board(), gesendet)
    assert gesendet == [2]


def test_zwei_projekte_laufen_nebeneinander():
    for p, pr in (("probe", 8), ("zwei", 9)):
        pf.weiter_setzen(p, True)
        assert fs.automatisch_vormerken(p, pr, 1, "a" * 40)
    board = _board()
    board["issues"].append({"nummer": 20, "labels": ["projekt:zwei"]})
    board["worktrees"].append({"name": "wt-zwei", "branch": "", "projekt": ""})
    board["gelandet"].append({"nummer": 9, "projekt": "zwei", "branch": "feat/zwei-teil-1"})
    gesendet = []
    _takt(board, gesendet)
    assert sorted(gesendet) == [2, 20]


@pytest.mark.parametrize("zustand, text", [(kaskade.LIMIT, "Claude Code ist im Limit"), (kaskade.UNBEKANNT, "nicht messbar"), (kaskade.FREI, "")])
def test_nur_mit_frischer_messung(monkeypatch, zustand, text):
    monkeypatch.setattr(fd.kaskade, "alle_verfuegbarkeiten", lambda **_: {"claude": kaskade.HarnessStand("claude", zustand)})
    if text:
        with pytest.raises(fs.Warten, match=text):
            fd._frei("claude", "probe")
    else:
        fd._frei("claude", "probe")


def test_bindung_ohne_globale_automatik_nur_mit_projektschalter(monkeypatch, tmp_path):
    monkeypatch.setattr(fd.anzeige, "automatik_an", lambda: False)
    monkeypatch.setattr(fd.paare, "lesen", lambda: [])
    monkeypatch.setattr(fd.besitz, "lesen", lambda _: "marke")
    monkeypatch.setattr(fd.besitz, "besitzer", lambda _: "claude")
    monkeypatch.setattr(fd.chat_inspektor, "gebundene_sitzung", lambda *a, **k: ZIEL)
    with pytest.raises(fs.Warten, match="nicht freigegeben"):
        fd._bindung(tmp_path, "probe")
    pf.weiter_setzen("probe", True)
    _merge(_pr(8, 1))
    assert fd._bindung(tmp_path, "probe") == ZIEL
    with pytest.raises(fs.Warten):
        fd._bindung(tmp_path, "geheim")


def test_sensibles_projekt_startet_nie_von_allein():
    pf.weiter_setzen("geheim", True)
    assert _merge(_pr(8, 1, projekt="geheim")) == []
    with pytest.raises(ValueError):
        fs.automatisch_vormerken("geheim", 8, 1, "a" * 40)


def test_wartender_automatischer_auftrag_sperrt_den_handstart_nicht():
    board = _board(themen=[{"thema": "probe"}], folgestarts={"probe": {"phase": "offen", "auto": True}})
    assert lb.issue_stand(board)["karten"]["2"]["startklar"] is True
    board["folgestarts"]["probe"]["phase"] = "versand"
    assert "Kein zweiter Start" in lb.issue_stand(board)["karten"]["2"]["grund"]


# --- Einstellungen --------------------------------------------------------------------------------------------

def _snap(tmp_path):
    z = um.ThemaZeile(thema="probe", master=um.MASTER_TEXTE["kontingent"], besitz="", pruefer="Automatisch", ausfuehrer="Workflow",
                      auto="", master_wert="kontingent")
    return replace(um.leer("test"), repo=tmp_path, schreiben=True, schreib_hinweis="", wechsel_pruefbar=True, themen=(z, replace(z, thema="geheim")))


def test_schalter_fragt_erst_und_speichert_dann(tmp_path):
    def aufnehmen():
        return _snap(tmp_path)
    frage = ls.ausfuehren({"art": "weiter", "thema": "probe", "wert": True}, aufnehmen)
    assert frage["wartet"] and "Kontingent" in frage["frage"] and pf.weiter() == {}
    assert ls.ausfuehren({"art": "weiter", "thema": "probe", "wert": True, "bestaetigt": True}, aufnehmen)["ok"]
    themen = {t["thema"]: t for t in ls.stand(aufnehmen, lambda: [], dict)["themen"]}
    assert themen["probe"]["weiter"] is True and themen["geheim"]["weiter"] is None
    with pytest.raises(ls.SteuerFehler, match="nie von allein"):
        ls.ausfuehren({"art": "weiter", "thema": "geheim", "wert": True, "bestaetigt": True}, aufnehmen)


def test_reihenfolge_der_programme_wirkt_in_der_uebergabe(tmp_path):
    def aufnehmen():
        return _snap(tmp_path)
    wert = ["agy", "claude", "hermes", "codex"]
    assert ls.ausfuehren({"art": "programme", "thema": "probe", "wert": wert, "bestaetigt": True}, aufnehmen)["ok"]
    assert list(mk.kaskade_reihenfolge("probe")) == wert and mk.kaskade_reihenfolge("andere") == mk.STANDARD_KASKADE
    assert ls.stand(aufnehmen, lambda: [], dict)["themen"][0]["programme"] == wert
    for falsch in ([], "claude", ["claude", "claude"], ["fremd"], [1]):
        with pytest.raises(ls.SteuerFehler):
            ls.ausfuehren({"art": "programme", "thema": "probe", "wert": falsch, "bestaetigt": True}, aufnehmen)
    with pytest.raises(ls.SteuerFehler, match="Hermes"):
        ls.ausfuehren({"art": "programme", "thema": "geheim", "wert": wert}, aufnehmen)


def test_oberflaeche_zeigt_schalter_reihenfolge_und_wartegrund():
    js = leitwarte_ui.render_js()
    for teil in ('"Nach einer Aufgabe die nächste starten"', "programmFolge(eltern, t)", '"Nächste Aufgabe: " + (f.satz || f.text)', '"↻ Automatik "'):
        assert teil in js, teil
