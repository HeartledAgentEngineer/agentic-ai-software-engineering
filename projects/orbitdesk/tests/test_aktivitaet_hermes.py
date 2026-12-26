"""Tests: Hermes-Aktivitaet aus der Kostenzeile (#232)."""
import os
import time

from orbitdesk import leitwarte_aktivitaet as la


def test_frische_kostenzeile_zaehlt_als_aktivitaet(tmp_path):
    datei = tmp_path / "api_calls.jsonl"
    datei.write_text('{"kosten_usd": 0.001}\n', encoding="utf-8")
    treffer = la.hermes_aktivitaet(pfad=datei, jetzt=time.time())
    assert len(treffer) == 1
    assert treffer[0]["harness"] == "hermes"
    assert treffer[0]["art"] == "arbeitet"


def test_alte_kostenzeile_zaehlt_nicht(tmp_path):
    datei = tmp_path / "api_calls.jsonl"
    datei.write_text("{}\n", encoding="utf-8")
    alt = time.time() - (la.HERMES_FRISCH_S + 60)
    os.utime(datei, (alt, alt))
    assert la.hermes_aktivitaet(pfad=datei, jetzt=time.time()) == []


def test_fehlende_datei_ist_kein_fehler(tmp_path):
    assert la.hermes_aktivitaet(pfad=tmp_path / "fehlt.jsonl", jetzt=time.time()) == []
