"""Tests: Issue-Aktionen im Pult (#235)."""
from pathlib import Path


def _html():
    from orbitdesk import leitwarte_ui
    return leitwarte_ui.render_html()


def _js():
    from orbitdesk import leitwarte_ui
    return leitwarte_ui.render_js()


def test_knopf_schliessen_und_umbenennen():
    js = _js()
    assert "Issue schließen" in js
    assert "issueAktion(daten.nummer, \"schliessen\")" in js
    assert "issueAktion(daten.nummer, \"titel\", neu.trim())" in js


def test_aktion_geht_ueber_die_route():
    js = _js()
    assert '"/api/issue/aktion"' in js
    assert "nummer: e.i.nummer" in js


def test_server_hat_die_route_und_die_aktionen():
    import orbitdesk.mobile_server as ms
    text = Path(ms.__file__).read_text(encoding="utf-8")
    assert '"/api/issue/aktion"' in text
    assert "issue_aktionen.ausfuehren" in text


def test_knopf_projekt_zuordnen():
    js = _js()
    assert "if (!(daten.issue && issueProjekt(daten.issue))) {" in js and "Projekt zuordnen" in js
    assert 'issueAktion(nummer, "thema", wahl.value)' in js
    assert 'issueAktion(nummer, "thema_weg")' in js
