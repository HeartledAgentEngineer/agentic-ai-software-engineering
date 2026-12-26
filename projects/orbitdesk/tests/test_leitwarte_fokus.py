"""Tests: Projekt-Fokus in der Leitwarte (#160)."""


def test_html_hat_fokus_bereich():
    from orbitdesk import leitwarte_ui
    html = leitwarte_ui.render_html()
    assert 'id="fokus"' in html
    assert 'id="fokus-zu"' in html
    assert 'aria-label="Projekt-Fokus"' in html


def test_fokus_js_baut_drei_spalten_und_schliesst():
    from orbitdesk import leitwarte_ui
    js = leitwarte_ui.render_js()
    for teil in ("function fokusBauen", "function fokusZeigen", "function fokusSchliessen",
                 "document.body.classList.add(\"fokus\")", "document.body.classList.remove(\"fokus\")",
                 "knoten(\"h3\", \"Was noch kommt\"", "knoten(\"h3\", \"In Arbeit\"",
                 "knoten(\"h3\", \"Pull Requests · CI\""):
        assert teil in js, teil


def test_fokus_wird_von_detailkarte_und_esc_bedient():
    from orbitdesk import leitwarte_ui
    js = leitwarte_ui.render_js()
    assert "Kanban + Chat öffnen" in js
    assert "fokusZeigen(daten.thema, daten.harness)" in js
    assert "if (fokusProjekt) { fokusSchliessen(); return; }" in js
    assert "if (fokusProjekt) { fokusBauen(fokusProjekt); }" in js


def test_fokus_blendet_die_spalten_zurueck():
    from orbitdesk import leitwarte_ui
    html = leitwarte_ui.render_html()
    assert "body.fokus #konsole" in html
