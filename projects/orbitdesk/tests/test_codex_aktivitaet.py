"""Tests für die Codex-Aktivität aus dem Rollout (Issue #231, Teil von #106)."""
import json
from datetime import datetime, timedelta, timezone

from orbitdesk import codex_aktivitaet as ca


def _ereignis(signal: str, zeit: datetime, *, art: str = "event_msg") -> bytes:
    return (json.dumps({"timestamp": zeit.isoformat(), "type": art,
                        "payload": {"type": signal}}) + "\n").encode("utf-8")


def test_letzte_beobachtung_sieben_faelle(tmp_path):
    jetzt = datetime.now(timezone.utc)
    vorher = jetzt - timedelta(seconds=2)
    abschluss = jetzt - timedelta(seconds=1)
    datei = tmp_path / "rollout-fixture.jsonl"

    # Zeitgleiches Chat- oder Tool-Material ist kein Lebenszyklusereignis.
    datei.write_bytes(_ereignis("task_started", vorher) + _ereignis("task_complete", abschluss, art="response_item"))
    assert ca.letzte_beobachtung(datei, datetime.now(timezone.utc)) == ca.Beobachtung(ca.ARBEITET, vorher)

    datei.write_bytes(datei.read_bytes() + _ereignis("task_complete", abschluss))
    assert ca.letzte_beobachtung(datei, jetzt) == ca.Beobachtung(ca.RUHT, abschluss)

    datei.write_bytes(datei.read_bytes() + _ereignis("turn_aborted", abschluss))
    assert ca.letzte_beobachtung(datei, jetzt) == ca.Beobachtung(ca.RUHT, abschluss)

    datei.write_bytes(_ereignis("task_started", vorher))
    assert ca.letzte_beobachtung(datei, jetzt + timedelta(minutes=6)) == ca.Beobachtung(ca.UNBEKANNT, vorher)

    datei.write_bytes(datei.read_bytes() + b'{"type":"event_msg"')
    assert ca.letzte_beobachtung(datei, jetzt) == ca.Beobachtung(ca.UNBEKANNT)

    datei.write_bytes(_ereignis("task_started", vorher) + b"{}\n" * 100)
    assert ca.letzte_beobachtung(datei, jetzt, limit=64) == ca.Beobachtung(ca.UNBEKANNT)

    datei.unlink()
    assert ca.letzte_beobachtung(datei, jetzt) == ca.Beobachtung(ca.UNBEKANNT)


def test_stand_ohne_eindeutigen_rollout_ist_unbekannt(monkeypatch):
    jetzt = datetime.now(timezone.utc)
    monkeypatch.setattr(ca.ack, "rollout_dateien", lambda _kennung: [])
    assert ca.stand("thread-a", jetzt) == ca.Beobachtung(ca.UNBEKANNT)
    monkeypatch.setattr(ca.ack, "rollout_dateien", lambda _kennung: [ca.Path("a"), ca.Path("b")])
    assert ca.stand("thread-a", jetzt) == ca.Beobachtung(ca.UNBEKANNT)
    assert ca.stand("", jetzt) == ca.Beobachtung(ca.UNBEKANNT)


def test_stand_liest_den_einen_rollout(tmp_path, monkeypatch):
    jetzt = datetime.now(timezone.utc)
    datei = tmp_path / "rollout-2026-12-14T15-59-58-thread-a.jsonl"
    datei.write_bytes(_ereignis("task_started", jetzt - timedelta(seconds=1)))
    monkeypatch.setattr(ca.ack, "rollout_dateien", lambda _kennung: [datei])
    stand = ca.stand("thread-a", datetime.now(timezone.utc))
    assert stand.zustand == ca.ARBEITET and stand.zeit is not None


def test_grosse_verdichtung_verschluckt_weder_start_noch_ende(tmp_path):
    datei = tmp_path / "rollout-gross.jsonl"
    zeit = datetime.now(timezone.utc) - timedelta(seconds=2)
    gross = json.dumps({"timestamp": zeit.isoformat(), "ordinal": 8, "type": "compacted",
                        "payload": {"message": "task_complete" + "x" * (3 * 1024**2)}}).encode() + b"\n"
    for signal, erwartet in [("task_started", ca.ARBEITET), ("task_complete", ca.RUHT), ("turn_aborted", ca.RUHT)]:
        datei.write_bytes(_ereignis(signal, zeit) + gross)
        assert ca.letzte_beobachtung(datei, datetime.now(timezone.utc)) == ca.Beobachtung(erwartet, zeit)
    datei.write_bytes(_ereignis("task_started", zeit) + gross.replace(b"compacted", b"event_msg"))
    assert ca.letzte_beobachtung(datei, datetime.now(timezone.utc)).zustand == ca.UNBEKANNT
