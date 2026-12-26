"""Telefonmodus für Orbi am PC (Issue #409): Orbi hört sich nicht selbst (Echo-Messung, Echo-Nachlauf)."""
from __future__ import annotations

import asyncio
import struct
from unittest.mock import MagicMock

import pytest

from orbitdesk import sprach_agent

Z = sprach_agent.LiveAnrufZustand


def pcm(pegel: float) -> bytes:
    return struct.pack("<320h", *[int(round(pegel * 8000))] * 320)


@pytest.fixture
def pipeline():
    schleife = asyncio.new_event_loop()
    jetzt = [100.0]
    engine = MagicMock(spec=sprach_agent.KlausVoiceEngine)
    engine.ist_am_sprechen.return_value = False
    p = sprach_agent.FullDuplexVoicePipeline(loop=schleife, klaus_engine_inst=engine, kontext_cache=False,
                                            uhr=lambda: jetzt[0])
    p.zustand = Z.HOEREN
    p._aktiv = True
    p.trigger_barge_in = MagicMock()
    p.jetzt = jetzt
    yield p
    schleife.close()


def chunks(p, pegel: float, anzahl: int) -> None:
    for _ in range(anzahl):
        p._chunk_verarbeiten(pcm(pegel))
        p.jetzt[0] += sprach_agent.CHUNK_S


def test_lautes_echo_der_eigenen_stimme_loest_kein_barge_in_aus(pipeline):
    pipeline.zustand = Z.SPRECHEN
    chunks(pipeline, 0.07, 150)                      # Orbis eigene Stimme, 3 s lang lauter als die feste Schwelle 0,04
    pipeline.trigger_barge_in.assert_not_called()


def test_deutlich_lautere_stimme_unterbricht_weiter(pipeline):
    pipeline.zustand = Z.SPRECHEN
    chunks(pipeline, 0.07, 50)                       # Echo gemessen
    chunks(pipeline, 0.2, 10)                        # Robin spricht klar darüber (200 ms)
    pipeline.trigger_barge_in.assert_called_once()


def test_ohne_messung_greift_die_anlaufsperre(pipeline):
    pipeline.zustand = Z.SPRECHEN
    chunks(pipeline, 0.3, sprach_agent.ECHO_ANLAUF_CHUNKS)   # die ersten 200 ms jeder Sprechphase sind Messung
    pipeline.trigger_barge_in.assert_not_called()


def test_echo_nachlauf_nach_dem_sprechen_startet_keine_aufnahme(pipeline):
    chunks(pipeline, 0.005, 40)                      # Ruhepegel geeicht
    pipeline.zustand = Z.SPRECHEN
    chunks(pipeline, 0.05, 30)
    pipeline.zustand = Z.HOEREN                      # Orbi ist fertig, der Raum hallt nach
    chunks(pipeline, 0.05, int(sprach_agent.ECHO_NACHLAUF_S / sprach_agent.CHUNK_S) - 1)
    assert not pipeline._aktuelle_aufnahme_chunks
    chunks(pipeline, 0.05, 6)                        # danach hört Orbi wieder normal zu
    assert pipeline._aktuelle_aufnahme_chunks
