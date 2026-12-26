import json
from types import SimpleNamespace

from orbitdesk import chat_inspektor as ci, chat_discovery as cd
from orbitdesk import leitwarte_aktivitaet as la, leitwarte_bindung as lb


def test_codex_helfer_nur_ueber_eindeutigen_elternchat(tmp_path, monkeypatch):
    eltern = "00000000-0000-4000-8000-000000000001"
    kinder = []
    for z in ("2", "3", "4"):
        kennung = eltern[:-1] + z
        f = tmp_path / f"rollout-2026-01-03T08-00-00-{kennung}.jsonl"
        parent = eltern if z != "4" else eltern[:-1] + "9"
        meta = {"source": {"subagent": {"thread_spawn": {"parent_thread_id": parent, "agent_path": "privat"}}}}
        f.write_text(json.dumps({"type": "session_meta", "payload": meta}) + "\n", encoding="utf-8")
        kinder.append(cd.ChatVorschlag("orbitdesk", "orbitdesk", "Codex", f.stem, ""))
    monkeypatch.setattr(ci, "aktive_chats_aller_harnesse", lambda **kw: kinder)
    monkeypatch.setattr(ci.paare, "lesen", lambda: [SimpleNamespace(thema="orbitdesk", codex_thread=eltern)])
    monkeypatch.setattr(ci.chat_zuordnung, "zuordnung_lesen", lambda: {})
    monkeypatch.setattr(ci, "agent_ausfuehrungs_status", lambda *a, **k: {"aktiv": True})
    monkeypatch.setattr(ci, "ist_sensibles_thema", lambda thema: False)
    monkeypatch.setattr(la, "hermes_aktivitaet", lambda: [])
    aktiv = la.aktivitaeten(lambda: ci.wer_rechnet_gerade(codex_ordner=tmp_path), lambda *_: None)
    assert len(aktiv) == 2 and all(a.get("worker") for a in aktiv)
    assert "00000000-" not in json.dumps(aktiv) and "privat" not in json.dumps(aktiv)
    b = dict(worktrees=[dict(name="wt-orbitdesk", projekt="orbitdesk", branch="fix/orbitdesk-sache-42")],
             issues=[dict(nummer=42, labels=["projekt:orbitdesk"])], aktivitaet=aktiv)
    assert lb.belegungen(b)["orbitdesk"]["status"] == "unbekannt"
    aktiv.append(dict(thema="orbitdesk", harness="Claude", worktree="wt-orbitdesk"))
    platz = lb.belegungen(b)["orbitdesk"]
    assert platz["harness"] == "Claude" and platz["status"] == "aktiv"
    assert len(platz["worker"]) == 2
    assert all(w["harness"] == "Codex" for w in platz["worker"])
    aktiv[0]["worktree"] = "wt-fremd"
    assert len(lb.belegungen(b)["orbitdesk"]["worker"]) == 1


def test_veralteter_stand_reserviert_ohne_live_farbe():
    b = dict(worktrees=[dict(name="wt-x", projekt="x", branch="fix/x-teil-7")],
             aktivitaet=[dict(worktree="wt-x", thema="x", harness="Codex", zeit="2026-01-01T10:00:00Z")],
             stand_alter_s=61)
    platz = lb.belegungen(b)["x"]
    assert platz["status"] == "veraltet" and not platz["harness"]
    assert platz["zeit"] == b["aktivitaet"][0]["zeit"]
