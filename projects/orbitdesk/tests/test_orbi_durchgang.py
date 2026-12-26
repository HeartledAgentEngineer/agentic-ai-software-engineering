"""#439: Mit Orbi Issues und Pull Requests durchgehen – vorlesen, zeigen, ändern erst nach „ja“."""
from __future__ import annotations

import pytest

from orbitdesk import (beschreibung, chat_inspektor, chat_mitlesen, issue_reihenfolge, leitwarte_anruf, leitwarte_daten, leitwarte_orbi,
                             leitwarte_ui, orbi_durchgang as od, orbi_sitzung, sprach_agent)

TEXTE = {("issue", 11): ("Alpha v0.1: Suche", "Die **Suche** findet alles.\n\n- [x] Feld\n- [ ] Treffer [Doku](https://x.test/a)"),
         ("issue", 12): ("Alpha v0.2: Sparmodus", "Spart Strom. Spart Geld."), ("issue", 13): ("Alpha v0.3: Export", ""),
         ("issue", 21): ("Beta v0.1: Bild", "Bild größer."), ("pr", 81): ("feat(beta): Bild", "Closes #21")}


@pytest.fixture
def welt(monkeypatch, tmp_path):
    monkeypatch.setattr(chat_inspektor, "ist_sensibles_thema", lambda t: t == "geheim")
    monkeypatch.setattr(issue_reihenfolge, "PFAD", tmp_path / "folge.sqlite")
    monkeypatch.setattr(leitwarte_daten, "repo_wurzel", lambda: tmp_path)
    monkeypatch.setattr(leitwarte_daten, "github_verwerfen", lambda repo: None)
    monkeypatch.setattr(sprach_agent, "kontext_neu_anstossen", lambda: None)

    class W:
        texte = dict(TEXTE)
        gespeichert: list = []
        board = dict(stand_alter_s=1, fehler=[], worktrees=[], gelandet=[], belegungen={}, themen=[],
                     prs=[dict(nummer=81, projekt="beta", titel="Bild"), dict(nummer=99, projekt="geheim", titel="x")],
                     issues=[dict(nummer=n, titel=t[0], labels=["projekt:" + ("alpha" if n < 20 else "beta")]) for (a, n), t in TEXTE.items() if a == "issue"],
                     issue_stand=dict(projekte={"alpha": 3, "beta": 1}))
    w = W()
    w.gespeichert = []

    def lesen(art, nr, **k):
        titel, text = w.texte[(art, nr)]
        return dict(art=art, nummer=nr, titel=titel, text=text, fassung=titel + text)

    def speichern(art, nr, *, titel, text, fassung, **k):
        if fassung != lesen(art, nr)["fassung"]:
            raise beschreibung.Konflikt(lesen(art, nr))
        w.gespeichert.append((art, nr, titel, text))
        w.texte[(art, nr)] = (titel, text)
        return lesen(art, nr)
    monkeypatch.setattr(beschreibung, "lesen", lesen)
    monkeypatch.setattr(beschreibung, "speichern", speichern)
    s = orbi_sitzung.Sitzung()
    monkeypatch.setattr(orbi_sitzung, "_SITZUNG", s)
    monkeypatch.setattr(s, "_roh_vom_modell", lambda *a, **k: pytest.fail("kein Modell"))
    w.s = s
    w.frage = lambda t: leitwarte_orbi.frage(t, board_fn=lambda: w.board)
    return w


@pytest.mark.parametrize("satz, nummern", [
    ("Geh die Issues von Alpha mit mir durch", [11, 12, 13]), ("Lass uns die Pull Requests durchgehen", [81]), ("Zeig mir #12", [12]),
    ("Zeig mir Pull Request 81", [81]), ("Können wir mal die Aufgaben der Reihe nach durchgehen?", [11, 12, 13, 21]), ("Die Issues bei Beta bitte durchgehen", [21]),
])
def test_beginn(welt, satz, nummern):
    assert [p["nummer"] for p in od.wunsch(satz, welt.board)["punkte"]] == nummern


@pytest.mark.parametrize("satz", ["Was macht Alpha?", "Wie viele Issues sind durch?", "Schließe Issue 12", "Welche Pull Requests sind durch?", "ja", "Setz #12 nach vorne"])
def test_anderes_beginnt_keinen_durchgang(welt, satz):
    assert od.wunsch(satz, welt.board) is None


def test_unbekanntes_projekt_und_nummer_werden_nicht_geraten(welt):
    assert "Welches Projekt" in welt.frage("Geh die Issues von Klotz durch")["antwort"]
    assert "finde ich" in welt.frage("Zeig mir #99")["antwort"]        # sensibel: wie nicht vorhanden


def test_vorlesen_weiter_zurueck_ende(welt):
    erg = welt.frage("Geh die Issues von Alpha mit mir durch")
    assert erg["antwort"] == ("1 von 3: Issue #11: Alpha v0.1: Suche.\nDie Suche findet alles. Feld. Treffer Doku.\n1 von 2 Punkten sind abgehakt.\nPasst das so?")
    assert erg["zeigen"] | {"nr": 0} == dict(art="issue", nummer=11, projekt="alpha", titel="Alpha v0.1: Suche", nr=0) and "wartet" not in erg
    assert "2 von 3: Issue #12" in welt.frage("Ja, passt so")["antwort"]
    assert "1 von 3" in welt.frage("zurück")["antwort"]
    welt.frage("weiter")
    assert "Noch keine Beschreibung." in welt.frage("weiter")["antwort"]
    erg = welt.frage("passt")
    assert "Wir sind durch" in erg["antwort"] and erg["zeigen"]["art"] == "zu" and welt.s.durchgang is None and welt.gespeichert == []


def test_diktat_wird_vorgelesen_und_erst_nach_ja_gespeichert(welt):
    welt.frage("Zeig mir #12")
    erg = welt.frage("Ergänze: gilt auch für den Ton")
    assert "Am Ende ergänze ich: „Gilt auch für den Ton“" in erg["antwort"] and "öffentlich" in erg["antwort"] and erg["wartet"]
    assert erg["zeigen"]["entwurf"]["text"].endswith("Gilt auch für den Ton") and welt.gespeichert == []
    welt.frage("Titel: Alpha v0.2: Stromsparen")
    assert "gespeichert" in welt.frage("ja")["antwort"]
    assert welt.gespeichert == [("issue", 12, "Alpha v0.2: Stromsparen", "Spart Strom. Spart Geld.\n\nGilt auch für den Ton")]


def test_nein_und_andere_frage_verwerfen_den_vorschlag(welt):
    welt.frage("Zeig mir #12")
    welt.frage("Ersetze Geld durch Zeit.")
    assert "Verworfen" in welt.frage("nein")["antwort"]
    welt.frage("Ersetze Geld durch Zeit.")
    assert "wartet" not in welt.frage("Was machen alle?") and welt.s.durchgang.entwurf is None
    welt.frage("ja")
    assert welt.gespeichert == []
    welt.frage("Zeig mir #12")
    welt.frage("Ersetze Geld durch Zeit.")
    welt.s.durchgang.zeit -= od.ENTWURF_S + 1
    assert "abgelaufen" in welt.frage("ja")["antwort"] and welt.gespeichert == []


def test_ersetzen_nur_bei_genau_einer_stelle(welt):
    welt.frage("Zeig mir #12")
    assert "mehrmals" in welt.frage("Ersetze Spart durch Frisst")["antwort"] and "nicht" in welt.frage("Ersetze Banane durch Apfel")["antwort"]
    assert welt.s.durchgang.entwurf is None


def test_fremde_aenderung_wird_nie_ueberschrieben(welt):
    welt.frage("Zeig mir #12")
    welt.frage("Ergänze mehr Text")
    welt.texte[("issue", 12)] = ("Alpha v0.2: Sparmodus", "Von jemand anderem.")
    assert "nichts überschrieben" in welt.frage("ja")["antwort"] and welt.gespeichert == []


def test_reihenfolge_nach_ja(welt):
    welt.frage("Geh die Issues von Alpha durch")
    welt.frage("weiter")
    erg = welt.frage("Nimm das als erstes")
    assert "von Platz 2 auf Platz 1" in erg["antwort"] and erg["wartet"] and issue_reihenfolge.lesen(welt.board)["alpha"] == [11, 12, 13]
    welt.frage("ja")
    assert issue_reihenfolge.lesen(welt.board)["alpha"] == [12, 11, 13]
    welt.frage("nach unten")
    issue_reihenfolge.verschieben(welt.board, 13, 12)
    assert "inzwischen geändert" in welt.frage("ja")["antwort"]
    welt.frage("Zeig mir Pull Request 81")
    assert "nur für Issues" in welt.frage("nach oben")["antwort"]


def test_unlesbarer_eintrag_haelt_den_durchgang_nicht_auf(welt):
    del welt.texte[("issue", 11)]
    assert "nicht lesen" in welt.frage("Geh die Issues von Alpha durch")["antwort"]
    assert "ändere ich nichts" in welt.frage("Ergänze Text")["antwort"] and "Issue #12" in welt.frage("weiter")["antwort"]


def test_zurueckgenommene_aeusserung_bewegt_den_durchgang_nicht_doppelt(welt):
    welt.frage("Geh die Issues von Alpha durch")

    def sag(text, ersetzt=None):
        lauf = orbi_sitzung.neuer_lauf(stt_ms=0)
        lauf.board_fn = lambda: welt.board
        welt.s.antworten(text, lambda s: None, None, lauf=lauf, ersetzt=ersetzt)
        return lauf
    erster = sag("weiter")
    sag("ja weiter", ersetzt=erster)
    assert welt.s.durchgang.punkt["nummer"] == 12


def test_chat_kurz_liest_nur_und_schuetzt_sensibles(welt, monkeypatch):
    gelesen = []
    monkeypatch.setattr(chat_mitlesen, "stand", lambda t, *a, **k: gelesen.append(t) or dict(sitzung="s", harness="claude", beitraege=[
        dict(rolle="agent", text="Alt."), dict(rolle="agent", text="Die **Tests** sind grün. Ich lande jetzt."), dict(rolle="werkzeug", text="x")]))
    antwort = welt.frage("Was macht der Chat von Alpha?")["antwort"]
    assert antwort.startswith("Bei alpha läuft gerade keine Aufgabe.") and antwort.endswith("Die Tests sind grün. Ich lande jetzt.") and "Zuletzt schrieb Claude" in antwort
    assert "bleibt bei Hermes" in welt.frage("Was macht der Chat von geheim?")["antwort"] and gelesen == ["alpha"]
    assert "art" not in welt.s.anzeige and welt.s.verlauf[-1]["nur_lokal"]      # Textfrage: der Bildschirm eines Anrufs bleibt (#475)
    lauf = orbi_sitzung.neuer_lauf()
    lauf.board_fn = lambda: welt.board
    welt.s.antworten("Was macht der Chat von Alpha?", lambda _s: None, lauf=lauf)
    assert welt.s.anzeige["art"] == "projekt"      # im Anruf gefragt


def test_anruf_zeigt_nur_was_in_ihm_besprochen_wird():
    stand = {"nr": 4, "art": "issue", "nummer": 1}
    a = leitwarte_anruf.Anruf(lambda **k: type("S", (), {"anruf_starten": lambda s: None, "anruf_beenden": lambda s: None})(), faden=lambda z: None, anzeige_fn=lambda: stand)
    assert "zeigen" not in a.starten()
    stand = {"nr": 5, "art": "projekt", "projekt": "alpha"}
    assert a.stand()["zeigen"]["projekt"] == "alpha"
    assert "zeigen" not in a.beenden()


def test_oberflaeche():
    js = leitwarte_ui.render_js()
    assert "orbiZeigen(x.d.zeigen, true);" in js and "if (an) { orbiZeigen(d.zeigen); }" in js and "Vorschlag, noch nicht gespeichert" in js
