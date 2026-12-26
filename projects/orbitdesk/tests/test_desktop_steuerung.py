"""Tests für das Modul desktop_steuerung (Monitor-Erkennung & Terminal-Kachelung)."""
from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from orbitdesk import desktop_steuerung


def test_monitore_ermitteln():
    """Prüft, dass monitore_ermitteln mindestens einen Monitor liefert und keine Ausnahme wirft."""
    monitore = desktop_steuerung.monitore_ermitteln()
    assert isinstance(monitore, list)
    assert len(monitore) >= 1
    for m in monitore:
        assert len(m) == 4
        # (left, top, right, bottom)
        assert m[2] > m[0]  # right > left
        assert m[3] > m[1]  # bottom > top


def test_berechne_quadranten():
    """Prüft die mathematische 4-Ecken-Aufteilung eines Monitors."""
    # Monitor 2 aus der echten Live-Messung: X=1536, Y=-101, R=3584, B=1051
    # B = 2048, H = 1152
    monitor = (1536, -101, 3584, 1051)
    quads = desktop_steuerung.berechne_quadranten(monitor)

    assert len(quads) == 4
    # Oben Links
    assert quads[0] == (1536, -101, 1024, 576)
    # Oben Rechts
    assert quads[1] == (2560, -101, 1024, 576)
    # Unten Links
    assert quads[2] == (1536, 475, 1024, 576)
    # Unten Rechts
    assert quads[3] == (2560, 475, 1024, 576)


def test_vier_ecken_terminals_befehlsbau():
    """Prüft, dass der Windows Terminal Befehl mit Split-Panes korrekt zusammengesetzt wird."""
    themen = ["master-schalter", "personal-ai-agent", "typefree"]
    sessions = {
        "master-schalter": ("agy", "conv-123", "02_Softwareentwicklung_IT/OrbitDesk"),
        "personal-ai-agent": ("hermes", "sess-456", "02_Softwareentwicklung_IT/personal_ai_agent"),
        "typefree": ("claude", "sess-789", "02_Softwareentwicklung_IT/typeFREE"),
    }

    with patch.object(desktop_steuerung, "themen_session_details", side_effect=lambda t: sessions.get(t)):
        cmd = desktop_steuerung.vier_ecken_terminals_befehl(themen)
        cmd_str = " ".join(cmd)
        assert "wt.exe" in cmd_str or "wt" in cmd_str
        assert "agy" in cmd_str
        assert "conv-123" in cmd_str
        assert "hermes" in cmd_str
        assert "sess-456" in cmd_str
        assert "claude" in cmd_str
        assert "sess-789" in cmd_str
        assert "split-pane" in cmd_str


def test_vier_ecken_terminals_starten():
    """Prüft, dass vier_ecken_terminals_starten subprocess.Popen aufruft."""
    with patch("subprocess.Popen", return_value=MagicMock()) as mock_popen:
        ok = desktop_steuerung.vier_ecken_terminals_starten(["master-schalter"])
        assert ok is True
        mock_popen.assert_called_once()


def test_themen_session_details_fallback():
    """Prüft die Rückgabe von themen_session_details bei Standardthemen."""
    res = desktop_steuerung.themen_session_details("unbekanntes-thema-xyz")
    assert res is not None
    harness, sid, ordner = res
    assert isinstance(harness, str)
    assert isinstance(sid, str)
    assert isinstance(ordner, str)


def test_fenster_nach_vorne_unbekannt():
    """Unbekannte Applikation wirft keine Ausnahme, sondern gibt False zurück."""
    erfolg = desktop_steuerung.fenster_nach_vorne("nicht_existierende_app_xyz_12345")
    assert erfolg is False
