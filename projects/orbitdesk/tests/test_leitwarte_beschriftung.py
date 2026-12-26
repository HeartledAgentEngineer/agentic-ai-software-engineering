"""#273: Beschriftungen stehen frei; die Felder für die Flugbahn bleiben unverändert."""
from orbitdesk import leitwarte_ui


def test_texte_sind_von_den_flugfeldern_getrennt():
    html = leitwarte_ui.render_html()
    assert '<div id="bucht-start"></div>' in html and '<div id="bucht-lande"></div>' in html
    assert 'id="station-start" class="station">Worktree-<wbr>Start<' in html
    assert 'id="station-lande" class="station">Merge · main<' in html
    assert "grid-template-columns:16% 68% 16%" in html          # Bühnenmaße wie bisher
    js = leitwarte_ui.render_js()
    assert 'rechteck("fenster"), a = rechteck("bucht-start"), z = rechteck("bucht-lande")' in js


def test_text_neben_dem_pult_entfaellt_wenn_kein_platz_ist():
    assert "body.pult-breit .station { display:none; }" in leitwarte_ui.render_html()
    assert 'classList.toggle("pult-breit", rand < 96)' in leitwarte_ui.render_js()


def test_pult_fuellt_seinen_platz_auch_mit_wenigen_issues():
    html = leitwarte_ui.render_html()
    assert "grid-template-rows:auto auto minmax(0,1fr) auto" in html
    assert "#konsole-kern { grid-row:3; }" in html
    assert "#legende-unten { grid-row:4; }" in html
