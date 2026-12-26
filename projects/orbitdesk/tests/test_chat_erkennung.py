"""#444: Welcher Chat schreibt in welchem Arbeitsordner? Erfundene Protokolle, keine echten Chats."""
from __future__ import annotations

import json
import os
import threading
import time
from datetime import datetime, timezone

import pytest

from orbitdesk import chat_erkennung as ce, chat_inspektor, leitwarte_daten as ld

A, B, C = (f"{n}{n}{n}{n}{n}{n}{n}{n}-1111-4111-8111-111111111111" for n in "abc")
JETZT = time.time()


def _zeit(vor_s=0):
    return datetime.fromtimestamp(JETZT - vor_s, timezone.utc).isoformat().replace("+00:00", "Z")


def _claude(name, vor_s=0, **ein):
    return {"type": "assistant", "timestamp": _zeit(vor_s), "message": {"content": [{"type": "tool_use", "name": name, "input": ein}]}}


def _codex(name, eingabe, vor_s=0):
    return {"type": "response_item", "timestamp": _zeit(vor_s), "payload": {"type": "function_call", "name": name, "arguments": eingabe}}


@pytest.fixture
def lesen(tmp_path, monkeypatch):
    ce._gelesen.clear()
    monkeypatch.setattr(chat_inspektor, "ist_sensibles_thema", lambda t: t == "privat")
    monkeypatch.setattr(chat_inspektor, "agent_ausfuehrungs_status", lambda h, sid, thema=None: {"aktiv": sid != C})

    def ablegen(harness, sid, *eintraege, anhang=False):
        ordner = tmp_path / harness / ("projekt" if harness == "claude" else "2026/12/24")
        ordner.mkdir(parents=True, exist_ok=True)
        datei = ordner / (f"{sid}.jsonl" if harness == "claude" else f"rollout-2026-12-24T01-02-03-{sid}.jsonl")
        with datei.open("a" if anhang else "w", encoding="utf-8") as f:
            f.write("".join(json.dumps(e) + "\n" for e in eintraege))

    def alle(gebunden=()):
        return ce.schreibende(tmp_path / "claude", tmp_path / "codex", JETZT, list(gebunden))
    alle.ablegen = ablegen
    return alle


def test_nur_schreiben_zaehlt(lesen):
    lesen.ablegen("claude", A, _claude("Edit", 60, file_path="C:\\x\\wt-alpha\\src\\a.py"),
                  _claude("Read", 30, file_path="C:/x/wt-beta/b.py"), _claude("Bash", 20, command="cd ~/x/wt-beta && git status"))
    (e,) = lesen()
    assert (e["harness"], e["worktree"], e["aktiv"], e["thema"]) == ("Claude", "wt-alpha", True, "")
    assert ce.schreibort(_claude("Bash", command="cd ~/x/wt-alpha && git add a.py && git commit -m x")) == "wt-alpha"
    assert ce.schreibort(_claude("Bash", command="cp ~/x/wt-alpha/a ~/x/wt-beta/a; git add a")) == "", "zwei Ordner: offen"
    assert ce.schreibort({"type": "user", "message": {"content": "schreib in x/wt-alpha/a.py"}}) == ""


def test_neue_zeilen_werden_nachgelesen(lesen):
    lesen.ablegen("claude", A, _claude("Write", 60, file_path="/x/wt-alpha/a"))
    assert lesen()[0]["worktree"] == "wt-alpha"
    lesen.ablegen("claude", A, _claude("Write", 5, file_path="/x/wt-beta/a"), anhang=True)
    assert lesen()[0]["worktree"] == "wt-beta"
    lesen.ablegen("claude", A, {"type": "assistant", "message": {"content": [{"type": "text", "text": "fertig"}]}}, anhang=True)
    assert lesen()[0]["worktree"] == "wt-beta", "ohne neues Schreiben bleibt der letzte Ort"


def test_codex_arbeitsordner_helfer_und_sensibles(lesen):
    kopf = {"type": "session_meta", "payload": {"cwd": "C:\\x\\wt-alpha", "source": "cli"}}
    lesen.ablegen("codex", A, kopf, _codex("exec_command", json.dumps({"cmd": "ls"}), 9), _codex("apply_patch", "*** Update File: src/a.py", 8))
    lesen.ablegen("codex", B, {"type": "session_meta", "payload": {"cwd": "/x/wt-beta", "source": {"subagent": {}}}}, _codex("apply_patch", "x"))
    lesen.ablegen("claude", C, _claude("Write", file_path="/x/wt-gamma/a"))
    assert [(e["harness"], e["worktree"]) for e in lesen()] == [("Claude", "wt-gamma"), ("Codex", "wt-alpha")]
    assert [e["worktree"] for e in lesen([("privat", "claude", C)])] == ["wt-alpha"]


def test_arbeitender_chat_vor_dem_der_zuletzt_schrieb(lesen):
    lesen.ablegen("claude", C, _claude("Write", 5, file_path="/x/wt-alpha/a"))         # ruht
    lesen.ablegen("claude", A, _claude("Write", 900, file_path="/x/wt-alpha/a"))
    assert ce.fuer_ordner(lesen(), "wt-alpha")["sitzung"] == A
    lesen.ablegen("claude", B, _claude("Write", 50, file_path="/x/wt-alpha/a"))
    assert ce.fuer_ordner(lesen(), "wt-alpha") is None, "zwei arbeitende: keine Aussage"
    ce._gelesen.clear()
    lesen.ablegen("claude", A, _claude("Write", 7200, file_path="/x/wt-alpha/a"))
    assert ce.fuer_ordner(lesen(), "wt-alpha")["sitzung"] == B, "wer hier 2 Stunden nicht schrieb, arbeitet woanders"
    assert ce.fuer_ordner(lesen(), "") is None


def _platz(monkeypatch, erkannt, messung=()):
    from orbitdesk import issue_thema, leitwarte_bindung
    from orbitdesk.leitwarte_live import Signale
    monkeypatch.setattr(issue_thema, "laden", lambda: {})
    monkeypatch.setattr(chat_inspektor, "ist_sensibles_thema", lambda t: t == "privat")
    board = dict(stand_alter_s=1, aktivitaet=[], fehler=[], prs=[], issues=[dict(nummer=31, labels=["projekt:alpha"], titel="x")],
                 worktrees=[dict(name="wt-alpha", projekt="alpha", branch="fix/alpha-test-31")])
    board["belegungen"] = leitwarte_bindung.belegungen(board)
    stand = Signale(lambda: board, lambda p: list(messung), erkannt=lambda: erkannt).board()
    return stand["belegungen"]["alpha"], json.dumps(stand)


def _erkannt(**felder):
    return {"harness": "Claude", "worktree": "wt-alpha", "thema": "", "sitzung": A, "aktiv": True, "geschrieben": _zeit(60), "zeit": _zeit(1),
            "art": "schreiben", **felder}


def test_unverbundener_chat_erscheint_am_shuttle_nur_als_anzeige(monkeypatch):
    platz, text = _platz(monkeypatch, [_erkannt()])
    assert (platz["status"], platz["harness"], platz["art"], platz["nur_anzeige"]) == ("aktiv", "Claude", "schreiben", True)
    assert platz["erkannt"] == {"id": ce.kennung("Claude", A), "harness": "Claude"} and A not in text and "_schrieb" not in text


def test_ruhender_chat_ist_der_letzte_und_eigener_braucht_kein_angebot(monkeypatch):
    platz, _ = _platz(monkeypatch, [_erkannt(aktiv=False, thema="alpha")])
    assert platz["status"] == "unbekannt" and platz["zuletzt"]["harness"] == "Claude" and "erkannt" not in platz
    platz, _ = _platz(monkeypatch, [_erkannt(thema="beta")])
    assert platz["quelle"] == "beta" and platz["erkannt"]["quelle"] == "beta"


def test_verbundener_arbeitender_chat_behaelt_vorrang(monkeypatch):
    signal = dict(thema="alpha", harness="Codex", art="testen", zeit=_zeit(2), cwd="/x/wt-alpha")
    platz, _ = _platz(monkeypatch, [_erkannt()], [signal])
    assert platz["harness"] == "Codex" and not platz["nur_anzeige"]


def test_github_wird_im_hintergrund_nachgeladen(tmp_path, monkeypatch):
    weiter, rufe = threading.Event(), []

    def langsam(befehl, repo):
        rufe.append(1)
        if len(rufe) > 1:
            assert weiter.wait(10)
        return json.dumps([{"number": len(rufe)}])
    monkeypatch.setattr(ld, "_ausfuehren", langsam)
    monkeypatch.setattr(ld, "_cache", {})
    uhr = [0.0]
    frage = lambda: ld._gh_json("pr", "number", tmp_path, langsam, lambda: uhr[0])[0]["number"]
    assert frage() == 1
    uhr[0] = 90
    assert frage() == 1 and frage() == 1, "der letzte Stand kommt sofort"
    weiter.set()
    for _ in range(100):
        if not ld._laedt:
            break
        time.sleep(0.05)
    assert frage() == 2 and len(rufe) == 2


def test_alter_ungesicherter_arbeit(tmp_path):
    (tmp_path / "a.txt").write_text("x")
    os.utime(tmp_path / "a.txt", (1_700_000_000, 1_700_000_000))
    assert ld._zuletzt_geaendert(tmp_path, b" M a.txt\0 D weg.txt\0").startswith("2023-11-14")
    assert ld._zuletzt_geaendert(tmp_path, b" D weg.txt\0") == ""
