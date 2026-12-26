"""Tests: Pultbreite und Flugbahnen im Fenster (#185)."""


def _html():
    from orbitdesk import leitwarte_ui
    return leitwarte_ui.render_html()


def _js():
    from orbitdesk import leitwarte_ui
    return leitwarte_ui.render_js()


def test_pult_ist_so_breit_wie_das_hangarfenster():
    assert "width:min(1560px, calc(100vw - 300px))" in _html()


def test_pult_laesst_sich_ziehen_und_ist_durchsichtig():
    html = _html()
    js = _js()
    assert 'id="pult-griff"' in html
    assert "cursor:ns-resize" in html
    assert "rgba(9,24,44,.60)" in html                      # durchlaessiger als vorher
    assert "resize:horizontal" not in html                  # #348: ganzes Pult statt einzelner Spalte ziehen
    assert "orbitdesk_pult_hoehe" in js
    assert ">7 Tage<" in html                             # #493: Zeiträume als Knöpfe
    js = _js()
    assert "b.start = { x: b.x + b.w * 0.01" in js
    assert "b.lande = { x: b.x + b.w * 0.87" in js
