"""OrbitDesk #284: Codex-Lauf nachweisen, ohne Inhalte zu veröffentlichen."""
import json
import os
from datetime import datetime, timezone

import pytest

from orbitdesk import chat_inspektor as ci, codex_aktivitaet as ca

SID = "12345678-1234-4321-8123-123456789abc"
STEM = "rollout-2026-01-02T03-04-05-" + SID


def rollout(root, art="task_started"):
    p = root / "2026/01/02" / (STEM + ".jsonl")
    p.parent.mkdir(parents=True, exist_ok=True)
    zeile = json.dumps({"timestamp": datetime.now(timezone.utc).isoformat(),
                        "type": "event_msg", "payload": {"type": art, "text": "nicht-ausgeben"}})
    p.write_text(zeile + "\n", encoding="utf-8")
    return p


def stand(root, sid=SID, thema="orbitdesk"):
    return ci.agent_ausfuehrungs_status("Codex", sid, basis_ordner=root, thema=thema)


@pytest.mark.parametrize("sid", [SID, STEM])
@pytest.mark.parametrize("art,status", [("task_started", "rechnet"), ("task_complete", "bereit"),
                                        ("turn_aborted", "bereit"), ("token_count", "unbekannt")])
def test_rollout(tmp_path, sid, art, status):
    rollout(tmp_path, art)
    d = stand(tmp_path, sid)
    assert d["status"] == status
    assert d["aktiv"] is (status == "rechnet")
    assert "nicht-ausgeben" not in str(d) and str(tmp_path) not in str(d)


def test_veraltet_mehrdeutig_und_unvollstaendig(tmp_path):
    p = rollout(tmp_path)
    os.utime(p, (1, 1))
    assert stand(tmp_path)["status"] == "unbekannt"
    p.write_bytes(p.read_bytes().rstrip())
    assert stand(tmp_path)["status"] == "unbekannt"
    rollout(tmp_path)
    rollout(tmp_path / "zweite")
    assert stand(tmp_path)["status"] == "unbekannt"
    assert not stand(tmp_path, "rollout-falsch-" + SID)["aktiv"]


def test_sensibel_liest_keine_ereignisse(tmp_path, monkeypatch):
    rollout(tmp_path)
    monkeypatch.setattr(ca, "letzte_beobachtung", lambda *a: pytest.fail("sensibel"))
    assert not stand(tmp_path, thema="personal-ai-agent")["aktiv"]


def test_altformat(tmp_path):
    (tmp_path / (SID + ".json")).write_text("{}", encoding="utf-8")
    assert stand(tmp_path)["aktiv"]


def test_gebundener_rollout_bis_zum_board(tmp_path, monkeypatch):
    from orbitdesk import chat_discovery as cd, leitwarte_aktivitaet as la, paare

    p = rollout(tmp_path)
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"type": "response_item", "payload": {
            "type": "function_call", "name": "exec_command",
            "arguments": json.dumps({"cmd": "pytest nicht-ausgeben"})}}) + "\n")
    chat = cd.ChatVorschlag(thema="anderer-name", titel="privat", quelle="Codex", sitzung_id=STEM, zeit="")
    monkeypatch.setattr(ci, "aktive_chats_aller_harnesse", lambda limit: [chat])
    monkeypatch.setattr(ci.chat_zuordnung, "zuordnung_lesen", lambda: {})
    monkeypatch.setattr(paare, "lesen", lambda: [paare.Paar("orbitdesk", SID, "x.md")])
    monkeypatch.setattr(la, "hermes_aktivitaet", lambda: [])
    def lesen():
        return ci.wer_rechnet_gerade(codex_ordner=tmp_path)
    aktiv = la.aktivitaeten(lesen, lambda h, s: p if h == "Codex" and s == STEM else None)
    (eintrag,) = la.worktree_zuordnen(aktiv, set())
    assert (eintrag["thema"], eintrag["harness"], eintrag["art"]) == ("orbitdesk", "Codex", "testen")
    assert not any(w in str(eintrag) for w in (SID, "privat", "nicht-ausgeben", str(tmp_path)))
    rollout(tmp_path, "task_complete")
    assert lesen() == []


def test_altformat_trotz_ordnerfehler(tmp_path, monkeypatch):
    def gesperrt(*args):
        raise PermissionError
    monkeypatch.setattr(ci.ack, "rollout_dateien", gesperrt)
    assert not stand(tmp_path)["aktiv"]
    (tmp_path / (SID + ".json")).write_text("{}", encoding="utf-8")
    assert stand(tmp_path)["aktiv"]
