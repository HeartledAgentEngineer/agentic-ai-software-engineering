"""Regressionstests für kurzzeitige Windows-Sperren der Assistent-Statusdatei."""

import pytest
from datetime import datetime, timezone

from orbitdesk import assistent_vorgaenge as av


@pytest.fixture
def daten(tmp_path, monkeypatch):
    monkeypatch.setenv("ORBITDESK_DATEN", str(tmp_path / "daten"))
    return tmp_path / "daten"


def _winerror_5():
    fehler = PermissionError("Datei vorübergehend belegt")
    fehler.winerror = 5
    return fehler


def _vorgang():
    return av.Vorgang("v-1", "engineering", "codex", "hermes", "vorbereitet",
                      datetime.now(timezone.utc).isoformat(), {}, "")


def test_assistent_status_wird_nach_kurzzeitiger_sperre_geschrieben(daten, monkeypatch):
    echt_schreiben = av._atomar_schreiben
    versuche = 0
    callback_aufrufe = 0

    def einmal_blockieren(pfad, inhalt):
        nonlocal versuche
        versuche += 1
        if versuche == 1:
            raise _winerror_5()
        echt_schreiben(pfad, inhalt)

    monkeypatch.setattr(av, "_atomar_schreiben", einmal_blockieren)
    monkeypatch.setattr(av.time, "sleep", lambda _: None)

    def aenderung(alt):
        nonlocal callback_aufrufe
        callback_aufrufe += 1
        return [*alt, _vorgang()]

    ergebnis = av.aendern(aenderung)

    assert [v.id for v in ergebnis] == ["v-1"]
    assert av.finden("v-1").phase == "vorbereitet"
    assert versuche == 2
    assert callback_aufrufe == 1


def test_anhaltende_windows_sperre_wird_nicht_verschluckt(daten, monkeypatch):
    versuche = 0

    def dauerhaft_blockieren(*_):
        nonlocal versuche
        versuche += 1
        raise _winerror_5()

    monkeypatch.setattr(av, "_atomar_schreiben", dauerhaft_blockieren)
    monkeypatch.setattr(av.time, "sleep", lambda _: None)

    with pytest.raises(PermissionError):
        av.aendern(lambda alt: [*alt, _vorgang()])

    assert versuche == 4
