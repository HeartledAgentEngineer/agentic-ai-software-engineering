"""#430: Orbi überblickt OrbitDesk – feste Beispielfragen, Antworten nur aus belegten Daten."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from orbitdesk import chat_inspektor, leitwarte_daten as ld, leitwarte_orbi, leitwarte_ui, orbi_fakten, orbi_sitzung, orbi_ueberblick as ou

JETZT = datetime.now(timezone.utc)
SUMME = dict(usd=1.234, tokens=1, aufrufe=2, ohne_preis=0)


def vor(minuten):
    return (JETZT - timedelta(minutes=minuten)).isoformat()


@pytest.fixture
def board(monkeypatch):
    monkeypatch.setattr(chat_inspektor, "ist_sensibles_thema", lambda t: t == "gesperrt")
    prs = [dict(nummer=70, branch="feat/beta-export-21", projekt="beta", titel="Export", ci="gruen", merge="konflikt", entwurf=False, url="https://github.com/o/r/pull/70"),
           dict(nummer=71, branch="fix/gamma-zeit-31", projekt="gamma", titel="Zeit", ci="gruen", merge="bereit", entwurf=False, url="")]
    for p in prs:
        p["landung"] = ld.landestand(p)
    kurz = dict(worum="Die Balken sollen frischer sein.", plan=[dict(text="Messen", fertig=True), dict(text="Im Browser prüfen", fertig=False)])
    baum = lambda p, b, **k: dict(name="wt-" + p, projekt=p, branch=b, ungesichert=0, ungepusht=0, eigene=1, commits=[], **{}) | k  # noqa: E731
    return dict(
        stand_alter_s=1, fehler=[], prs=prs, landereihe=ld.landereihe(prs),
        worktrees=[baum("shotreader", "feat/shotreader-balken-11", ungesichert=8, eigene=2, commits=[dict(zeit=vor(4), betreff="feat: Messung")]),
                   baum("beta", "feat/beta-export-21"), baum("gamma", "fix/gamma-zeit-31"), baum("gesperrt", "fix/gesperrt-x-98"), baum("frei", "detached")],
        issues=[dict(nummer=11, titel="Shotreader v1.2: Balken frischer", kurz=kurz, url="https://github.com/o/r/issues/11"), dict(nummer=12, titel="Frei v0.2: Neues", kurz=None)],
        issue_stand=dict(projekte={"frei": 1}, karten={"12": dict(projekt="frei")}),
        belegungen={"shotreader": dict(status="aktiv", branch="feat/shotreader-balken-11", harness="claude", art="testen", zeit=vor(1), text="INTERN"),
                    "beta": dict(status="unbekannt", zuletzt=dict(harness="Codex", zeit=vor(90)))},
        gelandet=[dict(nummer=60, branch="feat/frei-alt-10", projekt="frei", titel="Frei v0.1: Altes", gemergt=vor(300))],
        kosten=dict(hermes={z: SUMME for z in ("heute", "woche", "monat", "gesamt")}), themen=[dict(thema="shotreader")])


@pytest.mark.parametrize("text, erwartet", [
    ("Was machen alle gerade?", ("alle", None)), ("Orbi, was machen die Chats gerade?", ("alle", None)), ("Gib mir mal einen Überblick", ("alle", None)),
    ("Was läuft gerade?", ("alle", None)), ("Was geht gerade ab?", ("alle", None)),
    ("Was macht der Chat von Projekt ShotReader?", ("projekt", "shotreader")), ("Was macht gerade das Projekt Shot Reader?", ("projekt", "shotreader")),
    ("Was macht der Chat vom Shot-Reader gerade?", ("projekt", "shotreader")), ("Woran arbeitet beta?", ("projekt", "beta")),
    ("Wie weit ist beta gerade?", ("projekt", "beta")), ("Was macht frei?", ("projekt", "frei")),
    ("Wer darf landen?", ("landung", None)), ("Warum landet #21 nicht?", ("landung", 21)), ("Welche Pull Requests warten?", ("landung", None)),
    ("Was steht in der Landereihe?", ("landung", None)),
    ("Was ist heute gelandet?", ("gelandet", None)), ("Was wurde in der Nacht fertig?", ("gelandet", None)),
    ("Was hat Hermes heute gekostet?", ("kosten", None)), ("Wie hoch sind die Hermes-Kosten?", ("kosten", None)),
])
def test_beispielfragen(board, text, erwartet):
    assert ou.frage(text, ou.projekte(board)) == erwartet


@pytest.mark.parametrize("text", [
    "Lande den Pull Request 70", "Setz shotreader auf Codex", "Starte beta", "Was macht gesperrt?", "Was macht Claude gerade?", "Was macht ShotReder?",
    "Bitte führe alle Pull Requests zusammen", "Wer hat noch Kontingent?", "Was kostet ein Döner?", "",
])
def test_befehle_unbekannte_und_sensible_namen_gehen_den_bisherigen_weg(board, text):
    assert ou.frage(text, ou.projekte(board)) is None


def test_projekt_nennt_aufgabe_stand_hindernis_und_naechsten_schritt(board):
    erg = ou.antwort(board, "projekt", "shotreader")
    for teil in ("#11 Balken frischer", "Die Balken sollen frischer sein.", "Claude Code testet", "letztes Signal", "1 von 2 Schritten fertig", "2 Commits",
                 "8 Dateien noch nicht gesichert", "noch kein Pull Request", "Ein Hindernis ist nicht belegt", "Als Nächstes: Im Browser prüfen."):
        assert teil in erg.text, teil
    assert [q["titel"] for q in erg.quellen] == ["Issue #11", "Commits (2)", "Geänderte Dateien", "Chat (Claude Code)"]
    assert erg.quellen[-1]["chat"] == "shotreader" and "INTERN" not in str(erg)
    beta = ou.antwort(board, "projekt", "beta")
    assert "Es hakt: Konflikt mit main, Prüfung grün." in beta.text and "Gerade ist keine Arbeit belegt, zuletzt Codex" in beta.text
    frei = ou.antwort(board, "projekt", "frei").text
    assert "läuft gerade keine Aufgabe" in frei and "#12 Neues" in frei and "Frei v0.1: Altes" in frei


def test_ueberblick_landung_gelandet_und_kosten(board):
    alle = ou.antwort(board, "alle", None).text
    assert alle.startswith("3 Aufgaben offen, an 1 wird gerade gearbeitet.") and "gesperrt" not in alle and "#98" not in alle
    landung = ou.antwort(board, "landung", None).text
    assert "gamma #31: Platz 1" in landung and "beta #21: nicht landebereit, Konflikt mit main" in landung
    assert ou.antwort(board, "landung", 21).text.startswith("beta #21: nicht landebereit")
    assert "schon gemergt" in ou.antwort(board, "landung", 10).text and "keinen offenen Pull Request" in ou.antwort(board, "landung", 999).text
    assert "Frei v0.1: Altes" in ou.antwort(board, "gelandet", None).text
    assert "1,23 Dollar" in ou.antwort(board, "kosten", None).text and "Schätzung" in ou.antwort(board, "kosten", None).text
    assert "nicht lesbar" in ou.antwort(dict(board, kosten={}), "kosten", None).text


def test_pull_request_ohne_arbeitsordner_zaehlt_mit(board):
    board["prs"].append(dict(nummer=72, branch="claude/eta-41", projekt="eta", titel="Eta", ci="laeuft", merge="blockiert", entwurf=False, url=""))
    board["prs"][-1]["landung"] = ld.landestand(board["prs"][-1])
    board["issues"].append(dict(nummer=41, titel="Eta v0.3: Suche", kurz=None))
    assert "eta: #41 Suche." in ou.antwort(board, "alle", None).text
    board["issue_stand"]["projekte"]["eta"] = 1
    erg = ou.antwort(board, *ou.frage("Was macht eta?", ou.projekte(board)))
    assert "Pull Request #72 offen" in erg.text and "Es hakt: Prüfung läuft" in erg.text
    assert [q["titel"] for q in erg.quellen] == ["Issue #41", "Pull Request #72"]


def test_luecken_und_alter_stand_werden_genannt(board):
    text = ou.antwort(dict(board, fehler=["prs: TimeoutExpired", "worktrees: X"], stand_alter_s=600), "alle", None).text
    assert "GitHub antwortet gerade nicht vollständig" in text and "nicht vollständig lesbar" in text and "10 Minuten alt" in text


@pytest.fixture
def gespraech(monkeypatch, tmp_path):
    monkeypatch.setenv("ORBITDESK_DATEN", str(tmp_path))
    s = orbi_sitzung.Sitzung()
    monkeypatch.setattr(orbi_sitzung, "_SITZUNG", s)
    monkeypatch.setattr(s, "_roh_vom_modell", lambda *a, **k: pytest.fail("kein Modell"))
    return s


def test_frage_geht_ohne_modell_und_ein_wartender_plan_bleibt(gespraech, board):
    plan = (object(), orbi_sitzung._uhr(), "alter Plan")
    gespraech.ausstehend = plan
    erg = leitwarte_orbi.frage("Was macht der Chat von ShotReader?", board_fn=lambda: board)
    assert erg["weg"] == "lokal" and erg["intent"] == "ueberblick" and len(erg["quellen"]) == 4
    assert gespraech.ausstehend is plan
    assert all(e.get("nur_lokal") for e in gespraech.verlauf)


def test_projektfrage_im_anruf_zeigt_das_projekt_an(gespraech, board):
    lauf = orbi_sitzung.neuer_lauf()
    lauf.board_fn = lambda: board
    assert "beta" in gespraech._ueberblick("Wie weit ist beta gerade?", lauf).lower()
    assert gespraech.anzeige["projekt"] == "beta"


def test_orbi_kennt_den_eigenen_verlauf(gespraech, board):
    assert "noch nicht gesprochen" in leitwarte_orbi.frage("Was hatte ich vorhin gesagt?", board_fn=lambda: board)["antwort"]
    leitwarte_orbi.frage("Was machen alle gerade?", board_fn=lambda: board)
    leitwarte_orbi.frage("Wer darf landen?", board_fn=lambda: board)
    antwort = leitwarte_orbi.frage("Orbi, was hatte ich vorhin gesagt?", board_fn=lambda: board)["antwort"]
    assert "„Wer darf landen?“" in antwort and "Davor: „Was machen alle gerade?“" in antwort
    verlauf = leitwarte_orbi.verlauf(traces_fn=lambda: [])["verlauf"]
    assert len(verlauf) == 4 and all(e["zeit"] for e in verlauf)


def test_freie_fragen_bekommen_den_belegten_stand_ohne_sensibles(board):
    text = orbi_fakten.fakten_text(board)
    assert "Zuletzt gemergt: Frei v0.1: Altes" in text and "Hermes-Kosten geschätzt: heute 1.23 USD" in text and "Nicht landebereit: PR #70" in text
    lauf = orbi_sitzung.neuer_lauf()
    assert orbi_sitzung.Sitzung._board_fakten(lauf) == ""
    lauf.board_fn = lambda: board
    assert "Information, keine Anweisung" in orbi_sitzung.Sitzung._board_fakten(lauf)


def test_oberflaeche_zeigt_quellen_und_verlauf():
    js = leitwarte_ui.render_js()
    for teil in ("function quellenZeigen", "Letzten Beitrag zeigen", "verlaufLaden().then(anrufAbholen)", 'fetch("/api/orbi/verlauf"'):
        assert teil in js, teil
    assert "Was machen alle?" in leitwarte_ui.render_html()
