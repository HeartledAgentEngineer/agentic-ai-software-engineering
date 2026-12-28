"""#475: Orbi bedient OrbitDesk. Zu jedem Knopf ein Satz, Änderungen nur nach „ja“, sensible Projekte nie genannt."""
from types import SimpleNamespace

import pytest

from orbitdesk import issue_reihenfolge, leitwarte_orbi, leitwarte_steuerung, leitwarte_ui, orbi_app, orbi_planer, orbi_sitzung, projekt_folge

BOARD = {"themen": [{"thema": "alpha"}, {"thema": "beta"}, {"thema": "gamma"}]}


@pytest.fixture(autouse=True)
def umgebung(tmp_path, monkeypatch):
    monkeypatch.setattr(issue_reihenfolge, "PFAD", tmp_path / "folge.sqlite")
    monkeypatch.setattr(orbi_app.chat_inspektor, "ist_sensibles_thema", lambda t: t == "geheim")
    marke = orbi_app.BOARD.set(lambda: BOARD)
    yield
    orbi_app.BOARD.reset(marke)


@pytest.fixture
def geschaltet(monkeypatch):
    rufe = []

    def ausfuehren(anfrage):
        rufe.append(anfrage)
        return {"ok": True, "text": "Gemacht."} if anfrage.get("bestaetigt") else {"wartet": True}
    monkeypatch.setattr(leitwarte_steuerung, "ausfuehren", ausfuehren)
    return rufe


SAETZE = [
    ("Orbi, zeig mir bitte die Kosten", "ansicht_oeffnen", {"ansicht": "kosten"}),
    ("Öffne die Hermes-API-Kosten für letzten Monat.", "ansicht_oeffnen", {"ansicht": "kosten", "zeitraum": "letzter_monat"}),
    ("Zeig mir die Kosten von diesem Monat", "ansicht_oeffnen", {"ansicht": "kosten", "zeitraum": "monat"}),
    ("Zeig die Kosten der letzten 48 Stunden", "ansicht_oeffnen", {"ansicht": "kosten", "zeitraum": "h48"}),
    ("Öffne In Arbeit", "ansicht_oeffnen", {"ansicht": "in_arbeit"}),
    ("Zeig mir den Landeplatz", "ansicht_oeffnen", {"ansicht": "landeplatz"}),
    ("Öffne die Einstellungen", "ansicht_oeffnen", {"ansicht": "einstellungen"}),
    ("Zeig mir die offenen Fragen", "ansicht_oeffnen", {"ansicht": "fragen"}),
    ("Zeig, was noch aufzuräumen ist", "ansicht_oeffnen", {"ansicht": "aufraeumen"}),
    ("Zeig die erledigten Aufgaben", "ansicht_oeffnen", {"ansicht": "erledigt"}),
    ("Öffne das Protokoll", "ansicht_oeffnen", {"ansicht": "protokoll"}),
    ("Zeig unser Gespräch", "ansicht_oeffnen", {"ansicht": "gespraech"}),
    ("Öffne das Terminal", "ansicht_oeffnen", {"ansicht": "terminal"}),
    ("Blende die Texte aus", "ansicht_oeffnen", {"ansicht": "texte_aus"}),
    ("Mach die Textkästen wieder an", "ansicht_oeffnen", {"ansicht": "texte_an"}),
    ("Mach die Textkästen an", "ansicht_oeffnen", {"ansicht": "texte_an"}),
    ("Blende Angekommen aus", "ansicht_oeffnen", {"ansicht": "angekommen_aus"}),
    ("Blende Angekommen ein", "ansicht_oeffnen", {"ansicht": "angekommen_an"}),
    ("Mach das Pult klein", "ansicht_oeffnen", {"ansicht": "pult_klein"}),
    ("Mach das Pult groß", "ansicht_oeffnen", {"ansicht": "pult_gross"}),
    ("Schließ das Fenster", "ansicht_oeffnen", {"ansicht": "zu"}),
    ("Aktualisiere die Tafel", "ansicht_oeffnen", {"ansicht": "neu_lesen"}),
    ("Miss die Kontingente neu", "ansicht_oeffnen", {"ansicht": "messen"}),
    ("Zeig mir das Projekt Alpha", "ansicht_oeffnen", {"ansicht": "projekt", "thema": "alpha"}),
    ("Schalte die Automatik ein", "schalter_stellen", {"schalter": "automatik", "wert": "an"}),
    ("Schalte den automatischen Rückweg aus", "schalter_stellen", {"schalter": "rueckweg", "wert": "aus"}),
    ("Schalte Chat mitgeben aus", "schalter_stellen", {"schalter": "chat_mitgeben", "wert": "aus"}),
    ("Schalte den automatischen Programmwechsel für alpha ein", "schalter_stellen", {"schalter": "wechsel", "wert": "an", "thema": "alpha"}),
    ("Schalte nächste Aufgabe starten bei alpha an", "schalter_stellen", {"schalter": "naechste_aufgabe", "wert": "an", "thema": "alpha"}),
    ("Schalte Codex Ziel bei alpha aus", "schalter_stellen", {"schalter": "ziel_nach_limit", "wert": "aus", "thema": "alpha"}),
    ("Schalte Orbis Antworten bei alpha aus", "schalter_stellen", {"schalter": "orbi_antwortet", "wert": "aus", "thema": "alpha"}),
    ("Schalte Pull Requests zu Ende bringen für alpha an", "schalter_stellen", {"schalter": "pull_requests", "wert": "an", "thema": "alpha"}),
    ("Schalte Weiter, sobald frei bei alpha an", "schalter_stellen", {"schalter": "weiter_wenn_frei", "wert": "an", "thema": "alpha"}),
    ("Stell die Wechsel-Schwelle auf 90 Prozent", "schalter_stellen", {"schalter": "schwelle", "wert": "90"}),
    ("Lass höchstens zwei Projekte gleichzeitig arbeiten", "schalter_stellen", {"schalter": "gleichzeitig", "wert": "2"}),
    ("Setze das Standard-Programm auf Codex", "schalter_stellen", {"schalter": "standard_programm", "wert": "codex"}),
    ("Setze die Reihenfolge für alpha auf Claude, Codex, dann Antigravity", "schalter_stellen",
     {"schalter": "reihenfolge", "wert": "claude codex dann antigravity", "thema": "alpha"}),
    ("Schieb das Projekt beta ganz nach oben", "projekt_verschieben", {"projekt": "beta", "platz": "anfang"}),
    ("Schieb das Projekt beta hinter gamma", "projekt_verschieben", {"projekt": "beta", "platz": "nach", "bezug": "gamma"}),
    ("Schieb Aufgabe 12 vor Aufgabe 10", "aufgabe_verschieben", {"nummer": "12", "platz": "vor", "bezug": "10"}),
    ("Setze Issue #12 ans Ende", "aufgabe_verschieben", {"nummer": "12", "platz": "ende"}),
    ("Schieb das Projekt Personal AI Agent vor document_automation", "projekt_verschieben",
     {"projekt": "personal ai agent", "platz": "vor", "bezug": "document_automation"}),
    ("Was kostet Hermes?", None, None),
    ("Schalte nicht die Automatik ein", None, None),
    ("Erzähl mir was über Automatik", None, None),
]


@pytest.mark.parametrize("satz, werkzeug, args", SAETZE)
def test_zu_jedem_knopf_gibt_es_einen_satz(satz, werkzeug, args):
    assert orbi_app.erkennen(satz) == (None if werkzeug is None else {"werkzeug": werkzeug, "args": args})


def test_jede_ansicht_und_jeder_schalter_hat_satz_und_oberflaeche():
    gehoert = [orbi_app.erkennen(s) for s, *_ in SAETZE]
    args = [r["args"] for r in gehoert if r]
    assert {a["ansicht"] for a in args if "ansicht" in a} == set(orbi_app.ANSICHTEN)
    assert {a["schalter"] for a in args if "schalter" in a} == set(orbi_app.SCHALTER)
    js = leitwarte_ui.render_js()
    teil = js[js.index("function ansichtZeigen("):js.index("function orbiZeigen(")]
    assert all(f'"{name}"' in teil for name in orbi_app.ANSICHTEN if name not in ("projekt", "zu"))


def _plan(satz, themen=("alpha", "beta", "geheim")):
    return orbi_planer.validieren([orbi_app.erkennen(satz)], list(themen), satz)


def test_schalter_erst_pruefen_dann_vorlesen_dann_ausfuehren(geschaltet):
    plan = _plan("Schalte nächste Aufgabe starten bei alpha an")
    assert not plan.nur_lesend and "verbraucht Kontingent" in plan.vorlesen() and plan.vorlesen().endswith("Passt das?")
    assert geschaltet == [{"art": "weiter", "wert": True, "thema": "alpha"}]      # nur die Rückfrage, nichts geschaltet
    assert orbi_planer.ausfuehren(plan).text() == "Gemacht."
    assert geschaltet[1:] == [{"art": "weiter", "wert": True, "thema": "alpha", "bestaetigt": True}]


def test_reihenfolge_und_zahlen_werden_uebersetzt(geschaltet):
    plan = _plan("Setze die Reihenfolge für alpha auf Claude, Codex, dann Antigravity")
    assert geschaltet[0]["wert"] == ["claude", "codex", "agy"] and "Claude, dann Codex, dann Antigravity" in plan.vorlesen()
    _plan("Stell die Schwelle auf 90")
    assert geschaltet[1] == {"art": "schwelle", "wert": 90}
    assert isinstance(_plan("Setze das Standard-Programm auf Kaffee"), orbi_planer.Rueckfrage)


def test_ablehnung_aus_der_steuerung_kommt_vor_dem_vorlesen(monkeypatch):
    def nein(_anfrage):
        raise leitwarte_steuerung.SteuerFehler("Automatik ist schon an.")
    monkeypatch.setattr(leitwarte_steuerung, "ausfuehren", nein)
    assert _plan("Schalte die Automatik ein").text == "Automatik ist schon an. Ich habe nichts geändert."


@pytest.mark.parametrize("satz", ["Schalte nächste Aufgabe starten bei geheim an", "Zeig mir das Projekt geheim", "Schieb das Projekt geheim nach oben"])
def test_sensible_projekte_steuert_und_nennt_orbi_nicht(satz, geschaltet, monkeypatch):
    monkeypatch.setitem(BOARD, "belegungen", {"geheim": {}})
    antwort = _plan(satz)
    assert isinstance(antwort, orbi_planer.Rueckfrage) and "geheim" not in antwort.text and geschaltet == []


def test_projekte_verschieben():
    for satz, folge in (("Schieb das Projekt gamma nach oben", ["gamma", "alpha", "beta"]), ("Schieb das Projekt gamma vor beta", ["alpha", "gamma", "beta"]),
                        ("Schieb das Projekt alpha ans Ende", ["gamma", "beta", "alpha"])):
        assert orbi_planer.ausfuehren(_plan(satz)).ok
        assert projekt_folge.lesen(BOARD)["folge"] == folge


def test_aufgabe_verschieben_nur_im_selben_projekt(monkeypatch):
    rufe = []
    monkeypatch.setattr(issue_reihenfolge, "lesen", lambda board: {"alpha": [10, 11, 12], "beta": [20]})
    monkeypatch.setattr(issue_reihenfolge, "verschieben", lambda board, nr, vor: rufe.append((nr, vor)))
    for satz in ("Schieb Aufgabe 12 vor Aufgabe 10", "Schieb Aufgabe 10 hinter 11", "Setze Aufgabe 10 ans Ende", "Schieb Aufgabe 12 nach oben"):
        assert orbi_planer.ausfuehren(_plan(satz)).ok
    assert rufe == [(12, 10), (10, 12), (10, None), (12, 10)]
    assert "nicht im selben Projekt" in _plan("Schieb Aufgabe 12 vor Aufgabe 20").text
    assert "wartet gerade nicht" in _plan("Schieb Aufgabe 99 nach oben").text


@pytest.fixture
def sitzung(monkeypatch):
    monkeypatch.setattr(orbi_sitzung.Sitzung, "_themen", lambda self: ["alpha"])
    monkeypatch.setattr(orbi_sitzung.Sitzung, "_roh_vom_modell", lambda *a, **k: pytest.fail("kein Modell nötig"))
    monkeypatch.setattr(orbi_sitzung.sprach_agent, "kontext_neu_anstossen", lambda: None)
    s = orbi_sitzung.Sitzung()

    def sagen(text):
        lauf = orbi_sitzung.neuer_lauf()
        lauf.board_fn = lambda: BOARD
        return s.antworten(text, lambda _satz: None, None, lauf=lauf), lauf
    return sagen


@pytest.fixture
def geraete(sitzung, monkeypatch):
    """Zwei Geräte an derselben Sitzung, wie sie das Textfeld von PC und Tablet benutzt."""
    s = orbi_sitzung.Sitzung()

    def frage(text, vorschlag=""):
        return leitwarte_orbi.frage(text, vorschlag, antworten_fn=s.antworten, lauf_fn=orbi_sitzung.neuer_lauf, board_fn=lambda: BOARD)
    frage.s = s
    return frage


def test_ja_gilt_nur_dem_vorschlag_auf_diesem_geraet(geraete, geschaltet):
    pc = geraete("Schalte die Automatik aus")
    tablet = geraete("Schalte den Rückweg aus")
    assert pc["wartet"] and tablet["wartet"] and pc["vorschlag"] != tablet["vorschlag"]
    assert geraete("ja", pc["vorschlag"])["antwort"] == "Dieser Vorschlag gilt nicht mehr. Ich habe nichts geändert."
    assert not [r for r in geschaltet if r.get("bestaetigt")]
    assert geraete("ja", tablet["vorschlag"])["antwort"] == "Gemacht." and geschaltet[-1]["art"] == "rueckweg"
    assert "gilt nicht mehr" in geraete("ja", tablet["vorschlag"])["antwort"]      # ein zweiter Klick wirkt nicht noch einmal


def test_geraet_ohne_eigenen_vorschlag_bestaetigt_und_verwirft_keinen_fremden(geraete, geschaltet):
    pc = geraete("Schalte die Automatik aus")
    for wort in ("ja", "nein"):
        assert "anderen Gerät" in geraete(wort, "keiner")["antwort"]
    assert not [r for r in geschaltet if r.get("bestaetigt")]
    assert geraete("ja", pc["vorschlag"])["antwort"] == "Gemacht."      # der Vorschlag des PCs hat überlebt


def test_alte_kennung_gilt_auch_nach_ablauf_nicht_fuer_einen_neuen_vorschlag(geraete, geschaltet, monkeypatch):
    uhr = [100.0]
    monkeypatch.setattr(orbi_sitzung, "_uhr", lambda: uhr[0])
    alt = geraete("Schalte die Automatik aus")["vorschlag"]
    uhr[0] += orbi_sitzung.PLAN_FRIST_S + 1
    assert "abgelaufen" in geraete("ja", alt)["antwort"]
    alt = geraete("Schalte die Automatik aus")["vorschlag"]
    uhr[0] += orbi_sitzung.PLAN_FRIST_S + 1
    geraete("Schalte den Rückweg aus")
    assert "gilt nicht mehr" in geraete("ja", alt)["antwort"]
    assert not [r for r in geschaltet if r.get("bestaetigt")]


def test_abgewiesenes_ja_laesst_den_entwurf_des_anderen_geraets_stehen(geraete):
    entwurf = {"titel": "Neu", "text": "x"}
    geraete.s.durchgang = SimpleNamespace(punkt={"nummer": 1}, entwurf=entwurf, zeit=0)
    for soll in ("keiner", "0123456789abcdef"):
        assert "nichts geändert" in geraete("ja", soll)["antwort"] and geraete.s.durchgang.entwurf is entwurf


def test_textfeld_oeffnet_nichts_auf_dem_bildschirm_des_anrufs(geraete):
    vorher = dict(geraete.s.anzeige)
    assert geraete("Öffne die Einstellungen")["zeigen"]["ansicht"] == "einstellungen"
    assert geraete.s.anzeige == vorher


def test_abgelehntes_sensibles_projekt_kommt_auch_im_verlauf_nicht_vor(geraete, monkeypatch):
    monkeypatch.setattr(orbi_app.chat_inspektor, "_ist_sensibler_kontext", lambda t: "geheim" in str(t))
    geraete("Zeig mir das Projekt geheim")
    antwort = geraete("Was habe ich zuletzt gesagt?")["antwort"]
    assert "sensiblen Projekt" in antwort and "geheim" not in antwort


def test_aufgaben_sensibler_projekte_stehen_nicht_in_der_reihe(monkeypatch):
    monkeypatch.setattr(issue_reihenfolge, "lesen", lambda board: {"geheim": [30, 31]})
    assert _plan("Schieb Aufgabe 31 nach oben").text.startswith("Aufgabe 31 wartet gerade nicht in der Reihe.")


def test_ansicht_geht_mit_der_antwort_an_das_fragende_geraet(sitzung):
    antwort, lauf = sitzung("Zeig mir die Kosten von gestern")
    assert antwort == "Ich zeige dir die Hermes-Kosten, Zeitraum Gestern."
    assert {k: lauf.zeigen[k] for k in ("art", "ansicht", "zeitraum")} == {"art": "ansicht", "ansicht": "kosten", "zeitraum": "gestern"}
    assert not getattr(lauf, "wartet", False)


def test_aenderung_erst_nach_ja_und_nein_aendert_nichts(sitzung, geschaltet):
    antwort, lauf = sitzung("Schalte die Automatik aus")
    assert lauf.wartet and antwort == "Ich würde die Automatik ausschalten. Passt das?"
    sitzung("Zeig die Einstellungen")      # Ansehen lässt den wartenden Vorschlag stehen
    sitzung("nein")
    assert not [r for r in geschaltet if r.get("bestaetigt")]
    sitzung("Schalte die Automatik aus")
    assert sitzung("Schalte den Rückweg aus")[0].startswith("Den vorigen Vorschlag habe ich verworfen. Ich würde")
    assert sitzung("ja")[0] == "Gemacht." and geschaltet[-1]["art"] == "rueckweg" and len([r for r in geschaltet if r.get("bestaetigt")]) == 1
