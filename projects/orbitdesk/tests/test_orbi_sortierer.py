"""Tests für den Orbi Sprach-Sortierer & Multi-Harness-Verteiler (`orbi_sortierer.py`, M5a)."""
from __future__ import annotations

from pathlib import Path

import pytest

from orbitdesk import chat_nachricht, entscheidungen, orbi_sortierer, ziele


@pytest.fixture()
def daten_umgebung(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    ordner = tmp_path / "daten"
    ordner.mkdir()
    monkeypatch.setattr("orbitdesk.signale.daten_ordner", lambda: ordner)
    return ordner


def test_gemischte_ansage_sortieren_und_als_karten_ablegen(daten_umgebung: Path) -> None:
    ansage = (
        "Bei typeFREE bitte noch den Hotkey prüfen. "
        "Für Weiterbildung neues Goal: Kursmodul 3 diese Woche fertigstellen. "
        "Und irgendwas ohne Projektname einfach mal prüfen."
    )
    vorschlaege = orbi_sortierer.sortieren(
        ansage,
        bekannte_themen={"typefree", "weiterbildung", "orbitdesk"},
        verfuegbarkeit_fn=lambda: {"agy": "frei"},
    )
    assert len(vorschlaege) == 3
    assert vorschlaege[0].thema == "typefree"
    assert vorschlaege[0].typ == "auftrag_an_chat"
    assert vorschlaege[1].thema == "weiterbildung"
    assert vorschlaege[1].typ == "goal_setzen"
    assert vorschlaege[2].typ == "unklar"
    assert vorschlaege[2].thema is None

    pfad = daten_umgebung / "entscheidungen.json"
    abgelegt = orbi_sortierer.als_entscheidungskarten(vorschlaege, pfad=pfad)
    assert len(abgelegt["karten"]) == 2
    assert len(abgelegt["unklar"]) == 1
    offene = entscheidungen.offene_lesen(pfad=pfad)
    assert len(offene) == 2
    assert {k.thema for k in offene} == {"typefree", "weiterbildung"}
    assert any(k.kategorie == "goal_vorschlag" for k in offene)


def test_sensible_themen_und_prompt_injection_fail_closed(daten_umgebung: Path) -> None:
    # Sensibler Kontext im externen Kanal -> sofort abgelehnt!
    with pytest.raises(orbi_sortierer.SortierFehler, match="Sensibler Kontext"):
        orbi_sortierer.sortieren(
            "Bei personal-ai-agent bitte die privaten Notizen prüfen.",
            bekannte_themen={"personal-ai-agent", "orbitdesk"},
            erlaube_sensibel=False,
        )

    # Mit erlaube_sensibel=True (nur lokal Hermes) -> Ziel-Harness hart auf hermes gepinnt!
    sens = orbi_sortierer.sortieren(
        "Bei personal-ai-agent bitte die lokalen Tests prüfen.",
        bekannte_themen={"personal-ai-agent"},
        verfuegbarkeit_fn=lambda: {"claude": "frei", "codex": "frei", "agy": "frei"},
        erlaube_sensibel=True,
    )
    assert len(sens) == 1
    assert sens[0].thema == "personal-ai-agent"
    assert sens[0].ziel_harness == "hermes"

    # Prompt-Injection durch LLM-Vorsortierung (unbekannter Typ / Secret / >10 Elemente) -> abgelehnt!
    with pytest.raises(orbi_sortierer.SortierFehler, match="Unbekannter Vorschlagstyp"):
        orbi_sortierer.sortieren(
            "Bei orbitdesk testen.",
            bekannte_themen={"orbitdesk"},
            zerlegen_fn=lambda _t: [{"typ": "shell_exec", "thema": "orbitdesk", "inhalt": "rm -rf /"}],
        )

    with pytest.raises(orbi_sortierer.SortierFehler, match="Höchstens"):
        orbi_sortierer.sortieren(
            "Viele Punkte.",
            bekannte_themen={"orbitdesk"},
            zerlegen_fn=lambda _t: [{"typ": "auftrag_an_chat", "thema": "orbitdesk", "inhalt": f"Punkt {i}"} for i in range(11)],
        )


def test_ausfuehrung_niemals_ohne_bestaetigung_und_ziel_speicherung(daten_umgebung: Path) -> None:
    vorschlaege = orbi_sortierer.sortieren(
        "Für OrbitDesk neues Goal: M5 sauber fertigstellen. Bei OrbitDesk bitte die Tests ausführen.",
        bekannte_themen={"orbitdesk"},
        verfuegbarkeit_fn=lambda: {"agy": "frei"},
    )
    # Ohne bestaetigt=True -> immer fail-closed!
    with pytest.raises(orbi_sortierer.SortierFehler, match="Freigabe"):
        orbi_sortierer.vorschlag_ausfuehren(vorschlaege[0], bestaetigt=False)

    # Mit bestaetigt=True -> Goal wird in ziele.py gespeichert
    erg_goal = orbi_sortierer.vorschlag_ausfuehren(vorschlaege[0], bestaetigt=True)
    assert erg_goal["ok"] is True
    assert erg_goal["status"] == "goal_gespeichert"
    gespeichert = ziele.goal_lesen("orbitdesk")
    assert gespeichert is not None and "M5 sauber fertigstellen" in gespeichert.zieltext

    # Mit bestaetigt=True -> Auftrag wird an gebundenen Zielchat gesendet
    gesendet: list[tuple[str, str, str, str]] = []

    def fake_senden(w, k, t, n):
        gesendet.append((w, k, t, n))
        return chat_nachricht.SendeErgebnis(ok=True, status="zugestellt", harness=w, sitzung_id=k, meldung="ok")

    erg_chat = orbi_sortierer.vorschlag_ausfuehren(
        vorschlaege[1],
        bestaetigt=True,
        ziel_chat_fn=lambda _t, _h: {"werkzeug": "agy", "kennung": "conv-abc"},
        senden_fn=fake_senden,
    )
    assert erg_chat["ok"] is True
    assert erg_chat["status"] == "zugestellt"
    assert len(gesendet) == 1
    assert "Tests ausführen" in gesendet[0][3]
