"""Tests für die Orbi-Sitzung (Gedächtnis, Bestätigung, Handlungsweiche, Datenschutz) mit Attrappen.

Kein Test berührt echte Chats, Transporte, OpenRouter oder die Sprachausgabe: Modellaufruf, HTTP-Client, Aktionen und
`klaus_engine.sprechen` sind ersetzt; `ORBITDESK_DATEN` zeigt (conftest) auf einen leeren Temp-Ordner.
"""
from __future__ import annotations

import asyncio
import json
import threading
import time
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from orbitdesk import (alle, assistent, chat_inspektor, chat_register, chat_zuordnung, modi, orbi_planer,
                             orbi_sitzung, paare, pruefer_wahl, sprach_agent, sprach_zentrale, ziele)

THEMEN = ["master-schalter", "personal-ai-agent", "portfolio-optimierung", "typefree"]
GEHEIMTITEL = "GEHEIMTITEL-XYZ"
GEHEIMKENNUNG = "KENNUNG-123"

SCHREIBSAETZE = {
    "umbenennen": "Benenne das Thema master-schalter auf orbitdesk um",
    "uebergeben": "Übergebe master-schalter an hermes",
    "uebergabe_machen": "Mache die Übergabe an antigravity",
    "neues_thema": "Lege ein neues Thema an foo",
    "loeschen": "Lösche das Thema typefree",
    "sync": "Synchronisiere die Stände",
    "goal_loeschen": "Lösche das Goal für typefree",
    "chat_uebernehmen": "Übernimm den Chat foo",
    "master": "Setze den Master für typefree auf codex",
    "worker": "Setze den Ausführer für typefree auf claude",
    "pruefer": "Setze den Prüfer für typefree auf hermes",
    "arbeitsweise": "Setze die Arbeitsweise für typefree auf vibe",
    "naechster_schritt": "Nächster Schritt bei typefree ist Tests schreiben",
}
# Reine Fragen: landen im Frage-Weg (Modell mit Kontext). „Lage" und „Wann ist das Limit wieder frei?"
# sind seit v0.7.8 lokale Lesebefehle (deterministisch, ohne Modellaufruf) und werden dort getestet.
FRAGEN = ["Was läuft wo?", "Wer rechnet gerade?", "Wie stehen die Quoten und Antigravity?", "Welche Blocker gibt es?",
          "Wie schätzt du das Ganze ein?", "Wie würdest du das angehen?", "Wie sind die Budgets?"]


def plan_json(*schritte: dict) -> str:
    return json.dumps({"art": "plan", "schritte": list(schritte)}, ensure_ascii=False)


def schritt(werkzeug: str, **args) -> dict:
    return {"werkzeug": werkzeug, "args": args}


class Modell:
    """Attrappe für `orbi_sitzung.modell_aufruf`: liefert vorbereitete Antworten und merkt sich jede Nutzlast."""

    def __init__(self) -> None:
        self.payloads: list[dict] = []
        self.antworten: list = []

    def __call__(self, payload, key, timeout=8.0):
        self.payloads.append(payload)
        if not self.antworten:
            raise AssertionError("Unerwarteter Modellaufruf")
        antwort = self.antworten.pop(0)
        if isinstance(antwort, Exception):
            raise antwort
        return antwort


class Welt:
    def __init__(self) -> None:
        self.log: list[tuple] = []
        self.gesprochen: list[str] = []
        self.modell = Modell()

    def sag(self, text: str) -> tuple[str, list[str]]:
        saetze: list[str] = []
        antwort = orbi_sitzung.antworten(text, saetze.append)
        return antwort, saetze

    def aufrufe(self, name: str) -> list[tuple]:
        return [e for e in self.log if e[0] == name]


class _VerbotenerClient:
    def __init__(self, *a, **k) -> None:
        raise AssertionError("Kein echter HTTP-Aufruf in Tests")


def chat(werkzeug: str, kennung: str) -> chat_register.Chat:
    return chat_register.Chat(werkzeug, kennung, GEHEIMTITEL, "", datetime.now(timezone.utc), werkzeug)


@pytest.fixture
def welt(monkeypatch) -> Welt:
    w = Welt()
    orbi_sitzung.zuruecksetzen()
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.delenv("OPENROUTER_TTS_KEY", raising=False)
    monkeypatch.setattr(orbi_sitzung, "modell_aufruf", w.modell)
    monkeypatch.setattr(sprach_agent, "httpx", SimpleNamespace(Client=_VerbotenerClient))   # nie echtes Netz
    monkeypatch.setattr(paare, "lesen", lambda *a, **k: [SimpleNamespace(thema=t) for t in THEMEN])
    # Sprachausgabe: jede direkte Ausgabe über die Engine wäre ein Fehler (Ausgabe läuft über on_sentence)
    monkeypatch.setattr(sprach_agent.klaus_engine, "sprechen", lambda *a, **k: w.gesprochen.append(a[0]) or True)
    # nichts Echtes lesen
    monkeypatch.setattr(chat_inspektor, "wer_rechnet_gerade", lambda *a, **k: [])
    monkeypatch.setattr(chat_inspektor, "aktive_chats_aller_harnesse", lambda *a, **k: [
        SimpleNamespace(quelle="Claude", titel=GEHEIMTITEL, thema="typefree", sitzung_id=GEHEIMKENNUNG, zeit="")])
    monkeypatch.setattr(chat_inspektor, "aktive_chats_uebersicht",
                        lambda *a, **k: f"Gerade aktiv sind folgende Chats: In Claude der Chat „{GEHEIMTITEL}“.")
    monkeypatch.setattr(chat_zuordnung, "uebersicht", lambda *a, **k: [])
    # Aktionen: Attrappen (schreibend) mit Protokoll
    log = w.log

    def merke(name, rueckgabe=None):
        def f(*a, **k):
            log.append((name, *a, k) if k else (name, *a))
            return rueckgabe
        return f
    monkeypatch.setattr(assistent, "uebergeben", lambda thema, ziel, **kw: log.append(("uebergeben", thema, ziel, kw))
                        or SimpleNamespace(phase="gesendet", fehler=None))
    monkeypatch.setattr(assistent, "thema_umbenennen", merke("umbenennen", (True, "ok")))
    monkeypatch.setattr(assistent, "thema_vollstaendig_loeschen", merke("loeschen", (True, "ok")))
    monkeypatch.setattr(modi, "master_setzen", merke("master"))
    monkeypatch.setattr(modi, "worker_setzen", merke("worker"))
    monkeypatch.setattr(modi, "vibe_setzen", merke("vibe"))
    monkeypatch.setattr(pruefer_wahl, "setzen", merke("pruefer"))
    monkeypatch.setattr(ziele, "goal_loeschen", merke("goal_loeschen", True))
    monkeypatch.setattr(ziele, "goal_anlegen_oder_aktualisieren", merke("goal_anlegen"))
    monkeypatch.setattr(paare, "setzen", merke("paare_setzen"))
    monkeypatch.setattr(alle, "staende_synchronisieren", lambda *a, **k: log.append(("sync",)) or alle.Bericht(zeilen=["Sync OK"]))
    monkeypatch.setattr(sprach_agent, "chat_in_orbitdesk_uebernehmen", merke("chat_uebernehmen", (True, "ok")))
    monkeypatch.setattr(sprach_agent, "neues_thema_anlegen_und_delegieren", merke("thema_anlegen", "Ich habe das neue Thema 'foo' angelegt."))
    monkeypatch.setattr(sprach_zentrale, "thema_umbenennen", merke("sz_umbenennen", "x"))
    monkeypatch.setattr(sprach_zentrale, "thema_uebergeben", merke("sz_uebergeben", "x"))
    monkeypatch.setattr(orbi_planer, "_aktueller_master", lambda thema: "hermes")
    return w


def mit_schluessel(monkeypatch) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "attrappe")


class HttpClient:
    """Attrappe für `httpx.Client`: merkt sich jede Nutzlast und liefert einen festen SSE-Strom bzw. eine JSON-Antwort."""
    payloads: list[dict] = []

    def __init__(self, *a, **k) -> None:
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def stream(self, methode, url, headers=None, json=None):
        HttpClient.payloads.append(json)
        antwort = MagicMock()
        antwort.status_code = 200
        antwort.iter_lines.return_value = ['data: {"choices":[{"delta":{"content":"Alles klar. "}}]}', "data: [DONE]"]
        manager = MagicMock()
        manager.__enter__.return_value = antwort
        manager.__exit__.return_value = False
        return manager

    def post(self, url, headers=None, json=None, **k):
        HttpClient.payloads.append(json)
        antwort = MagicMock()
        antwort.status_code = 200
        antwort.json.return_value = {"choices": [{"message": {"content": "Klar Robin."}}]}
        return antwort


@pytest.fixture
def http(monkeypatch):
    HttpClient.payloads = []
    monkeypatch.setattr(sprach_agent, "httpx", SimpleNamespace(Client=HttpClient))
    return HttpClient


# --- Regression: Robins Satz -------------------------------------------------------------------------

ROBINS_SATZ = ("Ändere das Thema Master Schalter zur Orbit Desk um und setze den Master auf Claude und übergebe die letzten "
                   "3 Themen: Master Schalter, Typefree und Portfolio Optimierung von Hermes zu Anti-Gravity und "
                   "stoße die jeweiligen Chats an.")


def test_robins_satz_fuenf_schritte_erst_nach_ja(welt, monkeypatch):
    mit_schluessel(monkeypatch)
    monkeypatch.setattr(chat_zuordnung, "uebersicht", lambda *a, **k: [
        (chat("agy", f"a-{t}"), t, chat_zuordnung.GRUND_BESTAETIGT) for t in ("orbitdesk", "typefree", "portfolio-optimierung")])
    ueb = dict(ziel="Anti-Gravity", anstossen=True, von="Hermes")
    welt.modell.antworten.append(plan_json(
        schritt("thema_umbenennen", alt="Master Schalter", neu="orbitdesk"),
        schritt("master_setzen", thema="master-schalter", rolle="Claude"),          # altes Thema A: läuft auf B
        schritt("thema_uebergeben", thema="Master Schalter", **ueb),
        schritt("thema_uebergeben", thema="Typefree", **ueb),
        schritt("thema_uebergeben", thema="Portfolio Optimierung", **ueb)))
    antwort, saetze = welt.sag(ROBINS_SATZ)
    for wort in ("Erstens", "Zweitens", "Drittens", "Viertens", "Fünftens", "Passt das?"):
        assert wort in antwort
    assert welt.log == []                                           # vor „Ja“ wird nichts ausgeführt
    assert welt.modell.payloads[0]["provider"] == {"data_collection": "deny"}

    welt.sag("Ja")
    assert welt.log[0] == ("umbenennen", "master-schalter", "orbitdesk")
    assert welt.log[1] == ("master", "orbitdesk", "claude")
    uebergaben = welt.aufrufe("uebergeben")
    assert [(e[1], e[2]) for e in uebergaben] == [
        ("orbitdesk", "agy"), ("typefree", "agy"), ("portfolio-optimierung", "agy")]
    assert all(e[3]["von_chat"] is None and e[3]["nach_chat"] is not None for e in uebergaben)
    assert len(welt.log) == 5


def test_uebergebe_an_antigravity_ist_agy_nie_hermes(welt):
    antwort, _ = welt.sag("übergebe master-schalter an antigravity")      # kein Schlüssel: Regex-Ausweichweg
    assert "Antigravity" in antwort and "Passt das?" in antwort
    assert welt.log == []
    welt.sag("ja")
    (aufruf,) = welt.aufrufe("uebergeben")
    assert (aufruf[1], aufruf[2]) == ("master-schalter", "agy")
    assert all(e[2] != "hermes" for e in welt.aufrufe("uebergeben"))


@pytest.mark.parametrize("mit_modell", [False, True])
def test_mache_die_uebergabe_ohne_ziel_ist_rueckfrage(welt, monkeypatch, mit_modell):
    if mit_modell:
        mit_schluessel(monkeypatch)
        welt.modell.antworten.append(plan_json(schritt("thema_uebergeben")))
    antwort, _ = welt.sag("mache die übergabe")
    assert "Welches Thema" in antwort
    assert welt.log == [] and welt.aufrufe("uebergeben") == []
    welt.sag("ja")
    assert welt.aufrufe("uebergeben") == []


def test_thema_loeschen_nur_nach_ja_loeschen(welt):
    antwort, _ = welt.sag("lösche das thema typefree")
    assert "ja, löschen" in antwort
    assert welt.aufrufe("loeschen") == []
    antwort, _ = welt.sag("Ja.")                                    # einfaches Ja genügt nicht, der Plan bleibt stehen
    assert "Bitte sag: ja, löschen" in antwort
    assert welt.aufrufe("loeschen") == []
    antwort, _ = welt.sag("ja, löschen")
    assert welt.aufrufe("loeschen") == [("loeschen", "typefree")]
    assert "gelöscht" in antwort


def test_ja_loeschen_ohne_komma_genuegt_und_nein_verwirft_beide(welt):
    welt.sag("lösche das thema typefree")
    welt.sag("ja löschen")
    assert welt.aufrufe("loeschen") == [("loeschen", "typefree")]

    welt.log.clear()
    welt.sag("lösche das thema typefree")
    antwort, _ = welt.sag("Nein")
    assert "verworfen" in antwort
    welt.sag("ja, löschen")                                         # nichts mehr ausstehend
    assert welt.aufrufe("loeschen") == []

    welt.sag("setze den master für typefree auf codex")
    welt.sag("abbrechen")
    welt.sag("ja")
    assert welt.aufrufe("master") == []


def test_gleiche_auch_fuer_typefree_verlauf_mit_ergebnis_in_den_messages(welt, monkeypatch):
    mit_schluessel(monkeypatch)
    welt.modell.antworten.append(plan_json(schritt("master_setzen", thema="master-schalter", rolle="codex")))
    welt.sag("setze den master für master-schalter auf codex")
    welt.sag("ja")
    assert welt.log == [("master", "master-schalter", "codex")]
    welt.modell.antworten.append(plan_json(schritt("master_setzen", thema="typefree", rolle="codex")))
    welt.sag("und das gleiche auch für typefree")
    messages = welt.modell.payloads[-1]["messages"]
    assert len(messages) > 2 and messages[0]["role"] == "system" and messages[-1]["content"] == "und das gleiche auch für typefree"
    inhalt = json.dumps(messages, ensure_ascii=False)
    assert "setze den master für master-schalter auf codex" in inhalt
    schritte = [s for m in messages if m["role"] == "assistant" for s in json.loads(m["content"])["schritte"]]
    assert {"werkzeug": "master_setzen", "thema": "master-schalter", "rolle": "codex", "ok": True} in schritte
    assert welt.log == [("master", "master-schalter", "codex")]    # der zweite Plan wartet noch auf Ja


def test_verlauf_hoechstens_zehn_wechsel(welt, monkeypatch):
    from orbitdesk import orbi_sitzung
    orbi_sitzung.fakten_setzen(None)          # dieser Test zaehlt nur den Verlauf, nicht den Faktensatz
    mit_schluessel(monkeypatch)
    for i in range(12):
        welt.modell.antworten.append(json.dumps({"art": "antwort", "text": f"Frage {i}?"}))
    welt.sag("setze irgendetwas 0")
    welt.sag("setze irgendetwas 1")
    assert len(welt.modell.payloads[1]["messages"]) == 1 + 2 * 1 + 1      # nach einem Wechsel: system + 1 Wechsel + user
    welt.sag("setze irgendetwas 2")
    assert len(welt.modell.payloads[2]["messages"]) == 1 + 2 * 2 + 1      # nach zwei Wechseln steht der Verlauf drin
    for i in range(3, 11):
        welt.sag(f"setze irgendetwas {i}")
    welt.sag("setze irgendetwas 11")
    letzte = welt.modell.payloads[-1]["messages"]
    assert len(letzte) == 1 + 2 * 10 + 1                                   # nach 11 Wechseln höchstens 10 im Verlauf
    assert "setze irgendetwas 0" not in json.dumps(letzte, ensure_ascii=False)


# --- Modellausfall und Ausweichweg -----------------------------------------------------------------------

@pytest.mark.parametrize("ausfall", ["kein_schluessel", "ausnahme", "kaputtes_json", "art_unbekannt", "kein_objekt"])
def test_modellausfall_keine_aktion_ohne_bestaetigung(welt, monkeypatch, ausfall):
    if ausfall != "kein_schluessel":
        mit_schluessel(monkeypatch)
        welt.modell.antworten.append({"ausnahme": TimeoutError("zu langsam"), "kaputtes_json": "{nicht json",
                                      "art_unbekannt": json.dumps({"art": "zauber"}), "kein_objekt": "[1]"}[ausfall])
        if ausfall == "ausnahme":
            welt.modell.antworten[0] = TimeoutError("zu langsam")
    antwort, _ = welt.sag("setze den master für typefree auf codex")
    assert "Passt das?" in antwort and welt.log == []                 # Regex-Einzelschritt nur als Plan
    welt.sag("ja")
    assert welt.log == [("master", "typefree", "codex")]


def test_modellausfall_ohne_regex_treffer_aendert_nichts(welt, monkeypatch):
    mit_schluessel(monkeypatch)
    welt.modell.antworten.append(RuntimeError("weg"))
    antwort, _ = welt.sag("mache das mal irgendwie anders")
    assert "nicht sicher verstanden" in antwort and "nichts geändert" in antwort
    assert welt.log == []


def test_regex_pfad_unbekanntes_thema_oder_teilstring_ist_rueckfrage(welt, monkeypatch):
    monkeypatch.setattr(sprach_zentrale, "normalisiere_themaname", lambda *a, **k: pytest.fail("darf nicht gerufen werden"))
    for satz in ("setze den master für gibtesnicht auf codex", "setze den master für master auf codex",
                 "setze den master für typefre auf codex"):
        antwort, _ = welt.sag(satz)
        assert "kenne ich nicht" in antwort and "Passt das?" not in antwort
    welt.sag("ja")
    assert welt.log == []


def test_regex_pfad_hermes_nur_ausdruecklich(welt):
    antwort, _ = welt.sag("setze den master für typefree auf hermes")     # „hermes“ steht in der Äußerung: erlaubt
    assert "Passt das?" in antwort
    welt.sag("nein")
    welt.sag("übergebe typefree an hermes")
    welt.sag("ja")
    assert [(e[1], e[2]) for e in welt.aufrufe("uebergeben")] == [("typefree", "hermes")]


def test_modell_hermes_ohne_nennung_wird_abgelehnt(welt, monkeypatch):
    mit_schluessel(monkeypatch)
    welt.modell.antworten.append(plan_json(schritt("master_setzen", thema="typefree", rolle="hermes")))
    antwort, _ = welt.sag("setze den master für typefree auf den schnellen")
    assert "ausdrücklich" in antwort and welt.log == []
    welt.sag("ja")
    assert welt.log == []


def test_lesender_plan_laeuft_ohne_rueckfrage(welt, monkeypatch):
    mit_schluessel(monkeypatch)
    monkeypatch.setattr(sprach_zentrale, "wartende_limit_tasks_bericht", lambda: "Es warten 2 Chats")
    welt.modell.antworten.append(plan_json(schritt("wartende_tasks")))
    antwort, saetze = welt.sag("mache mir mal die wartenden tasks")
    assert "Es warten 2 Chats" in antwort and "Passt das?" not in antwort
    assert any("Es warten 2 Chats" in s for s in saetze)


def test_modellantwort_mit_erledigt_behauptung_wird_nicht_gesprochen(welt, monkeypatch):
    mit_schluessel(monkeypatch)
    welt.modell.antworten.append(json.dumps({"art": "antwort", "text": "Alles erledigt, ich habe umbenannt."}))
    antwort, _ = welt.sag("ändere irgendwas")
    assert "erledigt" not in antwort and "nichts geändert" in antwort


# --- Bestätigung, Verfall ---------------------------------------------------------------------------------

@pytest.mark.parametrize("ja", ["ja", "Ja.", "passt", "mach das", "Genau!", "okay", "ja bitte", "Ja, bitte."])
def test_plan_ohne_loeschen_laeuft_bei_ja(welt, ja):
    welt.sag("setze den master für typefree auf codex")
    assert welt.log == []
    welt.sag(ja)
    assert welt.log == [("master", "typefree", "codex")]
    welt.sag(ja)                                                       # nichts mehr ausstehend: nicht doppelt
    assert welt.log == [("master", "typefree", "codex")]


def test_ja_aber_nur_typefree_plant_neu_mit_altem_plan_im_kontext(welt, monkeypatch):
    mit_schluessel(monkeypatch)
    welt.modell.antworten.append(plan_json(schritt("master_setzen", thema="master-schalter", rolle="codex"),
                                           schritt("master_setzen", thema="typefree", rolle="codex")))
    welt.sag("setze beide master auf codex")
    welt.modell.antworten.append(plan_json(schritt("master_setzen", thema="typefree", rolle="codex")))
    antwort, _ = welt.sag("ja, aber nur typefree")
    assert "Passt das?" in antwort and welt.log == []
    zweiter = welt.modell.payloads[1]["messages"]
    assert any(m["role"] == "system" and "Ausstehender Plan" in m["content"] and "master-schalter" in m["content"] for m in zweiter)
    welt.sag("ja")
    assert welt.log == [("master", "typefree", "codex")]


def test_plan_verfaellt_nach_fuenf_minuten(welt, monkeypatch):
    zeit = [1000.0]
    monkeypatch.setattr(orbi_sitzung, "_uhr", lambda: zeit[0])
    welt.sag("setze den master für typefree auf codex")
    zeit[0] += orbi_sitzung.PLAN_FRIST_S + 1
    antwort, _ = welt.sag("ja")
    assert "abgelaufen" in antwort and welt.log == []

    welt.sag("setze den master für typefree auf codex")
    zeit[0] += orbi_sitzung.PLAN_FRIST_S - 5                          # noch innerhalb der Frist
    welt.sag("ja")
    assert welt.log == [("master", "typefree", "codex")]


def test_plan_verfaellt_bei_anruf_beenden(welt):
    welt.sag("setze den master für typefree auf codex")
    sprach_agent.JarvisLiveSession().anruf_beenden()                   # ruft orbi_sitzung.anruf_beenden
    welt.sag("ja")
    assert welt.log == []
    welt.sag("lösche das thema typefree")
    orbi_sitzung.anruf_beenden()
    welt.sag("ja, löschen")
    assert welt.aufrufe("loeschen") == []


def test_zweiter_schritt_scheitert_rueckmeldung_nennt_alle_drei(welt, monkeypatch):
    def kaputt(thema, rolle):
        raise modi.ModusFehler("Thema gerade belegt")
    monkeypatch.setattr(modi, "master_setzen", kaputt)
    mit_schluessel(monkeypatch)
    welt.modell.antworten.append(plan_json(
        schritt("thema_umbenennen", alt="typefree", neu="tf"),
        schritt("master_setzen", thema="tf", rolle="codex"),
        schritt("worker_setzen", thema="tf", rolle="claude")))
    welt.sag("benenne typefree um in tf, setze dort den master auf codex und den ausführer auf claude")
    antwort, _ = welt.sag("ja")
    assert welt.aufrufe("worker") == []
    assert "Erstens" in antwort and "Zweitens ist fehlgeschlagen" in antwort and "Thema gerade belegt" in antwort
    assert "Nicht ausgeführt" in antwort and "Ausführer" in antwort


# --- Recherche und Ausgabekanal ---------------------------------------------------------------------------

def test_recherche_bei_ausstehendem_plan_startet_keine_recherche(welt, monkeypatch):
    monkeypatch.setattr(sprach_agent, "recherche_mit_ack", lambda *a, **k: pytest.fail("darf nicht starten"))
    welt.sag("setze den master für typefree auf codex")
    antwort, _ = welt.sag("Recherchiere bitte die letzten Projekte im Hintergrund")
    assert welt.log == []
    welt.sag("ja")
    assert welt.log == []                                              # der alte Plan wurde ersetzt, nichts läuft


def test_recherche_ausgabe_laeuft_ueber_on_sentence_ohne_direktes_sprechen(welt, monkeypatch):
    monkeypatch.setattr(sprach_zentrale, "aktive_projekte_uebersicht", lambda: "Projekt Alpha aktiv")
    saetze: list[str] = []
    fertig = threading.Event()

    def on_sentence(satz):
        saetze.append(satz)
        if "Projekt Alpha aktiv" in satz:
            fertig.set()

    orbi_sitzung.antworten("Recherchiere bitte die letzten Projekte im Hintergrund", on_sentence)
    assert fertig.wait(5), saetze
    assert any("Ich schaue kurz im Hintergrund nach" in s for s in saetze)
    assert welt.gesprochen == []                                       # klaus_engine.sprechen wurde nie gerufen


def test_recherche_ohne_rueckruf_spricht_weiter_direkt(monkeypatch):
    gesprochen = []
    fertig = threading.Event()
    monkeypatch.setattr(sprach_agent.klaus_engine, "sprechen", lambda text, async_play=True: gesprochen.append(text) or fertig.set())
    sprach_agent.recherche_mit_ack("x", lambda: "Ergebnis")
    assert fertig.wait(5) and gesprochen == ["Ergebnis"]


# --- Handlungsweiche ---------------------------------------------------------------------------------------

@pytest.mark.parametrize("name, satz", sorted(SCHREIBSAETZE.items()))
def test_jeder_schreibende_zweig_landet_beim_planer_nie_im_frageweg(welt, monkeypatch, name, satz):
    monkeypatch.setattr(sprach_agent, "stream_openrouter_antwort", lambda *a, **k: pytest.fail("Frageweg darf nicht laufen"))
    assert orbi_sitzung.ist_handlung(satz)
    mit_schluessel(monkeypatch)
    welt.modell.antworten.append(json.dumps({"art": "antwort", "text": "Was genau?"}))
    antwort, _ = welt.sag(satz)
    assert len(welt.modell.payloads) == 1 and antwort
    assert welt.log == []


@pytest.mark.parametrize("zusatz", ["Ändere das bitte", "Setze es um", "Übergib das", "Lösche das", "Benenne es", "Stoße die Chats an",
                                    "Lege das neu an", "Mache es", "und das gleiche für typefree", "auch für typefree", "auch noch das"])
def test_zusatzwoerter_landen_beim_planer(zusatz):
    assert orbi_sitzung.ist_handlung(zusatz)


# So spricht Robin wirklich — nicht die Lehrbuchform der Regexe. Jeder Satz muss beim Planer landen.
NATUERLICHE_HANDLUNGEN = [
    "Mach den Master von typefree auf codex",
    "Setz bei typefree den Master auf codex",
    "Wechsle den Master von typefree zu codex",
    "Stell typefree auf codex um",
    "Nimm für typefree codex als Master",
    "Ich will, dass typefree ab jetzt codex als Master hat",
    "Gib typefree an hermes weiter",
    "Schick typefree rüber zu hermes",
    "Wirf testprojekt raus",
    "Nenne typefree ab jetzt typefree-neu",
    "Mach die Stände gleich",
    "Setz den nächsten Schritt für typefree auf Tests schreiben",
    "Bei typefree ist der nächste Schritt Tests schreiben",
    "Ändere den Ausführer von typefree auf claude",
]


@pytest.mark.parametrize("satz", NATUERLICHE_HANDLUNGEN)
def test_natuerliche_sprechweisen_landen_beim_planer(satz):
    """Die Handlungsweiche darf nicht an der Lehrbuchform hängen: Robins freie Formulierungen zählen."""
    assert orbi_sitzung.ist_handlung(satz), f"nicht als Handlung erkannt: {satz}"


@pytest.mark.parametrize("frage", FRAGEN)
def test_reine_fragen_landen_nicht_beim_planer(welt, monkeypatch, frage):
    assert not orbi_sitzung.ist_handlung(frage)
    aufgerufen = []
    monkeypatch.setattr(sprach_agent, "stream_openrouter_antwort",
                        lambda text, on_sentence, cancel=None: aufgerufen.append(text) or on_sentence("Antwort.") or "Antwort.")
    welt.sag(frage)
    assert aufgerufen == [frage] and welt.modell.payloads == []


def test_befehl_verarbeiten_ruft_nie_eine_schreibende_funktion(welt):
    for satz in SCHREIBSAETZE.values():
        antwort = sprach_agent.befehl_verarbeiten(satz)
        assert antwort == sprach_agent.BESTAETIGUNG_NOETIG, satz
    for satz in FRAGEN + ["hallo orbi", "Hol ChatGPT nach vorne ", "stand von typefree"]:
        with patch("orbitdesk.sprach_zentrale.fenster_nach_vorne_holen", return_value="x"), \
             patch("orbitdesk.sprach_zentrale.projekt_aktivitaet_und_stand", return_value="x"), \
             patch("orbitdesk.sprach_zentrale.limit_reset_bericht", return_value="x"), \
             patch("orbitdesk.signale.alle_limits_lesen", return_value=[]):
            sprach_agent.befehl_verarbeiten(satz)
    assert welt.log == []


# --- Datenschutz --------------------------------------------------------------------------------------------

def test_alle_chat_payloads_enthalten_data_collection_deny(welt, monkeypatch, http):
    mit_schluessel(monkeypatch)
    # 1. Planer
    welt.modell.antworten.append(json.dumps({"art": "antwort", "text": "Was genau?"}))
    welt.sag("setze irgendwas")
    # 2. Frage-Weg (nicht deterministisch) und 3. deterministischer Weg mit Modell
    welt.sag("Wie schätzt du das Ganze ein?")
    monkeypatch.setattr(sprach_zentrale, "wer_arbeitet_gerade_bericht", lambda: "Niemand rechnet")
    welt.sag("Wer rechnet gerade?")
    # 4. dynamische_sprachantwort
    sprach_agent.dynamische_sprachantwort("Wie sind die Budgets?", "Alles im grünen Bereich.", api_key="attrappe")
    nutzlasten = welt.modell.payloads + http.payloads
    assert len(nutzlasten) == 4
    for nutzlast in nutzlasten:
        assert nutzlast["provider"]["data_collection"] == "deny"
    planer = welt.modell.payloads[0]
    assert planer["temperature"] == 0 and planer["max_tokens"] == 400 and planer["response_format"] == {"type": "json_object"}
    assert planer["model"] == sprach_agent.FAST_BRAIN_MODELL and planer.get("stream") is False
    frage = http.payloads[0]
    assert "Du hast in diesem Zug nichts ausgeführt" in frage["messages"][0]["content"]
    assert "Du bedienst direkt die OrbitDesk-Benutzeroberfläche" not in frage["messages"][0]["content"]


def test_kein_payload_enthaelt_chat_titel_oder_kennung(welt, monkeypatch, http):
    mit_schluessel(monkeypatch)
    welt.modell.antworten.append(json.dumps({"art": "antwort", "text": "Was genau?"}))
    welt.sag("setze irgendwas")
    welt.sag("Wie schätzt du das Ganze ein?")
    monkeypatch.setattr(sprach_zentrale, "wer_arbeitet_gerade_bericht", lambda: "Niemand rechnet")
    welt.sag("Wer rechnet gerade?")
    sprach_agent.dynamische_sprachantwort("Welche Chats arbeiten gerade?", f"In Claude der Chat {GEHEIMTITEL}.", api_key="attrappe")
    sprach_agent.dynamische_sprachantwort("Wie sind die Budgets?", "Alles im grünen Bereich.", api_key="attrappe")
    alles = json.dumps(welt.modell.payloads + http.payloads, ensure_ascii=False)
    assert GEHEIMTITEL not in alles and GEHEIMKENNUNG not in alles
    assert "Aktive Chats je Harness: Claude 1" in alles                # nur die Anzahl bleibt im Kontext


def test_chat_inhalte_werden_lokal_vorgelesen_ohne_modellaufruf(welt, monkeypatch, http):
    mit_schluessel(monkeypatch)
    monkeypatch.setattr(sprach_zentrale, "aktive_chats_bericht", lambda: f"In Claude der Chat {GEHEIMTITEL}.")
    monkeypatch.setattr(sprach_zentrale, "chat_inhalt_bericht", lambda thema="": f"Inhalt: Refactoring bei {GEHEIMTITEL}.")
    monkeypatch.setattr(sprach_zentrale, "chat_gedanken_vorlesen", lambda thema="": "Der Agent plant Schritt drei.")
    for satz, erwartet in (("Welche Chats arbeiten gerade?", GEHEIMTITEL), ("Was ist der Inhalt des Chats von typefree?", "Refactoring"),
                           ("Lies mir die Gedanken von typefree vor", "Schritt drei"), ("Gibt es neue Chats?", None)):
        assert sprach_agent.ist_lokaler_lesebefehl(satz)
        antwort, saetze = welt.sag(satz)
        assert antwort and saetze
        if erwartet:
            assert any(erwartet in s for s in saetze)
    assert welt.modell.payloads == [] and http.payloads == []         # kein einziger Modellaufruf
    # auch ein direkter Aufruf des Streaming-Wegs gibt nichts ans Modell
    sprach_agent.stream_openrouter_antwort("Welche Chats arbeiten gerade?", lambda s: None)
    assert http.payloads == []
    # im Verlauf des nächsten Planer-Payloads steht der vorgelesene Text nicht
    welt.modell.antworten.append(json.dumps({"art": "antwort", "text": "Was genau?"}))
    welt.sag("setze irgendwas")
    inhalt = json.dumps(welt.modell.payloads[-1]["messages"], ensure_ascii=False)
    assert GEHEIMTITEL not in inhalt and "Refactoring" not in inhalt and "Schritt drei" not in inhalt
    assert orbi_sitzung.LOKAL_VORGELESEN in inhalt


def test_lage_und_limitfrage_sind_lokale_lesebefehle_ohne_modellaufruf(welt, monkeypatch, http):
    """Seit v0.7.8: „Lage" und „Wann ist das Limit wieder frei?" werden deterministisch lokal beantwortet."""
    mit_schluessel(monkeypatch)
    monkeypatch.setattr(sprach_zentrale, "lage_bericht", lambda: "Gerade alles ruhig, Robin.")
    monkeypatch.setattr(sprach_zentrale, "limit_reset_bericht", lambda: "Das Limit setzt sich bald zurück.")
    for satz in ("Wie ist die genaue Lage bei dir?", "Wann ist das Limit wieder frei?"):
        assert sprach_agent.ist_lokaler_lesebefehl(satz)
        antwort, saetze = welt.sag(satz)
        assert antwort and saetze
    assert welt.modell.payloads == [] and http.payloads == []         # kein Modellaufruf für Lokalbefehle


# --- Verdrahtung der drei Eingänge -------------------------------------------------------------------------

def test_text_input_loop_ruft_orbi_sitzung_antworten():
    loop = asyncio.new_event_loop()
    try:
        pipeline = sprach_agent.FullDuplexVoicePipeline(loop=loop, klaus_engine_inst=MagicMock(spec=sprach_agent.KlausVoiceEngine))
        pipeline._aktiv = True
        aufrufe = []

        def antworten(text, on_sentence, cancel=None, **kwargs):
            aufrufe.append((text, cancel is pipeline.interrupt_event))
            pipeline._aktiv = False
            return ""

        async def ablauf():
            await pipeline.text_input_queue.put("hallo orbi")
            await asyncio.wait_for(pipeline._text_input_loop(), timeout=5)

        with patch("orbitdesk.orbi_sitzung.antworten", antworten):
            loop.run_until_complete(ablauf())
        assert aufrufe == [("hallo orbi", True)]
    finally:
        loop.close()


def test_werkzeug_budgets_liest_die_kostenuebersicht(welt, monkeypatch):
    from orbitdesk import kosten_budget
    monkeypatch.setattr(kosten_budget, "kosten_uebersicht", lambda *a, **k: "Gesamtkosten: 0.0000 $")
    lauf = orbi_planer.ausfuehren(orbi_planer.validieren([schritt("budgets")], THEMEN, "budgets"))
    assert lauf.ok and "Gesamtkosten" in lauf.text()


# --- Sprachfluss S1 (v0.7.1): Lauf-Objekt und Rücknahme bei zusammengeführten Äußerungen ------------------------

def _antworten(text, lauf=None, ersetzt=None, cancel=None):
    saetze: list[str] = []
    antwort = orbi_sitzung.antworten(text, saetze.append, cancel, lauf=lauf, ersetzt=ersetzt)
    return antwort, saetze


def test_zusammenfuehren_frageweg_laesst_nur_den_zusammengefuehrten_eintrag(welt):
    sitzung = orbi_sitzung.sitzung()
    l1, l2 = orbi_sitzung.neuer_lauf(), orbi_sitzung.neuer_lauf()
    _antworten("Wie ist die genaue Lage", l1)
    assert [e["aeusserung"] for e in sitzung.verlauf] == ["Wie ist die genaue Lage"]
    _antworten("Wie ist die genaue Lage bei dir", l2, ersetzt=l1)
    assert [e["aeusserung"] for e in sitzung.verlauf] == ["Wie ist die genaue Lage bei dir"]
    assert l1.verworfen and not l2.verworfen


def test_zusammenfuehren_leseweg_laesst_nur_den_zusammengefuehrten_eintrag(welt, monkeypatch):
    monkeypatch.setattr(sprach_zentrale, "aktive_chats_bericht", lambda: "In Claude laeuft ein Chat.")
    sitzung = orbi_sitzung.sitzung()
    l1, l2 = orbi_sitzung.neuer_lauf(), orbi_sitzung.neuer_lauf()
    _antworten("Welche Chats", l1)
    assert len(sitzung.verlauf) == 1 and sitzung.verlauf[0]["antwort"] == orbi_sitzung.LOKAL_VORGELESEN
    _antworten("Welche Chats arbeiten gerade", l2, ersetzt=l1)
    assert [e["aeusserung"] for e in sitzung.verlauf] == ["Welche Chats arbeiten gerade"]


def test_zusammenfuehren_lesender_plan_wird_zurueckgenommen(welt, monkeypatch):
    from orbitdesk import kosten_budget
    mit_schluessel(monkeypatch)
    monkeypatch.setattr(kosten_budget, "kosten_uebersicht", lambda *a, **k: "Gesamtkosten: 0.0000 $")
    welt.modell.antworten += [plan_json(schritt("budgets")), plan_json(schritt("budgets"))]
    sitzung = orbi_sitzung.sitzung()
    l1, l2 = orbi_sitzung.neuer_lauf(), orbi_sitzung.neuer_lauf()
    _antworten("Mache mir die Budgets", l1)
    assert not l1.ausgefuehrt and len(sitzung.verlauf) == 1       # lesende Pläne setzen `ausgefuehrt` nie
    _antworten("Mache mir die Budgets bitte", l2, ersetzt=l1)
    assert l1.verworfen
    assert [e["aeusserung"] for e in sitzung.verlauf] == ["Mache mir die Budgets bitte"]


def test_verworfener_planungslauf_laesst_seinen_plan_nicht_stehen(welt, monkeypatch):
    mit_schluessel(monkeypatch)
    welt.modell.antworten += [plan_json(schritt("master_setzen", thema="typefree", rolle="codex")),
                              json.dumps({"art": "antwort", "text": "Was genau soll ich tun?"})]
    sitzung = orbi_sitzung.sitzung()
    l1, l2 = orbi_sitzung.neuer_lauf(), orbi_sitzung.neuer_lauf()
    _antworten("Setze den Master für typefree", l1)
    assert sitzung.ausstehend is not None
    _antworten("Setze den Master für typefree auf irgendwas", l2, ersetzt=l1)
    assert sitzung.ausstehend is None                                # der Plan des verworfenen Laufs ist weg
    assert "Ausstehender Plan" not in json.dumps(welt.modell.payloads[1]["messages"], ensure_ascii=False)
    assert welt.log == []


def test_verworfener_lauf_gibt_den_verbrauchten_alten_plan_zurueck(welt, monkeypatch):
    mit_schluessel(monkeypatch)
    welt.modell.antworten += [plan_json(schritt("master_setzen", thema="typefree", rolle="codex")),
                              json.dumps({"art": "antwort", "text": "Was genau?"}),
                              json.dumps({"art": "antwort", "text": "Was genau?"})]
    sitzung = orbi_sitzung.sitzung()
    l0, l1, l2 = (orbi_sitzung.neuer_lauf() for _ in range(3))
    _antworten("Setze den Master für typefree auf codex", l0)
    assert sitzung.ausstehend is not None
    _antworten("Nein, mach lieber", l1)                              # keine reine Verneinung: der alte Plan wird verbraucht
    assert sitzung.ausstehend is None
    _antworten("Nein, mach lieber anders", l2, ersetzt=l1)
    # der zusammengeführte Lauf sieht den alten Plan wieder als ausstehend (steht im Planer-Verlauf)
    nachrichten = welt.modell.payloads[-1]["messages"]
    assert any(m["role"] == "system" and "Ausstehender Plan" in m["content"] for m in nachrichten)


def test_rucknahme_stellt_den_alten_plan_mit_urspruenglicher_zeit_wieder_her(welt):
    sitzung = orbi_sitzung.sitzung()
    l0, l1 = orbi_sitzung.neuer_lauf(), orbi_sitzung.neuer_lauf()
    _antworten("Setze den Master für typefree auf codex", l0)
    alt = sitzung.ausstehend
    assert alt is not None
    _antworten("Nein, mach lieber", l1)                              # ohne Schlüssel: Rückfrage, alter Plan verbraucht
    assert sitzung.ausstehend is None
    with sitzung._sperre:
        assert sitzung._zuruecknehmen(l1) is True
    assert sitzung.ausstehend is alt                                  # dasselbe Tupel, also mit der ursprünglichen Zeit


def test_spaeter_verlaufsschreibversuch_eines_verworfenen_laufs_schreibt_nichts(welt):
    sitzung = orbi_sitzung.sitzung()
    l1, l2 = orbi_sitzung.neuer_lauf(), orbi_sitzung.neuer_lauf()
    _antworten("Wie ist die genaue Lage", l1)
    _antworten("Wie ist die genaue Lage bei dir", l2, ersetzt=l1)
    anzahl = len(sitzung.verlauf)
    sitzung._verlauf_anhaengen(l1, {"aeusserung": "spaet", "antwort": "", "schritte": []})
    assert len(sitzung.verlauf) == anzahl
    _antworten("noch eine Frage", l1)                                 # ein verworfener Lauf schreibt auch über `_frage` nichts
    assert len(sitzung.verlauf) == anzahl


def test_rollback_mitten_im_frageweg(welt, monkeypatch):
    """Die Rücknahme passiert, während `_frage` des ersten Laufs noch streamt: am Ende steht nur der zweite Eintrag."""
    sitzung = orbi_sitzung.sitzung()
    l1, l2 = orbi_sitzung.neuer_lauf(), orbi_sitzung.neuer_lauf()

    def stream(prompt, on_sentence, cancel=None):
        if prompt == "erster Teil":
            _antworten("erster Teil zweiter Teil", l2, ersetzt=l1)    # zusammengeführter Lauf nimmt l1 zurück
            on_sentence("Zu spaete Antwort.")
            return "Zu spaete Antwort."
        on_sentence("Zusammen.")
        return "Zusammen."

    monkeypatch.setattr(sprach_agent, "stream_openrouter_antwort", stream)
    _antworten("erster Teil", l1)
    assert [e["aeusserung"] for e in sitzung.verlauf] == ["erster Teil zweiter Teil"]


def test_ja_setzt_ausgefuehrt_und_wird_nie_zurueckgenommen(welt):
    sitzung = orbi_sitzung.sitzung()
    _antworten("Setze den Master für typefree auf codex", orbi_sitzung.neuer_lauf())
    l1 = orbi_sitzung.neuer_lauf()
    _antworten("ja", l1)
    assert l1.ausgefuehrt and welt.log == [("master", "typefree", "codex")]
    l2 = orbi_sitzung.neuer_lauf()
    _antworten("noch eine Frage zur Lage", l2, ersetzt=l1)
    assert not l1.verworfen
    assert any(e["aeusserung"] == "ja" for e in sitzung.verlauf)


def test_planer_prueft_cancel_nach_der_modellantwort(welt, monkeypatch):
    mit_schluessel(monkeypatch)
    cancel = threading.Event()

    def modell(payload, key, timeout=8.0):
        cancel.set()                                                  # während das Modell antwortet, wird zurückgenommen
        return plan_json(schritt("master_setzen", thema="typefree", rolle="codex"))

    monkeypatch.setattr(orbi_sitzung, "modell_aufruf", modell)
    antwort, saetze = _antworten("Setze den Master für typefree auf codex", cancel=cancel)
    sitzung = orbi_sitzung.sitzung()
    assert antwort == "" and saetze == []
    assert sitzung.ausstehend is None and len(sitzung.verlauf) == 0


def test_geaenderter_plan_stoesst_den_kontext_neu_an(welt, monkeypatch):
    from orbitdesk import kosten_budget
    aufrufe = []
    monkeypatch.setattr(sprach_agent, "kontext_neu_anstossen", lambda: aufrufe.append(1))
    _antworten("Setze den Master für typefree auf codex")
    assert aufrufe == []                                              # nur vorgelesen, noch nichts geändert
    _antworten("ja")
    assert aufrufe == [1]
    mit_schluessel(monkeypatch)
    monkeypatch.setattr(kosten_budget, "kosten_uebersicht", lambda *a, **k: "Gesamtkosten: 0.0000 $")
    welt.modell.antworten.append(plan_json(schritt("budgets")))
    _antworten("Mache mir die Budgets")
    assert aufrufe == [1]                                             # lesende Pläne ändern nichts


def test_eingabe_senden_ruft_ohne_lauf_auf_und_bekommt_den_sprechtext(welt):
    session = sprach_agent.JarvisLiveSession()
    antwort = session.eingabe_senden("Wie ist die genaue Lage bei dir?")
    assert isinstance(antwort, str) and antwort
    assert welt.gesprochen == [antwort]


def test_nach_barge_in_schreibt_der_laufende_lauf_nichts_mehr(welt, monkeypatch):
    """Barge-In setzt `cancel`; spätere Sätze des Streams gelangen weder zu `on_sentence` noch in den Verlauf."""
    sitzung = orbi_sitzung.sitzung()
    cancel = threading.Event()

    def stream(prompt, on_sentence, cancel_event=None):
        on_sentence("Eins.")
        cancel.set()                                                  # Barge-In
        on_sentence("Zwei.")                                          # kommt noch, darf aber nicht mehr ankommen
        return "Eins. Zwei."

    monkeypatch.setattr(sprach_agent, "stream_openrouter_antwort", stream)
    antwort, saetze = _antworten("Wie schätzt du das Ganze ein", cancel=cancel)
    assert saetze == ["Eins."]
    assert sitzung.verlauf[-1]["antwort"] == "Eins."


# --- #103: Auftrag aus einer Karte als ausstehender Plan ------------------------------------------------
def _karte_plan(harness="codex", thema="typefree"):
    return [{"werkzeug": "chat_anweisen", "args": {"thema": thema, "nachricht": "Bitte übernimm Issue #7.",
                                                   "harness": harness}}]


@pytest.fixture
def freie_karte(monkeypatch):
    """Zuständigkeit und Kontingent sind frei. Den Weg selbst prüft test_projektstart."""
    from orbitdesk import fortsetzen, modi as m
    monkeypatch.setattr(fortsetzen, "karte", lambda t, n, a, h="": fortsetzen.Eintrag(t, n, ziel=h or "codex", lage="frei", auftrag=a))
    monkeypatch.setattr(m, "lesen", lambda *a, **k: {"typefree": 1})
    gestartet = []
    monkeypatch.setattr(fortsetzen, "_einen_starten", lambda e: gestartet.append((e.ziel, e.projekt, e.auftrag)) or ("gesendet", "zugestellt"))
    return gestartet


@pytest.mark.parametrize("fehler", [False, True])
def test_karte_plan_prueft_beim_ja_erneut(welt, freie_karte, monkeypatch, fehler):
    from orbitdesk import leitwarte_daten as ld
    monkeypatch.setattr(ld, "repo_wurzel", lambda: None)
    baeume = []
    def lesen(_):
        if fehler:
            raise OSError("intern")
        return list(baeume)
    monkeypatch.setattr(ld, "worktrees_lesen", lesen)
    monkeypatch.setattr(orbi_planer, "ausfuehren", lambda *a: pytest.fail("Doppelstart"))
    assert orbi_sitzung.plan_vorschlagen("Starte Issue #7.", _karte_plan(), lambda s: None)["wartet"]
    baeume.append(dict(name="wt-typefree", projekt="typefree", branch="fix/typefree-extern-3"))
    antwort, _ = welt.sag("ja")
    assert ("nicht prüfbar" if fehler else "noch in Arbeit") in antwort and "intern" not in antwort and not freie_karte
    assert orbi_sitzung.sitzung().ausstehend is None


def test_karte_plan_wartet_auf_ja_und_sendet_erst_dann(welt, freie_karte, monkeypatch):
    from orbitdesk import leitwarte_daten as ld
    monkeypatch.setattr(ld, "repo_wurzel", lambda: None)
    monkeypatch.setattr(ld, "worktrees_lesen", lambda _: [dict(name="wt-typefree", projekt="", branch=""),
                                                       dict(name="wt-anderes", projekt="anderes", branch="fix/anderes-x")])
    monkeypatch.setattr(ld, "_ausfuehren", lambda *a:
                        '{"number":7,"state":"OPEN","labels":[{"name":"projekt:typefree"}]}')
    saetze: list[str] = []
    erg = orbi_sitzung.plan_vorschlagen("Starte Issue #7 in typefree mit Codex.", _karte_plan(), saetze.append)
    assert erg["wartet"] is True and freie_karte == []               # nichts geht ohne „ja“ raus
    assert erg["schritte"][0]["werkzeug"] == "chat_anweisen" and saetze
    assert welt.modell.payloads == []                                # kein Modellaufruf für den Kartenstart
    welt.sag("ja")
    assert freie_karte == [("codex", "typefree", "Bitte übernimm Issue #7.")]


def test_karte_plan_nein_verwirft(welt, freie_karte, monkeypatch):
    from orbitdesk import chat_nachricht
    monkeypatch.setattr(chat_nachricht, "senden", lambda *a: pytest.fail("darf nicht senden"))
    assert orbi_sitzung.plan_vorschlagen("Starte Issue #7.", _karte_plan(), lambda s: None)["wartet"] is True
    antwort, _ = welt.sag("nein")
    assert "verworfen" in antwort and not freie_karte
    assert orbi_sitzung.sitzung().ausstehend is None


def test_karte_plan_unbekanntes_thema_wartet_nicht(welt):
    erg = orbi_sitzung.plan_vorschlagen("Starte Issue #7.", _karte_plan(thema="gibtsnicht"), lambda s: None)
    assert erg["wartet"] is False and orbi_sitzung.sitzung().ausstehend is None
