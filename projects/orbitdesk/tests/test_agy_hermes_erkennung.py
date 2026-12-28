"""#473: Antigravity- und Hermes-Chats automatisch erkennen (ohne Inhalte/Titel bei Hermes & Sensiblem)."""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path

import pytest

from orbitdesk import (
    anzeige,
    chat_erkennung as ce,
    chat_inspektor,
    leitwarte_aktivitaet as la,
    leitwarte_bindung as lb,
    leitwarte_technik as lt,
)

SID_AGY = "11111111-1111-4111-8111-111111111111"
SID_AGY_PA = "22222222-2222-4222-8222-222222222222"
SID_AGY_PRIV = "33333333-3333-4333-8333-333333333333"
SID_HERMES = "local-hermes-test-0001"
SID_CODEX = "44444444-4444-4444-8444-444444444444"
GEHEIM = "GEHEIMER-INHALT-DARF-NICHT-RAUS"


def _zeit(vor_s: int = 0) -> str:
    return datetime.fromtimestamp(time.time() - vor_s, timezone.utc).isoformat()


def _agy_datei(basis: Path, sid: str, *zeilen: dict) -> Path:
    datei = basis / sid / ".system_generated" / "logs" / "transcript.jsonl"
    datei.parent.mkdir(parents=True, exist_ok=True)
    datei.write_text("".join(json.dumps(z) + "\n" for z in zeilen), encoding="utf-8")
    return datei


def test_antigravity_schreibort_und_taetigkeit(tmp_path, monkeypatch):
    ce._gelesen.clear()
    monkeypatch.setattr(chat_inspektor, "ist_sensibles_thema", lambda t: False)
    monkeypatch.setattr(chat_inspektor, "agent_ausfuehrungs_status",
                        lambda h, sid, thema=None: {"aktiv": True, "status": "rechnet", "zeit": _zeit(5)})

    eintrag = {
        "type": "PLANNER_RESPONSE",
        "created_at": _zeit(10),
        "thinking": GEHEIM,
        "tool_calls": [{"name": "edit_file", "args": {"Path": f"/work/wt-orbitdesk/src/{GEHEIM}.py"}}],
    }
    datei = _agy_datei(tmp_path / "agy", SID_AGY, eintrag)
    assert ce.schreibort(eintrag) == "wt-orbitdesk"
    assert la.letzte_taetigkeit(datei) == {"art": "schreiben", "text": "schreibt Code"}

    funde = ce.schreibende(tmp_path / "claude", tmp_path / "codex", time.time(), gebunden=[], agy=tmp_path / "agy")
    assert len(funde) == 1
    assert (funde[0]["harness"], funde[0]["worktree"], funde[0]["aktiv"], funde[0]["art"]) == (
        "Antigravity", "wt-orbitdesk", True, "schreiben",
    )
    assert GEHEIM not in json.dumps(funde)


def test_antigravity_personal_ai_agent_nur_technik_ohne_transkript(tmp_path, monkeypatch):
    """#473: Aktiver Antigravity-Chat für personal-ai-agent erscheint am Shuttle, ohne sein Transkript zu öffnen."""
    ce._gelesen.clear()
    monkeypatch.setattr(anzeige, "sensible_themen_lesen", lambda *_: ("personal-ai-agent", "privat"))
    monkeypatch.setattr(chat_inspektor, "ist_sensibles_thema", lambda t: lb.projekt(t) in ("personal-ai-agent", "privat"))
    jetzt_iso = _zeit(5)
    monkeypatch.setattr(chat_inspektor, "agent_ausfuehrungs_status",
                        lambda h, sid, thema=None: {"aktiv": True, "status": "rechnet", "zeit": jetzt_iso})

    # Transkript mit GEHEIM darf bei sensiblem personal-ai-agent NIE gelesen werden!
    _agy_datei(tmp_path / "agy", SID_AGY_PA, {
        "type": "PLANNER_RESPONSE", "created_at": jetzt_iso,
        "tool_calls": [{"name": "edit_file", "args": {"Path": f"/x/wt-anderes/{GEHEIM}.py"}}],
    })
    _agy_datei(tmp_path / "agy", SID_AGY_PRIV, {
        "type": "PLANNER_RESPONSE", "created_at": jetzt_iso,
        "tool_calls": [{"name": "edit_file", "args": {"Path": f"/x/wt-privat/{GEHEIM}.py"}}],
    })

    gebunden = [("personal-ai-agent", "agy", SID_AGY_PA), ("privat", "agy", SID_AGY_PRIV)]
    technik: list = []
    liste = ce.schreibende(tmp_path / "claude", tmp_path / "codex", time.time(),
                           gebunden=gebunden, technik=technik, agy=tmp_path / "agy")
    assert liste == []
    assert len(technik) == 1
    assert technik[0]["harness"] == "Antigravity" and technik[0]["aktiv"] is True
    assert GEHEIM not in json.dumps(technik) and SID_AGY_PA not in json.dumps(technik)

    # Und leitwarte_technik.belegungen ordnet es wt-personal-ai sauber als Antigravity zu — auch wenn ein alter
    # ruhender Codex-Chat exakt in wt-personal-ai stand!
    ruhender_codex = {"harness": "Codex", "worktree": "wt-personal-ai", "aktiv": False,
                      "geschrieben": _zeit(7200), "zeit": _zeit(7200), "art": "arbeitet"}
    board_technik = {
        "worktrees": [{"name": "wt-personal-ai", "branch": "feat/personal-ai-agent-tabs-270", "projekt": "personal-ai"}],
        "prs": [],
    }
    plaetze = lt.belegungen(board_technik, [{"nummer": 270, "labels": ["projekt:personal-ai-agent"]}],
                            [ruhender_codex, *technik])
    platz = plaetze["personal-ai-agent"]
    assert (platz["status"], platz["harness"], platz["art"]) == ("aktiv", "Antigravity", "arbeitet")


def test_hermes_nur_zustand_und_zuordnung_nie_inhalte(tmp_path, monkeypatch):
    """#473: Hermes liefert ausschließlich Zustand und Zuordnung für gebundene Chats, niemals Titel oder Inhalte."""
    ce._gelesen.clear()
    monkeypatch.setattr(chat_inspektor, "ist_sensibles_thema", lambda t: t == "privat")
    jetzt_iso = _zeit(5)

    def status_fn(h, sid, thema=None):
        return {"aktiv": sid == SID_HERMES, "status": "rechnet" if sid == SID_HERMES else "bereit",
                "zeit": jetzt_iso, "detail": GEHEIM}

    monkeypatch.setattr(chat_inspektor, "agent_ausfuehrungs_status", status_fn)
    gebunden = [
        ("orbitdesk", "hermes", SID_HERMES),
        ("privat", "hermes", "local-hermes-privat"),
        ("typefree", "hermes", "local-hermes-ruht"),
    ]
    funde = ce.schreibende(tmp_path / "claude", tmp_path / "codex", time.time(),
                           gebunden=gebunden, hermes_status=True)
    assert [(f["harness"], f["thema"], f["worktree"], f["aktiv"]) for f in funde] == [
        ("Hermes", "orbitdesk", "wt-orbitdesk", True)
    ]
    assert GEHEIM not in json.dumps(funde)


def test_eindeutiger_neuer_codex_chat_ohne_konkurrenz(monkeypatch):
    monkeypatch.setattr(chat_inspektor, "ist_sensibles_thema", lambda t: t == "privat")
    einzeln = [{"harness": "Codex", "worktree": "wt-orbitdesk", "thema": "", "aktiv": True, "sitzung": SID_CODEX}]
    assert ce.eindeutiger_codex_chat(einzeln, "wt-orbitdesk") == einzeln[0]
    assert ce.eindeutiger_codex_chat([dict(einzeln[0], thema="orbitdesk")], "wt-orbitdesk") is None
    assert ce.eindeutiger_codex_chat([einzeln[0], dict(einzeln[0], harness="Claude")], "wt-orbitdesk") is None
    assert ce.eindeutiger_codex_chat([dict(einzeln[0], worktree="wt-privat")], "wt-privat") is None
