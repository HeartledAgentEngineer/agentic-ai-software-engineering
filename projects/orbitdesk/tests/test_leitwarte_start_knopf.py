"""Start erst nach Prüfung der Projektzuordnung und Arbeitskopie (#288)."""


def _js():
    from orbitdesk import leitwarte_ui
    return leitwarte_ui.render_js()


def test_startleiste_nur_an_freigegebenen_karten():
    js = _js()
    assert "if (!platz && !vorgemerkt && status.startklar) { startLeiste(k, e.i.nummer); }" in js
    assert "projektDialog(e.i.nummer" in js


def test_start_schickt_issue_und_harness():
    js = _js()
    assert '"/api/orbi/starten"' in js
    assert "auftragStarten(nummer, wahl.value)" in js
