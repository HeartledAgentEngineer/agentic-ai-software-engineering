"""#344: Steuerung mittig bei Orbi, Orbit-Listen als großes Fenster, eigener Schalter für Gemergtes.

Die Geometrie (Mitte, keine Überdeckung, Fenster unter den Kontingentleisten, zwei Spalten oder Reiter) ist im
Browser bei 1006, 1162, 1348 und 1920 px gemessen (siehe CHANGELOG); diese Tests halten die Struktur fest.
"""
from __future__ import annotations

import re

from orbitdesk import leitwarte_ui


def test_in_arbeit_sitzt_im_orbi_kopf_und_einstellungen_oben_rechts():
    html = leitwarte_ui.render_html()
    kopf = html[html.index('class="kappe b orbi-kopf"'):html.index('id="chatstand"')]
    mitte = kopf[kopf.index('class="orbi-mitte"'):kopf.index('id="signal-abruf"')]
    assert 'id="laufend-toggle"' in mitte and 'id="steuerung-knopf"' not in mitte      # #393: Zahnrad oben rechts
    assert "#steuerung-knopf { position:fixed; top:8px; right:10px;" in html and "⚙ Steuerung" not in html
    # nicht mehr im (ausgeblendeten) Energie-Kopf und nicht mehr in die Pult-Ecke verschoben
    assert html.count('id="steuerung-knopf"') == 1
    assert "mini-ecke\"); el(\"konsole\").appendChild(st)" not in leitwarte_ui.render_js()
    assert 'id="anruf"' in kopf and 'id="orbi-brain"' in kopf      # #481: eine Zeile für Titel, Liste, Anruf und Programm
    assert ".orbi-kopf #signal-abruf:not(.warn) { display:none; }" in html


def test_rechte_spalte_hat_schalter_am_pult_und_zwei_reiter():
    html = leitwarte_ui.render_html()
    assert html.count('id="gelandet-toggle"') == 1
    knoepfe = html[html.index('<div id="pult-knoepfe">'):html.index('id="pult-rand-links"')]
    assert 'id="gelandet-toggle"' in knoepfe and 'aria-controls="dock"' in knoepfe      # bleibt erreichbar, wenn die Spalte zu ist
    spalte = html[html.index('id="spalte-gelandet"'):html.index('id="sp-gelandet"')]
    assert 'id="ge-offen"' in spalte and 'id="ge-fertig"' in spalte


def test_orbit_listen_fenster_struktur():
    html = leitwarte_ui.render_html()
    assert 'aria-controls="orbitlisten"' in html and 'aria-expanded="false"' in html
    fenster = html[html.index('id="orbitlisten"'):html.index('id="detailkarte"')]
    for kennung in ("ol-reiter-flug", "ol-reiter-schild", "ol-max", "ol-zu", "dock-laufend", "ol-trenner",
                    "sp-flug", "sp-schild"):
        assert f'id="{kennung}"' in fenster, kennung
    assert 'role="separator"' in fenster and 'aria-orientation="vertical"' in fenster
    # Die Listen hängen nicht mehr im Dock
    dock = html[html.index('<main id="dock"'):html.index("</main>")]
    assert "sp-flug" not in dock and "sp-schild" not in dock


def test_fenster_liegt_unter_der_detailkarte_und_unter_den_leisten():
    html = leitwarte_ui.render_html()
    fenster = re.search(r"#orbitlisten \{[^}]*z-index:(\d+)", html)
    detail = re.search(r"#detailkarte \{[^}]*z-index:(\d+)", html)
    assert fenster and detail
    z_fenster, z_detail = int(fenster.group(1)), int(detail.group(1))
    assert z_detail > z_fenster
    assert html.count("calc(100vh - 165px)") == 3   # Höhe, Höchsthöhe, maximiert: unter den Kontingentleisten


def test_escape_schliesst_nur_die_oberste_ebene_und_fokus_kehrt_zurueck():
    js = leitwarte_ui.render_js()
    esc = js[js.index('if (e.key !== "Escape"'):]
    esc = esc[:esc.index("});")]
    assert esc.index("fokusSchliessen") < esc.index("detailZeigen(null)") < esc.index("listenSchliessen")
    assert 'if (!el("detailkarte").classList.contains("hidden")) { detailZeigen(null); return; }' in esc
    assert "listenAusloeser = document.activeElement" in js and "zurueck.focus()" in js
    assert 'ol.classList.toggle("schmal", ol.clientWidth < 720)' in js
    assert "Math.max(20, Math.min(80" in js and 'localStorage.setItem("orbitdesk_ol_links"' in js
