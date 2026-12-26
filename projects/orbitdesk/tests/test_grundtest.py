"""Grundtest vor jedem Commit (#440): Jedes Modul ist gültiges Python und die Oberfläche gültiges JavaScript."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from orbitdesk import leitwarte_ui


def test_alle_module_sind_gueltiges_python():
    ordner = Path(leitwarte_ui.__file__).parent
    for datei in sorted(ordner.rglob("*.py")):
        compile(datei.read_text(encoding="utf-8"), str(datei), "exec")


@pytest.mark.skipif(shutil.which("node") is None, reason="node nicht installiert")
def test_oberflaeche_ist_gueltiges_javascript(tmp_path):
    skript = tmp_path / "ui.js"
    skript.write_text(leitwarte_ui.render_js(), encoding="utf-8")
    lauf = subprocess.run(["node", "--check", str(skript)], capture_output=True, encoding="utf-8", timeout=60)
    assert lauf.returncode == 0, lauf.stderr[-1500:]
