"""Tests: Chat aus dem Shuttle heraus im Terminal fortsetzen (#232)."""


def _js():
    from orbitdesk import leitwarte_ui
    return leitwarte_ui.render_js()


def test_knopf_im_detail_wenn_sitzung_bekannt():
    js = _js()
    assert "if (daten.sessionId && daten.harness) {" in js
    assert "Chat fortsetzen (Terminal)" in js
    assert "terminalMitResume(daten.harness, daten.sessionId)" in js


def test_terminal_startet_mit_resume():
    js = _js()
    assert "function terminalMitResume(harness, id)" in js
    assert "resume: resumeId" in js
