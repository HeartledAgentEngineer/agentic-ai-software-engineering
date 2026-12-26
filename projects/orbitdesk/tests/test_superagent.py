"""Superagent-Router (W5, Issue #420): Orbi delegiert an den Harness mit freier Kapazität."""
from __future__ import annotations

from pathlib import Path

import pytest

from orbitdesk import chat_nachricht, orbi_planer, superagent
from orbitdesk.kaskade import FREI, LIMIT, UNBEKANNT, HarnessStand

KETTE = ("claude", "codex", "agy", "hermes")


@pytest.fixture(autouse=True)
def daten_env(tmp_path: Path, monkeypatch):
    daten = tmp_path / "daten"
    daten.mkdir()
    monkeypatch.setenv("ORBITDESK_DATEN", str(daten))
    return daten


def _staende(**zustaende: str) -> dict[str, HarnessStand]:
    return {h: HarnessStand(h, zustaende.get(h, UNBEKANNT), max_prozent=40.0) for h in KETTE}


def _bindung(*mit_chat: str):
    return lambda h: (h, f"sid-{h}") if h in mit_chat else None


def test_reihenfolge_master_zuerst_dann_kette():
    assert superagent.reihenfolge("orbitdesk", master="codex", kette=KETTE) == ["codex", "claude", "agy", "hermes"]
    assert superagent.reihenfolge("orbitdesk", master="kontingent", kette=KETTE) == list(KETTE)


def test_master_frei_mit_chat_gewinnt():
    wahl = superagent.ziel_waehlen("orbitdesk", staende=_staende(claude=FREI, codex=FREI), master="claude",
                                   kette=KETTE, bindung=_bindung("claude", "codex"))
    assert (wahl.harness, wahl.sitzung) == ("claude", "sid-claude") and "Master" in wahl.grund


def test_master_im_limit_naechster_freier_harness():
    wahl = superagent.ziel_waehlen("orbitdesk", staende=_staende(claude=LIMIT, codex=FREI), master="claude",
                                   kette=KETTE, bindung=_bindung("claude", "codex"))
    assert wahl.harness == "codex" and "nächster freier Harness" in wahl.grund
    assert wahl.lage["claude"] == LIMIT
    assert "Claude limit (40 % verbraucht)" in wahl.grund and "Codex frei (40 % verbraucht)" in wahl.grund      # #419


def test_unbekannte_messung_ist_nicht_frei():
    wahl = superagent.ziel_waehlen("orbitdesk", staende=_staende(codex=FREI), master="claude", kette=KETTE,
                                   bindung=_bindung("claude", "codex"))
    assert wahl.harness == "codex"


def test_freier_harness_ohne_chat_wird_uebersprungen_und_benannt():
    wahl = superagent.ziel_waehlen("orbitdesk", staende=_staende(codex=FREI), master="claude", kette=KETTE,
                                   bindung=_bindung())
    assert wahl.harness is None and "ohne Chat zu orbitdesk: Codex" in wahl.grund


def test_sensibles_thema_wird_nie_delegiert():
    wahl = superagent.ziel_waehlen("personal-ai-agent", staende=_staende(codex=FREI), master="claude", kette=KETTE,
                                   bindung=_bindung("codex"))
    assert wahl.harness is None and "Hermes" in wahl.grund


def test_planer_auftrag_delegieren_braucht_ja_und_sendet_an_gewaehlten_chat(monkeypatch):
    plan = orbi_planer.validieren(
        [{"werkzeug": "auftrag_delegieren", "args": {"thema": "orbitdesk", "nachricht": "Tests laufen lassen"}}],
        ("orbitdesk",), "lass orbitdesk die Tests laufen")
    assert isinstance(plan, orbi_planer.Plan) and not plan.nur_lesend
    assert "freier Kapazität" in plan.vorlesen()
    monkeypatch.setattr(superagent, "ziel_waehlen",
                        lambda thema: superagent.Wahl("codex", "sid-codex", "Codex (nächster freier Harness)"))
    gesendet = []

    def senden(h, sid, thema, text):
        gesendet.append((h, sid, thema, text))
        return chat_nachricht.SendeErgebnis(True, "zugestellt", h, sid, "Zugestellt.")

    monkeypatch.setattr(chat_nachricht, "senden", senden)
    ausf = orbi_planer.ausfuehren(plan)
    assert gesendet == [("codex", "sid-codex", "orbitdesk", "Tests laufen lassen")]
    assert ausf.ok and "Codex" in ausf.ergebnisse[0][1].text


def test_planer_delegiert_nicht_bei_sensiblem_thema():
    res = orbi_planer.validieren(
        [{"werkzeug": "auftrag_delegieren", "args": {"thema": "personal-ai-agent", "nachricht": "weiter"}}],
        ("personal-ai-agent",), "personal-ai-agent weiter")
    assert isinstance(res, orbi_planer.Rueckfrage) and "sensibel" in res.text.lower()


def test_vorschau_ist_lesend(monkeypatch):
    plan = orbi_planer.validieren([{"werkzeug": "delegieren_vorschau", "args": {"thema": "orbitdesk"}}],
                                  ("orbitdesk",), "wohin ginge ein auftrag zu orbitdesk")
    assert isinstance(plan, orbi_planer.Plan) and plan.nur_lesend
    monkeypatch.setattr(superagent, "ziel_waehlen",
                        lambda thema: superagent.Wahl(None, None, "kein Harness mit freier Kapazität"))
    assert "nicht delegieren" in orbi_planer.ausfuehren(plan).ergebnisse[0][1].text


@pytest.mark.parametrize("werkzeug", ["auftrag_delegieren", "chat_anweisen"])
def test_laengere_nachricht_an_den_chat_wird_angenommen(werkzeug):
    """#449: 500 Zeichen waren für einen Auftrag zu wenig; die Vorschau nennt die volle Länge."""
    def plan(laenge):
        return orbi_planer.validieren([{"werkzeug": werkzeug, "args": {"thema": "orbitdesk", "nachricht": "x" * laenge}}],
                                      ("orbitdesk",), "gib das weiter")
    lang = plan(orbi_planer.NACHRICHT_MAX)
    assert isinstance(lang, orbi_planer.Plan) and lang.schritte[0].args["nachricht"] == "x" * 2000
    assert "ganze Nachricht: 2000 Zeichen" in lang.vorlesen()
    zu_lang = plan(2001)
    assert isinstance(zu_lang, orbi_planer.Rueckfrage)
    assert "2001 Zeichen, erlaubt sind 2000" in zu_lang.text and "nichts geändert" in zu_lang.text


def test_planer_antwort_waechst_nur_mit_langem_auftrag():
    from orbitdesk import orbi_brain
    system = {"role": "system", "content": "s" * 9000}
    assert orbi_brain.antwort_grenze([system, {"role": "user", "content": "kurz"}, {"role": "user", "content": "Setze Claude"}]) == 400
    assert orbi_brain.antwort_grenze([system, {"role": "user", "content": "a"}, {"role": "user", "content": "x" * 2000}]) == 1300
    assert orbi_brain.antwort_grenze([system, {"role": "user", "content": "Setze Claude"}]) == 400
    offen = {"role": "system", "content": orbi_brain.OFFENER_PLAN + "x" * 1500}
    assert orbi_brain.antwort_grenze([system, offen, {"role": "user", "content": "nimm Codex"}]) > 1000
