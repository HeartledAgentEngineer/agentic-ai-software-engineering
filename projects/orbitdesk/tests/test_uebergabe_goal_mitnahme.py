"""Tests für die lückenlose Goal-Mitnahme bei Übergaben (Issue #106 / Orbit Supervisor)."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import pytest

from orbitdesk import besitz, codex_senden, uebergabe, vorgaenge, ziele
from orbitdesk.auftrag import Auftrag

THREAD = "016bccde-1234-7000-8000-000000000001"
JETZT = datetime(2026, 11, 20, 12, 0, tzinfo=timezone.utc)
ENDE = JETZT + timedelta(hours=3)
PROGRAMM = "C:/werkzeuge/codex.exe"


@pytest.fixture
def umgebung(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    daten = tmp_path / "daten"
    daten.mkdir(parents=True)
    monkeypatch.setenv("ORBITDESK_DATEN", str(daten))
    monkeypatch.setenv("ORBITDESK_REPO", str(repo))
    monkeypatch.setenv("ORBITDESK_CODEX", PROGRAMM)
    return repo


def _git_attrappe(status=" M datei.py\n"):
    def git(repo, args):
        if args[:2] == ["rev-parse", "--short"]:
            return "abc1234\n"
        if args[:2] == ["rev-list", "--count"]:
            return "42\n"
        if args[0] == "status":
            return status
        raise AssertionError(args)
    return git


def test_codex_senden_uebergibt_goal_im_paket(umgebung):
    thema = "orbitdesk"
    # 1. Goal anlegen
    goal = ziele.goal_anlegen_oder_aktualisieren(
        thema=thema,
        titel="Orbit Supervisor Wächter bauen",
        zieltext="Lückenloser Wirklichkeitsabgleich und Sprach-Goals",
        naechster_schritt="Tests verifizieren",
    )
    assert goal.thema == thema

    # 2. Auftrag erstellen
    auftrag = Auftrag(thema, "lauf-goal-1", f"{thema}@4102444800", THREAD,
                      f".hermes/uebergabe/laufend/{thema}.md",
                      f".hermes/uebergabe/laufend/{thema}.master", 95.0, 50.0, ENDE, "2A")

    # 3. Besitz vorbereiten
    datei = besitz.pfad(umgebung, auftrag.laufend)
    datei.parent.mkdir(parents=True, exist_ok=True)
    datei.write_text(f"reserviert {auftrag.lauf_id} {JETZT.isoformat()}", encoding="utf-8")
    reservierung = besitz.lesen(datei)

    aufrufe = []
    def transport(liste, timeout):
        aufrufe.append(liste)
        return 0

    erg = codex_senden.senden(auftrag, umgebung, datei, reservierung, JETZT,
                              transport=transport, git=_git_attrappe())

    assert erg.phase == "gesendet"
    assert erg.paket.is_file()

    # 4. Verifikation: Das erzeugte Übergabepaket enthält den Goal-Abschnitt
    paket_text = erg.paket.read_text(encoding="utf-8")
    assert "## Goal & Fortschritt" in paket_text
    assert "Orbit Supervisor Wächter bauen" in paket_text
    assert "Lückenloser Wirklichkeitsabgleich und Sprach-Goals" in paket_text
    assert "Tests verifizieren" in paket_text
