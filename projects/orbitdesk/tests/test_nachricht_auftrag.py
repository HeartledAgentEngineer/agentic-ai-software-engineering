"""Tests für Chat-Zustellungen als Auftrag (`masterwechsel nachricht`) und den Hintergrundweg."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from orbitdesk import chat_inspektor, chat_nachricht, cli


@pytest.fixture
def daten_env(tmp_path: Path, monkeypatch):
    daten = tmp_path / "daten"
    daten.mkdir()
    monkeypatch.setenv("ORBITDESK_DATEN", str(daten))
    return daten


def test_hermes_hintergrund_startet_abgekoppelt_und_meldet_eingereiht(daten_env: Path, monkeypatch):
    gestartet: list[list[str]] = []

    def merken(befehl):
        gestartet.append(list(befehl))

    monkeypatch.setattr(chat_nachricht, "_hermes_auftrag_starten", merken)
    monkeypatch.setattr(chat_nachricht, "hermes_programm", lambda: "hermes")

    def darf_nicht_laufen(cmd, timeout):  # pragma: no cover - wird nur bei Fehler aufgerufen
        raise AssertionError("Der Auftrag darf nicht synchron gesendet werden")

    erg = chat_nachricht.senden(
        "hermes", "sess-hermes-1", "weiterbildung", "Erklär mir die aktuelle Frage.",
        transport=darf_nicht_laufen,
        hintergrund=True,
    )

    assert erg.ok and erg.status == "eingereiht"
    assert gestartet == [["hermes", "chat", "--resume", "sess-hermes-1", "-q", "Erklär mir die aktuelle Frage."]]


def test_hermes_standard_bleibt_synchron(daten_env: Path, monkeypatch):
    gestartet: list[list[str]] = []
    monkeypatch.setattr(chat_nachricht, "_hermes_auftrag_starten", lambda befehl: gestartet.append(list(befehl)))
    monkeypatch.setattr(chat_nachricht, "hermes_programm", lambda: "hermes")
    befehle: list[list[str]] = []

    erg = chat_nachricht.senden(
        "hermes", "sess-hermes-1", "weiterbildung", "Bitte prüfen.",
        transport=lambda cmd, timeout: befehle.append(list(cmd)) or 0,
        hermes_db=daten_env / "nicht_vorhanden.db",
    )

    assert gestartet == []
    assert befehle == [["hermes", "chat", "--resume", "sess-hermes-1", "-q", "Bitte prüfen."]]
    assert erg.ok and erg.status == "eingereiht"


def test_nachricht_cli_verlangt_genau_eine_quelle(daten_env: Path, capsys):
    code = cli.main(["nachricht", "weiterbildung", "--an", "hermes"])
    assert code == 2
    assert "genau eines von --text oder --datei" in capsys.readouterr().err

    code = cli.main(["nachricht", "weiterbildung", "--an", "hermes", "--text", "a", "--datei", "b.md"])
    assert code == 2


def test_nachricht_cli_ohne_bindung_bricht_ab(daten_env: Path, monkeypatch, capsys):
    monkeypatch.setattr(chat_inspektor, "gebundene_sitzung", lambda thema, harness=None: None)

    code = cli.main(["nachricht", "weiterbildung", "--an", "claude", "--text", "Hallo"])

    assert code == 1
    assert "keine eindeutige Sitzung" in capsys.readouterr().err


def test_nachricht_cli_gibt_json_und_liest_datei(daten_env: Path, monkeypatch, capsys, tmp_path: Path):
    monkeypatch.setattr(chat_inspektor, "gebundene_sitzung", lambda thema, harness=None: ("hermes", "sess-hermes-1"))
    monkeypatch.setattr(chat_nachricht, "_hermes_auftrag_starten", lambda befehl: None)
    monkeypatch.setattr(chat_nachricht, "hermes_programm", lambda: "hermes")
    text_datei = tmp_path / "frage.md"
    text_datei.write_text("Aktuelle Frage 22 aus dem ExamTrainer.", encoding="utf-8")

    code = cli.main(["nachricht", "weiterbildung", "--an", "hermes", "--datei", str(text_datei), "--json"])

    assert code == 0
    daten = json.loads(capsys.readouterr().out.strip())
    assert daten["ok"] is True
    assert daten["status"] == "eingereiht"
    assert daten["harness"] == "hermes"


def test_nachricht_cli_sperrt_sensibles_thema(daten_env: Path, monkeypatch, capsys):
    from orbitdesk import anzeige

    anzeige.sensible_themen_setzen(["bewerbungen-weiterbildung"])
    monkeypatch.setattr(chat_inspektor, "gebundene_sitzung", lambda thema, harness=None: ("hermes", "sess-hermes-1"))
    schreiben: list[list[str]] = []
    monkeypatch.setattr(chat_nachricht, "_hermes_auftrag_starten", lambda befehl: schreiben.append(list(befehl)))

    code = cli.main(["nachricht", "bewerbungen-weiterbildung", "--an", "hermes", "--text", "Bitte prüfen."])

    ausgabe = capsys.readouterr()
    assert code == 1
    assert "sensibel" in (ausgabe.out + ausgabe.err)
    assert schreiben == []
