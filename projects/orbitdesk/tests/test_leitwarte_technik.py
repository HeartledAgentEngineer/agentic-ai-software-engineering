"""#529: Vom Personal AI Agent zeigt OrbitDesk nur den technischen Stand. Erfundene Daten, keine echten Chats."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from orbitdesk import (anzeige, chat_erkennung as ce, chat_inspektor, issue_thema, leitwarte_bindung as lb, leitwarte_daten as ld,
                       leitwarte_technik as lt, leitwarte_ui, mcp_server)

GEHEIM = "GEHEIMER-TEXT"
REPO = Path("/repo")
BAEUME = """worktree /x/wt-orbitdesk
HEAD a
branch refs/heads/fix/orbitdesk-eins-11

worktree /x/wt-personal-ai-agent
HEAD b
branch refs/heads/feat/personal-ai-agent-kanban-22

worktree /x/wt-privat
HEAD c
branch refs/heads/fix/privat-drei-33
"""


def _pr(nr, zweig, **mehr):
    return {"number": nr, "title": f"PR {nr}", "headRefName": zweig, "author": {"login": GEHEIM}, "body": GEHEIM, **mehr}


OFFEN = [_pr(1, "fix/orbitdesk-eins-11"), _pr(2, "feat/personal-ai-agent-kanban-22"), _pr(3, "fix/privat-drei-33")]
FERTIG = [_pr(4, "fix/orbitdesk-alt-9", mergedAt="2026-12-25T10:00:00Z"), _pr(5, "fix/personal-ai-alt-8", mergedAt="2026-12-26T10:00:00Z"),
          _pr(6, "fix/privat-alt-7", mergedAt="2026-12-24T10:00:00Z")]
ISSUES = [{"number": 22, "title": "Kanban", "labels": [{"name": "projekt:personal-ai-agent"}]},
          {"number": 23, "title": "Weiter", "labels": [{"name": "projekt:personal-ai-agent"}]}]


@pytest.fixture(autouse=True)
def _umgebung(monkeypatch):
    ld._cache.clear()
    monkeypatch.setattr(anzeige, "sensible_themen_lesen", lambda *_: ("personal-ai-agent", "privat"))
    monkeypatch.setattr(issue_thema, "laden", lambda: {})
    yield
    ld._cache.clear()


def _lauf(befehl, _cwd):
    if befehl[:2] == ["git", "worktree"]:
        return BAEUME
    if befehl[:2] == ["gh", "pr"]:
        return json.dumps(FERTIG if "merged" in befehl else OFFEN)
    if befehl[:2] == ["gh", "issue"]:
        return json.dumps(ISSUES)
    return ""


def _board():
    return ld.board_daten(REPO, themen_fn=lambda: [{"thema": "personal-ai-agent"}], runner=_lauf, wechsel_fn=lambda: [], gelandet=True)


CHAT = {"harness": "Claude", "worktree": "wt-personal-ai-agent", "aktiv": True, "geschrieben": "2026-12-26T01:00:00+00:00",
        "zeit": "2026-12-26T01:01:00+00:00", "art": "werkzeug", "text": GEHEIM, "titel": GEHEIM, "sitzung": GEHEIM, "thema": GEHEIM}


def test_auszug_getrennt_und_uebrige_listen_unveraendert():
    b = _board()
    ohne = {k: v for k, v in b.items() if k != "technik"}
    for liste in ("worktrees", "prs", "gelandet", "landereihe"):
        assert not [e for e in ohne[liste] if "personal" in json.dumps(e)], liste
    assert set(ohne["belegungen"]) == {"orbitdesk"}
    t = b["technik"]
    assert [w["name"] for w in t["worktrees"]] == ["wt-personal-ai-agent"]
    assert [p["nummer"] for p in t["prs"]] == [2] and [p["nummer"] for p in t["gelandet"]] == [5]
    platz = t["belegungen"]["personal-ai-agent"]
    assert (platz["issue"], platz["pr"], platz["status"]) == (22, 2, "unbekannt")
    alles = json.dumps(b)
    assert "privat" not in alles and GEHEIM not in json.dumps(t) and "/x/" not in alles, "andere gesperrte Themen und Pfade bleiben draußen"


def test_nur_freigegebene_felder_und_ein_projekt():
    assert lt.NUR_TECHNIK == {"personal-ai-agent"}, "ein weiteres Projekt braucht Robins Entscheidung"
    assert not {"pfad", "autor", "oid"} & {*lt.BAUM, *lt.PR, *lt.GELANDET}
    assert lt.auszug({"name": "a", "commits": ["fix: x"], "neu": GEHEIM}, lt.BAUM) == {"name": "a", "commits": ["fix: x"]}
    fremd = [{"projekt": "personal-ai", "name": "wt-privat"}, {"projekt": "personal-ai", "name": "WT-Privat"},
             {"projekt": "personal-ai", "name": "wt-andere"}]
    assert lt.eigene(fremd, ld._sensibel) == fremd[2:], "Groß- und Kleinschreibung umgeht die Sperre nicht"
    assert ld._filtern([{"projekt": "orbitdesk", "name": "WT-Privat"}, {"projekt": "orbitdesk", "name": "wt-orbitdesk"}])[1] == 1
    assert "personal-ai-agent" in anzeige.SENSIBLE_STANDARD_THEMEN and chat_inspektor.ist_sensibles_thema("personal-ai-agent")


def test_vom_chat_nur_programm_zeit_und_art():
    t = _board()["technik"]
    platz = lt.belegungen(t, [], [CHAT])["personal-ai-agent"]
    assert (platz["status"], platz["harness"], platz["art"], platz["text"]) == ("aktiv", "Claude", "werkzeug", "nutzt ein Werkzeug")
    assert GEHEIM not in json.dumps(platz)
    ruht = lt.belegungen(t, [], [dict(CHAT, aktiv=False)])["personal-ai-agent"]
    assert ruht["status"] == "unbekannt" and ruht["zuletzt"] == {"harness": "Claude", "zeit": CHAT["geschrieben"], "ruht": True}
    assert lt.belegungen(t, [], [dict(CHAT, art=GEHEIM)])["personal-ai-agent"]["art"] == "arbeitet"
    assert lt.belegungen(t, [], [dict(CHAT, harness=GEHEIM)])["personal-ai-agent"]["harness"] == ""
    assert lt.belegungen(t, [], [CHAT], veraltet=True)["personal-ai-agent"]["status"] == "veraltet"


def test_erkennung_gibt_gesperrten_chat_nur_als_auszug(tmp_path, monkeypatch):
    ce._gelesen.clear()
    monkeypatch.setattr(chat_inspektor, "agent_ausfuehrungs_status", lambda *a, **k: {"aktiv": True})
    from datetime import datetime, timezone
    jetzt = datetime.now(timezone.utc)
    ids = {n: f"{n * 8}-1111-4111-8111-111111111111" for n in "abc"}
    (tmp_path / "claude" / "p").mkdir(parents=True)
    for n, ort in (("a", "wt-personal-ai-agent"), ("b", "wt-privat"), ("c", "wt-privat")):      # c: freigegebener Chat, fremder Ordner
        zeile = {"type": "assistant", "timestamp": jetzt.isoformat(), "message": {"content": [
            {"type": "text", "text": GEHEIM}, {"type": "tool_use", "name": "Edit", "input": {"file_path": f"/x/{ort}/{GEHEIM}.py"}}]}}
        (tmp_path / "claude" / "p" / f"{ids[n]}.jsonl").write_text(json.dumps(zeile) + "\n", encoding="utf-8")
    gebunden = [("personal-ai-agent", "claude", ids["a"]), ("privat", "claude", ids["b"]), ("personal-ai-agent", "claude", ids["c"])]
    technik: list = []
    assert ce.schreibende(tmp_path / "claude", tmp_path / "codex", jetzt.timestamp(), gebunden, technik) == []
    assert [e["worktree"] for e in technik] == ["wt-personal-ai-agent"] and technik[0]["art"] == "schreiben"
    assert set(technik[0]) <= {"harness", "worktree", "aktiv", "geschrieben", "zeit", "art", "wartet_seit"}
    assert GEHEIM not in json.dumps(technik) and ids["a"] not in json.dumps(technik)
    assert ce.schreibende(tmp_path / "claude", tmp_path / "codex", jetzt.timestamp(), gebunden) == [], "ohne Auszug wie bisher"


def test_live_stand_fuehrt_auszug_getrennt():
    from orbitdesk.leitwarte_live import Signale
    gefragt = []
    quelle = Signale(_board, lambda projekte: gefragt.append(projekte) or [], technik=lambda: [CHAT])
    voll, kurz = quelle.board(), quelle.kurz()
    for stand in (voll, kurz):
        assert "personal-ai-agent" not in stand["belegungen"]
        assert stand["technik"]["belegungen"]["personal-ai-agent"]["text"] == "nutzt ein Werkzeug"
        assert GEHEIM not in json.dumps(stand["technik"])
    assert not any("personal-ai-agent" in p for p in gefragt), "gebundene Chats des Projekts werden nicht abgefragt"
    kaputt = Signale(_board, lambda projekte: [], technik=lambda: 1 / 0)
    assert kaputt.board()["technik"]["belegungen"]["personal-ai-agent"]["status"] == "unbekannt"


def test_start_bleibt_gesperrt_mit_wahrem_grund():
    b = _board()
    karten = lt.karten_sperren(lb.issue_stand(b), b["technik"])["karten"]
    assert {(k["startklar"], k["grund"]) for k in karten.values()} == {(False, lt.IN_ARBEIT)}
    frei = lt.karten_sperren(lb.issue_stand(b), {})["karten"]
    assert {(k["startklar"], k["grund"]) for k in frei.values()} == {(False, lt.KEIN_START)}


def test_commits_nur_fuer_dieses_projekt(monkeypatch):
    commit = {"kurz": "abc", "zeit": "2026-12-26T01:00:00+01:00", "betreff": "fix: Kanban", "dateien": ["a/b.py"]}
    gelesen = []
    monkeypatch.setattr(ld, "_commits", lambda pfad, *_: gelesen.append(pfad.name) or [dict(commit)])
    assert ld.commits_der_aufgabe(REPO, "wt-personal-ai-agent", _lauf)["commits"][0]["betreff"] == "fix: Kanban"
    gesperrt = ld.commits_der_aufgabe(REPO, "wt-privat", _lauf)
    assert gesperrt["commits"] == [] and gesperrt["grund"] and gelesen == ["wt-personal-ai-agent"]


def test_mitlesen_und_landung_bleiben_zu():
    from orbitdesk import chat_mitlesen, landung
    assert "sensibles thema" in str(chat_mitlesen._chat_finden("personal-ai-agent", "")).lower()
    pr = dict(_board()["technik"]["prs"][0], fremd=False, ziel="main", oid="a" * 40)
    assert not landung._erlaubt(pr, {"personal-ai-agent": "x"})


def test_mcp_reicht_nur_den_auszug_weiter():
    marke = mcp_server._VORRAT.set(_board)
    try:
        antwort = mcp_server.tool_board({})
    finally:
        mcp_server._VORRAT.reset(marke)
    assert antwort["technik"]["prs"][0]["nummer"] == 2
    assert GEHEIM not in json.dumps(antwort["technik"])


def test_oberflaeche_fuegt_auszug_ein():
    node = shutil.which("node")
    if node is None:
        pytest.skip("node fehlt")
    js = leitwarte_ui.render_js()
    start = js.index("  function technikEinfuegen(")
    code = js[start:js.index("  function boardUebernehmen(b) {")] + f"""
var b = technikEinfuegen({json.dumps(_board())});
var leer = technikEinfuegen({{ worktrees: [] }});
console.log(JSON.stringify([b.worktrees.map(w => w.name), b.prs.map(p => p.nummer), b.gelandet.map(p => p.nummer),
  Object.keys(b.belegungen).sort(), b.sensibel_anzahl, "technik" in b, leer]));"""
    r = subprocess.run([node, "-"], input=code, capture_output=True, encoding="utf-8", timeout=20)
    assert r.returncode == 0, r.stderr[-500:]
    assert json.loads(r.stdout) == [["wt-orbitdesk", "wt-personal-ai-agent"], [1, 2], [5, 4], ["orbitdesk", "personal-ai-agent"],
                                    3, False, {"worktrees": []}]
