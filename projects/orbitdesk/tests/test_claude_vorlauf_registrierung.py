"""Tests für die lokale Claude-SessionStart-Registrierung; ausschließlich synthetische Daten."""
from __future__ import annotations

import json
import pytest

from orbitdesk import (auftraege, chat_zuordnung, claude_hook, claude_vorlauf,
                             claude_vorlauf_registrierung, paare)

SESSION = "11111111-1111-4111-8111-111111111111"
THEMA = "engineering"


@pytest.fixture
def start(umgebung):
    """Legt nur eine künstliche, bestätigte Sitzung und ein synthetisches Wake-Signal an."""
    chat_zuordnung.bestaetigen("claude", SESSION, THEMA)
    paare.setzen(THEMA, "00000000-0000-4000-8000-0000000000a1", paare.laufend_bilden(THEMA), aktiv=True)
    signalpfad = auftraege.ordner(SESSION) / "wake.json"
    payload = {"hook_event_name": "SessionStart", "session_id": SESSION,
               "cwd": str(umgebung.repo.resolve()), "source": "resume"}
    return umgebung, signalpfad, payload


def _json(payload: dict) -> bytes:
    return json.dumps(payload).encode("utf-8")


def test_sessionstart_registriert_sentinel_watchpfad_und_sicheren_arbeitskontext(start):
    _, signalpfad, payload = start

    ausgabe = claude_vorlauf_registrierung.registrieren(_json(payload))

    assert ausgabe["hookSpecificOutput"]["hookEventName"] == "SessionStart"
    assert ausgabe["hookSpecificOutput"]["watchPaths"] == [str(signalpfad.resolve())]
    context = ausgabe["hookSpecificOutput"]["additionalContext"]
    assert "Arbeitsgrenze" in context
    assert "Fortsetzungspunkt" in context
    assert THEMA in context and paare.laufend_bilden(THEMA) in context
    assert "Übergabebereit: ja · <UTC-Zeit> · <HEAD-Kurzform>" in context
    assert "Prüfe vor dem Schreiben Besitz und aktuellen HEAD" in context
    assert SESSION not in context and str(signalpfad) not in context
    sentinel = {"version": 1, "sitzung": SESSION, "registered": True}
    assert signalpfad.read_bytes() == json.dumps(sentinel, separators=(",", ":")).encode("utf-8")
    register = signalpfad.parent / "registrierung.json"
    erwartete_marke = {
        "sitzung": SESSION, "repo": str(start[0].repo.resolve()), "thema": THEMA,
        "signal_path": str(signalpfad.resolve()),
    }
    assert register.read_bytes() == json.dumps(erwartete_marke, separators=(",", ":")).encode("utf-8")


def test_claude_hook_sessionstart_gibt_nur_gepruefte_registrierung_aus(start, capsys):
    _, signalpfad, payload = start

    assert claude_hook.main(_json(payload)) == 0

    ausgabe = json.loads(capsys.readouterr().out)
    assert ausgabe["hookSpecificOutput"]["watchPaths"] == [str(signalpfad.resolve())]


def test_ordnerwechsel_meldet_denselben_vorlauf_pfad_neu_an(start, capsys):
    _, signalpfad, payload = start
    assert claude_hook.main(_json(payload)) == 0
    capsys.readouterr()

    assert claude_hook.main(_json({**payload, "hook_event_name": "CwdChanged"})) == 0

    ausgabe = json.loads(capsys.readouterr().out)
    assert ausgabe == {"hookSpecificOutput": {"hookEventName": "CwdChanged", "watchPaths": [str(signalpfad.resolve())]}}


def test_bestehendes_signal_bleibt_unveraendert(start):
    _, signalpfad, payload = start
    signalpfad.parent.mkdir(parents=True, exist_ok=True)
    signalpfad.write_text('{"synthetic":"existing"}', encoding="utf-8")

    ausgabe = claude_vorlauf_registrierung.registrieren(_json(payload))

    assert ausgabe["hookSpecificOutput"]["watchPaths"] == [str(signalpfad.resolve())]
    assert signalpfad.read_text(encoding="utf-8") == '{"synthetic":"existing"}'


@pytest.mark.parametrize("aenderung", [
    {"session_id": "22222222-2222-4222-8222-222222222222"},
    {"cwd": "C:/fremdes-repo"},
    {"hook_event_name": "UserPromptSubmit"},
])
def test_falsche_sitzung_repo_oder_hookereignis_wird_nicht_registriert(start, aenderung):
    _, _, payload = start
    payload.update(aenderung)

    assert claude_vorlauf_registrierung.registrieren(_json(payload)) is None


def test_ohne_bestaetigte_sessionzuordnung_keine_registrierung(start):
    _, _, payload = start
    chat_zuordnung.aufheben("claude", SESSION)

    assert claude_vorlauf_registrierung.registrieren(_json(payload)) is None


def test_inaktives_paar_oder_falscher_besitzer_keine_registrierung(start):
    umgebung, _, payload = start
    paare.setzen(THEMA, "00000000-0000-4000-8000-0000000000a1", paare.laufend_bilden(THEMA), aktiv=False)
    assert claude_vorlauf_registrierung.registrieren(_json(payload)) is None

    paare.setzen(THEMA, "00000000-0000-4000-8000-0000000000a1", paare.laufend_bilden(THEMA), aktiv=True)
    umgebung.marke_setzen("Master: codex")
    assert claude_vorlauf_registrierung.registrieren(_json(payload)) is None


def test_unpassender_registrierungsmarker_und_symlink_sind_fail_closed(start, tmp_path):
    _, signalpfad, payload = start
    signalpfad.parent.mkdir(parents=True, exist_ok=True)
    marker = signalpfad.parent / "registrierung.json"
    marker.write_text(json.dumps({"sitzung": SESSION, "repo": "C:/anderes-repo", "thema": THEMA,
                                  "signal_path": str(signalpfad.resolve())}),
                      encoding="utf-8")
    assert claude_vorlauf_registrierung.registrieren(_json(payload)) is None
    assert not signalpfad.exists()

    marker.unlink()
    outside = tmp_path / "outside"
    outside.write_bytes(b"")
    signalpfad.symlink_to(outside)
    assert claude_vorlauf_registrierung.registrieren(_json(payload)) is None


def test_filechanged_nach_claim_gibt_nur_stderr_aus_und_quittiert_nach_flush(start, monkeypatch, capsys):
    _, signalpfad, payload = start
    claude_vorlauf_registrierung.registrieren(_json(payload))
    event = {"hook_event_name": "FileChanged", "session_id": SESSION, "file_path": str(signalpfad.resolve())}
    order: list[str] = []

    class Stderr:
        inhalt = ""

        def write(self, text):
            order.append("write")
            self.inhalt += text

        def flush(self):
            order.append("flush")

    stderr = Stderr()
    monkeypatch.setattr(claude_hook.sys, "stderr", stderr)

    def claim(eingabe):
        assert json.loads(eingabe) == event
        order.append("claim")
        return "prep-0123456789abcdef01234567"

    def receipt(sitzung, auftrag_id):
        order.append("receipt")
        assert (sitzung, auftrag_id) == (SESSION, "prep-0123456789abcdef01234567")
        return True

    monkeypatch.setattr(claude_vorlauf, "weckanspruch", claim)
    monkeypatch.setattr(claude_vorlauf, "quittieren", receipt)
    assert claude_hook.main(_json(event)) == 2

    output = capsys.readouterr()
    assert output.out == ""
    assert output.err == ""
    assert order == ["claim", "write", "flush", "receipt"]
    assert stderr.inhalt == claude_hook.FILE_CHANGED_HINWEIS
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize("claim_id", [None, ""])
def test_filechanged_ohne_claim_bleibt_stumm_mit_exit_0(start, monkeypatch, capsys, claim_id):
    _, signalpfad, _ = start
    event = {"hook_event_name": "FileChanged", "session_id": SESSION, "file_path": str(signalpfad.resolve())}
    monkeypatch.setattr(claude_vorlauf, "weckanspruch", lambda _eingabe: claim_id)
    monkeypatch.setattr(claude_vorlauf, "quittieren", lambda *_args: pytest.fail("ohne Claim keine Quittung"))

    assert claude_hook.main(_json(event)) == 0

    output = capsys.readouterr()
    assert output.out == output.err == ""
