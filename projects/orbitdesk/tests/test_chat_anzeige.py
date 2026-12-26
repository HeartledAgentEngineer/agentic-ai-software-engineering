"""#339 · ausdrückliche Anzeige eines fremden Projektchats ohne Steuerrecht."""
from datetime import datetime, timedelta, timezone
import json
import threading
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from orbitdesk import chat_inspektor, issue_thema, leitwarte_bindung as lb, leitwarte_live as live
from orbitdesk import mobile_server, terminal_backend


@pytest.fixture
def fall(monkeypatch):
    monkeypatch.setattr(issue_thema, "laden", lambda: {})
    monkeypatch.setattr(chat_inspektor, "ist_sensibles_thema", lambda thema: thema == "privat")
    zeit = datetime.now(timezone.utc).isoformat()
    messung = [dict(thema="orbitdesk", harness="Codex", art="testen", zeit=zeit,
                    cwd="/INTERN", sitzung="GEHEIM", lauf="erster")]
    t = [0]
    ziel = dict(thema="workspace", issue=330, branch="chore/workspace-auftrag-330",
                worktree="wt-agentic-engineering")
    basis = dict(worktrees=[
        dict(name=ziel["worktree"], branch=ziel["branch"], projekt="workspace"),
        dict(name="wt-orbitdesk", branch="", projekt=""),
        dict(name="wt-privat", branch="", projekt="")],
        issues=[dict(nummer=330, labels=["projekt:workspace"])], prs=[], aktivitaet=[], fehler=[])
    def board():
        return dict(basis, belegungen=lb.belegungen(basis))
    quelle = live.Signale(board, lambda projekte: list(messung), uhr=lambda: t[0])
    body = dict(ziel=ziel, quelle="orbitdesk", harness="Codex", zeit=zeit)
    return quelle, body, basis, messung, t


def test_bindung_wirkt_nur_als_anzeige(fall):
    q, body, _, _, _ = fall
    b = q.board()
    assert b["belegungen"]["workspace"]["status"] == "unbekannt"
    assert b["chatstand"][0]["waehlbar"]
    assert q.chat_anzeigen(body)
    b = q.board()
    a = b["belegungen"]["workspace"]
    assert (a["status"], a["harness"], a["art"], a["quelle"]) == ("aktiv", "Codex", "testen", "orbitdesk")
    assert a["nur_anzeige"] and not b["chatstand"] and not q.kurz()["chatstand"]
    assert all(s not in json.dumps(b) for s in ("GEHEIM", "INTERN", "erster"))
    assert not lb.belegungen(b)["workspace"]["harness"]
    with pytest.raises(terminal_backend.TerminalFehler):
        mobile_server.codex_fortsetzen(b, body["ziel"])
    assert q.chat_anzeigen(dict(ziel=body["ziel"], loesen=True))
    assert q.kurz()["chatstand"] and not q.kurz()["belegungen"]["workspace"]["harness"]


@pytest.mark.parametrize("fallart", ["anderes_issue", "andere_sitzung", "anderer_lauf", "konflikt",
                                     "veraltet", "abgelaufen", "beendet", "abgeschlossen", "baumwechsel"])
def test_widerruf(fall, fallart):
    q, body, b, m, t = fall
    q.board()
    assert q.chat_anzeigen(body)
    t[0] += 4
    if fallart == "anderes_issue":
        b["worktrees"][0]["branch"] = "fix/workspace-zwei-332"
        b["issues"].append(dict(nummer=332, labels=["projekt:workspace"]))
    elif fallart == "andere_sitzung":
        m[0]["sitzung"] = "andere"
    elif fallart == "anderer_lauf":
        m[0]["lauf"] = "zweiter"
    elif fallart == "konflikt":
        m.append(dict(m[0], sitzung="zweite"))
    elif fallart == "veraltet":
        m[0]["zeit"] = (datetime.now(timezone.utc)-timedelta(minutes=6)).isoformat()
    elif fallart == "abgelaufen":
        t[0] += 3601
    elif fallart == "beendet":
        m[0].update(ruht=True, art="beendet")
    elif fallart == "abgeschlossen":
        b["issues"].clear()
    else:
        b["worktrees"][0]["name"] = "wt-neu"
    assert not q.board()["belegungen"]["workspace"]["harness"]


def test_falsche_ziele_und_private_quellen(fall):
    q, body, _, m, _ = fall
    m.append(dict(m[0], thema="privat"))
    assert "privat" not in json.dumps(q.board()["chatstand"])
    assert not q.chat_anzeigen(dict(body, quelle="privat"))
    for feld, wert in [("thema", "falsch"), ("worktree", "wt-zwei"), ("branch", "neu"), ("issue", True)]:
        assert not q.chat_anzeigen(dict(body, ziel={**body["ziel"], feld: wert}))
    assert not q.chat_anzeigen(dict(body, harness="Hermes"))
    m[0]["bestaetigt"] = False
    assert not q.chat_anzeigen(body)


def test_lokal_mit_anmeldung(fall):
    q, body, _, _, _ = fall
    token = "z" * 40
    srv = mobile_server.server_erstellen("127.0.0.1", 0, token=token, status_fn=lambda: {},
                                         board_fn=q.board, zustellen_async=False)
    srv.signale = q
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    try:
        q.board()
        url = f"http://127.0.0.1:{srv.server_port}/api/anzeige/chat"
        def senden(daten, auth):
            return urlopen(Request(url, data=json.dumps(daten).encode(),
                            headers={"Authorization": "Bearer " + auth, "Content-Type": "application/json"}), timeout=4)
        with pytest.raises(HTTPError) as e:
            senden(body, "falsch")
        assert e.value.code == 401
        with senden(body, token) as antwort:
            assert json.load(antwort) == {"ok": True}
        with pytest.raises(HTTPError) as e:
            senden(dict(body, quelle="privat"), token)
        assert e.value.code == 409
    finally:
        srv.shutdown()
        srv.server_close()
        thread.join(timeout=3)


def test_branchwechsel_zwischen_zwei_boardabrufen(fall):
    q, body, b, _, _ = fall
    aktuell = [dict(w) for w in b["worktrees"]]
    quelle = live.Signale(q._board_fn, q._messen, baeume=lambda: aktuell)
    quelle.board()
    assert quelle.chat_anzeigen(body)
    aktuell[0]["branch"] = "fix/workspace-weiter-82"
    assert not quelle.kurz()["belegungen"]["workspace"]["harness"]
