"""Codex-Daemon: sicherstellen, dass `codex queue --resume` den lokalen Daemon erreicht (#229)."""
from __future__ import annotations

import pytest

from orbitdesk import assistent, chat_nachricht, codex_daemon, codex_senden

EXE = "C:/werkzeuge/codex.exe"


class Fake:
    """Ausführer-Fake: `version` liefert die Rückgaben der Reihe nach, `start` wird mitgezählt."""

    def __init__(self, version_rcs, start_wirft=False, version_wirft=False):
        self.version_rcs = list(version_rcs)
        self.start_wirft = start_wirft
        self.version_wirft = version_wirft
        self.aufrufe = []

    def __call__(self, liste, timeout):
        self.aufrufe.append(list(liste))
        if liste[-1] == "version":
            if self.version_wirft:
                raise OSError("kaputt")
            return self.version_rcs.pop(0) if self.version_rcs else 1
        if self.start_wirft:
            raise OSError("Zugriff verweigert")
        return 0

    @property
    def starts(self):
        return [a for a in self.aufrufe if a[-1] == "start"]


@pytest.fixture(autouse=True)
def _frisch():
    codex_daemon._zuruecksetzen()
    yield
    codex_daemon._zuruecksetzen()


def test_laeuft_kein_start():
    f = Fake([0])
    assert codex_daemon.sicherstellen(EXE, ausfuehren=f) is True
    assert f.starts == [] and f.aufrufe == [[EXE, "app-server", "daemon", "version"]]


def test_laeuft_nicht_start_dann_laeuft():
    f = Fake([1, 0])
    assert codex_daemon.sicherstellen(EXE, ausfuehren=f) is True
    assert f.starts == [[EXE, "app-server", "daemon", "start"]]


def test_start_wirft_gibt_false_ohne_ausnahme():
    f = Fake([1, 1], start_wirft=True)
    assert codex_daemon.sicherstellen(EXE, ausfuehren=f) is False


def test_start_ohne_erfolg_gibt_false():
    assert codex_daemon.sicherstellen(EXE, ausfuehren=Fake([1, 1])) is False


def test_version_wirft_gibt_false():
    assert codex_daemon.laeuft(EXE, ausfuehren=Fake([], version_wirft=True)) is False
    assert codex_daemon.sicherstellen(EXE, ausfuehren=Fake([], version_wirft=True)) is False


def test_programm_none_gibt_false(monkeypatch):
    monkeypatch.setattr(codex_senden, "programm", lambda: None)
    f = Fake([0])
    assert codex_daemon.laeuft(ausfuehren=f) is False
    assert codex_daemon.sicherstellen(ausfuehren=f) is False
    assert f.aufrufe == []


def test_drosselung_nach_erfolg_60_sekunden():
    f = Fake([0, 0])
    assert codex_daemon.sicherstellen(EXE, ausfuehren=f, jetzt_mono=100.0) is True
    assert codex_daemon.sicherstellen(EXE, ausfuehren=f, jetzt_mono=159.0) is True
    assert len(f.aufrufe) == 1                      # innerhalb 60 s keine erneute Prüfung
    assert codex_daemon.sicherstellen(EXE, ausfuehren=f, jetzt_mono=161.0) is True
    assert len(f.aufrufe) == 2                      # danach wieder geprüft


def test_misserfolg_wird_nicht_gedrosselt():
    f = Fake([1, 1, 1, 1])
    assert codex_daemon.sicherstellen(EXE, ausfuehren=f, jetzt_mono=100.0) is False
    assert codex_daemon.sicherstellen(EXE, ausfuehren=f, jetzt_mono=101.0) is False
    assert len(f.starts) == 2


# --- Einbindung in die Sendewege ------------------------------------------------------

def test_codex_senden_haengt_resume_auch_bei_resume_false_an(monkeypatch):
    monkeypatch.setenv("ORBITDESK_CODEX", EXE)
    gesehen = []
    assert assistent._codex_senden("k1", "Text", lambda l, t: gesehen.append(list(l)) or 0, resume=False) == "ok"
    assert gesehen == [[EXE, "queue", "--thread", "k1", "--message", "Text", "--resume"]]


def test_mit_test_transport_wird_sicherstellen_nicht_aufgerufen(monkeypatch):
    monkeypatch.setenv("ORBITDESK_CODEX", EXE)

    def verboten(*a, **k):
        raise AssertionError("sicherstellen darf mit Test-Transport nicht laufen")

    monkeypatch.setattr(codex_daemon, "sicherstellen", verboten)
    assert assistent._codex_senden("k1", "Text", lambda l, t: 0) == "ok"


def test_ohne_transport_laeuft_sicherstellen_vor_dem_transport(monkeypatch):
    monkeypatch.setenv("ORBITDESK_CODEX", EXE)
    reihenfolge = []
    monkeypatch.setattr(codex_daemon, "sicherstellen", lambda *a, **k: reihenfolge.append("daemon") or True)
    monkeypatch.setattr(codex_senden, "_transport", lambda l, t: reihenfolge.append("transport") or 0)
    assert assistent._codex_senden("k1", "Text", None) == "ok"
    assert reihenfolge == ["daemon", "transport"]


def test_daemon_fehlschlag_blockiert_den_versand_nicht(monkeypatch):
    monkeypatch.setenv("ORBITDESK_CODEX", EXE)
    monkeypatch.setattr(codex_daemon, "sicherstellen", lambda *a, **k: False)
    monkeypatch.setattr(codex_senden, "_transport", lambda l, t: 0)
    assert assistent._codex_senden("k1", "Text", None) == "ok"


def test_chat_nachricht_codex_ruft_sicherstellen_nur_ohne_transport(monkeypatch, tmp_path):
    monkeypatch.setenv("ORBITDESK_DATEN", str(tmp_path))
    monkeypatch.setenv("ORBITDESK_CODEX", EXE)
    aufrufe = []
    monkeypatch.setattr(codex_daemon, "sicherstellen", lambda *a, **k: aufrufe.append(a) or True)
    sitzung = "016bdcde-1234-7000-8000-000000000002"
    chat_nachricht.senden("codex", sitzung, "orbitdesk", "Hallo", transport=lambda c, t: 0)
    assert aufrufe == []                                    # Test-Transport: kein Daemon-Aufruf
    reihenfolge = []
    monkeypatch.setattr(codex_daemon, "sicherstellen", lambda *a, **k: reihenfolge.append("daemon") or True)
    monkeypatch.setattr(chat_nachricht, "_standard_transport", lambda c, t: reihenfolge.append("transport") or 0)
    chat_nachricht.senden("codex", sitzung, "orbitdesk", "Hallo")
    assert reihenfolge[:2] == ["daemon", "transport"]


# --- Leiste -----------------------------------------------------------------------------

def test_leiste_daemon_pruefen_protokolliert_nur_bei_zustandswechsel(monkeypatch):
    pytest.importorskip("pystray", reason="Taskleiste nur unter Windows")
    from orbitdesk import leiste
    zeilen = []
    monkeypatch.setattr(leiste, "_protokoll", zeilen.append)
    l = leiste.Leiste.__new__(leiste.Leiste)
    l._codex_daemon_ok = None
    zustaende = iter([False, False, True, True, False])
    monkeypatch.setattr(codex_daemon, "sicherstellen", lambda *a, **k: next(zustaende))
    for _ in range(5):
        l._codex_daemon_pruefen()
    assert zeilen == [
        "Codex-Daemon nicht erreichbar – Übergaben an Codex starten nicht von selbst",
        "Codex-Daemon läuft wieder",
        "Codex-Daemon nicht erreichbar – Übergaben an Codex starten nicht von selbst",
    ]


def test_leiste_daemon_pruefen_wirft_nie(monkeypatch):
    pytest.importorskip("pystray", reason="Taskleiste nur unter Windows")
    from orbitdesk import leiste
    monkeypatch.setattr(leiste, "_protokoll", lambda t: None)
    l = leiste.Leiste.__new__(leiste.Leiste)
    l._codex_daemon_ok = None
    def kaputt(*a, **k):
        raise RuntimeError("x")
    monkeypatch.setattr(codex_daemon, "sicherstellen", kaputt)
    l._codex_daemon_pruefen()
    assert l._codex_daemon_ok is False
