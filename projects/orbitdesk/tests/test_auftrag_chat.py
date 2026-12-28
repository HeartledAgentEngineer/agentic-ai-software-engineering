"""#564: Explizite, widerrufbare Chat-Zuordnung bei abweichendem Startordner und Originalchat am PC."""
from __future__ import annotations

import json
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from orbitdesk import (
    anzeige,
    auftrag_chat,
    chat_erkennung as ce,
    chat_inspektor,
    issue_thema,
    leitwarte_bindung as lb,
    leitwarte_daten as ld,
    leitwarte_live as live,
    mobile_server,
    signale,
    terminal_backend,
)

SID_A = "aaaaaaaa-1111-4111-8111-111111111111"
SID_B = "bbbbbbbb-2222-4222-8222-222222222222"
SID_PRIVAT = "cccccccc-3333-4333-8333-333333333333"
GEHEIM = "GEHEIMER-CHATTEXT-UND-SCHLUESSEL"
PRIVAT_PFAD = "/privat/alter-ordner-geheim"


def _zeit(offset_s: int = 0) -> str:
    return datetime.fromtimestamp(time.time() - offset_s, timezone.utc).isoformat()


def _kandidat(sid: str, *, harness: str = "Codex", thema: str = "personal-ai-agent",
              worktree: str = "", start_worktree: str = "wt-alt", aktiv: bool = True,
              art: str = "schreiben", zeit: str | None = None) -> dict:
    return {
        "id": ce.kennung(harness, sid),
        "harness": harness,
        "sitzung": sid,
        "thema": thema,
        "worktree": worktree,
        "start_worktree": start_worktree,
        "aktiv": aktiv,
        "geschrieben": "",
        "zeit": zeit or _zeit(5),
        "art": art,
        "text": GEHEIM,
        "cwd": PRIVAT_PFAD,
    }


@pytest.fixture
def umgebung(tmp_path, monkeypatch):
    monkeypatch.setattr(signale, "daten_ordner", lambda: tmp_path)
    monkeypatch.setattr(issue_thema, "laden", lambda: {})
    monkeypatch.setattr(anzeige, "sensible_themen_lesen", lambda *_: ("personal-ai-agent", "privat"))
    monkeypatch.setattr(chat_inspektor, "ist_sensibles_thema", lambda t: lb.projekt(t) in ("personal-ai-agent", "privat"))
    return tmp_path


def _technik_board(branch: str = "feat/personal-ai-feature-563", issue_nr: int = 563,
                   pr_nr: int = 566, ci: str = "gruen", gelandet: list | None = None) -> dict:
    wt = {"name": "wt-personal-ai", "branch": branch, "projekt": "personal-ai",
          "eigene": 2, "commits": [{"zeit": _zeit(60), "betreff": "feat: punkt"}]}
    pr = {"nummer": pr_nr, "titel": "PR 566", "branch": branch, "projekt": "personal-ai",
          "ci": ci, "merge": "bereit", "landung": {"frei": True, "schritt": "Zusammenführen"}}
    issues = [{"nummer": issue_nr, "titel": "Test-Issue", "labels": ["projekt:personal-ai-agent"]}]
    return {
        "stand_alter_s": 2,
        "worktrees": [],
        "prs": [],
        "gelandet": [],
        "issues": issues,
        "aktivitaet": [],
        "fehler": [],
        "belegungen": {},
        "technik": {
            "worktrees": [wt],
            "prs": [pr],
            "gelandet": list(gelandet or []),
        },
    }


def test_abweichender_startordner_explizit_zuordnen_und_widerrufen(umgebung):
    """#564: Codex-Chat aus älterem Ordner explizit zuordnen -> belegte Aktivität, Issue/PR/CI bleiben erhalten, keine Leaks."""
    board = _technik_board()
    kand = [_kandidat(SID_A, thema="personal-ai-agent", start_worktree="wt-alt", aktiv=True, art="testen")]
    quelle = live.Signale(lambda: board, lambda _: [], technik=lambda: [], kandidaten=lambda: list(kand))

    # Vor Zuordnung: keine automatische Bindung bei abweichendem Startordner, Kandidat wählbar
    vorher = quelle.board()
    platz = vorher["technik"]["belegungen"]["personal-ai-agent"]
    assert platz["status"] == "unbekannt"
    assert platz["issue"] == 563 and platz["pr"] == 566
    assert len(platz["chat_kandidaten"]) == 1
    assert platz["chat_kandidaten"][0]["id"] == ce.kennung("Codex", SID_A)
    assert platz["chat_kandidaten"][0]["abweichend"] is True
    assert all(geheim not in json.dumps(vorher) for geheim in (SID_A, GEHEIM, PRIVAT_PFAD))

    # Explizite Zuordnung setzen
    ziel = {"thema": "personal-ai-agent", "issue": 563, "branch": "feat/personal-ai-feature-563", "worktree": "wt-personal-ai"}
    res = quelle.auftrag_chat_setzen({"ziel": ziel, "chat_id": ce.kennung("Codex", SID_A)})
    assert res["ok"] is True

    nachher = quelle.board()
    aktiv = nachher["technik"]["belegungen"]["personal-ai-agent"]
    assert (aktiv["status"], aktiv["harness"], aktiv["art"], aktiv["text"]) == ("aktiv", "Codex", "testen", "testet")
    assert aktiv["issue"] == 563 and aktiv["pr"] == 566
    assert aktiv["zugeordnet"]["aktiv"] is True and aktiv["zugeordnet"]["oeffnen"] is True
    assert aktiv["zugeordnet"]["abweichend"] is True
    assert nachher["technik"]["worktrees"][0]["eigene"] == 2
    assert nachher["technik"]["prs"][0]["ci"] == "gruen"
    assert all(geheim not in json.dumps(nachher) for geheim in (SID_A, GEHEIM, PRIVAT_PFAD))

    # Expliziter Widerruf
    res_aus = quelle.auftrag_chat_setzen({"ziel": ziel, "loesen": True})
    assert res_aus["ok"] is True
    frei = quelle.kurz()["technik"]["belegungen"]["personal-ai-agent"]
    assert frei["status"] == "unbekannt" and "zugeordnet" not in frei


def test_ruhende_sitzung_leitet_keine_aktivitaet_ab(umgebung):
    """#564: Ruhende Sitzung darf trotz expliziter Zuordnung und Besitz nie als aktiv gelten."""
    board = _technik_board()
    zeit = _zeit(600)
    kand = [_kandidat(SID_A, thema="personal-ai-agent", aktiv=False, zeit=zeit)]
    quelle = live.Signale(lambda: board, lambda _: [], technik=lambda: [], kandidaten=lambda: list(kand))
    quelle.board()

    ziel = {"thema": "personal-ai-agent", "issue": 563, "branch": "feat/personal-ai-feature-563", "worktree": "wt-personal-ai"}
    quelle.auftrag_chat_setzen({"ziel": ziel, "chat_id": ce.kennung("Codex", SID_A)})

    stand = quelle.board()["technik"]["belegungen"]["personal-ai-agent"]
    assert stand["status"] == "unbekannt", "ruhende Sitzung darf nie als aktiv gemeldet werden"
    assert stand["zuletzt"] == {"harness": "Codex", "zeit": zeit, "ruht": True}
    assert stand["zugeordnet"]["aktiv"] is False and stand["zugeordnet"]["ruht"] is True


def test_konkurrierende_chats_keine_automatische_bindung_und_auto_widerruf(umgebung):
    """#564: Zwei konkurrierende aktive Chats binden sich nie automatisch; Branchwechsel oder Landung widerruft."""
    board = _technik_board()
    kand = [
        _kandidat(SID_A, harness="Codex", thema="personal-ai-agent", aktiv=True, art="schreiben"),
        _kandidat(SID_B, harness="Claude", thema="personal-ai-agent", aktiv=True, art="testen"),
        _kandidat(SID_PRIVAT, harness="Codex", thema="privat", aktiv=True, art="schreiben"),
    ]
    quelle = live.Signale(lambda: board, lambda _: [], technik=lambda: [], kandidaten=lambda: list(kand))
    stand = quelle.board()
    platz = stand["technik"]["belegungen"]["personal-ai-agent"]
    assert platz["status"] == "unbekannt"
    assert {c["id"] for c in platz["chat_kandidaten"]} == {ce.kennung("Codex", SID_A), ce.kennung("Claude", SID_B)}
    assert SID_PRIVAT not in json.dumps(stand) and ce.kennung("Codex", SID_PRIVAT) not in json.dumps(stand)

    # Gesperrter Privat-Chat ist nicht zuordenbar
    ziel = {"thema": "personal-ai-agent", "issue": 563, "branch": "feat/personal-ai-feature-563", "worktree": "wt-personal-ai"}
    with pytest.raises(auftrag_chat.AuftragChatFehler):
        quelle.auftrag_chat_setzen({"ziel": ziel, "chat_id": ce.kennung("Codex", SID_PRIVAT)})

    # Explizit SID_B wählen
    quelle.auftrag_chat_setzen({"ziel": ziel, "chat_id": ce.kennung("Claude", SID_B)})
    assert quelle.board()["technik"]["belegungen"]["personal-ai-agent"]["harness"] == "Claude"

    # Landung (PR gemergt) widerruft Zuordnung automatisch
    board["technik"]["gelandet"].append({"nummer": 566, "branch": "feat/personal-ai-feature-563"})
    gelandet_stand = quelle.board()["technik"]["belegungen"]["personal-ai-agent"]
    assert "zugeordnet" not in gelandet_stand and gelandet_stand["status"] == "unbekannt"
    assert auftrag_chat.laden() == {}


def test_subagenten_verdraengen_aktiven_hauptchat_nicht(tmp_path, monkeypatch):
    """#564: Mehr als 25 Codex-Subagenten dürfen den aktiven Hauptchat nicht aus dem Scan verdrängen."""
    ce._gelesen.clear()
    monkeypatch.setattr(chat_inspektor, "ist_sensibles_thema", lambda t: False)
    monkeypatch.setattr(chat_inspektor, "agent_ausfuehrungs_status", lambda h, sid, thema=None: {"aktiv": True})
    ordner = tmp_path / "codex" / "2026/12/27"
    ordner.mkdir(parents=True)
    jetzt = time.time()

    # Älterer aktiver Hauptchat (abweichender Startordner, kein wt-Schreibbefehl)
    haupt = ordner / f"rollout-2026-12-27T10-00-00-{SID_A}.jsonl"
    haupt.write_text(
        json.dumps({"type": "session_meta", "payload": {"cwd": "C:/alt/haupt", "source": "cli"}}) + "\n"
        + json.dumps({"type": "response_item", "timestamp": _zeit(10),
                      "payload": {"type": "function_call", "name": "exec_command", "arguments": "{\"cmd\":\"pytest\"}"}}) + "\n",
        encoding="utf-8",
    )
    os_utime_alt = jetzt - 120
    import os
    os.utime(haupt, (os_utime_alt, os_utime_alt))

    # 30 frischere Subagenten
    for i in range(30):
        sub_sid = f"{i:08x}-4444-4444-8444-444444444444"
        sub = ordner / f"rollout-2026-12-27T11-00-{i:02d}-{sub_sid}.jsonl"
        sub.write_text(
            json.dumps({"type": "session_meta", "payload": {"cwd": "C:/x/wt-orbitdesk", "source": {"subagent": {}}}} ) + "\n",
            encoding="utf-8",
        )
        os.utime(sub, (jetzt - i, jetzt - i))

    kandidaten: list = []
    ce.schreibende(tmp_path / "claude", tmp_path / "codex", jetzt, gebunden=[], kandidaten=kandidaten)
    assert [k["sitzung"] for k in kandidaten] == [SID_A]


def test_fuer_ordner_erkennt_projektalias_aber_nie_mehrdeutig():
    """#564: wt-personal-ai und wt-personal-ai-agent matchen nur eindeutig, nie bei zwei aktiven Chats."""
    a = {"harness": "Codex", "worktree": "wt-personal-ai-agent", "aktiv": True, "sitzung": SID_A}
    b = {"harness": "Claude", "worktree": "wt-personal-ai-agent", "aktiv": True, "sitzung": SID_B}
    assert ce.fuer_ordner([a], "wt-personal-ai") == a
    assert ce.fuer_ordner([a, b], "wt-personal-ai") is None
    assert ce.fuer_ordner([dict(a, worktree="wt-anderes")], "wt-personal-ai") is None


def test_originalchat_am_pc_oeffnen_und_server_routen(umgebung, tmp_path, monkeypatch):
    """#564: Am autorisierten PC lässt sich der zugeordnete Originalchat öffnen; SID/Pfad verlassen den Server nicht."""
    wt_pfad = tmp_path / "wt-personal-ai"
    wt_pfad.mkdir()
    board = _technik_board()
    kand = [_kandidat(SID_A, thema="personal-ai-agent", aktiv=True)]
    quelle = live.Signale(lambda: board, lambda _: [], technik=lambda: [], kandidaten=lambda: list(kand))
    token = "t" * 40

    gestartet = []
    monkeypatch.setattr(ld, "repo_wurzel", lambda: tmp_path)
    monkeypatch.setattr(ld, "worktrees_lesen", lambda *a, **k: [
        {"name": "wt-personal-ai", "branch": "feat/personal-ai-feature-563", "pfad": str(wt_pfad)}
    ])
    monkeypatch.setattr(terminal_backend, "starte", lambda programm, **kw: gestartet.append((programm, kw["resume"], kw["cwd"])) or "abc123def456")

    srv = mobile_server.server_erstellen("127.0.0.1", 0, token=token, status_fn=lambda: {},
                                         board_fn=quelle.board, zustellen_async=False)
    srv.signale = quelle
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        quelle.board()
        ziel = {"thema": "personal-ai-agent", "issue": 563, "branch": "feat/personal-ai-feature-563", "worktree": "wt-personal-ai"}
        base = f"http://127.0.0.1:{srv.server_port}"

        def post(pfad, daten, auth=token):
            req = Request(base + pfad, data=json.dumps(daten).encode("utf-8"),
                          headers={"Authorization": f"Bearer {auth}", "Content-Type": "application/json"})
            return urlopen(req, timeout=5)

        # Ohne Token -> 401
        with pytest.raises(HTTPError) as e:
            post("/api/auftrag/chat", {"ziel": ziel, "chat_id": ce.kennung("Codex", SID_A)}, auth="falsch")
        assert e.value.code == 401

        # Öffnen vor Zuordnung -> 409
        with pytest.raises(HTTPError) as e:
            post("/api/auftrag/chat/oeffnen", {"ziel": ziel})
        assert e.value.code == 409

        # Explizit zuordnen -> 200
        with post("/api/auftrag/chat", {"ziel": ziel, "chat_id": ce.kennung("Codex", SID_A)}) as r:
            body = json.load(r)
            assert body["ok"] is True and SID_A not in json.dumps(body)

        # Am autorisierten PC Originalchat öffnen -> 200 mit ephemeral Terminal-ID, ohne SID/Pfad
        with post("/api/auftrag/chat/oeffnen", {"ziel": ziel}) as r:
            body = json.load(r)
            assert body == {"id": "abc123def456", "programm": "codex"}
            assert SID_A not in json.dumps(body) and str(wt_pfad) not in json.dumps(body)
        assert gestartet == [("codex", SID_A, str(wt_pfad))]

        # Widerrufen -> 200, danach Öffnen wieder 409
        with post("/api/auftrag/chat", {"ziel": ziel, "loesen": True}) as r:
            assert json.load(r)["ok"] is True
        with pytest.raises(HTTPError) as e:
            post("/api/auftrag/chat/oeffnen", {"ziel": ziel})
        assert e.value.code == 409
    finally:
        srv.shutdown()
        srv.server_close()
        t.join(timeout=3)
