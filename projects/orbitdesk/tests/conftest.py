"""Gemeinsame Hilfen für die Tests des Wechselassistenten (synthetisches Thema, Repo und Datenordner)."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest

from orbitdesk import assistent_vorgaenge, besitz, claude_messen, claude_wecken, codex_daemon, modi, issue_reihenfolge, orbi_harness, orbi_log, paare, sprach_agent, zustand

THEMA = "engineering"
THREAD = "00000000-0000-4000-8000-0000000000a1"


@pytest.fixture(autouse=True)
def _kein_echter_codex_daemon(monkeypatch):
    """Sicherung: Tests starten nie einen echten `codex`-Prozess für den Daemon (Standard-Ausführer = Fake)."""
    monkeypatch.setattr(codex_daemon, "_standard_ausfuehren", lambda liste, timeout: 1)
    codex_daemon._zuruecksetzen()


@pytest.fixture(autouse=True)
def _kein_echter_claude(monkeypatch):
    """Sicherung (#597): Tests lesen keine echte Chatliste und wecken nie einen echten Claude-Chat."""
    def gesperrt(*_a, **_k):
        raise OSError("im Test gesperrt")
    monkeypatch.setattr(claude_wecken, "_ausfuehren", gesperrt)
    monkeypatch.setattr(claude_wecken, "_liste", None)


@pytest.fixture(autouse=True)
def _orbi_ohne_gedaechtnis(monkeypatch):
    from orbitdesk import orbi_anstoss
    monkeypatch.setattr(orbi_anstoss, "_gesehen", {})
    from orbitdesk import codex_ziel
    monkeypatch.setattr(codex_ziel, "_gelesen", {"zeit": 0.0})


class Umgebung:
    """Datenordner und Repo unter `tmp_path`; echte Daten unter `%USERPROFILE%` werden nie berührt."""

    thema = THEMA

    def __init__(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        self.daten = tmp_path / "daten"
        self.daten.mkdir()
        monkeypatch.setenv("ORBITDESK_DATEN", str(self.daten))
        self.repo = tmp_path / "repo"
        (self.repo / ".git").mkdir(parents=True)
        monkeypatch.setenv("ORBITDESK_REPO", str(self.repo))
        paare.setzen(THEMA, THREAD, paare.laufend_bilden(THEMA), aktiv=True)

    def master_datei(self, thema: str = THEMA) -> Path:
        return besitz.pfad(self.repo, paare.laufend_bilden(thema))

    def marke(self, thema: str = THEMA) -> str:
        return besitz.lesen(self.master_datei(thema))

    def marke_setzen(self, text: str, thema: str = THEMA) -> None:
        besitz.schreiben(self.master_datei(thema), text)

    def vorbereiten(self, vorgang_id: str, ziel: str = "hermes", von: str = "claude",
                    phase: str = "vorbereitet", thema: str = THEMA) -> assistent_vorgaenge.Vorgang:
        """Vorgang wie vor dem Wechsel vermerken (Vorzustand = aktuelles Profil und wörtliche Marke)."""
        profil = modi.profil(thema)
        vorgang = assistent_vorgaenge.Vorgang(
            vorgang_id, thema, ziel, von, phase, datetime.now(timezone.utc).isoformat(),
            {"master": profil.master, "worker": profil.worker, "modell": profil.modell},
            self.marke(thema))
        assistent_vorgaenge.aendern(lambda alt: [*alt, vorgang])
        return vorgang

    def uebergeben(self, vorgang_id: str, ziel: str = "hermes", thema: str = THEMA) -> modi.Profil:
        """Rolle wie der Assistent setzen: Themensperre halten, dann die gesperrte Kapsel aufrufen."""
        with zustand.thema_sperre(thema, blockierend=True, frist=1.0) as frei:
            assert frei
            return modi.master_uebergeben_gesperrt(thema, ziel, vorgang_id=vorgang_id, repo=self.repo)


@pytest.fixture
def umgebung(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Umgebung:
    return Umgebung(tmp_path, monkeypatch)


@pytest.fixture(autouse=True)
def _keine_echten_chatquellen(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Das Chat-Register liest in KEINEM Test echte Quellen: alle fünf Pfade zeigen auf Nichtvorhandenes."""
    leer = tmp_path / "keine-chatquellen"
    monkeypatch.setenv("ORBITDESK_CLAUDE_DESKTOP", str(leer / "claude-data"))
    monkeypatch.setenv("ORBITDESK_CLAUDE_PROJEKTE", str(leer / "claude-projects"))
    monkeypatch.setenv("ORBITDESK_CODEX_STATE", str(leer / "codex.sqlite"))
    monkeypatch.setenv("ORBITDESK_HERMES_STATE", str(leer / "hermes.db"))
    monkeypatch.setenv("ORBITDESK_AGY_HEIM", str(leer / "gemini"))
    monkeypatch.delenv("HERMES_HOME", raising=False)


@pytest.fixture(autouse=True)
def erneuerungen(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    """Kein Test startet je ein echtes `claude auth status`: die Erneuerung der Messung ist ein Zähler (ohne Erfolg).

    Jeder Aufruf hängt etwas an die Liste; Tests, die die Erneuerung selbst prüfen, rufen `claude_anmeldung.erneuern`
    direkt oder setzen `claude_messen.cli_erneuern` neu.
    """
    aufrufe: list[int] = []

    def zaehlen(*_args, **_kwargs) -> bool:
        aufrufe.append(1)
        return False

    def kein_token(*_args, **_kwargs) -> bool:
        return False      # echter Refresh läuft nie; Tests, die ihn prüfen, setzen `claude_messen.token_erneuern` neu

    monkeypatch.setattr(claude_messen, "cli_erneuern", zaehlen)
    monkeypatch.setattr(claude_messen, "token_erneuern", kein_token)
    return aufrufe


@pytest.fixture(autouse=True)
def _kein_echtes_codex_und_keine_echten_daten(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Kein Test startet je ein echtes `codex.exe` oder liest den echten Datenordner (`~/.master-schalter`)
    bzw. die echten Codex-Sitzungen (`~/.codex`).

    Beides zeigt auf Nichtvorhandenes unter `tmp_path`; Tests, die etwas Eigenes brauchen, setzen es selbst neu.
    """
    monkeypatch.setenv("ORBITDESK_DATEN", str(tmp_path / "keine-echten-daten"))
    monkeypatch.setenv("ORBITDESK_CODEX", str(tmp_path / "kein-codex" / "codex.exe"))
    monkeypatch.setenv("ORBITDESK_CODEX_SESSIONS", str(tmp_path / "keine-codex-sitzungen"))
    monkeypatch.setattr(issue_reihenfolge, "PFAD", tmp_path / "keine-echte-reihenfolge.sqlite")
    for k in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "OPENAI_API_KEY", "OPENROUTER_API_KEY", "OPENROUTER_TTS_KEY"):
        monkeypatch.delenv(k, raising=False)


@pytest.fixture(autouse=True)
def _kein_echtes_audio_und_sauberer_orbi_zustand(monkeypatch: pytest.MonkeyPatch):
    """Kein Test öffnet Mikrofon oder Lautsprecher: `sounddevice` ist ersetzt (Tests, die Audio brauchen, setzen eine
    Attrappe). Kontext-Cache und Orbi-Logdatei beginnen und enden leer."""
    monkeypatch.setattr(sprach_agent, "sd", None)
    monkeypatch.setattr(sprach_agent, "audio_laden", lambda: sprach_agent.sd)
    # #391: Kein Test startet Claude, Codex oder Antigravity (Kontingent); wer Prozesse braucht, gibt eine Attrappe mit.
    monkeypatch.setattr(orbi_harness, "programm", lambda harness: None)
    sprach_agent.kontext_cache_aktivieren(False)
    yield
    sprach_agent.kontext_cache_aktivieren(False)
    orbi_log.schliessen()
