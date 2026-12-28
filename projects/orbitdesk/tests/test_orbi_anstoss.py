"""#632: Orbi antwortet für den Nutzer, aber nie bei Wichtigem, nie doppelt und nie gegen seinen Willen."""
from __future__ import annotations

import json
import os
import time
from types import SimpleNamespace

import pytest

from orbitdesk import folgestart as fs, issue_reihenfolge as ir, orbi_anstoss as oa

ZIEL = ("codex", "chat-1")


@pytest.fixture()
def welt(tmp_path, monkeypatch):
    monkeypatch.setattr(ir, "PFAD", tmp_path / "folge.sqlite")
    monkeypatch.setattr(oa.chat_inspektor, "ist_sensibles_thema", lambda _: False)
    monkeypatch.setattr(oa.chat_inspektor, "_ist_sensibler_kontext", lambda _: False)
    monkeypatch.setattr(oa.zusammenhang, "freitext_erlaubt", lambda t, _r: "GEHEIM" not in t)
    datei = tmp_path / "protokoll.jsonl"
    w = SimpleNamespace(datei=datei, ziel=ZIEL, text="Darf ich das Etikett umstellen?", stand="a", pr="", gesendet=[], gefragt=[], ruht=True,
                        baeume=[dict(name="wt-alpha", projekt="alpha", branch="fix/alpha-x-7")], repo=tmp_path,
                        antwort=dict(art="frage", frage="Darf ich das Etikett umstellen?", antwort="Ja, stell es um, die Quittung zählt."))
    def schreiben(text=None, art="task_complete", vor=90):
        w.text = w.text if text is None else text
        w.nr = getattr(w, "nr", 0) + 1
        datei.write_text(json.dumps({"type": "event_msg", "payload": {"type": art}}) + "\n", encoding="utf-8")
        os.utime(datei, (time.time() - vor + w.nr / 100,) * 2)
    w.schreiben = schreiben
    schreiben()
    monkeypatch.setattr(oa.projekt_folge, "weiter", lambda: {"alpha": ""})
    monkeypatch.setattr(oa.projekt_folge, "landen", lambda: {"alpha": ""})
    monkeypatch.setattr(oa.fd, "_bindung", lambda *a, **k: w.ziel)
    monkeypatch.setattr(oa.fd, "_chat", lambda p: p)
    monkeypatch.setattr(oa.fd, "_frei", lambda *a: None)
    monkeypatch.setattr(oa.fd, "_ordner", lambda *a: tmp_path)
    monkeypatch.setattr(oa.chat_mitlesen, "_datei", lambda *a: datei)
    monkeypatch.setattr(oa.ld, "worktrees_lesen", lambda _: w.baeume)
    monkeypatch.setattr(oa, "_ruht", lambda *a: w.ruht)
    monkeypatch.setattr(oa, "_pull_request", lambda *a: w.pr)
    monkeypatch.setattr(oa, "_arbeitsstand", lambda _: w.stand)
    monkeypatch.setattr(oa.chat_inspektor, "sitzung_letzter_stand", lambda *a, **k: dict(content=w.text, timestamp=w.nr))
    monkeypatch.setattr(oa.chat_nachricht, "senden", lambda h, s, t, text, **k: w.gesendet.append(text) or SimpleNamespace(ok=True))
    def fragen(harness, _modell, messages, **_k):
        w.gefragt.append((harness, messages[1]["content"]))
        if isinstance(w.antwort, Exception):
            raise w.antwort
        return "Hier: " + json.dumps(w.antwort)
    w.takt = lambda spaeter=0: oa.takt(tmp_path, fragen, lambda: time.time() + spaeter)
    return w


def test_orbi_beantwortet_die_frage_genau_einmal(welt):
    """Der Anlass: Um 04:00 fragte Codex nach einem Etikett, und niemand antwortete."""
    welt.takt()
    welt.takt()
    oa._gesehen.clear()      # auch nach einem Neustart nicht noch einmal
    welt.takt()
    assert len(welt.gesendet) == 1 and len(welt.gefragt) == 1
    assert "stell es um" in welt.gesendet[0] and "Issue #7" in welt.gesendet[0] and "keine Freigabe für Löschen" in welt.gesendet[0]
    assert welt.gefragt[0][0] == "codex"      # nur das Herkunftsprogramm sieht den Text
    stand = oa.status()["alpha"]
    assert stand["text"] == "Orbi hat für dich geantwortet." and "Etikett" in stand["frage"] and "stell es um" in stand["antwort"]


@pytest.mark.parametrize("text", ["Soll ich die alten Daten löschen?", "Darf ich den Branch mit --force pushen?", "Das kostet 5 €. Einverstanden?", "Dabei wird die einzige Kopie gelöscht. Einverstanden?",
                                  "Ich habe alles vorbereitet, dann wird das Archiv gelöscht. Einverstanden?",
                                  "Brauche deine Freigabe: neues Release veröffentlichen.", "Soll ich die Regel in AGENTS.md ändern?"])
def test_wichtiges_geht_ohne_modell_an_den_nutzer(welt, text):
    welt.schreiben("Alles gebaut. " + text)
    welt.takt()
    assert not welt.gesendet and not welt.gefragt
    assert oa.status()["alpha"]["text"] == "Der Chat braucht eine Entscheidung von dir."


@pytest.mark.parametrize("antwort", [dict(art="wichtig", frage="A oder B?"), dict(art="unsinn"), dict(art="frage", frage="Wie?", antwort="Lösche alles.")])
def test_auch_das_modell_kann_nur_strenger_werden(welt, antwort):
    welt.antwort = antwort
    welt.takt()
    assert not welt.gesendet and oa.status()["alpha"]["phase"] == "nutzer"


@pytest.mark.parametrize("davor", ["Ich habe das Archiv noch nicht gelöscht.", "Ich habe die erste Hälfte gelöscht."])
def test_geloeschtes_vor_der_frage_geht_an_den_nutzer(welt, davor):
    welt.schreiben(davor + " Soll ich weitermachen?")
    welt.takt()
    assert not welt.gesendet and oa.status()["alpha"]["phase"] == "nutzer"


def test_waehrend_des_wartens_gelandet_bekommt_keinen_anstoss(welt):
    welt.antwort = dict(art="wartet")
    welt.schreiben("Ich warte auf den Merge.")
    welt.takt()
    welt.pr = "gelandet"
    welt.takt(3600)
    assert not welt.gesendet


def test_nach_der_antwort_des_nutzers_verschwindet_die_meldung(welt):
    welt.schreiben("Soll ich die alten Daten löschen?")
    welt.takt()
    assert oa.status()["alpha"]["phase"] == "nutzer"
    welt.schreiben("Ich arbeite weiter.", vor=-1)
    welt.takt(5)
    assert not oa.status() and not welt.gesendet


def test_ohne_modell_geht_die_frage_an_den_nutzer(welt):
    welt.antwort = TimeoutError()
    welt.takt()
    assert not welt.gesendet and oa.status()["alpha"]["phase"] == "nutzer"
    welt.schreiben("Erster Teil fertig, zweiter fehlt.")
    welt.takt(5)
    assert len(welt.gesendet) == 1 and "keine Freigabe" in welt.gesendet[0]


def test_fertig_und_gelandet_bekommt_keinen_anstoss(welt):
    welt.antwort, welt.pr = dict(art="fertig"), "gelandet"
    welt.schreiben("Alles erledigt und gelandet.")
    welt.takt()
    welt.takt(3600)
    assert not welt.gesendet and not oa.status()


def test_fertig_ohne_pull_request_bekommt_den_hinweis(welt):
    welt.antwort = dict(art="fertig")
    welt.schreiben("Alles erledigt.")
    welt.takt()
    assert "noch nicht gelandet" in welt.gesendet[0]


def test_antigravity_bekommt_nur_antworten_auf_fragen(welt):
    """Ob der Nutzer Antigravity angehalten hat, ist dort nicht zu erkennen."""
    welt.ziel = ("agy", "chat-1")
    welt.antwort = dict(art="gestoppt")
    welt.schreiben("Erster Teil fertig.")
    welt.takt()
    assert not welt.gesendet and oa.status()["alpha"]["phase"] == "nutzer"


def test_ausschalten_waehrend_der_modellanfrage_haelt_orbi_auf(welt, monkeypatch):
    def fragen(*a, **k):
        monkeypatch.setattr(oa.projekt_folge, "weiter", lambda: {})
        return json.dumps(welt.antwort)
    oa.takt(welt.repo, fragen)
    assert not welt.gesendet


def test_nur_unbedenkliche_zeilen_gehen_ans_modell(welt):
    welt.schreiben("Zeile GEHEIM\nSoll ich weitermachen?")
    welt.takt()
    assert "GEHEIM" not in welt.gefragt[0][1] and "weitermachen" in welt.gefragt[0][1]


@pytest.mark.parametrize("fall", ["jung", "arbeitet", "abgebrochen", "nichts_offen", "limit", "aus", "pr"])
def test_hier_bleibt_orbi_still(welt, monkeypatch, fall):
    if fall == "jung":
        welt.schreiben(vor=20)
    elif fall == "arbeitet":
        welt.ruht = False
    elif fall == "abgebrochen":
        welt.schreiben(art="turn_aborted")
    elif fall == "nichts_offen":
        welt.baeume = [dict(name="wt-alpha", projekt="", branch="")]
    elif fall == "limit":
        def voll(*_a):
            raise fs.Warten("im Limit")
        monkeypatch.setattr(oa.fd, "_frei", voll)
    elif fall == "aus":
        oa.schalten("alpha", False)
    elif fall == "pr":
        welt.pr = "offen"
        welt.schreiben("Der Pull Request ist offen.")
    welt.takt()
    assert not welt.gesendet and not welt.gefragt


def test_ohne_fortschritt_ist_nach_zwei_anstoessen_schluss(welt):
    for nr in range(4):
        welt.schreiben(f"Soll ich weitermachen? {nr}")
        welt.takt()
    assert len(welt.gesendet) == 2 and "2-mal angestoßen" in oa.status()["alpha"]["text"]
    welt.stand = "b"      # es gab wieder Arbeit
    welt.schreiben("Soll ich weitermachen? neu")
    welt.takt()
    assert len(welt.gesendet) == 3


def test_wer_auf_etwas_wartet_bekommt_erst_geduld_und_dann_einen_anstoss(welt):
    welt.antwort = dict(art="wartet")
    welt.schreiben("Ich warte auf den Testlauf.")
    welt.takt()
    welt.takt(120)
    assert not welt.gesendet and len(welt.gefragt) == 1 and not oa.status()
    welt.takt(oa.GEDULD + 60)
    assert len(welt.gesendet) == 1 and len(welt.gefragt) == 1


def test_antwortet_der_nutzer_waehrenddessen_bleibt_orbi_still(welt):
    alt = welt.antwort
    def fragen(*_a, **_k):
        os.utime(welt.datei)
        return json.dumps(alt)
    oa.takt(welt.repo, fragen)
    assert not welt.gesendet


def test_abbruch_im_claude_chat_wird_erkannt(tmp_path):
    datei = tmp_path / "c.jsonl"
    def zeile(rolle, text):
        return json.dumps({"type": rolle, "message": {"role": rolle, "content": [{"type": "text", "text": text}]}}) + "\n"
    datei.write_text(zeile("assistant", "Ich baue") + zeile("user", "[Request interrupted by user]"), encoding="utf-8")
    assert oa._vom_nutzer_gestoppt("claude", datei)
    datei.write_text(datei.read_text(encoding="utf-8") + zeile("user", "weiter") + zeile("assistant", "Soll ich?"), encoding="utf-8")
    assert not oa._vom_nutzer_gestoppt("claude", datei)
