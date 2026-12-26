"""Tests: Shuttle-Detail oeffnet Kanban und Terminal (#232)."""


def _js():
    from orbitdesk import leitwarte_ui
    return leitwarte_ui.render_js()


def test_fokus_kennt_harness_und_sitzung():
    js = _js()
    assert "function fokusZeigen(projekt, harness)" in js
    assert 'mitlesenStart(projekt, harness);' in js


def test_knopf_oeffnet_kanban_mit_terminal():
    js = _js()
    assert "Kanban + Chat öffnen" in js
    assert "fokusZeigen(daten.thema, daten.harness)" in js


def test_nur_der_startknopf_oeffnet_ohne_sitzung():
    js = _js()
    assert 'el("terminal-start").addEventListener("click", function () { terminalStarten(); });' in js
    assert 'if (!id || el("terminal-start").disabled) return;' in js
