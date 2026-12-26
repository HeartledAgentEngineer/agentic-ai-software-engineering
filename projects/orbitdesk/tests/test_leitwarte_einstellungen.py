"""#393: Einstellungen hinter dem Zahnrad; das Rechtsklick-Menü entfällt, jede Funktion hat einen neuen Platz."""
from __future__ import annotations

import json
import re
import threading
import time
from dataclasses import replace

import pytest

pystray = pytest.importorskip("pystray")   # Taskleisten-Symbol gibt es nur unter Windows

from orbitdesk import (anzeige, leiste, leiste_auftrag, leitwarte_steuerung as ls, leitwarte_ui,  # noqa: E402
                             matrix_konfiguration, modi, zustand)
from orbitdesk import uebersicht_modell as um  # noqa: E402


@pytest.fixture(autouse=True)
def daten(tmp_path, monkeypatch):
    monkeypatch.setenv("ORBITDESK_DATEN", str(tmp_path / "daten"))
    return tmp_path


def _snap(tmp_path):
    return replace(um.leer("test"), automatik=False, kaskade_rueckweg=False, repo=tmp_path, schreiben=True,
                   schreib_hinweis="", wechsel_pruefbar=True)


# --- Auftrag vom Fenster an das Symbol ----------------------------------------------------------------

def test_auftrag_wird_quittiert_und_nur_einmal_ausgefuehrt():
    geholt = []

    def symbol():
        while not geholt:
            auftrag = leiste_auftrag.abholen()
            if auftrag:
                geholt.append(auftrag)
            time.sleep(0.01)

    faden = threading.Thread(target=symbol, daemon=True)
    faden.start()
    assert leiste_auftrag.senden("modelle", frist=5, takt=0.01) is True
    faden.join(5)
    assert geholt[0][1] == "modelle"
    assert leiste_auftrag.abholen() is None and leiste_auftrag.abholen(geholt[0][0]) is None


def test_ohne_symbol_bleibt_kein_auftrag_liegen():
    assert leiste_auftrag.senden("beenden", frist=0.05, takt=0.01) is False
    assert leiste_auftrag.abholen() is None


@pytest.mark.parametrize("auftrag", [{"id": "a", "art": "beenden", "zeit": 1000.0}, {"id": "a", "art": "loeschen", "zeit": 5000.0},
                                     {"id": 7, "art": "beenden", "zeit": 5000.0}, {"art": "beenden"}, []])
def test_alte_fremde_und_kaputte_auftraege_verfallen(auftrag):
    leiste_auftrag._atomar_schreiben(leiste_auftrag._datei(), json.dumps(auftrag))
    assert leiste_auftrag.abholen(jetzt=5000.0) is None


def test_symbol_fuehrt_auftraege_mit_den_bisherigen_wegen_aus(monkeypatch):
    monkeypatch.setattr(leiste.pystray, "Icon", lambda *a, **k: None)
    monkeypatch.setattr(leiste, "AUFTRAG_TAKT_SEKUNDEN", 0.001)
    symbol, getan = leiste.Leiste(), []
    auftraege = iter([None, ("1", "anmelden"), ("2", "modelle"), ("3", "beenden")])
    monkeypatch.setattr(leiste.leiste_auftrag, "abholen", lambda letzte="": next(auftraege))
    monkeypatch.setattr(symbol, "_claude_anmelden_aktion", lambda: getan.append("anmelden") or 1 / 0)    # Fehler beendet nichts
    monkeypatch.setattr(symbol, "_modelle_aktualisieren_aktion", lambda: getan.append("modelle"))
    monkeypatch.setattr(symbol, "_beenden", lambda: (getan.append("beenden"), symbol._stopp.set()))
    symbol._auftrag_takt()
    assert getan == ["anmelden", "modelle", "beenden"]


def test_symbol_hat_kein_menue_mehr_aber_den_linksklick(monkeypatch):
    menues, geoeffnet = [], []
    monkeypatch.setattr(leiste.pystray, "Icon", lambda *a, **k: menues.append(k["menu"]))
    monkeypatch.setattr(leiste.Leiste, "_web_aktion", lambda self, *a: geoeffnet.append(1))
    leiste.Leiste()
    assert isinstance(menues[0], pystray.Menu) and menues[0].visible is False      # nichts zu zeigen: kein Rechtsklick-Menü
    menues[0](None)
    assert geoeffnet == [1]


# --- Aktionen ------------------------------------------------------------------------------------------

def test_anmelden_und_abgleichen_mit_einem_klick_beenden_erst_nach_ja(tmp_path, monkeypatch):
    gesendet = []
    monkeypatch.setattr(leiste_auftrag, "senden", lambda art: gesendet.append(art) or True)
    for art in ("anmelden", "modelle"):
        antwort = ls.ausfuehren({"art": art}, lambda: _snap(tmp_path))
        assert antwort["ok"] is True and antwort["wartet"] is False
    frage = ls.ausfuehren({"art": "beenden"}, lambda: _snap(tmp_path))
    assert frage["wartet"] is True and "Laufende Chats arbeiten weiter" in frage["frage"] and gesendet == ["anmelden", "modelle"]
    assert ls.ausfuehren({"art": "beenden", "bestaetigt": True}, lambda: _snap(tmp_path))["ok"] is True
    assert gesendet[-1] == "beenden"


def test_ohne_symbol_sagt_die_antwort_was_zu_tun_ist(tmp_path, monkeypatch):
    monkeypatch.setattr(leiste_auftrag, "senden", lambda art: False)
    antwort = ls.ausfuehren({"art": "anmelden"}, lambda: _snap(tmp_path))
    assert antwort["ok"] is False and "über die Verknüpfung neu" in antwort["text"]


def test_standard_programm_erst_nach_ja_und_rueckgabe_nur_bei_codex(tmp_path, monkeypatch):
    from orbitdesk import wechsel
    gewechselt, rueck = [], threading.Event()
    monkeypatch.setattr(zustand, "lesen", lambda: zustand.Zustand(master="claude"))
    monkeypatch.setattr(wechsel, "wechseln", lambda wert: gewechselt.append(wert) or wechsel.Ergebnis("gewechselt", wert, None, ""))
    monkeypatch.setattr(ls.rueckgabe, "rueckgabe", rueck.set)
    assert "Übergabe-Nachricht" in ls.ausfuehren({"art": "standard_master", "wert": "codex"}, lambda: _snap(tmp_path))["frage"]
    assert gewechselt == []
    assert ls.ausfuehren({"art": "standard_master", "wert": "codex", "bestaetigt": True}, lambda: _snap(tmp_path))["ok"] is True
    assert gewechselt == ["codex"] and rueck.wait(5)
    for falsch in ("claude", "beamen", None):
        with pytest.raises(ls.SteuerFehler):
            ls.ausfuehren({"art": "standard_master", "wert": falsch, "bestaetigt": True}, lambda: _snap(tmp_path))


# --- Alt gegen neu ---------------------------------------------------------------------------------------

UMZUG = {     # Punkt im früheren Rechtsklick-Menü -> Stelle in der Oberfläche
    "Hauptschalter Automatik": '"Automatisch wechseln"', "Aktualisieren": "/api/kontingente/messen",
    "Live-Anruf mit Orbi": "/api/orbi/anruf", "Anmelden bei Claude": 'steuerAktion("anmelden"',
    "Übergabe starten": 'verwOeffnen("uebergabe")', "offene Wechsel": '"Offene Übergabe: "',
    "Beenden": 'steuerAktion("beenden"', "Wechsel-Schwelle": 'steuerAktion("schwelle"',
    "Modelle aktualisieren": 'steuerAktion("modelle"', "Automatik je Thema": '"Wechselt bei Limit"',
    "Automatik-Weg": 'steuerAktion("weg"', "Arbeitsmodus: Master": '"Zuständig"', "Arbeitsmodus: Ausführer": '"Setzt um"',
    "Arbeitsmodus: Modell": 'feld("Modell"', "Standard-Master": 'steuerAktion("standard_master"',
}


@pytest.mark.parametrize("alt", UMZUG)
def test_jeder_menuepunkt_hat_einen_neuen_platz(alt):
    assert UMZUG[alt] in leitwarte_ui.render_js()


def test_einstellungen_sprechen_normale_worte():
    js = leitwarte_ui.render_js()
    teil = js[js.index("  function einstAbschnitt("):js.index("  function limitWirkung(")]
    texte = " ".join(re.findall(r'"([^"]*)"', teil))
    for wort in ("Lage", "Kaskade", "Cooldown", "Harness", "Tray", "Matrix", "Argon", "Master "):
        assert wort not in texte, wort
    assert teil.index('"Wenn ein Abo im Limit ist"') < teil.index('"Wer arbeitet woran"') < teil.index('"Darstellung"')
    assert "function fokusWer(" in teil and "fokusWer(projekt);" in js          # auch direkt am Projekt umstellbar


def test_stand_nennt_das_standard_programm(tmp_path, monkeypatch):
    monkeypatch.setattr(zustand, "lesen", lambda: zustand.Zustand(master="hermes"))
    stand = ls.stand(lambda: _snap(tmp_path), lambda: [], lambda: {})
    assert stand["standard_master"] == "hermes" and [w["wert"] for w in stand["standard_wahl"]] == list(zustand.MASTER)
    assert anzeige.MASTER_NAMEN["claude"] in [w["text"] for w in stand["standard_wahl"]]


# --- „Argon“ ----------------------------------------------------------------------------------------------

def test_argon_ist_weg_und_alte_auswahl_bleibt_lesbar(tmp_path):
    assert "argon" not in json.dumps([modi.AGY_MODELLE, matrix_konfiguration.PRESETS, matrix_konfiguration.VERFUEGBARE_MASTER,
                                      matrix_konfiguration.VERFUEGBARE_PRUEFER, matrix_konfiguration.VERFUEGBARE_WORKER,
                                      matrix_konfiguration.VERFUEGBARE_ROTATIONEN]).lower()
    datei = tmp_path / "matrix.json"
    datei.write_text(json.dumps({"preset": "Antigravity & Argon (Google AI)", "lage_1": {"master": "Argon (Antigravity)"}}), encoding="utf-8")
    gelesen = matrix_konfiguration.matrix_lesen(datei)
    assert gelesen["preset"] in matrix_konfiguration.PRESETS and gelesen["lage_1"]["master"] == "Gemini (Antigravity)"
