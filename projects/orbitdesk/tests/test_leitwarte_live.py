"""#297 – lokaler Abruf ohne erneutes Laden der externen Quellen."""
from concurrent.futures import ThreadPoolExecutor
import json
import threading

import pytest

from orbitdesk import leitwarte_bindung, orbi_status


def signal(thema="alpha", harness="Codex", art="testen"):
    return dict(thema=thema, harness=harness, art=art, zeit="2026-03-15T12:23:34+00:00",
                text="INTERN", session_id="INTERN", cwd="/INTERN/wt-"+thema)


@pytest.fixture
def basis(monkeypatch):
    from orbitdesk import chat_inspektor, issue_thema
    monkeypatch.setattr(issue_thema, "laden", lambda: {})
    monkeypatch.setattr(chat_inspektor, "ist_sensibles_thema", lambda thema: thema == "privat")
    board = dict(stand_alter_s=12, aktivitaet=[], issues=[], worktrees=[], fehler=[], prs=[])
    for n, thema in [(31, "alpha"), (42, "beta")]:
        board["worktrees"].append(dict(name="wt-"+thema, projekt=thema, branch=f"fix/{thema}-test-{n}"))
        board["issues"].append(dict(nummer=n, labels=["projekt:"+thema], titel="INTERN"))
    board["belegungen"] = leitwarte_bindung.belegungen(board)
    return board


def test_lokal_ohne_board_neu_zu_laden(basis):
    from orbitdesk.leitwarte_live import Signale
    t, volle, daten = [0], [], [signal(), signal("beta","Claude","wartet")]
    quelle = Signale(lambda: volle.append(True) or basis, lambda projekte: list(daten), uhr=lambda: t[0])
    assert quelle.kurz() is None and not volle
    b = quelle.board()
    assert "#31" in orbi_status.antwort(b, "aktiv")
    assert b["belegungen"]["alpha"]["art"] == "testen"
    t[0] += 4
    daten[0] = signal(art="schreiben")
    neu = quelle.kurz()
    assert neu["belegungen"]["alpha"]["art"] == "schreiben"
    assert neu["belegungen"]["beta"]["art"] == "wartet"
    assert neu["signal_abruf"] and neu["stand_alter_s"] == 16
    assert "INTERN" not in json.dumps(neu) and "issues" not in neu
    assert len(volle) == 1
    assert "schreibt" in orbi_status.antwort(quelle.board(), 31)
    assert "aktivitaet" in basis and basis["aktivitaet"] == []


def test_kein_raten_bei_ausfall_konflikt_oder_altem_stand(basis):
    from orbitdesk.leitwarte_live import Signale
    t, daten = [0], [signal(), signal(harness="Claude")]
    quelle = Signale(lambda: basis, lambda p: list(daten), uhr=lambda: t[0])
    assert quelle.board()["belegungen"]["alpha"]["status"] == "mehrdeutig"
    t[0] += 4
    daten.clear()
    assert quelle.kurz()["belegungen"]["alpha"]["status"] == "unbekannt"
    t[0] += 4
    daten.append(signal())
    assert quelle.kurz()["belegungen"]["alpha"]["status"] == "aktiv"
    t[0] += 54
    alt = quelle.kurz()
    assert alt["stand_alter_s"] > 60 and alt["belegungen"]["alpha"]["status"] == "veraltet"
    assert not alt["belegungen"]["alpha"]["harness"]
    ausfall = Signale(lambda: basis, lambda p: 1/0)
    assert ausfall.board()["belegungen"]["alpha"]["status"] == "unbekannt"
    assert ausfall.kurz()["signal_fehler"]


def test_gleichzeitige_leser_teilen_einen_abruf(basis):
    from orbitdesk.leitwarte_live import Signale
    t, zaehler, start, frei = [0], [], threading.Event(), threading.Event()

    def messen(projekte):
        zaehler.append(True)
        if len(zaehler) > 1:
            start.set()
            assert frei.wait(3)
        return [signal()]

    quelle = Signale(lambda: basis, messen, uhr=lambda: t[0])
    quelle.board()
    t[0] += 4
    with ThreadPoolExecutor(4) as pool:
        jobs = [pool.submit(quelle.kurz) for _ in range(4)]
        assert start.wait(2)
        frei.set()
        assert all(j.result()["belegungen"]["alpha"]["art"] == "testen" for j in jobs)
    assert len(zaehler) == 2


def test_nur_gebundene_technische_quellen(monkeypatch):
    from orbitdesk import chat_inspektor as ci, leitwarte_aktivitaet as la, leitwarte_live as live
    monkeypatch.setattr(ci, "gebundene_sitzungen", lambda: [
        ("alpha", "codex", "probe-0000"), ("privat", "claude", "probe-0001"),
        ("beta", "hermes", "probe-0002"), ("fremd", "agy", "probe-0003")])
    monkeypatch.setattr(ci, "ist_sensibles_thema", lambda t: t == "privat")
    monkeypatch.setattr(ci, "aktive_chats_aller_harnesse", lambda *a, **k: pytest.fail("keine Chatsuche"))
    aufrufe = []
    def stand(h, sid, **kw):
        aufrufe.append(sid)
        return dict(aktiv=True, zeit="2026-01-02T03:04:05+00:00")
    monkeypatch.setattr(ci, "agent_ausfuehrungs_status", stand)
    monkeypatch.setattr(la, "protokoll_finden", lambda *a: None)
    live.gebundene_signale({"alpha", "beta", "privat"})
    assert aufrufe == ["probe-0000"]


def test_abruf_nur_mit_token_und_ohne_neues_board(basis):
    from urllib.request import Request, urlopen
    from urllib.error import HTTPError
    from orbitdesk import mobile_server, leitwarte_live
    token = "x" * 40
    voll = []
    srv = mobile_server.server_erstellen("127.0.0.1", 0, token=token, status_fn=lambda: {},
                                         board_fn=lambda: voll.append(True) or basis, zustellen_async=False)
    srv.signale = leitwarte_live.Signale(srv.board_fn, lambda p: [signal()])
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    try:
        url = f"http://127.0.0.1:{srv.server_port}/api/aktivitaet"
        anfrage = Request(url, headers={"Authorization": "Bearer " + token})
        for req, code in [(url, 401), (anfrage, 503)]:
            with pytest.raises(HTTPError) as e:
                urlopen(req, timeout=4)
            assert e.value.code == code
        assert not voll
        srv.signale.board()
        with urlopen(anfrage, timeout=4) as antwort:
            assert antwort.headers["Cache-Control"] == "no-store"
            assert json.load(antwort)["belegungen"]["alpha"]["art"] == "testen"
        assert len(voll) == 1
    finally:
        srv.shutdown()
        srv.server_close()
        thread.join(timeout=3)


def test_kein_wiederverwenden_beim_wechsel_der_belegung(basis):
    from orbitdesk.leitwarte_live import Signale
    from copy import deepcopy
    werte = [signal()]
    gesetzt = Signale(lambda: deepcopy(basis), lambda p: list(werte), uhr=lambda: 0)
    assert gesetzt.board()["belegungen"]["alpha"]["status"] == "aktiv"
    basis["worktrees"][0]["branch"] = "fix/alpha-neu-93"
    basis["issues"].append(dict(nummer=93, labels=["projekt:alpha"]))
    basis["belegungen"] = leitwarte_bindung.belegungen(basis)
    werte.clear()
    stand = gesetzt.board()["belegungen"]["alpha"]
    assert stand["issue"] == 93 and stand["status"] == "unbekannt"


def test_ausfall_lokal_beruehrt_hermes_und_helfer_nicht(basis):
    from orbitdesk.leitwarte_live import Signale
    basis["aktivitaet"] = [
        dict(thema="alpha", worktree="wt-alpha", harness="Hermes", art="testen", zeit="2026-03-15T12:23:34Z"),
        dict(thema="alpha", worktree="wt-alpha", harness="Codex", art="schreiben", worker=True),
        dict(thema="beta", worktree="wt-beta", harness="Claude", art="lesen")]
    basis["belegungen"] = leitwarte_bindung.belegungen(basis)
    quelle = Signale(lambda: basis, lambda p: 1/0)
    stand = quelle.board()
    kurz = quelle.kurz()
    assert kurz["signal_fehler"] and kurz["belegungen"]["beta"]["status"] == "unbekannt"
    alpha = kurz["belegungen"]["alpha"]
    assert alpha["harness"] == "Hermes" and alpha["worker"][0]["art"] == "schreiben"
    antwort = orbi_status.antwort(stand, 31)
    assert "Hermes" in antwort and "Ausführer Codex" in antwort and "unvollständig" in antwort


def test_examtrainer_aus_weiterbildung_ist_nur_anzeige(basis):
    from orbitdesk import leitwarte_live, mobile_server, terminal_backend
    w = dict(name="wt-examtrainer", branch="fix/examtrainer-test-19", projekt="examtrainer")
    basis["worktrees"].extend([w, dict(name="haupt", branch="main", projekt="")])
    basis["issues"].append(dict(nummer=19, labels=["projekt:examtrainer"]))
    basis["belegungen"] = leitwarte_bindung.belegungen(basis)
    sig = dict(signal("weiterbildung"), cwd="/haupt")
    def messen(p):
        assert "weiterbildung" in p
        return [sig]
    stand = leitwarte_live.Signale(lambda: basis, messen).board()
    a = stand["belegungen"]["examtrainer"]
    assert a["harness"] == "Codex" and a["art"] == "testen" and a["nur_anzeige"]
    assert "INTERN" not in json.dumps(a)
    with pytest.raises(terminal_backend.TerminalFehler):
        mobile_server.codex_fortsetzen(stand, a)
    stand["aktivitaet"].append(dict(signal("examtrainer", "Claude"), worktree=""))
    assert leitwarte_bindung.belegungen(stand)["examtrainer"]["status"] == "mehrdeutig"
    sig["cwd"] = "/haupt/wt-alpha"
    assert not leitwarte_live.Signale(lambda: basis, messen).board()["belegungen"]["examtrainer"]["harness"]


def test_laufende_zuletzt_und_freier_tisch(basis):
    from orbitdesk.leitwarte_live import Signale
    t, daten = [0], [signal()]
    quelle = Signale(lambda: basis, lambda p: daten, uhr=lambda: t[0])
    assert quelle.board()["belegungen"]["alpha"]["zuletzt"]["harness"] == "Codex"
    t[0] += 4
    daten[0].update(art="beendet", ruht=True, zeit="2026-03-15T12:23:41+00:00")
    ende = quelle.kurz()["belegungen"]["alpha"]
    assert not ende["harness"] and ende["zuletzt"]["ruht"] and ende["zuletzt"]["zeit"].endswith("41+00:00")
    basis["worktrees"][0]["branch"] = "fix/alpha-neu-85"
    basis["belegungen"] = leitwarte_bindung.belegungen(basis)
    assert "zuletzt" not in quelle.board()["belegungen"]["alpha"]
    basis["worktrees"][0].update(branch="", projekt="")
    basis["belegungen"] = leitwarte_bindung.belegungen(basis)
    frei = quelle.board()
    assert "alpha" not in frei["belegungen"] and frei["chatstand"][0]["ruht"]
    assert "INTERN" not in json.dumps(frei["chatstand"])
    t[0] += 4
    daten[0] = signal()
    assert not quelle.kurz()["chatstand"][0]["ruht"]


def test_letzter_chat_nennt_fremdes_chatthema_ohne_sitzungskennung(basis):
    """#343: Wird ein Chat eines anderen Themas angezeigt, behält „zuletzt“ dessen technischen Namen."""
    from orbitdesk import leitwarte_live
    w = dict(name="wt-examtrainer", branch="fix/examtrainer-test-19", projekt="examtrainer")
    basis["worktrees"].extend([w, dict(name="haupt", branch="main", projekt="")])
    basis["issues"].append(dict(nummer=19, labels=["projekt:examtrainer"]))
    basis["belegungen"] = leitwarte_bindung.belegungen(basis)
    t, daten = [0], [dict(signal("weiterbildung"), cwd="/haupt")]
    quelle = leitwarte_live.Signale(lambda: basis, lambda p: daten, uhr=lambda: t[0])
    z = quelle.board()["belegungen"]["examtrainer"]["zuletzt"]
    assert z == {"harness": "Codex", "zeit": "2026-03-15T12:23:34+00:00", "ruht": False, "quelle": "weiterbildung"}
    t[0] += 4
    daten[0].update(art="beendet", ruht=True, zeit="2026-03-15T12:23:41+00:00")
    z = quelle.kurz()["belegungen"]["examtrainer"]["zuletzt"]
    assert z["ruht"] and z["quelle"] == "weiterbildung" and "INTERN" not in json.dumps(z)
    # Endet danach ein eigener Projektchat, darf der Name des alten Chats nicht stehen bleiben
    t[0] += 4
    daten[0] = dict(signal("examtrainer"), art="beendet", ruht=True, zeit="2026-03-15T12:25:00+00:00")
    z = quelle.kurz()["belegungen"]["examtrainer"]["zuletzt"]
    assert z == {"harness": "Codex", "zeit": "2026-03-15T12:25:00+00:00", "ruht": True}
    # Eigener Projektchat: kein zusätzlicher Name
    daten.append(signal("alpha"))
    t[0] += 4
    assert "quelle" not in quelle.board()["belegungen"]["alpha"]["zuletzt"]
