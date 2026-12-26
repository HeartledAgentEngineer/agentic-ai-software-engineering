"""Tests: Terminal-Routen im Webserver (#161)."""
from pathlib import Path


def _quelle():
    from orbitdesk import mobile_server
    return Path(mobile_server.__file__).read_text(encoding="utf-8")


def test_routen_vorhanden():
    quelle = _quelle()
    for teil in ('"/api/terminal/start"', "_TERMINAL_RE", "terminal_backend.lies",
                 "terminal_backend.schreibe", "terminal_backend.stoppe"):
        assert teil in quelle, teil


def test_terminal_routen_verlangen_bearer():
    quelle = _quelle()
    # Get und Post prüfen Bearer; die Startroute liegt hinter den Auth-Prüfungen.
    i_start = quelle.index('"/api/terminal/start"')
    i_auth = quelle.index("if not self._bearer_ok():", quelle.index("def do_POST"))
    assert i_auth < i_start
    # GET-Route ebenfalls mit Bearer
    i_get = quelle.index("m_terminal = _TERMINAL_RE.match(pfad)")
    i_bearer_get = quelle.index("if not self._bearer_ok():", i_get)
    assert i_bearer_get - i_get < 200


def test_csp_bleibt_self():
    from orbitdesk import mobile_server
    assert "connect-src 'self'" in mobile_server._CSP_HEADER
