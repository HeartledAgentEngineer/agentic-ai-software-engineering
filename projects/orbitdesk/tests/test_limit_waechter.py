"""Tests für das Limit-Timer- und Auto-Resume-Modul (`limit_waechter.py`)."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
import pytest

from orbitdesk import limit_waechter, signale


@pytest.fixture
def test_umgebung(tmp_path, monkeypatch):
    daten_ordner = tmp_path / "daten"
    daten_ordner.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("ORBITDESK_DATEN", str(daten_ordner))
    return daten_ordner


def test_registriere_limit_pause_und_lesen(test_umgebung):
    jetzt = datetime(2026, 11, 8, 4, 30, tzinfo=timezone.utc)
    res = limit_waechter.registriere_limit_pause(
        thema="master-schalter",
        harness="claude",
        session_id="session-1234",
        limit_typ="5h_limit",
        daten_dir=test_umgebung,
        jetzt=jetzt,
    )
    assert res["thema"] == "master-schalter"
    assert res["harness"] == "claude"
    assert res["status"] == "wartet"

    tasks = limit_waechter.wartende_tasks_lesen(test_umgebung)
    assert len(tasks) == 1
    assert tasks[0]["session_id"] == "session-1234"


def test_naechster_limit_reset_bericht(monkeypatch):
    jetzt = datetime(2026, 11, 8, 4, 30, tzinfo=timezone.utc)
    reset_zeit = jetzt + timedelta(hours=1, minutes=15)

    fake_fenster = (
        signale.Fenster("5h", 95.0, reset=reset_zeit),
        signale.Fenster("Woche", 20.0, reset=jetzt + timedelta(days=2)),
    )
    fake_konti = [signale.Kontingent("Claude", fake_fenster, stand=jetzt)]
    monkeypatch.setattr(signale, "alle_lesen", lambda jetzt=None: fake_konti)

    res = limit_waechter.naechster_limit_reset(jetzt=jetzt)
    assert res is not None
    harness, uhr, diff = res
    assert "Claude" in harness
    assert diff == 75 * 60

    bericht = limit_waechter.naechster_limit_reset_bericht(jetzt=jetzt)
    assert "Claude" in bericht or "Minute" in bericht or "Stunde" in bericht


def test_pruefe_und_wecke_faellige_tasks(test_umgebung):
    jetzt = datetime(2026, 11, 8, 4, 30, tzinfo=timezone.utc)
    # Task 1: Reset liegt in der Zukunft -> darf nicht geweckt werden
    limit_waechter.registriere_limit_pause(
        thema="thema-zukunft",
        harness="claude",
        session_id="sid-zukunft",
        limit_typ="5h",
        daten_dir=test_umgebung,
        jetzt=jetzt,
    )
    # Task 2: Reset ist abgelaufen -> muss geweckt werden
    t2 = {
        "thema": "thema-vergangenheit",
        "harness": "claude",
        "session_id": "sid-fertig",
        "limit_typ": "5h",
        "limit_zeitpunkt": (jetzt - timedelta(hours=1)).isoformat(),
        "reset_zeit": (jetzt - timedelta(minutes=5)).isoformat(),
        "status": "wartet",
        "erstellt_am": (jetzt - timedelta(hours=1)).isoformat(),
    }
    bisher = limit_waechter.wartende_tasks_lesen(test_umgebung)
    bisher.append(t2)
    limit_waechter.wartende_tasks_schreiben(bisher, test_umgebung)

    geweckt = limit_waechter.pruefe_und_wecke_faellige_tasks(
        jetzt=jetzt, daten_dir=test_umgebung, trockenlauf=True
    )
    assert len(geweckt) == 1
    assert geweckt[0]["session_id"] == "sid-fertig"

    stand = limit_waechter.wartende_tasks_lesen(test_umgebung)
    by_id = {t["session_id"]: t["status"] for t in stand}
    assert by_id["sid-zukunft"] == "wartet"
    assert by_id["sid-fertig"] == "reaktiviert"


def test_pruefe_und_wecke_faellige_tasks_agy_mindestsperrfrist_und_reprobe(test_umgebung):
    jetzt = datetime(2026, 11, 8, 4, 30, tzinfo=timezone.utc)
    g_datei = signale.gemini_datei()

    # 1. Fall: Mindestsperrfrist (30m) noch NICHT abgelaufen, obwohl Probe frei (<100%)
    t_gesperrt = {
        "thema": "master-schalter",
        "harness": "agy",
        "session_id": "sid-agy-gesperrt",
        "limit_typ": "429_limit",
        "limit_zeitpunkt": (jetzt - timedelta(minutes=10)).isoformat(),
        "reset_zeit": (jetzt + timedelta(minutes=20)).isoformat(),
        "status": "wartet",
        "erstellt_am": (jetzt - timedelta(minutes=10)).isoformat(),
    }
    limit_waechter.wartende_tasks_schreiben([t_gesperrt], test_umgebung)
    signale.gemini_schreiben(
        {"Gemini Woche": {"used_percent": 50.0, "resets_at": None}},
        jetzt=jetzt, datei=g_datei,
    )

    geweckt = limit_waechter.pruefe_und_wecke_faellige_tasks(jetzt=jetzt, daten_dir=test_umgebung, trockenlauf=True)
    assert len(geweckt) == 0
    stand = limit_waechter.wartende_tasks_lesen(test_umgebung)
    assert stand[0]["status"] == "wartet"

    # 2. Fall: Mindestsperrfrist abgelaufen, ABER Messung zeigt weiterhin 100% (noch im Limit)
    t_gesperrt["limit_zeitpunkt"] = (jetzt - timedelta(minutes=35)).isoformat()
    t_gesperrt["reset_zeit"] = (jetzt - timedelta(minutes=5)).isoformat()
    limit_waechter.wartende_tasks_schreiben([t_gesperrt], test_umgebung)
    signale.gemini_schreiben(
        {"Gemini Woche": {"used_percent": 100.0, "resets_at": None}},
        jetzt=jetzt, datei=g_datei,
    )

    geweckt = limit_waechter.pruefe_und_wecke_faellige_tasks(jetzt=jetzt, daten_dir=test_umgebung, trockenlauf=True)
    assert len(geweckt) == 0
    stand = limit_waechter.wartende_tasks_lesen(test_umgebung)
    assert stand[0]["status"] == "wartet"

    # 2b. Fall (R126-2): Fehlende Wochenquote oder Offline-Fehler darf NICHT wecken (fail-closed)
    signale.gemini_schreiben(
        {"Gemini 5h": {"used_percent": 20.0, "resets_at": None}, "Gemini Woche": {"used_percent": None, "resets_at": None}},
        jetzt=jetzt, datei=g_datei,
    )
    assert limit_waechter.pruefe_und_wecke_faellige_tasks(jetzt=jetzt, daten_dir=test_umgebung, trockenlauf=True) == []

    # Veraltete (> 5 min) / Offline-Messung darf ebenfalls nicht wecken
    signale.gemini_schreiben(
        {"Gemini Woche": {"used_percent": 20.0, "resets_at": None}},
        jetzt=jetzt - timedelta(minutes=10), datei=g_datei,
    )
    assert limit_waechter.pruefe_und_wecke_faellige_tasks(jetzt=jetzt, daten_dir=test_umgebung, trockenlauf=True) == []

    # 2c. Fall (R127-1): Frische 100-%-Messung mit abgelaufener Reset-Zeit (`zurueckgesetzt=True`) ist ungemessen -> NICHT wecken!
    signale.gemini_schreiben(
        {"Gemini Woche": {"used_percent": 100.0, "resets_at": (jetzt - timedelta(seconds=10)).isoformat()}},
        jetzt=jetzt - timedelta(seconds=30), datei=g_datei,
    )
    assert limit_waechter.pruefe_und_wecke_faellige_tasks(jetzt=jetzt, daten_dir=test_umgebung, trockenlauf=True) == []

    # 2d. Fall (R127-2/R133): Frische 429-Probe (neuer als letzte Servermessung) meldet Limit und blockiert Wecken
    signale.gemini_schreiben(
        {"Gemini Woche": {"used_percent": 20.0, "resets_at": None}},
        jetzt=jetzt - timedelta(minutes=2), datei=g_datei,
    )
    probes = test_umgebung / "antigravity_probes.json"
    probes.write_text(json.dumps({
        "argon": {"status": "RESOURCE_EXHAUSTED 429", "zeit": (jetzt - timedelta(minutes=1)).isoformat()},
    }), encoding="utf-8")
    assert limit_waechter.pruefe_und_wecke_faellige_tasks(jetzt=jetzt, daten_dir=test_umgebung, trockenlauf=True) == []
    reset_info = limit_waechter.naechster_limit_reset(jetzt=jetzt)
    assert reset_info is not None and reset_info[0] == "Antigravity"

    # 2e. Fall (R128/R133): Auch bei > 5 min alter Servermessung + neuerer frischer 429-Probe bleibt Limit aktiv (kein „frei“)
    signale.gemini_schreiben(
        {"Gemini Woche": {"used_percent": 20.0, "resets_at": None}},
        jetzt=jetzt - timedelta(hours=5), datei=g_datei,
    )
    probes.write_text(json.dumps({
        "argon": {"status": "RESOURCE_EXHAUSTED 429", "zeit": (jetzt - timedelta(hours=4)).isoformat()},
    }), encoding="utf-8")
    reset_alt = limit_waechter.naechster_limit_reset(jetzt=jetzt)
    assert reset_alt is not None and reset_alt[0] == "Antigravity"
    bericht_alt = limit_waechter.naechster_limit_reset_bericht(jetzt=jetzt).lower()
    assert "alle kontingente sind frei" not in bericht_alt
    assert "re-probe" in bericht_alt
    probes.unlink()

    # 2f. Fall (R128): 99.6 % (gerundet 100 % im Kartenkopf) gilt auch im Wächter als voll (konsistente Grenze)
    signale.gemini_schreiben(
        {"Gemini Woche": {"used_percent": 99.6, "resets_at": None}},
        jetzt=jetzt, datei=g_datei,
    )
    assert limit_waechter.pruefe_und_wecke_faellige_tasks(jetzt=jetzt, daten_dir=test_umgebung, trockenlauf=True) == []

    # 2g. Fall (R129): GPT/Claude 5h bei 100 % (während Gemini Woche < 100 %) meldet trotzdem Limit in `naechster_limit_reset`
    signale.gemini_schreiben(
        {
            "Gemini Woche": {"used_percent": 83.3, "resets_at": (jetzt + timedelta(hours=3)).isoformat()},
            "GPT/Claude 5h": {"used_percent": 100.0, "resets_at": (jetzt + timedelta(hours=2)).isoformat()},
        },
        jetzt=jetzt, datei=g_datei,
    )
    reset_gpt = limit_waechter.naechster_limit_reset(jetzt=jetzt)
    assert reset_gpt is not None and "GPT/Claude 5h" in reset_gpt[0] and reset_gpt[2] is not None

    # 2h. Fall (R130-1/R133): Früherer Antigravity-Reset (20 min) schlägt späteren Claude-Reset (75 min)
    orig_alle_lesen = signale.alle_lesen
    try:
        signale.alle_lesen = lambda *a, **k: [
            signale.Kontingent("Claude", (signale.Fenster("5h", 95.0, reset=jetzt + timedelta(minutes=75)),), stand=jetzt)
        ]
        signale.gemini_schreiben(
            {"Gemini Woche": {"used_percent": 100.0, "resets_at": (jetzt + timedelta(minutes=20)).isoformat()}},
            jetzt=jetzt, datei=g_datei,
        )
        reset_frueher = limit_waechter.naechster_limit_reset(jetzt=jetzt)
        assert reset_frueher is not None and reset_frueher[0] == "Antigravity Gemini Woche" and reset_frueher[2] == 20 * 60
    finally:
        signale.alle_lesen = orig_alle_lesen

    # 2i. Fall (R130-2/R131-2): Ohne gemessene Wochenquote (oder offline/veraltet) nie „Alle Kontingente sind frei“ melden
    signale.gemini_schreiben(
        {"Gemini 5h": {"used_percent": 20.0, "resets_at": None}, "Gemini Woche": {"used_percent": None, "resets_at": None}},
        jetzt=jetzt, datei=g_datei,
    )
    bericht_unbekannt = limit_waechter.naechster_limit_reset_bericht(jetzt=jetzt).lower()
    assert "alle kontingente sind frei" not in bericht_unbekannt
    assert "unbekannt" in bericht_unbekannt

    # 3. Fall: Mindestsperrfrist abgelaufen UND frische Messung zeigt freie Quote (<100%) -> Wecken erlaubt!
    signale.gemini_schreiben(
        {"Gemini Woche": {"used_percent": 65.0, "resets_at": None}},
        jetzt=jetzt, datei=g_datei,
    )
    geweckt = limit_waechter.pruefe_und_wecke_faellige_tasks(jetzt=jetzt, daten_dir=test_umgebung, trockenlauf=True)
    assert len(geweckt) == 1
    assert geweckt[0]["session_id"] == "sid-agy-gesperrt"
    stand = limit_waechter.wartende_tasks_lesen(test_umgebung)
    assert stand[0]["status"] == "reaktiviert"


def test_reaktiviere_chat_trockenlauf():
    for h in ("agy", "codex", "claude", "hermes"):
        assert limit_waechter.reaktiviere_chat(h, "any-session", trockenlauf=True) is True


def test_wartende_tasks_bericht(test_umgebung):
    assert "keine Chats" in limit_waechter.wartende_tasks_bericht(test_umgebung)

    limit_waechter.registriere_limit_pause(
        thema="master-schalter",
        harness="claude",
        session_id="sid-1",
        limit_typ="5h",
        daten_dir=test_umgebung,
    )
    bericht = limit_waechter.wartende_tasks_bericht(test_umgebung)
    assert "master-schalter" in bericht
    assert "claude" in bericht.lower()
