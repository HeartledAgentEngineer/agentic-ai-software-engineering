"""Tests: Startanimation des Ladeshuttles (#194)."""


def _js():
    from orbitdesk import leitwarte_ui
    return leitwarte_ui.render_js()


def test_animation_haengt_an_neuem_shuttle():
    js = _js()
    assert "!ersterBau && !bekannt.has(flug)" in js
    assert "n.startZeit = alt.startZeit" in js
    assert "startFrei = n.startZeit + START_DAUER + ANDOCK_DAUER" in js
    assert "prefers-reduced-motion: reduce" in js


def test_heck_schwebt_und_wird_mit_entfernung_kleiner():
    js = _js()
    assert "function shuttleHeck(" in js
    assert "heckDetails(cx, nah)" in js
    assert "breite / (1 + (breite / ende - 1) * distanz)" in js
    assert "schatten(1 - weich(t * 3))" in js
    assert "1 + 0.45 * ladep" not in js


def test_hangar_massstab_und_waagerechte_landung():
    js = _js()
    assert "Math.min(cv.width * 0.335, bild.b * 0.22)" in js
    assert "hangarPlatz(b,dpr,false)" in js
    assert "hangarPlatz(b,dpr,true)" in js
    assert "shuttleRumpf(s.px,s.py,groesse,weich((t-0.5)*2),0,0,true,lichtFarbe(s))" in js
    assert "groesse *= 1 + 1.6 * naehe" in js and "breite * 2.5 * naehe" in js
    assert "+ breite * 0.14 * naehe;" in js and "0.30 * weich(abfahrt" not in js      # #435: kein Anheben


def test_nur_aktive_fluege_oeffnen_terminal():
    js = _js()
    assert "shuttleGetroffen(sh, maus.x, maus.y, dpr)" in js
    assert "if (shuttleGetroffen(sh, x, y, dpr))" in js
    assert "fokusZeigen(daten.thema);\n        terminalMitResume(daten.harness, daten.sessionId)" in js
    assert 'sh.zustand !== "gelandet" && sh.abflug == null' in js
    assert "sh.fort > FELD_AUS && sh.fort < FELD_EIN;" in js
    assert "if (!p || !(imAktivenOrbit(sh) || schwebt(sh)))" in js
    assert 'sessionId: terminalZiel(ta)' in js
    assert 'arbeitDetail(treffer)' in js
