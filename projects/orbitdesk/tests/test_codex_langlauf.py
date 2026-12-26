"""Regression #282: lange Codex-Läufe bis zur neuesten technischen Grenze lesen."""
import io
import json
import os
from datetime import datetime, timedelta, timezone

import pytest

from orbitdesk import codex_aktivitaet as ca


def signal(art, zeit):
    return json.dumps(dict(type="event_msg", timestamp=zeit.isoformat(), payload=dict(type=art))).encode() + b"\n"


def test_langer_lauf_und_abbruch(tmp_path):
    p = tmp_path / "synthetisch.jsonl"
    jetzt = datetime.now(timezone.utc)
    start = jetzt - timedelta(hours=2)
    fuellung = b'{"type":"response_item","text":"' + b"x" * 64000 + b'"}\n'
    p.write_bytes(signal("task_started", start) + fuellung * 300)
    assert ca.letzte_beobachtung(p, jetzt) == ca.Beobachtung(ca.ARBEITET, start)
    assert ca.letzte_beobachtung(p, jetzt, limit=1024).zustand == ca.UNBEKANNT
    with p.open("ab") as f:
        f.write(signal("turn_aborted", jetzt) + fuellung * 36)
    assert ca.letzte_beobachtung(p, jetzt) == ca.Beobachtung(ca.RUHT, jetzt)
    with p.open("ab") as f:
        f.write(signal("task_started", jetzt)[:-1])
    assert ca.letzte_beobachtung(p, jetzt).zustand == ca.UNBEKANNT
    p.write_bytes(signal("task_started", start) + fuellung * 38)
    os.utime(p, (1, 1))
    assert ca.letzte_beobachtung(p, jetzt).zustand == ca.UNBEKANNT


@pytest.mark.parametrize("versatz", [-1, 0, 1, 32, 127])
def test_blockgrenzen_und_kurzer_leseweg(versatz):
    daten = b"alt\n" + b"k" * (131072 + versatz) + b"\nneu\n"
    f = io.BytesIO(daten)
    it = ca._rueckwaerts(f, len(daten), len(daten))
    assert next(it).rstrip() == b"neu"
    assert [z.rstrip() for z in it] == [b"k" * (131072 + versatz), b"alt"]
    assert [z.rstrip() for z in ca._rueckwaerts(f, len(daten), 8)] == [b"neu"]


def test_abgebrochene_oder_zu_grosse_zeile(tmp_path):
    p = tmp_path / "synthetisch.jsonl"
    jetzt = datetime.now(timezone.utc)
    p.write_bytes(signal("task_started", jetzt) + b"x" * (2 * 1024**2 + 1) + b"\n")
    assert ca.letzte_beobachtung(p, jetzt).zustand == ca.UNBEKANNT
    with p.open("ab") as f:
        f.write(signal("task_complete", jetzt))
    assert ca.letzte_beobachtung(p, jetzt).zustand == ca.RUHT
