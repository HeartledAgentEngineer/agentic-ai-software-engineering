"""Waechter: Version in Code, pyproject und CHANGELOG muss gleich sein.

Hintergrund (17.12.): Beim Aufloesen von Merge-Konflikten sind die Versionsbumps in
`pyproject.toml`, `__init__.py` und den Versions-Tests verloren gegangen - nur der Tag lief weiter.
Dieser Test macht genau diese Abweichung sofort rot.
"""
import re
from pathlib import Path

PROJEKT = Path(__file__).resolve().parents[1]


def _pyproject_version() -> str:
    text = (PROJEKT / "pyproject.toml").read_text(encoding="utf-8")
    treffer = re.search(r'^version\s*=\s*"([^"]+)"', text, re.MULTILINE)
    assert treffer, "version fehlt in pyproject.toml"
    return treffer.group(1)


def _changelog_version() -> str:
    text = (PROJEKT / "CHANGELOG.md").read_text(encoding="utf-8")
    treffer = re.search(r"^##\s*\[(\d+\.\d+\.\d+)\]", text, re.MULTILINE)
    assert treffer, "CHANGELOG hat keinen Versionsabschnitt"
    return treffer.group(1)


def test_version_ist_ueberall_gleich():
    from orbitdesk import __version__

    pyproject = _pyproject_version()
    changelog = _changelog_version()
    assert __version__ == pyproject, f"__init__ {__version__} != pyproject {pyproject}"
    assert __version__ == changelog, f"__init__ {__version__} != CHANGELOG {changelog}"
