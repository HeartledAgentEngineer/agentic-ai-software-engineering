"""Tests: Terminal im Projekt-Fokus (#162)."""


def _html():
    from orbitdesk import leitwarte_ui
    return leitwarte_ui.render_html()


def _js():
    from orbitdesk import leitwarte_ui
    return leitwarte_ui.render_js()


def test_terminal_bereich_im_fokus():
    html = _html()
    for teil in ('id="terminal-bereich"', 'id="terminal-wahl"', 'id="terminal-start"',
                 'id="terminal-stop"', 'id="terminal-ausgabe"', 'id="terminal-eingabe"',
                 '<option value="powershell">', '<option value="claude">', '<option value="codex">',
                 '<option value="agy">', '<option value="hermes">'):
        assert teil in html, teil


def test_terminal_js_nutzt_die_backend_routen():
    js = _js()
    for teil in ("function terminalStarten", "function terminalStoppen", "function terminalSenden",
                 '"/api/terminal/start"', '"/api/terminal/" + terminalId + "?seit="',
                 '"/input"', '"/stop"', "setInterval(terminalHolen, 700)"):
        assert teil in js, teil


def test_schliessen_beendet_das_terminal():
    js = _js()
    assert "function fokusSchliessen() {\n    terminalStoppen();" in js
