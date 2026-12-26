"""Kein Aufruf ins Leere: `modul.name` auf eigene Module muss es dort auch geben (#417).

Ein `except Exception` verschluckt solche Fehler im Betrieb, deshalb wird hier der Quelltext geprüft.
"""
import ast
import importlib
import sys
from pathlib import Path

import pytest

import orbitdesk

ORDNER = Path(orbitdesk.__file__).parent
EIGENE = {p.stem for p in ORDNER.glob("*.py")}
OHNE_WINDOWS = {"leiste": "pystray"}      # Modul -> Paket, ohne das es sich nicht laden lässt


def _modul(name: str):
    return importlib.import_module(f"orbitdesk.{name}")


def leere_zugriffe(quelltext: str) -> list[str]:
    baum = ast.parse(quelltext)
    module: dict[str, set[str]] = {}
    for knoten in ast.walk(baum):
        if isinstance(knoten, ast.ImportFrom) and (knoten.module or "orbitdesk") == "orbitdesk":
            for a in knoten.names:
                if a.name in EIGENE:
                    module.setdefault(a.asname or a.name, set()).add(a.name)
    # Namen, die irgendwo auch eine Variable oder ein Parameter sind, lassen sich so nicht beurteilen
    variablen = {k.id for k in ast.walk(baum) if isinstance(k, ast.Name) and isinstance(k.ctx, ast.Store)}
    variablen |= {k.arg for k in ast.walk(baum) if isinstance(k, ast.arg)}
    return [f"Zeile {k.lineno}: {k.value.id}.{k.attr}" for k in ast.walk(baum)
            if isinstance(k, ast.Attribute) and isinstance(k.value, ast.Name) and k.value.id in module
            and k.value.id not in variablen and not any(hasattr(_modul(m), k.attr) for m in module[k.value.id])]


@pytest.mark.parametrize("datei", sorted(ORDNER.glob("*.py")), ids=lambda p: p.stem)
def test_aufrufe_eigener_module_gibt_es(datei):
    if sys.platform != "win32":
        for modul, paket in OHNE_WINDOWS.items():
            if f"import {modul}" in datei.read_text(encoding="utf-8"):
                pytest.importorskip(paket)
    assert leere_zugriffe(datei.read_text(encoding="utf-8")) == []


def test_pruefung_erkennt_einen_aufruf_ins_leere():
    assert leere_zugriffe("from . import modi\nmodi.profil_fuer('a')\nmodi.profil('a')\n") == ["Zeile 2: modi.profil_fuer"]
