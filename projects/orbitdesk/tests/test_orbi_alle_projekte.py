"""#520: Orbi kennt jedes Projekt und jedes Issue, auch wenn niemand daran arbeitet. Erfundene Daten."""
from __future__ import annotations

import pytest

from orbitdesk import (anzeige, beschreibung, issue_thema, leitwarte_daten, leitwarte_orbi, orbi_aufgabe as oa, orbi_durchgang as od, orbi_sitzung,
                       orbi_ueberblick as ou, sprach_agent)

KURZ = {"worum": "Orbi wählt das Modell.", "plan": [{"text": "Auswahl", "fertig": True}, {"text": "Anzeige", "fertig": False}]}


def _issue(nr, titel, projekt, kurz=None):
    return dict(nummer=nr, titel=titel, kurz=kurz, labels=["projekt:" + projekt])


@pytest.fixture
def board(monkeypatch, tmp_path):
    monkeypatch.setattr(anzeige, "sensible_themen_lesen", lambda *_: ("personal-ai-agent", "privat"))
    monkeypatch.setattr(issue_thema, "laden", lambda: {})
    monkeypatch.setattr(leitwarte_daten, "repo_wurzel", lambda: tmp_path)
    monkeypatch.setattr(leitwarte_daten, "github_verwerfen", lambda repo: None)
    (tmp_path / ".githooks").mkdir()
    (tmp_path / ".githooks" / "branch-projekte.txt").write_text(
        "# Kopf\n@immer AGENTS.md\nshotreader  a/\nprivat  b/\nrag|rag-systeme  c/\n", encoding="utf-8")
    issues = [_issue(471, "OrbitDesk v0.12: Schneller", "orbitdesk"), _issue(474, "OrbitDesk v0.13: Modellwahl", "orbitdesk", KURZ),
              _issue(88, "ExamTrainer v2: Karten", "examtrainer"), _issue(89, "ExamTrainer v3: Bilder", "examtrainer"),
              _issue(540, "Agent v1: Suche", "personal-ai-agent", {"worum": "Kontakte finden.", "plan": []}), _issue(99, "GEHEIM", "privat")]
    zweig = "feat/personal-ai-agent-suche-540"
    return dict(
        stand_alter_s=1, fehler=[], prs=[], landereihe=[], themen=[], belegungen={}, issues=issues,
        gelandet=[dict(nummer=7, branch="feat/orbitdesk-alt-70", projekt="orbitdesk", titel="Alt", gemergt="")],
        worktrees=[dict(name="wt-orbitdesk", projekt="orbitdesk", branch="feat/orbitdesk-schnell-471", ungesichert=0, ungepusht=0, eigene=1, commits=[])],
        reihenfolge={"orbitdesk": [474], "examtrainer": [89, 88]},
        issue_stand=dict(projekte={"orbitdesk": 2, "examtrainer": 2, "personal-ai-agent": 1, "privat": 1},
                         karten={str(i["nummer"]): dict(projekt=i["labels"][0][8:]) for i in issues}),
        technik=dict(worktrees=[dict(name="wt-personal-ai", projekt="personal-ai", branch=zweig, ungesichert=2, ungepusht=0, eigene=3,
                                     commits=[dict(zeit="", betreff="feat: Suche")])], prs=[], gelandet=[],
                     belegungen={"personal-ai-agent": dict(status="aktiv", branch=zweig, harness="claude", art="schreiben", zeit="", text="schreibt Code")}))


@pytest.mark.parametrize("text, erwartet", [
    ("Worum geht es bei Issue 474?", ("issue", 474)), ("Worum geht's bei 474?", ("issue", 474)), ("Was ist mit #474?", ("issue", 474)),
    ("Erklär mir Aufgabe 474", ("issue", 474)), ("Wie weit ist Issue Nummer 474?", ("issue", 474)),
    ("Was ist bei ExamTrainer offen?", ("offen", "examtrainer")), ("Was ist beim Exam Trainer noch offen?", ("offen", "examtrainer")),
    ("Welche Issues hat ExamTrainer?", ("offen", "examtrainer")), ("Was kommt bei OrbitDesk als nächstes?", ("offen", "orbitdesk")),
    ("Was steht bei ExamTrainer an?", ("offen", "examtrainer")), ("Welche Aufgaben sind bei Shot Reader offen?", ("offen", "shotreader")),
    ("Was machen alle Projekte?", ("alle", None)), ("Was machen gerade alle Chats?", ("alle", None)),
    ("Was macht Shot Reader?", ("projekt", "shotreader")), ("Was macht der Personal AI Agent?", ("projekt", "personal-ai-agent")),
    ("Was macht mein Personal Agent gerade?", ("projekt", "personal-ai-agent")), ("Was ist beim Personal Agent offen?", ("offen", "personal-ai-agent")),
    ("Was ist bei privat offen?", None), ("Was ist 474 mal 2?", None), ("Was ist offen?", None), ("Starte Issue 474", None), ("Was ist ein Shuttle?", None),
])
def test_fragen(board, text, erwartet):
    assert ou.frage(text, ou.lesbare(board)) == erwartet


def test_auskunft_ist_weiter_als_steuerung(board):
    assert ou.lesbare(board) == ["examtrainer", "orbitdesk", "personal-ai-agent", "rag", "shotreader"]
    assert "personal-ai-agent" not in ou.projekte(board), "starten und verschieben darf Orbi dort nichts"


def test_issue_ohne_arbeit_und_in_arbeit(board):
    text = ou.antwort(board, "issue", 474).text
    for teil in ("#474 in orbitdesk: Modellwahl.", "Orbi wählt das Modell.", "1 von 2 Schritten", "noch niemand", "Platz 1 von 1"):
        assert teil in text, teil
    assert "Gerade ist keine Arbeit belegt" in ou.antwort(board, "issue", 471).text
    assert "schon gelandet" in ou.antwort(board, "issue", 70).text
    for nr in (99, 1234):
        assert ou.antwort(board, "issue", nr).text == f"#{nr} finde ich unter den offenen Aufgaben nicht."


def test_offene_aufgaben_in_der_eingestellten_reihenfolge(board):
    text = ou.antwort(board, "offen", "examtrainer").text
    assert text.startswith("Bei examtrainer: 0 in Arbeit, 2 in der Warteschlange.") and text.index("#89") < text.index("#88")
    assert "In Arbeit: #471 Schneller." in ou.antwort(board, "offen", "orbitdesk").text
    assert "keine Aufgabe offen" in ou.antwort(board, "offen", "shotreader").text


def test_personal_agent_technisch_ohne_chat(board):
    erg = ou.antwort(board, "projekt", "personal-ai-agent")
    assert "#540 Suche" in erg.text and "Claude Code schreibt" in erg.text and "3 Commits" in erg.text
    assert not [q for q in erg.quellen if "chat" in q], "Chattexte bleiben zu"
    assert "personal-ai-agent: #540" in ou.antwort(board, "alle", None).text
    assert "GEHEIM" not in str([ou.antwort(board, a, z) for a, z in (("alle", None), ("issue", 99), ("landung", None))])


def test_modell_bekommt_gefragte_issues_aber_nichts_sensibles(board):
    text = oa.fakten(board, "Wie würdest du Issue 474 angehen?")
    assert "Gefragt: #474 in orbitdesk: Modellwahl. Orbi wählt das Modell. Offene Schritte: Anzeige" in text and "#88" not in text
    assert "#88" in oa.fakten(board, "Was hältst du vom Exam Trainer?")
    alles = oa.fakten(board, "Issue 540 und Issue 99 vom Personal AI Agent und privat")
    assert "540" not in alles and "GEHEIM" not in alles
    ohne_karten = oa.fakten(dict(board, issue_stand={}), "Issue 474, Issue 540 und Issue 99")
    assert "#474" in ohne_karten and "540" not in ohne_karten and "GEHEIM" not in ohne_karten
    board["issues"].append(dict(nummer=77, titel="Ohne Angabe", kurz=None, labels=[]))
    assert "Ohne Angabe" not in oa.fakten(board, "Issue 77"), "unbekanntes Projekt geht nicht ans Modell"
    assert "Karten" in oa.antwort(board, "Erzähl mir was zu Issue 88")
    ersatz = oa.antwort(board, "Wie würdest du Issue 474 angehen?")
    assert "#474" in ersatz and "#471" not in ersatz, "gefragt war 474, nicht die laufende Aufgabe"


def test_widerspruechliche_labels_sperren(board):
    board["issues"].append(dict(nummer=78, titel="DOPPELT", kurz=None, labels=["projekt:orbitdesk", "projekt:privat"]))
    for karten in ({}, {"78": dict(projekt="orbitdesk")}, {"78": dict(projekt="")}):
        stand = dict(board, issue_stand=dict(projekte={}, karten=karten))
        assert "DOPPELT" not in oa.fakten(stand, "Issue 78") and "finde ich" in ou.antwort(stand, "issue", 78).text
    board["worktrees"][0]["branch"] = "feat/orbitdesk-doppelt-78"      # auch wenn gerade jemand daran arbeitet
    assert "DOPPELT" not in oa.fakten(board, "Was läuft?") + ou.antwort(board, "alle", None).text
    assert "finde ich" in od.wunsch("Schreib bei 78 dazu: Test", board)["fehler"]


@pytest.mark.parametrize("satz, nr, neu", [
    ("Schreib bei 474 dazu, dass es auch am Handy geht", 474, "dass es auch am Handy geht"), ("Ergänze bei Issue 474: auch am Handy", 474, "auch am Handy"),
    ("Orbi, bitte schreibe zu Aufgabe #88 noch dazu: größere Schrift", 88, "größere Schrift"),
])
def test_ergaenzung_per_nummer(board, satz, nr, neu):
    w = od.wunsch(satz, board)
    assert [p["nummer"] for p in w["punkte"]] == [nr] and w["dazu"] == neu


def test_ergaenzung_wird_erst_nach_ja_gespeichert(board, monkeypatch):
    gespeichert = []
    monkeypatch.setattr(sprach_agent, "kontext_neu_anstossen", lambda: None)
    monkeypatch.setattr(beschreibung, "lesen", lambda art, nr, **k: dict(art=art, nummer=nr, titel="Modellwahl", text="Alt.", fassung="1"))
    monkeypatch.setattr(beschreibung, "speichern",
                        lambda art, nr, **k: gespeichert.append((nr, k["text"])) or dict(titel="Modellwahl", text=k["text"], fassung="2"))
    s = orbi_sitzung.Sitzung()
    monkeypatch.setattr(orbi_sitzung, "_SITZUNG", s)
    monkeypatch.setattr(s, "_roh_vom_modell", lambda *a, **k: pytest.fail("kein Modell"))

    def frage(text):
        return leitwarte_orbi.frage(text, board_fn=lambda: board)
    erg = frage("Schreib bei 474 dazu: auch am Handy")
    assert "Issue #474: Modellwahl." in erg["antwort"] and "Soll ich speichern?" in erg["antwort"] and erg["wartet"] and gespeichert == []
    assert "gespeichert" in frage("ja")["antwort"].lower() and gespeichert == [(474, "Alt.\n\nAuch am Handy")]
    frage("Schreib bei 474 dazu: zweiter Satz")
    assert "finde ich" in frage("Schreib bei 99 dazu: Test")["antwort"]
    frage("Schreib bei 474 dazu: dritter Satz")
    assert "verworfen" in frage("Ersetze gibtesnicht durch neu")["antwort"]
    with monkeypatch.context() as m:      # das lose „ja“ darf an das Modell gehen, nur speichern darf es nichts
        m.setattr(s, "_roh_vom_modell", lambda *a, **k: "")
        frage("ja")
    assert len(gespeichert) == 1, "nach einer misslungenen Bitte speichert „ja“ keinen alten Entwurf"
    assert "#540" in frage("Was macht der Personal AI Agent?")["antwort"]
    assert "läuft gerade keine Aufgabe" in frage("Was macht ShotReader?")["antwort"], "die Projektfrage brach vorher mit einem Fehler ab"
