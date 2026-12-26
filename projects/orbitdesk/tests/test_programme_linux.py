"""#346: Unter Linux werden die Programme im Suchpfad gefunden, unter Windows bleibt alles wie bisher."""
from __future__ import annotations

import pytest

from orbitdesk import codex_senden, modelle, orbi_harness

PROGRAMM = orbi_harness.programm      # conftest ersetzt die Erkennung in Tests sonst durch „nichts installiert“


@pytest.fixture(autouse=True)
def leer(monkeypatch, tmp_path):
    for name in ("ORBITDESK_CODEX", "ORBITDESK_CLAUDE_CLI", "ORBITDESK_AGY_CLI", "APPDATA"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(modelle, "_claude_kandidaten", lambda: ())
    monkeypatch.setattr(modelle, "_claude_nativ_kandidaten", lambda: ())
    for modul in (codex_senden, modelle, orbi_harness):
        monkeypatch.setattr(modul.shutil, "which", lambda name: f"/usr/bin/{name}")


@pytest.mark.parametrize("harness, name", [("claude", "claude"), ("codex", "codex"), ("agy", "agy")])
def test_linux_nimmt_den_suchpfad(monkeypatch, harness, name):
    monkeypatch.setattr("sys.platform", "linux")
    assert PROGRAMM(harness) == [f"/usr/bin/{name}"]


@pytest.mark.parametrize("harness", ["claude", "codex", "agy"])
def test_windows_nimmt_nie_eine_shellhuelle_aus_dem_suchpfad(monkeypatch, harness):
    monkeypatch.setattr("sys.platform", "win32")
    assert PROGRAMM(harness) is None
