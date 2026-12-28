"""Start erst nach Prüfung der Projektzuordnung und Arbeitskopie (#288)."""


def _js():
    from orbitdesk import leitwarte_ui
    return leitwarte_ui.render_js()


def test_ein_start_je_projekt_und_nur_wenn_der_server_es_erlaubt():
    js = _js()
    assert js.count("startLeiste(k, ") == 2 and "startLeiste(k, frei.i.nummer, p);" in js      # Definition und genau ein Aufruf
    assert "filter(function (x) { return x.s.startklar; })[0]" in js
    assert "projektDialog(e.i.nummer" in js


def test_start_schickt_issue_und_harness():
    js = _js()
    assert '"/api/orbi/starten"' in js
    assert "auftragStarten(nummer, wahl.value)" in js
