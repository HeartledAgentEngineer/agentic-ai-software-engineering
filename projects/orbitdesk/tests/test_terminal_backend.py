"""Tests: Terminal-Backend (#161) - Allowlist, Umgebung, Ausgabe, Stop."""
import sys
import time

import pytest

from orbitdesk import terminal_backend as tb

ECHO = {"echo": [sys.executable, "-u", "-c",
                 "import sys\nfor zeile in sys.stdin:\n    print('A:' + zeile.strip(), flush=True)\n"]}


def _warten(sitzung_id, seit=0, enthalten="", sekunden=5.0):
    ende = time.time() + sekunden
    while time.time() < ende:
        daten = tb.lies(sitzung_id, seit)
        texte = [z["text"] for z in daten["zeilen"]]
        if any(enthalten in t for t in texte):
            return daten
        time.sleep(0.05)
    raise AssertionError(f"keine Ausgabe mit {enthalten!r}")


def test_unbekanntes_programm_wird_abgelehnt():
    with pytest.raises(tb.TerminalFehler):
        tb.starte("rm -rf /", programme=ECHO)


def test_umgebung_erbt_keine_schluessel():
    gebaut = tb.umgebung_bauen({"PATH": "C:/x", "OPENAI_API_KEY": "geheim", "AZURE_KEY": "auch"})
    assert gebaut == {"PATH": "C:/x"}


def test_start_eingabe_ausgabe_und_stop():
    sitzung_id = tb.starte("echo", programme=ECHO)
    try:
        tb.schreibe(sitzung_id, "hallo")
        daten = _warten(sitzung_id, enthalten="A:hallo")
        assert daten["laeuft"] is True and daten["naechste"] >= 1
    finally:
        tb.stoppe(sitzung_id)
    assert not any(s["id"] == sitzung_id for s in tb.sitzungen())


def test_zu_viele_sitzungen_werden_abgelehnt():
    ids = [tb.starte("echo", programme=ECHO) for _ in range(tb.MAX_SITZUNGEN)]
    try:
        with pytest.raises(tb.TerminalFehler):
            tb.starte("echo", programme=ECHO)
    finally:
        for sitzung_id in ids:
            tb.stoppe(sitzung_id)


def test_unbekannte_sitzung_und_abort():
    with pytest.raises(tb.TerminalFehler):
        tb.lies("gibtsnicht")
    sitzung_id = tb.starte("echo", programme=ECHO)
    tb.stoppe(sitzung_id)
    with pytest.raises(tb.TerminalFehler):
        tb.schreibe(sitzung_id, "zu spaet")
