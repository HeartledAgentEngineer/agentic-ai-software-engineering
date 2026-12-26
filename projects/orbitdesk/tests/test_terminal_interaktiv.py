"""#277 – interaktive Windows-Konsole und eindeutiges Fortsetzen."""
import os
import sys
import time

import pytest

from orbitdesk import terminal_backend as tb


def _warte(sid, bedingung):
    ende = time.monotonic() + 10
    while time.monotonic() < ende:
        d = tb.lies(sid)
        if bedingung(d):
            return d
        time.sleep(0.05)
    pytest.fail("Der erwartete Terminalzustand fehlt")


@pytest.mark.skipif(sys.platform != "win32", reason="Windows-Terminal")
def test_echtes_terminal_ohne_prompt_mit_ausgabe_und_exit(monkeypatch, tmp_path):
    datei = tmp_path / "terminal probe.py"
    datei.write_text(
        "import os,sys\n"
        "assert sys.stdin.isatty() and sys.stdout.isatty()\n"
        "assert 'OPENAI_API_KEY' not in os.environ\n"
        "print('Testbereit', end='', flush=True)\n"
        "text=input()\n"
        "print('Ergebnis '+text,flush=True)\n"
        "sys.exit(17)\n", encoding="utf-8")
    monkeypatch.setenv("OPENAI_API_KEY", "synthetisch")
    monkeypatch.setattr(tb, "_codex_exe", lambda: sys.executable)
    monkeypatch.setitem(tb.ERLAUBTE_PROGRAMME, "codex", ["codex", "-u", str(datei)])
    sid = tb.starte("codex")
    try:
        d = _warte(sid, lambda d: "Testbereit" in d["bild"])
        assert d["laeuft"] and d["ausgabe"] and d["exitcode"] is None
        assert "\x1b" not in d["bild"]
        tb.schreibe(sid, "Test 277")
        d = _warte(sid, lambda d: not d["laeuft"] and d["fertig"])
        assert d["exitcode"] == 17 and "Ergebnis Test 277" in d["bild"]
    finally:
        tb.stoppe(sid)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows-Terminal")
def test_resume_ein_prozess_auch_bei_zwei_einstiegen(monkeypatch, tmp_path):
    sid = "00000000-0000-4000-8000-000000000277"
    datei = tmp_path / "probe.py"
    datei.write_text("import sys\nassert sys.argv[1:] == ['resume', '" + sid + "']\n"
                      "print('Fortgesetzt',flush=True)\ninput()\n", encoding="utf-8")
    monkeypatch.setattr(tb, "_codex_exe", lambda: sys.executable)
    monkeypatch.setitem(tb.ERLAUBTE_PROGRAMME, "codex", ["codex", "-u", str(datei)])
    a = tb.starte("codex", resume=sid)
    try:
        _warte(a, lambda d: "Fortgesetzt" in d["bild"])
        assert tb.starte("codex", resume=sid) == a
        assert len([s for s in tb.sitzungen() if s["id"] == a]) == 1
        with pytest.raises(tb.TerminalFehler):
            tb.schreibe(a, "erste\rzweite")
    finally:
        tb.stoppe(a)
    with pytest.raises(tb.TerminalFehler):
        tb.lies(a)


def test_weder_falsche_bindung_noch_neuer_chat(monkeypatch):
    from orbitdesk import chat_inspektor as ci
    from orbitdesk import mobile_server as ms
    sid = "00000000-0000-4000-8000-000000000277"
    board = dict(worktrees=[dict(name="wt-probe", projekt="probe", branch="fix/probe-277")],
                 issues=[dict(nummer=277, labels=["projekt:probe"])],
                 aktivitaet=[dict(thema="probe", harness="Codex", worktree="wt-probe")])
    ziel = dict(thema="probe", worktree="wt-probe", branch="fix/probe-277")
    monkeypatch.setattr(ci, "gebundene_sitzung", lambda *a, **k: ("codex", sid))
    assert ms.codex_fortsetzen(board, ziel) == sid
    for falsch in [dict(ziel, worktree="wt-falsch"), dict(ziel, branch="main"), {}, None]:
        with pytest.raises(tb.TerminalFehler):
            ms.codex_fortsetzen(board, falsch)
    for falsch in [dict(board, stand_alter_s=61), dict(board, aktivitaet=[]),
                   dict(board, aktivitaet=board["aktivitaet"] * 2)]:
        with pytest.raises(tb.TerminalFehler):
            ms.codex_fortsetzen(falsch, ziel)
    monkeypatch.setattr(ci, "gebundene_sitzung", lambda *a, **k: None)
    with pytest.raises(tb.TerminalFehler):
        ms.codex_fortsetzen(board, ziel)


def test_arbeitsordner_nur_aus_git(monkeypatch, tmp_path):
    from orbitdesk import mobile_server as ms
    ziel = dict(thema="probe", worktree="wt-probe", branch="fix/probe-277")
    baum = dict(name="wt-probe", branch="fix/probe-277", pfad=str(tmp_path))
    monkeypatch.setattr(ms, "codex_fortsetzen", lambda board, ziel: "test-277")
    monkeypatch.setattr(ms.leitwarte_daten, "worktrees_lesen", lambda *a, **k: [baum])
    monkeypatch.setattr(tb, "starte", lambda programm, **k: (programm, k["resume"], k["cwd"]))
    body = dict(programm="codex", arbeit=ziel, cwd="falsch")
    assert ms._terminal_start(body, dict) == ("codex", "test-277", str(tmp_path))
    baum["branch"] = "main"
    for falsch in [body, dict(body, programm="claude"), dict(body, resume="test-277"),
                   dict(programm="codex", resume="test-277")]:
        with pytest.raises(tb.TerminalFehler):
            ms._terminal_start(falsch, dict)
