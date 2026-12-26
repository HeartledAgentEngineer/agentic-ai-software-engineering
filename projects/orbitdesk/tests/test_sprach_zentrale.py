"""Tests für die Sprachzentrale (`sprach_zentrale.py`)."""
from __future__ import annotations

from pathlib import Path
import pytest

from orbitdesk import kosten_budget, paare, sprach_zentrale, ziele

THEMA = "orbitdesk"


@pytest.fixture
def umgebung(tmp_path, monkeypatch):
    daten = tmp_path / "daten"
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    monkeypatch.setenv("ORBITDESK_DATEN", str(daten))
    monkeypatch.setenv("ORBITDESK_REPO", str(repo))
    paare.setzen(THEMA, "015accde-1234-7000-8000-000000000000", paare.laufend_bilden(THEMA), aktiv=True)
    return repo


def test_was_laeuft_wo_mit_aktivem_goal(umgebung):
    ziele.goal_anlegen_oder_aktualisieren(
        THEMA,
        titel="OrbitDesk Ausbau",
        zieltext="Test",
        laufende_arbeit="Implementiert Sprachadapter",
        naechster_schritt="Gesamtabnahme",
    )
    ansage = sprach_zentrale.was_laeuft_wo()
    assert "orbitdesk" in ansage
    assert "Implementiert Sprachadapter" in ansage
    assert "Gesamtabnahme" in ansage


def test_offene_pruefungen_und_blocker(umgebung):
    ziele.goal_anlegen_oder_aktualisieren(
        THEMA,
        titel="OrbitDesk",
        zieltext="Test",
        offene_aufgaben=["Prüfbericht erstellen", "Codex Gegenprüfung"],
        wartegrung="Wartet auf Codex-Freigabe",
    )
    ansage = sprach_zentrale.offene_pruefungen_und_blocker()
    assert "Wartet auf Codex-Freigabe" in ansage
    assert "2 Aufgaben oder Prüfungen" in ansage


def test_fragen_an_robin_bei_budget_warnung(umgebung):
    kosten_budget.budget_limit_setzen(THEMA, limit_usd=1.00)
    # Budget überschreiten
    try:
        kosten_budget.verbrauch_buchen(THEMA, modell="gpt-6-luna", input_tokens=2_500_000, output_tokens=0)
    except Exception:
        pass
    # Manuell auf Warnschwelle setzen
    kosten_budget.budget_limit_setzen(THEMA, limit_usd=0.10)

    ansage = sprach_zentrale.fragen_an_robin()
    assert "Robin" in ansage


def test_thema_ansage_einzeln(umgebung):
    ziele.goal_anlegen_oder_aktualisieren(
        THEMA,
        titel="OrbitDesk Leitwarte",
        zieltext="Steuerung",
        laufende_arbeit="Schritt 5 aktiv",
        naechster_schritt="Endtest",
    )
    ansage = sprach_zentrale.thema_ansage(THEMA)
    assert "Projekt orbitdesk" in ansage
    assert "Schritt 5 aktiv" in ansage
    assert "Endtest" in ansage


def test_limit_reset_und_wartende_tasks_berichte(umgebung):
    b1 = sprach_zentrale.limit_reset_bericht()
    assert isinstance(b1, str)
    assert len(b1) > 0

    b2 = sprach_zentrale.wartende_limit_tasks_bericht()
    assert isinstance(b2, str)
    assert len(b2) > 0


def test_thema_umbenennen_sprachausgabe(umgebung):
    from orbitdesk import assistent
    # Vorhandenes Thema THEMA ("orbitdesk") nach "orbit-core" umbenennen
    ansage = sprach_zentrale.thema_umbenennen(THEMA, "orbit-core")
    assert "orbitdesk" in ansage
    assert "orbit-core" in ansage
    assert "erfolgreich" in ansage

    # Fehlerfall ungültiger Name
    ansage_err = sprach_zentrale.thema_umbenennen("ungueltig/name", "ziel")
    assert "nicht umbenannt werden" in ansage_err


def test_wer_arbeitet_gerade_sprachausgabe():
    from unittest.mock import patch
    from orbitdesk import chat_inspektor

    # Fall 1: Keine rechnenden Agenten und keine offenen Chats
    with patch.object(chat_inspektor, "wer_rechnet_gerade", return_value=[]), \
         patch.object(chat_inspektor, "aktive_chats_aller_harnesse", return_value=[]):
        ansage_leer = sprach_zentrale.wer_arbeitet_gerade_bericht()
        assert "kein Agent aktiv" in ansage_leer

    # Fall 1b: Kein Rechner, aber die jüngste Sitzung war eben noch aktiv – das wird gesagt
    from datetime import datetime, timedelta, timezone
    frisch = (datetime.now(timezone.utc) - timedelta(seconds=120)).strftime("%Y-%m-%dT%H:%M:%S")
    with patch.object(chat_inspektor, "wer_rechnet_gerade", return_value=[]), \
         patch.object(chat_inspektor, "aktive_chats_aller_harnesse",
                      return_value=[_chat("Hermes", "personal AI agent", "personal-ai-agent", frisch)]):
        ansage_frisch = sprach_zentrale.wer_arbeitet_gerade_bericht()
    assert "kein Agent aktiv" in ansage_frisch
    assert "jüngste Sitzung" in ansage_frisch
    assert "personal-ai-agent" in ansage_frisch
    assert "vor 2 Minuten" in ansage_frisch

    # Fall 2: Rechnende Agenten vorhanden
    rechnend = [
        {"thema": "orbitdesk", "harness": "Antigravity", "detail": "Führt Tool run_command aus"}
    ]
    with patch.object(chat_inspektor, "wer_rechnet_gerade", return_value=rechnend):
        ansage_aktiv = sprach_zentrale.wer_arbeitet_gerade_bericht()
        assert "Antigravity" in ansage_aktiv
        assert "orbitdesk" in ansage_aktiv
        assert "run_command" in ansage_aktiv


def test_chat_inhalt_bericht_sprachausgabe():
    from unittest.mock import patch
    from orbitdesk import chat_inspektor

    with patch.object(chat_inspektor, "chat_inhalt_zusammenfassung", return_value="In orbitdesk bat Robin um Umbenennung."):
        ansage = sprach_zentrale.chat_inhalt_bericht("orbitdesk")
        assert "In orbitdesk bat Robin um Umbenennung." in ansage


# --- v0.7.6: ehrliche Chat-Antwort und Sperren-Bericht ------------------------------------------------


def _chat(quelle, titel, thema, zeit):
    from orbitdesk import chat_discovery
    return chat_discovery.ChatVorschlag(thema=thema, titel=titel, quelle=quelle, sitzung_id="sess-" + thema, zeit=zeit)


def test_welche_chats_arbeiten_nennt_live_rechner_und_alter():
    from unittest.mock import patch
    from orbitdesk import chat_inspektor
    from datetime import datetime, timedelta, timezone

    jetzt = datetime.now(timezone.utc)
    frisch = (jetzt - timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%S")
    alt = (jetzt - timedelta(hours=30)).strftime("%Y-%m-%dT%H:%M:%S")
    chats = [
        _chat("Hermes", "orbitdesk", "orbitdesk", frisch),
        _chat("Hermes", "dauerlauf-nov", "dauerlauf-nov", frisch),
        _chat("Claude", "7c7e8fa2-e9c4-4289-935a-008d7c2a5f0a", "7c7e8fa2-e9c4-4289-935a-008d7c2a5f0a", alt),
    ]
    rechnend = [{"thema": "orbitdesk", "harness": "Hermes", "detail": "Rechnet / führt Befehle aus"}]
    with patch.object(chat_inspektor, "wer_rechnet_gerade", return_value=rechnend), \
         patch.object(chat_inspektor, "aktive_chats_aller_harnesse", return_value=chats):
        ansage = sprach_zentrale.welche_chats_arbeiten_bericht()

    assert "Gerade rechnet: Hermes im Thema orbitdesk" in ansage
    assert "„orbitdesk“" in ansage
    assert "vor 10 Minuten" in ansage
    assert "7c7e8fa2" not in ansage          # Kennung wird nicht gesprochen
    assert "eine Sitzung" in ansage
    assert "vor 30 Stunden" in ansage
    assert "nichts offen" in ansage          # Codex und Antigravity ohne Chat


def test_aktivbericht_ohne_rechner_aber_frischer_sitzung_nennt_juengste_aktivitaet():
    """Robin sah den Personal AI Agent laufen; der Bericht darf dann nicht „alles ist ruhig" wirken."""
    from unittest.mock import patch
    from orbitdesk import chat_inspektor
    from datetime import datetime, timedelta, timezone

    frisch = (datetime.now(timezone.utc) - timedelta(seconds=120)).strftime("%Y-%m-%dT%H:%M:%S")
    chats = [_chat("Hermes", "egal", "personal-ai-agent", frisch)]
    with patch.object(chat_inspektor, "wer_rechnet_gerade", return_value=[]), \
         patch.object(chat_inspektor, "aktive_chats_aller_harnesse", return_value=chats):
        ansage = sprach_zentrale.welche_chats_arbeiten_bericht()
    assert "kein Agent in genau diesem Moment" in ansage
    assert "die jüngste Sitzung (Hermes „personal-ai-agent“)" in ansage
    assert "war aber vor 2 Minuten aktiv" in ansage
    assert "alle warten auf eine Eingabe" not in ansage
    assert "Offene Chats je Harness" in ansage


def test_aktivbericht_bei_lauter_alten_sitzungen_bleibt_beim_warte_text():
    from unittest.mock import patch
    from orbitdesk import chat_inspektor
    from datetime import datetime, timedelta, timezone

    alt = (datetime.now(timezone.utc) - timedelta(hours=30)).strftime("%Y-%m-%dT%H:%M:%S")
    chats = [_chat("Hermes", "lange her", "lange-her", alt)]
    with patch.object(chat_inspektor, "wer_rechnet_gerade", return_value=[]), \
         patch.object(chat_inspektor, "aktive_chats_aller_harnesse", return_value=chats):
        ansage = sprach_zentrale.welche_chats_arbeiten_bericht()
    assert "alle warten auf eine Eingabe" in ansage
    assert "jüngste Sitzung" not in ansage


def test_welche_chats_arbeiten_ohne_rechner_und_ohne_chats():
    from unittest.mock import patch
    from orbitdesk import chat_inspektor

    with patch.object(chat_inspektor, "wer_rechnet_gerade", return_value=[]), \
         patch.object(chat_inspektor, "aktive_chats_aller_harnesse", return_value=[]):
        ansage = sprach_zentrale.welche_chats_arbeiten_bericht()
    assert "kein Agent" in ansage
    assert "keine offenen Chats" in ansage


def test_protokoll_bericht_uebersetzt_begriffe_und_nennt_alter():
    """„Was hast du zuletzt geändert?" wird in Klartext übersetzt, mit Alter, ohne Rohbegriffe."""
    from orbitdesk import protokoll

    protokoll.schreiben("", "typefree", "orbi_master_setzen", "ok")
    protokoll.schreiben("", "orbitdesk", "orbi_ziel_setzen", "ok")
    bericht = sprach_zentrale.protokoll_bericht()
    assert "Master gesetzt" in bericht and "typefree" in bericht
    assert "Ziel gesetzt" in bericht and "orbitdesk" in bericht
    assert "gerade eben" in bericht          # frisch geschrieben
    assert "master_setzen" not in bericht    # Rohbegriff wird übersetzt


def test_protokoll_bericht_leer_sagt_das_ehrlich():
    bericht = sprach_zentrale.protokoll_bericht()
    assert "noch nichts" in bericht.lower()


def test_protokoll_bericht_zeigt_fehler_grund():
    from orbitdesk import protokoll

    protokoll.schreiben("", "typefree", "orbi_thema_uebergeben", "Thema gerade belegt")
    bericht = sprach_zentrale.protokoll_bericht()
    assert "Thema gerade belegt" in bericht


def test_chat_haengt_bericht_nennt_volles_fenster_und_stillen_chat():
    from unittest.mock import patch
    from orbitdesk import chat_inspektor, signale
    from datetime import datetime, timedelta, timezone

    alt = (datetime.now(timezone.utc) - timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%S")
    chat = _chat("Codex", "Portfolio chat codex nun angelegt", "portfolio-chat-codex-nun-angelegt", alt)
    fenster = type("F", (), {"name": "5h", "prozent": 100.0})()
    limit = type("L", (), {"anbieter": "Codex", "titel": "OpenAI ChatGPT Plus (Codex)", "fenster": (fenster,)})()
    with patch.object(chat_inspektor, "aktive_chats_aller_harnesse", return_value=[chat]), \
         patch.object(signale, "alle_limits_lesen", return_value=[limit]):
        ansage = sprach_zentrale.chat_haengt_bericht("welcher chat hängt bei chatgpt codex")

    assert "Codex 5h 100 %" in ansage
    assert "portfolio-chat-codex-nun-angelegt" in ansage
    assert "zuletzt aktiv vor 2 Stunden" in ansage
    assert "ins Limit gelaufenen Chat" in ansage


def test_chat_haengt_bericht_ohne_volles_fenster_und_ohne_chat():
    from unittest.mock import patch
    from orbitdesk import chat_inspektor, signale

    fenster = type("F", (), {"name": "5h", "prozent": 42.0})()
    limit = type("L", (), {"anbieter": "Codex", "titel": "OpenAI ChatGPT Plus (Codex)", "fenster": (fenster,)})()
    with patch.object(chat_inspektor, "aktive_chats_aller_harnesse", return_value=[]), \
         patch.object(signale, "alle_limits_lesen", return_value=[limit]):
        ansage = sprach_zentrale.chat_haengt_bericht("hängt ein chat bei codex")

    assert "kein Kontingent-Fenster voll" in ansage
    assert "keine Sitzungen" in ansage
    assert "ins Limit gelaufenen Chat" not in ansage


def test_lage_bericht_buendelt_rechner_fenster_messfehler_und_sperren(tmp_path):
    import json
    from unittest.mock import patch
    from datetime import datetime, timezone
    from orbitdesk import chat_inspektor, signale, wartet, zustand

    (tmp_path / "messfehler.json").write_text(json.dumps({
        "claude": {"kategorie": "anmeldung_abgelaufen", "text": "Claude-Messzugang abgelaufen"},
    }), encoding="utf-8")

    fenster = type("F", (), {"name": "5h", "prozent": 100.0, "reset": datetime(2026, 11, 12, 2, 8, tzinfo=timezone.utc)})()
    limit = type("L", (), {"anbieter": "Codex", "titel": "OpenAI ChatGPT Plus (Codex)", "fenster": (fenster,), "fehler": None})()
    rechnend = [{"thema": "orbitdesk", "harness": "Hermes", "detail": "Rechnet"}]

    with patch.object(chat_inspektor, "wer_rechnet_gerade", return_value=rechnend), \
         patch.object(signale, "alle_limits_lesen", return_value=[limit]), \
         patch.object(signale, "daten_ordner", return_value=tmp_path), \
         patch.object(wartet, "alle_lesen", return_value=[]):
        ansage = sprach_zentrale.lage_bericht()

    assert "Gerade rechnet: Hermes im Thema orbitdesk" in ansage
    assert "Codex 5h 100 %" in ansage
    assert "Reset" in ansage
    assert "Claude-Messzugang abgelaufen" in ansage


def test_lage_bericht_ohne_alles_meldet_ruhe(tmp_path):
    from unittest.mock import patch
    from orbitdesk import chat_inspektor, signale, wartet

    with patch.object(chat_inspektor, "wer_rechnet_gerade", return_value=[]), \
         patch.object(signale, "alle_limits_lesen", return_value=[]), \
         patch.object(signale, "daten_ordner", return_value=tmp_path), \
         patch.object(wartet, "alle_lesen", return_value=[]):
        ansage = sprach_zentrale.lage_bericht()

    assert "kein Agent" in ansage
    assert "ruhig" in ansage or "keine" in ansage.lower()


def test_themen_bericht_nennt_namen_mit_master():
    from unittest.mock import patch
    from orbitdesk import modi, paare

    themen = [type("P", (), {"thema": "orbitdesk"})(), type("P", (), {"thema": "typefree"})()]
    profile = {"orbitdesk": type("M", (), {"master": "claude"})(), "typefree": type("M", (), {"master": "codex"})()}
    with patch.object(paare, "lesen", return_value=themen), \
         patch.object(modi, "profil", side_effect=lambda t: profile[t]):
        ansage = sprach_zentrale.themen_bericht()

    assert "2 Themen" in ansage
    assert "orbitdesk (Master claude)" in ansage
    assert "typefree (Master codex)" in ansage


def test_wann_frei_bericht_nennt_fenster_und_restzeit():
    from unittest.mock import patch
    from datetime import datetime, timedelta, timezone
    from orbitdesk import signale

    jetzt = datetime.now(timezone.utc)
    f5 = type("F", (), {"name": "5h", "prozent": 100.0, "reset": jetzt + timedelta(minutes=6, seconds=30)})()
    fw = type("F", (), {"name": "Woche", "prozent": 47.0, "reset": jetzt + timedelta(days=6, seconds=30)})()
    limit = type("L", (), {"anbieter": "Codex", "titel": "OpenAI ChatGPT Plus (Codex)", "fenster": (f5, fw)})()
    with patch.object(signale, "alle_limits_lesen", return_value=[limit]):
        ansage = sprach_zentrale.wann_frei_bericht("wann ist codex wieder frei")

    assert "Codex" in ansage
    assert "5h 100 %" in ansage
    assert "noch 6 min" in ansage
    assert "Woche 47 %" in ansage


def test_wann_frei_bericht_hermes_hat_kein_abo_fenster():
    ansage = sprach_zentrale.wann_frei_bericht("wann ist hermes wieder frei")
    assert "kein Abo-Fenster" in ansage


def test_fehler_bericht_liest_messfehler(tmp_path):
    import json
    from unittest.mock import patch
    from orbitdesk import signale

    (tmp_path / "messfehler.json").write_text(json.dumps({
        "claude": {"text": "Claude-Messzugang abgelaufen – auth login nötig"},
    }), encoding="utf-8")
    with patch.object(signale, "daten_ordner", return_value=tmp_path):
        ansage = sprach_zentrale.fehler_bericht()
    assert "Claude-Messzugang abgelaufen" in ansage


def test_fehler_bericht_ohne_datei_meldet_sauber(tmp_path):
    from unittest.mock import patch
    from orbitdesk import signale

    with patch.object(signale, "daten_ordner", return_value=tmp_path):
        ansage = sprach_zentrale.fehler_bericht()
    assert "Keine Messfehler" in ansage


def test_neuigkeiten_bericht_nennt_letzte_commits_mit_alter():
    from unittest.mock import patch
    from datetime import datetime, timedelta, timezone

    ct = int((datetime.now(timezone.utc) - timedelta(hours=2)).timestamp())
    fake = type("P", (), {"returncode": 0, "stdout": f"abc1234|{ct}|fix(orbitdesk): v0.7.7 fertig\n"})()
    with patch("orbitdesk.sprach_zentrale.subprocess.run", return_value=fake):
        ansage = sprach_zentrale.neuigkeiten_bericht()
    assert "fix(orbitdesk): v0.7.7 fertig" in ansage
    assert "vor 2 Stunden" in ansage


def test_master_wirklichkeit_und_bericht_nennen_abweichungen():
    from unittest.mock import patch
    from types import SimpleNamespace
    from datetime import datetime, timedelta, timezone
    from orbitdesk import chat_inspektor, chat_zuordnung, modi, paare

    jetzt = datetime.now(timezone.utc)
    frisch = (jetzt - timedelta(minutes=30)).strftime("%Y-%m-%dT%H:%M:%S")
    alt = (jetzt - timedelta(days=3)).strftime("%Y-%m-%dT%H:%M:%S")
    themen = [type("P", (), {"thema": "portfolio-optimierung"})(),
              type("P", (), {"thema": "typefree"})()]
    profile = {"portfolio-optimierung": type("M", (), {"master": "claude"})(),
               "typefree": type("M", (), {"master": "agy"})()}
    zuordnung = {"agy:aaa": "portfolio-optimierung", "claude:bbb": "portfolio-optimierung", "agy:ccc": "typefree"}
    chats = [SimpleNamespace(quelle="Antigravity", sitzung_id="aaa", zeit=frisch, thema="t", titel="t"),
             SimpleNamespace(quelle="Claude", sitzung_id="bbb", zeit=alt, thema="t", titel="t"),
             SimpleNamespace(quelle="Antigravity", sitzung_id="ccc", zeit=frisch, thema="t", titel="t")]
    with patch.object(paare, "lesen", return_value=themen), \
         patch.object(modi, "profil", side_effect=lambda t: profile[t]), \
         patch.object(chat_zuordnung, "zuordnung_lesen", return_value=zuordnung), \
         patch.object(chat_inspektor, "aktive_chats_aller_harnesse", return_value=chats):
        zeilen = sprach_zentrale.master_wirklichkeit()
        bericht = sprach_zentrale.master_wirklichkeit_bericht()

    assert zeilen[0]["wirklich"] == "agy"                    # die jüngste registrierte Aktivität gewinnt
    assert zeilen[1]["wirklich"] == "agy"
    assert "portfolio-optimierung" in bericht
    assert "Antigravity" in bericht and "Abweichungen" in bericht
    assert "Gleiche die Master ab" in bericht


def test_master_wirklichkeit_bericht_ohne_abweichung():
    from unittest.mock import patch
    from types import SimpleNamespace
    from datetime import datetime, timedelta, timezone
    from orbitdesk import chat_inspektor, chat_zuordnung, modi, paare

    jetzt = datetime.now(timezone.utc)
    frisch = (jetzt - timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%S")
    themen = [type("P", (), {"thema": "typefree"})(), type("P", (), {"thema": "orbitdesk"})()]
    profile = {"typefree": type("M", (), {"master": "agy"})(),
               "orbitdesk": type("M", (), {"master": "kontingent"})()}
    zuordnung = {"agy:ccc": "typefree", "agy:ddd": "orbitdesk"}
    chats = [SimpleNamespace(quelle="Antigravity", sitzung_id="ccc", zeit=frisch, thema="t", titel="t"),
             SimpleNamespace(quelle="Antigravity", sitzung_id="ddd", zeit=frisch, thema="t", titel="t")]
    with patch.object(paare, "lesen", return_value=themen), \
         patch.object(modi, "profil", side_effect=lambda t: profile[t]), \
         patch.object(chat_zuordnung, "zuordnung_lesen", return_value=zuordnung), \
         patch.object(chat_inspektor, "aktive_chats_aller_harnesse", return_value=chats):
        bericht = sprach_zentrale.master_wirklichkeit_bericht()
    assert "Alle Master passen" in bericht
    assert "Abweichungen" not in bericht


def test_ziel_arbeitet_bereits_erkennt_frischen_registrierten_chat():
    from unittest.mock import patch
    from types import SimpleNamespace
    from datetime import datetime, timedelta, timezone
    from orbitdesk import chat_inspektor, chat_zuordnung

    jetzt = datetime.now(timezone.utc)
    frisch = (jetzt - timedelta(minutes=30)).strftime("%Y-%m-%dT%H:%M:%S")
    with patch.object(chat_zuordnung, "zuordnung_lesen", return_value={"claude:445e": "portfolio-optimierung"}), \
         patch.object(chat_inspektor, "aktive_chats_aller_harnesse",
                      return_value=[SimpleNamespace(quelle="Claude", sitzung_id="445e", zeit=frisch, thema="t", titel="t")]):
        hinweis = sprach_zentrale.ziel_arbeitet_bereits("claude", "portfolio-optimierung")
        leer = sprach_zentrale.ziel_arbeitet_bereits("codex", "portfolio-optimierung")
    assert "bereits ein registrierter Chat" in hinweis
    assert "Nur Rolle wechseln" in hinweis
    assert leer == ""


def test_master_wirklichkeit_beruecksichtigt_codex_thread_aus_paar_allein():
    from unittest.mock import patch
    from types import SimpleNamespace
    from datetime import datetime, timezone
    from orbitdesk import chat_inspektor, chat_zuordnung, modi, paare

    thread = "015accde-1234-7000-8000-000000000000"
    paar = SimpleNamespace(thema="portfolio-optimierung", codex_thread=thread)
    chat = SimpleNamespace(quelle="Codex", sitzung_id=thread,
                           zeit=datetime.now(timezone.utc).isoformat(), thema="t", titel="t")
    with patch.object(paare, "lesen", return_value=[paar]), \
         patch.object(modi, "profil", return_value=SimpleNamespace(master="claude")), \
         patch.object(chat_zuordnung, "zuordnung_lesen", return_value={}), \
         patch.object(chat_inspektor, "aktive_chats_aller_harnesse", return_value=[chat, chat]):
        zeilen = sprach_zentrale.master_wirklichkeit()

    assert zeilen[0]["wirklich"] == "codex"
    assert zeilen[0]["chats"] == 1


def test_ziel_codex_nimmt_nur_den_exakten_thread_aus_dem_paar():
    from unittest.mock import patch
    from types import SimpleNamespace
    from datetime import datetime, timezone
    from orbitdesk import chat_inspektor, chat_zuordnung, paare

    thread = "015accde-1234-7000-8000-000000000000"
    paar = SimpleNamespace(thema="portfolio-optimierung", codex_thread=thread)
    chat = SimpleNamespace(quelle="Codex", sitzung_id="anderer-thread",
                           zeit=datetime.now(timezone.utc).isoformat(), thema="t", titel="t")
    with patch.object(paare, "lesen", return_value=[paar]), \
         patch.object(chat_zuordnung, "zuordnung_lesen", return_value={}), \
         patch.object(chat_inspektor, "aktive_chats_aller_harnesse", return_value=[chat]):
        hinweis_falsch = sprach_zentrale.ziel_arbeitet_bereits("codex", "portfolio-optimierung")
    assert hinweis_falsch == ""

    chat.sitzung_id = thread
    with patch.object(paare, "lesen", return_value=[paar]), \
         patch.object(chat_zuordnung, "zuordnung_lesen", return_value={}), \
         patch.object(chat_inspektor, "aktive_chats_aller_harnesse", return_value=[chat]):
        hinweis_exakt = sprach_zentrale.ziel_arbeitet_bereits("codex", "portfolio-optimierung")
    assert "bereits ein registrierter Chat" in hinweis_exakt


def test_was_laeuft_wo_nennt_fremd_rechnende_agenten():
    from unittest.mock import patch
    from orbitdesk import chat_inspektor

    rechnend = [{"thema": "fremdprojekt", "harness": "Hermes", "detail": "Rechnet"}]
    with patch.object(chat_inspektor, "wer_rechnet_gerade", return_value=rechnend):
        ansage = sprach_zentrale.was_laeuft_wo()
    assert "fremdprojekt" in ansage
    assert "Daneben rechnet" in ansage


def test_haengende_arbeiten_meldet_alte_sperrdatei(umgebung):
    import os
    from datetime import datetime, timedelta, timezone

    daten = Path(os.environ["ORBITDESK_DATEN"])
    daten.mkdir(parents=True, exist_ok=True)
    p = daten / "automatik-altprojekt.lock"
    p.write_text("", encoding="utf-8")
    alt = (datetime.now(timezone.utc) - timedelta(days=3)).timestamp()
    os.utime(p, (alt, alt))

    ansage = sprach_zentrale.haengende_arbeiten_bericht()
    assert "automatik-altprojekt" in ansage
    assert "seit 3 Tagen" in ansage


def test_haengende_arbeiten_ignoriert_junge_und_gehaltene_sperren(umgebung):
    import os
    from datetime import datetime, timedelta, timezone
    from orbitdesk import zustand

    daten = Path(os.environ["ORBITDESK_DATEN"])
    daten.mkdir(parents=True, exist_ok=True)
    (daten / "automatik-frisch.lock").write_text("", encoding="utf-8")
    gehalten = daten / "automatik-laeuft.lock"
    gehalten.write_text("", encoding="utf-8")
    alt = (datetime.now(timezone.utc) - timedelta(days=5)).timestamp()
    os.utime(gehalten, (alt, alt))

    with zustand.thema_sperre("laeuft") as ok:
        assert ok
        ansage = sprach_zentrale.haengende_arbeiten_bericht()
    assert "frisch" not in ansage
    assert "laeuft" not in ansage


def test_haengende_arbeiten_meldet_wartende_meldung(umgebung):
    from datetime import datetime, timedelta, timezone
    from orbitdesk import wartet

    wartet.setzen(THEMA, "auf Freigabe von Codex", jetzt=datetime.now(timezone.utc) - timedelta(days=4))
    ansage = sprach_zentrale.haengende_arbeiten_bericht()
    assert THEMA in ansage
    assert "auf Freigabe von Codex" in ansage
    assert "seit 4 Tagen" in ansage


def test_haengende_arbeiten_ohne_befund(umgebung):
    ansage = sprach_zentrale.haengende_arbeiten_bericht()
    assert "Nichts hängt" in ansage

