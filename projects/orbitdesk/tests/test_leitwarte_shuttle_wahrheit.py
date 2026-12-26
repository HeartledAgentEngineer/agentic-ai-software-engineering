"""Tests: Alles Angefangene fliegt, sonst nichts (#197, erweitert durch #369)."""


def _js():
    from orbitdesk import leitwarte_ui
    return leitwarte_ui.render_js()


def test_nur_angefangene_arbeit_fliegt():
    js = _js()
    assert "function issueVon(w)" in js
    assert "if (!pr && !angefangen(w)) { return; }" in js


def test_issue_wird_aus_dem_branch_ende_gelesen():
    js = _js()
    assert '/-(\\d+)$/.exec(String(w.branch || ""))' in js
