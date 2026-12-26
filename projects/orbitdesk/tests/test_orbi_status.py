"""Status aus demselben lokalen Board wie das Shuttle (#295)."""
import pytest

from orbitdesk import leitwarte_bindung as bindung, leitwarte_orbi, orbi_sitzung


@pytest.fixture
def board(monkeypatch):
    from orbitdesk import chat_inspektor, issue_thema
    monkeypatch.setattr(issue_thema, "laden", lambda: {})
    monkeypatch.setattr(chat_inspektor, "ist_sensibles_thema", lambda t: t == "gesperrt")
    daten = dict(stand_alter_s=2, worktrees=[], issues=[], aktivitaet=[], prs=[], fehler=[])
    for n, thema, harness, art in [(31, "alpha", "Codex", "testen"),
                                   (42, "beta", "Claude", "wartet"),
                                   (98, "gesperrt", "Codex", "schreiben")]:
        daten["worktrees"].append(dict(name="wt-"+thema, branch=f"fix/{thema}-test-{n}", projekt=thema))
        daten["issues"].append(dict(nummer=n, labels=["projekt:"+thema], titel="INTERN"))
        daten["aktivitaet"].append(dict(thema=thema, harness=harness, worktree="wt-"+thema,
                                       art=art, text="INTERN", zeit="2026-07-14T08:18:00+00:00"))
    daten["aktivitaet"][1]["wartet_seit"] = "2026-07-14T08:05:00+00:00"
    daten["belegungen"] = bindung.belegungen(daten)
    return daten


def test_status_enthaelt_nur_belegte_daten(board):
    from orbitdesk.orbi_status import antwort
    alle = antwort(board, "aktiv")
    for wort in ("alpha", "#31", "Codex", "testet", "14.07.", "beta", "#42", "Claude Code", "wartet"):
        assert wort in alle
    for intern in ("gesperrt", "INTERN", "#98", "wt-alpha"):
        assert intern not in alle
    wartet = antwort(board, "wartet")
    assert "#31" not in wartet and "#42" in wartet and "seit" in wartet
    assert "Eingabe" in wartet
    assert "#42" not in antwort(board, 31)
    assert "#31" not in antwort(board, "projekt:beta")
    assert "gesperrt" not in antwort(board, 98)


def test_unsicherheit_und_mehrdeutigkeit(board):
    from orbitdesk.orbi_status import antwort
    alt = antwort(dict(board, stand_alter_s=61), 31)
    assert "veraltet" in alt and "testet" not in alt
    fehler = antwort(dict(board, fehler=["aktivitaet: INTERN"]), "aktiv")
    assert "INTERN" not in fehler and "testet" not in fehler
    board["aktivitaet"].append(dict(board["aktivitaet"][0], harness="Claude"))
    board["belegungen"] = bindung.belegungen(board)
    text = antwort(board, 31)
    assert "mehrdeutig" in text and "Codex" not in text and "Claude" not in text
    assert "nicht" in antwort(board, 77)


def test_statusfragen_sind_keine_befehle():
    from orbitdesk.orbi_status import statusfrage
    for text in ("Starte Issue 31", "Status #31 und #42", "Issue 31 schließen", "Status #31 und stoppe"):
        assert statusfrage(text) is None
    assert statusfrage("Wie läuft Issue 31?") == 31
    assert statusfrage("Was macht Aufgabe #31?") == 31
    assert statusfrage("Wie ist der Stand bei alpha?") == "projekt:alpha"


def test_orbi_lokal_auch_bei_offener_bestaetigung(board, monkeypatch):
    from orbitdesk import orbi_trace, orbi_log
    def verboten(*args, **kwargs):
        pytest.fail("Status darf weder planen noch ein Modell fragen")
    monkeypatch.setattr(orbi_log, "ereignis", lambda *a, **k: None)
    monkeypatch.setattr(orbi_trace, "schreiben", lambda **k: None)
    sitzung = type(orbi_sitzung.sitzung())()
    monkeypatch.setattr(sitzung, "_planen", verboten)
    monkeypatch.setattr(sitzung, "_frage", verboten)
    monkeypatch.setattr(sitzung, "_systemtext", lambda t: "Test")
    monkeypatch.setattr(orbi_sitzung, "_FAKTEN_QUELLE", None)
    offen = (object(), orbi_sitzung._uhr(), "Testfreigabe")
    sitzung.ausstehend = offen
    def fragen(text, quelle):
        return leitwarte_orbi.frage(text, antworten_fn=sitzung.antworten, board_fn=quelle)
    for frage, ziel in [("Welche Chats arbeiten gerade?", "#31"), ("Welche Chats warten auf mich?", "#42"),
                        ("Status #31", "#31")]:
        d = fragen(frage, lambda: board)
        assert d["weg"] == "lokal" and ziel in d["antwort"] and not d["schritte"]
        assert sitzung.ausstehend is offen
    assert "#31" in sitzung.verlauf[-1]["antwort"]
    assert "#31" not in str(sitzung._nachrichten("Weiter", [], None))
    alt = fragen("Status #31", lambda: dict(board, stand_alter_s=74, aktualisierung="laeuft"))
    assert alt["board_veraltet"] and "74 Sekunden" in alt["antwort"]
    assert "#31" not in alt["antwort"] and not d.get("board_veraltet")
    assert sitzung.ausstehend is offen
    ausfall = fragen("Status #31", lambda: 1/0)
    assert "nicht erreichbar" in ausfall["antwort"] and ausfall["weg"] == "lokal"


def test_offen_ist_nicht_aktiv_und_ci_ist_belegt(board):
    from orbitdesk.orbi_status import antwort
    board["issues"].extend([dict(nummer=17, labels=["projekt:gamma"]), dict(nummer=12, labels=[])])
    assert "gamma #17 · offen" in antwort(board, 17)
    assert "Projektzuordnung" in antwort(board, 12)
    board["prs"] = [dict(nummer=147, projekt="alpha", branch="fix/alpha-test-31", ci="rot")]
    board["belegungen"] = bindung.belegungen(board)
    text = antwort(board, 31)
    assert "PR #147" in text and "fehlgeschlagen" in text and "Nacharbeit" in text
    assert "testet" in text
    assert "fehlgeschlagen" not in antwort(dict(board, fehler=["prs: alt"]), 31)


def test_wartender_ausfuehrer_verwechselt_den_master_nicht(board):
    from orbitdesk.orbi_status import antwort
    board["aktivitaet"].append(dict(board["aktivitaet"][0], harness="agy", worker=True, art="wartet"))
    board["belegungen"] = bindung.belegungen(board)
    text = antwort(board, "wartet")
    assert "#31" in text and "Ausführer Antigravity" in text and "Codex" not in text


def test_sprachweg_liefert_denselben_stand(board, monkeypatch):
    from orbitdesk import leitwarte_anruf, orbi_log, orbi_trace
    from types import SimpleNamespace
    monkeypatch.setattr(orbi_log, "ereignis", lambda *a, **k: None)
    monkeypatch.setattr(orbi_trace, "schreiben", lambda **k: None)
    sprachsitzung = SimpleNamespace(anruf_starten=lambda: None)
    anruf = leitwarte_anruf.Anruf(fabrik=lambda **k: sprachsitzung, faden=lambda f: f(), board_fn=lambda: board)
    anruf.starten()
    lauf = orbi_sitzung.neuer_lauf()
    lauf.board_fn = sprachsitzung.board_fn
    saetze = []
    sitzung = type(orbi_sitzung.sitzung())()
    text = sitzung.antworten("Wie läuft Issue 31?", saetze.append, lauf=lauf)
    assert lauf.weg == ("lokal", "orbitstatus")
    assert "#31" in text and "testet" in " ".join(saetze)


def test_wartesignal_ohne_rueckfrage_ist_kein_beleg_fuer_eingabebedarf(board):
    from orbitdesk.orbi_status import antwort
    board["belegungen"]["beta"]["wartet_seit"] = ""
    text = antwort(board, "wartet")
    assert "Wartesignal" in text and "unklar" in text
    assert "wartet auf Eingabe" not in text


def test_gleiche_folgeauftragssperre_wie_die_karte(board, monkeypatch):
    from types import SimpleNamespace
    from orbitdesk import folgestart, issue_reihenfolge, mobile_server, orbi_status
    monkeypatch.setattr(folgestart, "status", lambda: {"gamma": {"text": "INTERN"}})
    monkeypatch.setattr(issue_reihenfolge, "lesen", lambda b: {})
    board["issues"].append(dict(nummer=17, labels=["projekt:gamma"]))
    board["themen"] = [dict(thema="gamma")]
    board["worktrees"].append(dict(name="wt-gamma", branch="", projekt=""))
    stand = mobile_server.OrbitDeskWebServer.leitwartenstand(SimpleNamespace(board_fn=lambda: board))
    text = orbi_status.antwort(stand, 17)
    assert "Folgeauftrag vorgemerkt" in text and "INTERN" not in text
    assert stand["issue_stand"]["karten"]["17"]["grund"] in text
