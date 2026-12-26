"""Tests: Chat im Terminal fortsetzen (#232)."""
import pytest

from orbitdesk import terminal_backend as tb


def test_resume_haengt_die_kennung_an_den_befehl(monkeypatch):
    monkeypatch.setattr(tb, "_sitzungen", {})
    gesehen = {}

    class FakePopen:
        def __init__(self, befehl, **kwargs):
            gesehen["befehl"] = befehl
            self.stdout = None
            self.stdin = None

    monkeypatch.setattr(tb.subprocess, "Popen", FakePopen)
    monkeypatch.setattr(tb, "_leser", lambda sitzung, strom: None)
    tb.starte("claude", umgebung={"PATH": "x"}, resume="abc-123_def")
    assert gesehen["befehl"][:3] == ["claude", "--resume", "abc-123_def"]


def test_unbekanntes_programm_oder_kaputte_kennung_wird_abgelehnt():
    with pytest.raises(tb.TerminalFehler):
        tb.starte("powershell", umgebung={}, resume="abc")
    with pytest.raises(tb.TerminalFehler):
        tb.starte("claude", umgebung={}, resume="../../boese")
