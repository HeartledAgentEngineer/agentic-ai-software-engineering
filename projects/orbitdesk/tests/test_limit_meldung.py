"""#545: Claude Code meldet „Limit erreicht“ per Hook. Die Meldung stößt nur die Messung an, den Wechsel entscheidet die Kaskade."""
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone

import pytest

pytest.importorskip("pystray")
from orbitdesk import claude_hook, leiste, postfach, status, zusammenhang as zh  # noqa: E402

T0 = datetime(2026, 12, 26, 12, 0, tzinfo=timezone.utc)
CHAT = "chat-eins"


@pytest.fixture(autouse=True)
def ordner(tmp_path, monkeypatch):
    monkeypatch.setattr(status, "daten_ordner", lambda: tmp_path)
    return tmp_path


def _hook(ereignis="StopFailure", zeit=T0, chat=CHAT, **mehr):
    roh = {"hook_event_name": ereignis, "session_id": chat, "last_assistant_message": "geheimer Text", **mehr}
    assert claude_hook.verarbeiten(json.dumps(roh).encode(), zeit, lambda t: pytest.fail("der Hook gibt nichts aus")) is None


def test_limit_wird_gemeldet_ohne_text(ordner):
    _hook(error="rate_limit")
    assert status.lesen("claude", CHAT) == (status.RUHT, T0) and status.limit_seit("claude", CHAT) == T0
    assert "geheim" not in "".join(p.read_text(encoding="utf-8") for p in ordner.rglob("*.json"))


@pytest.mark.parametrize("fehler", ["server_error", "billing_error", None, ["rate_limit"]])
def test_andere_fehler_melden_kein_limit(fehler):
    _hook(error=fehler)
    assert status.lesen("claude", CHAT) is None


def test_arbeitet_der_chat_wieder_gilt_die_meldung_nicht_mehr():
    _hook(error="rate_limit")
    status.schreiben("claude", CHAT, status.ARBEITET, "UserPromptSubmit", T0 + timedelta(seconds=5))
    assert status.limit_seit("claude", CHAT) is None and status.limit_meldungen("claude", T0 - timedelta(hours=1)) == {}


def test_leiste_misst_je_meldung_zweimal_und_sonst_nie():
    l = leiste.Leiste()

    def misst(sekunden):
        l._messung_angefordert.clear()
        erg = l._limit_meldung_pruefen(T0 + timedelta(seconds=sekunden))
        assert erg == l._messung_angefordert.is_set()
        return erg
    assert not misst(0)
    _hook(error="rate_limit")
    datei = status.datei("claude", CHAT)
    os.utime(datei, (T0.timestamp(), T0.timestamp()))
    assert [misst(s) for s in (5, 26, 36, 200, 331, 341, 2000)] == [False, True, False, False, True, False, False]


def _melden(chat, sekunden):
    zeit = T0 + timedelta(seconds=sekunden)
    _hook(error="rate_limit", zeit=zeit, chat=chat)
    os.utime(status.datei("claude", chat), (zeit.timestamp(), zeit.timestamp()))


def test_mehrere_chats_verdraengen_sich_nicht():
    l = leiste.Leiste()
    messungen = []
    for s in range(0, 420, 10):
        if s <= 100 and s % 20 == 0:      # alle 20 Sekunden meldet ein weiterer Chat sein Limit
            _melden(f"chat-{s}", s)
        if l._limit_meldung_pruefen(T0 + timedelta(seconds=s)):
            messungen.append(s)
    assert messungen[0] == 30, "die erste Messung wird nicht aufgeschoben"
    assert all(b - a >= 25 for a, b in zip(messungen, messungen[1:]))
    for chat in range(0, 101, 20):
        assert any(chat + 25 <= m <= chat + 65 for m in messungen) and any(chat + 330 <= m <= chat + 370 for m in messungen) or chat + 370 > 420


def test_waehrend_einer_messsperre_bleibt_die_nachmessung_offen():
    l = leiste.Leiste()
    _melden(CHAT, 0)
    l._429_aktiv = True
    assert not l._limit_meldung_pruefen(T0 + timedelta(seconds=30)) and not l._messung_angefordert.is_set()
    l._429_aktiv = False
    assert l._limit_meldung_pruefen(T0 + timedelta(seconds=310))


def _ruhig(tmp_path, chat_alter, jetzt=T0):
    datei = tmp_path / "chat.jsonl"
    datei.write_text("{}\n", encoding="utf-8")
    zeit = (jetzt - timedelta(seconds=chat_alter)).timestamp()
    os.utime(datei, (zeit, zeit))
    return zh._ruhig("claude", CHAT, datei, None, jetzt)


def test_nach_dem_limit_gilt_der_chat_schnell_als_ruhig(tmp_path):
    assert "eben noch aktiv" in _ruhig(tmp_path, 30)                 # ohne Meldung bleibt es bei fünf Minuten
    _hook(error="rate_limit", zeit=T0 - timedelta(seconds=30))
    assert _ruhig(tmp_path, 30) == "" and "eben noch aktiv" in _ruhig(tmp_path, 10)


def test_schreibt_der_chat_nach_der_meldung_weiter_gilt_die_lange_ruhe(tmp_path):
    for meldung, letzte_zeile in ((120, 40), (40, 30), (35, 31)):
        _hook(error="rate_limit", zeit=T0 - timedelta(seconds=meldung))
        assert "eben noch aktiv" in _ruhig(tmp_path, letzte_zeile)
    _hook(error="rate_limit", zeit=T0 - timedelta(seconds=32))
    assert _ruhig(tmp_path, 31) == ""                               # die Fehlerzeile selbst zählt nicht als Weiterarbeiten


def test_ungesicherte_aenderungen_brauchen_weiter_fuenf_minuten(tmp_path):
    _hook(error="rate_limit", zeit=T0 - timedelta(seconds=30))
    _ruhig(tmp_path, 30)
    w = {"ungesichert": 2, "geaendert": (T0 - timedelta(minutes=1)).isoformat()}
    assert "eben noch geschrieben" in zh._ruhig("claude", CHAT, tmp_path / "chat.jsonl", w, T0)


def test_der_neue_chat_soll_den_alten_stand_nennen():
    text = postfach.TEXT_NEU_AUTOMATIK.format(thema="demo", vorgang="v-1", laufend="notiz.md")
    assert "Aus dem bisherigen Chat" in text and text.index("START v-1") < text.index("stehen geblieben")
