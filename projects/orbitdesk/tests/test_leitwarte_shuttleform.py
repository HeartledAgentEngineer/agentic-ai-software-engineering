"""Tests: Shuttle-Form im Star-Trek-Stil (#194)."""


def _js():
    from orbitdesk import leitwarte_ui
    return leitwarte_ui.render_js()


def test_2d_shuttle_hat_rumpf_und_zwei_gondeln():
    js = _js()
    assert "Star-Trek-Anmutung (#194): runder Rumpf mit zwei Plasma-Gondeln" in js
    assert "[-8.4, 8.4].forEach" in js
    assert "cx.ellipse(0, 0, 12 * g, 4.6 * g" in js


def test_3d_shuttle_hat_gondeln_mit_leuchtspitze():
    js = _js()
    assert "shuttleModell(THREE,true)" in js
    assert "shuttleModell(THREE,false)" in js
    assert "DUESE_Y = -0.185, DUESE_Z = 0.66" in js      # #501: neben dem Rumpf, unten bündig
    assert "Plasmaduese" in js
    assert "duesenPositionen(hangarModell.kamera, breite)" in js
    assert "emissive: 0x00b8e6" in js


def test_kein_flugzeug_mehr():
    js = _js()
    assert "kein Star-Trek-Nachbau" not in js


def test_kabine_und_gondeln_in_beiden_detailstufen():
    import shutil
    import subprocess
    from pathlib import Path
    import pytest
    from orbitdesk import leitwarte_ui

    node = shutil.which("node")
    if not node:
        pytest.skip("Geometrieprüfung benötigt Node")
    js = _js()
    modell = js[js.index("function shuttleModell("):js.index("// Eigene Kamera")]
    probe = """
const THREE=require('./three.min.js'), assert=require('node:assert/strict');
const nah=shuttleModell(THREE,true), fern=shuttleModell(THREE,false);
function messen(obj) {
    const rumpf=obj.getObjectByName('Kabine'), fenster=obj.getObjectByName('Frontglas');
    assert.ok(rumpf && fenster);
    const geo=rumpf.geometry.attributes.position, bug=[];
    for (let i=0;i<geo.count;i++) if (geo.getX(i)>0.99) bug.push(geo.getZ(i));
    assert.ok(Math.max(...bug)-Math.min(...bug)<0.35);      // #501: runder Bug
    let box=new THREE.Box3().setFromObject(rumpf);
    assert.ok(box.max.y-box.min.y>0.49);
    assert.ok(new THREE.Box3().setFromObject(fenster).getSize(new THREE.Vector3()).z>0.65);
    const duesen=obj.children.filter(m=>m.name==='Plasmaduese');
    assert.equal(duesen.length,2);
    for(const [i,m] of duesen.entries()){
        const c=new THREE.Box3().setFromObject(m).getCenter(new THREE.Vector3());
        assert.ok(Math.abs(c.z-[-DUESE_Z,DUESE_Z][i])<0.001 && Math.abs(c.y-DUESE_Y)<0.001 && c.x<-0.98);
    }
    const g=new THREE.Box3().setFromObject(obj.children.filter(m=>m.name==='Gondel')[1]);
    assert.ok(g.min.z>box.max.z && g.min.z-box.max.z<0.05 && g.max.z<0.82);      // dicht neben dem Rumpf
    const b=new THREE.Box3().setFromObject(obj.getObjectByName('Unterboden'));
    assert.ok(Math.abs(g.min.y-b.min.y)<0.005);      // #501: Gondeln und Rumpf schließen unten auf einer Höhe ab
    return [...box.min.toArray(),...box.max.toArray()].map(v=>+v.toFixed(2));
}
assert.deepEqual(messen(nah),messen(fern));
assert.ok(nah.children.length>fern.children.length);
assert.ok(fern.children.length<=24);
"""
    subprocess.run([node, "-"], input=(modell+probe).encode(), cwd=Path(leitwarte_ui.__file__).parent / "vendor",
                   capture_output=True, check=True)


def test_beide_hangarkameras_zeigen_alle_modellpunkte():
    import shutil
    import subprocess
    from pathlib import Path
    import pytest
    from orbitdesk import leitwarte_ui

    node = shutil.which("node")
    if not node:
        pytest.skip("Geometrieprüfung benötigt Node")
    js = _js()
    source = js[js.index("function shuttleModell("):js.index("function shuttleHeck(")]
    probe = """
const THREE=require('./three.min.js'),szene3d=true;
THREE.WebGLRenderer=class{setSize(){}render(s,c){c.updateMatrixWorld();s.updateMatrixWorld()}};
let maxX=0,maxY=0;
for(const vorne of [true,false]){
 for(let i=1;i<=101;i++){
   hangarAnsicht(vorne,i/101);
   const alle=[]; hangarModell.halle.children[0].traverse(o=>{if(o.geometry)alle.push(o)});
   for(const obj of alle){
     let pos=obj.geometry.attributes.position;
     for(let j=0;j<pos.count;j++) {
        const p=new THREE.Vector3().fromBufferAttribute(pos,j).applyMatrix4(obj.matrixWorld).project(hangarModell.kamera);
        maxX=Math.max(maxX,Math.abs(p.x));maxY=Math.max(maxY,Math.abs(p.y));
     }
   }
 }
}

if(!(maxX>0 && maxY>0 && Math.max(maxX,maxY)<1))process.exitCode=1;
"""
    subprocess.run([node, "-"], input=(source+probe).encode(), cwd=Path(leitwarte_ui.__file__).parent / "vendor",
                   check=True)


def test_licht_nur_bei_arbeitendem_programm():
    """#443: Farbe des arbeitenden Programms; wartend, treibend oder im Limit bleibt das Shuttle dunkel."""
    import shutil
    import subprocess
    import pytest

    node = shutil.which("node")
    if not node:
        pytest.skip("benötigt Node")
    js = _js()
    quelle = js[js.index("function lichtFarbe("):js.index("function shuttleModell(")]
    probe = """
const assert=require('assert'); let limit=false;
const ohneTreibstoff=()=>limit, farbe=h=>({claude:'#f0905f',codex:'#46d17a'})[h];
assert.equal(lichtFarbe({harness:'claude',taetig:{art:'testen'}}),'#f0905f');
assert.equal(lichtFarbe({harness:'codex',taetig:{art:'schreiben'}}),'#46d17a');
assert.equal(lichtFarbe({harness:'claude',taetig:{art:'wartet'}}),'');
assert.equal(lichtFarbe({harness:''}),''); assert.equal(lichtFarbe({harness:'fremd'}),'');
limit=true; assert.equal(lichtFarbe({harness:'claude',taetig:{art:'testen'}}),'');
"""
    subprocess.run([node, "-"], input=(quelle + probe).encode(), check=True, timeout=30)


def _modell(probe):
    import json
    import shutil
    import subprocess
    from pathlib import Path
    import pytest
    from orbitdesk import leitwarte_ui

    node = shutil.which("node")
    if not node:
        pytest.skip("Geometrieprüfung benötigt Node")
    js = _js()
    quelle = js[js.index("function shuttleModell("):js.index("function lichtSetzen(")]
    lauf = subprocess.run([node, "-"], input=("const THREE=require('./three.min.js');\n" + quelle + """
function punkte(wurzel, raus) { const p=[]; wurzel.updateMatrixWorld(true); wurzel.traverse(o => { if (!o.geometry || raus && raus(o)) { return; }
  const a=o.geometry.attributes.position; for (let i=0;i<a.count;i++) { p.push(new THREE.Vector3().fromBufferAttribute(a,i).applyMatrix4(o.matrixWorld)); } }); return p; }
const m = shuttleModell(THREE, true), k = m.getObjectByName("Klappe");
""" + probe).encode(), cwd=Path(leitwarte_ui.__file__).parent / "vendor", capture_output=True, timeout=30)
    assert lauf.returncode == 0, lauf.stderr.decode()[-1500:]
    return json.loads(lauf.stdout)


def test_klappe_dreht_um_die_unterkante_und_ist_sonst_zu():
    """#492: Zu liegt die Klappe bündig im Heck, offen reicht sie als Rampe nach hinten unten."""
    zu, auf, achse, stangen, wieder = _modell("""
const mass = () => { const p = punkte(k); return [Math.min(...p.map(v=>v.x)), Math.min(...p.map(v=>v.y)), Math.max(...p.map(v=>v.y))]; };
const zu = mass(), a0 = k.position.toArray(); klappeStellen(THREE, m, 1); const auf = mass(), a1 = k.position.toArray();
const st = m.children.filter(o => o.name === "Stange").map(o => o.scale.y); klappeStellen(THREE, m, 0);
console.log(JSON.stringify([zu, auf, [a0, a1], st, k.rotation.z]));""")
    assert achse[0] == achse[1] and abs(achse[0][1] - zu[1]) < 0.02      # Scharnier an der Unterkante
    assert zu[0] > -0.96 and auf[0] < -1.4 and -0.375 < auf[1] < -0.360 and auf[2] < 0      # #513: Boden, um die Absenkung verschoben
    assert len(stangen) == 2 and all(0.1 < s < 0.6 for s in stangen) and wieder == 0


def test_laderampe_liegt_beim_wippen_auf_dem_hallenboden():
    """#513: Die Kante bleibt auf dem Boden, die Rampe ist flach genug zum Beladen und beim Öffnen taucht nichts ein."""
    boden, wippen, oeffnen, zu = _modell("""
const tief = (auf, hoehe) => { klappeStellen(THREE, m, auf, hoehe); m.updateMatrixWorld(true); return [Math.min(...punkte(k).map(v => v.y)), k.rotation.z, m.position.y]; };
const w = [-0.016, 0, 0.016].map(h => tief(1, h)), o = [0.2, 0.45, 0.6, 0.7, 0.85, 0.95].map(a => tief(a, 0)[0]), z = tief(0, 0);
console.log(JSON.stringify([HALLENBODEN, w, o, [z[2], m.getObjectByName("Auszug").position.y]]));""")
    assert all(abs(kante - boden) < 0.006 for kante, _winkel, _hoehe in wippen)
    assert len({round(winkel, 4) for _kante, winkel, _hoehe in wippen}) == 3 and all(1.57 < winkel < 2.05 for _kante, winkel, _hoehe in wippen)
    assert min(oeffnen) > boden - 0.006 and zu == [0, 0]
    assert "boden - breite * 0.205" in _js() and abs(0.205 / (0.895 / 2) + boden) < 0.001      # derselbe Boden wie im Hangarbild


def test_heckteile_sind_eingelassen():
    """#492: Hinter der Rumpfkante (x = -0,945) steht außer den Düsen nichts weiter als eine Fuge vor."""
    assert _modell("""
const p = punkte(m, o => /Duese|duese|Gondel/.test(o.name)).filter(v => v.y > -0.17 && Math.abs(v.z) < 0.5);
console.log(JSON.stringify(Math.min(...p.map(v => v.x))));""") > -0.965


def test_rumpf_und_gondeln_beruehren_sich_nur_an_den_traegern():
    abstand, traeger = _modell("""
const nur = n => punkte(m, o => !n.includes(o.name)), rumpf = nur(["Kabine","Unterboden"]), g = nur(["Gondel"]).filter(v => v.z > 0);
const r = rumpf.filter(v => v.z > 0); let nah = 9;
for (const a of g) { for (const b of r) { const d = a.distanceToSquared(b); if (d < nah) { nah = d; } } }
const tr = nur(["Details"]).filter(v => v.z > 0.42 && v.z < 0.60 && v.y > -0.26 && v.y < -0.15 && v.x > -0.72 && v.x < 0.18);
console.log(JSON.stringify([Math.sqrt(nah), tr.length]));""")
    assert abstand > 0.02 and traeger > 0


def test_klappe_geht_nach_dem_andocken_auf_und_vor_dem_abflug_zu():
    import json
    import shutil
    import subprocess
    import pytest

    node = shutil.which("node")
    if not node:
        pytest.skip("benötigt Node")
    js = _js()
    code = """const ANDOCK_DAUER = 2600, KLAPPE_DAUER = 1300, weich = t => { t = Math.max(0, Math.min(1, t)); return t*t*(3-2*t); };
let parkSeit = 10000, shuttles = [{}];
""" + js[js.index("function klappeAuf("):js.index("function dockt(")] + """
const vorher = [12600, 13250, 13900, 99999].map(klappeAuf); shuttles = [{ startZeit: 101300 }];
console.log(JSON.stringify([vorher, [99000, 100650, 101300].map(klappeAuf)]));"""
    lauf = subprocess.run([node, "-"], input=code.encode(), capture_output=True, check=True, timeout=30)
    assert json.loads(lauf.stdout) == [[0, 0.5, 1, 1], [1, 0.5, 0]]
    assert "Math.max(performance.now() + KLAPPE_DAUER, startFrei)" in js


def test_frontscheibe_ist_ein_stueck_und_laeuft_um_die_ecken():
    """#501: Die Scheibe reicht ohne Lücke von Seite zu Seite, ist gewölbt und liegt überall vor dem Rumpf."""
    mitte, seite, breite, teile = _modell("""
const g = m.getObjectByName("Frontglas"), p = punkte(g), bei = z => Math.max(...p.filter(v => Math.abs(Math.abs(v.z)-z) < 0.03).map(v => v.x));
console.log(JSON.stringify([bei(0), bei(0.44), Math.max(...p.map(v => v.z)) - Math.min(...p.map(v => v.z)), m.children.filter(o => o.name === "Frontglas").length]));""")
    assert mitte - seite > 0.12 and breite > 0.9 and teile == 1


def test_frontscheibe_reicht_auf_die_seitenwaende_und_hat_keinen_knick():
    """#505: Seitlich liegt ein breites Stück Glas auf der Wand, die Unterkante läuft in der Mitte glatt durch."""
    laenge, tiefe, knick = _modell("""
const p = punkte(m.getObjectByName("Frontglas")), r = p.filter(v => v.z > 0.42), unten = p.slice(-97);
const st = i => (unten[i+1].x-unten[i].x) / (unten[i+1].z-unten[i].z);
console.log(JSON.stringify([Math.max(...r.map(v => v.x)) - Math.min(...r.map(v => v.x)), Math.max(...p.map(v => v.y)) - Math.min(...r.map(v => v.y)), Math.abs(st(48)-st(47))]));""")
    assert laenge > 0.35 and tiefe > 0.2 and knick < 0.05


def test_einrichtung_bleibt_hinter_der_geschlossenen_klappe():
    """#503: Labor, Rechnerplatz und Kisten stehen im Laderaum und stoßen weder an die Klappe noch durch die Rückwand."""
    schirme, klappe_innen, davor, kisten = _modell("""
const raum = v => Math.abs(v.z) < 0.28 && v.y > -0.09 && v.y < 0.26;
const p = punkte(m, o => /Kabine|Duese|duese|Gondel|Stange|Rueckwand/.test(o.name) || k.getObjectById(o.id)).filter(raum).filter(v => v.x < -0.45);
const kiste = s => p.filter(v => s*v.z > 0.15 && v.x < -0.62 && v.y < 0).length;
console.log(JSON.stringify([m.children.filter(o => o.name === "Anzeige").length, Math.max(...punkte(k).filter(raum).map(v => v.x)), Math.min(...p.map(v => v.x)), [kiste(-1), kiste(1)]]));""")
    assert schirme == 3 and min(kisten) > 50
    assert davor > klappe_innen + 0.03


def test_lack_folgt_der_echten_laenge_um_den_rumpf():
    """#501: Gleicher Weg auf dem Rumpf heißt gleicher Weg im Bild, sonst entstehen Zerrstreifen auf dem Dach."""
    verhaeltnis = _modell("""
const g = m.getObjectByName("Kabine").geometry, p = g.attributes.position, uv = g.attributes.uv, je = 97, r = [];
for (let j=0; j<96; j++) { const a = 10*je+j, b = a+1, d = Math.hypot(p.getY(b)-p.getY(a), p.getZ(b)-p.getZ(a)); if (d > 0.004) { r.push((uv.getY(b)-uv.getY(a))/d); } }
console.log(JSON.stringify(Math.max(...r) / Math.min(...r)));""")
    assert verhaeltnis < 1.25
    assert "bumpMap" not in _js()


def test_krankenstation_mit_scannerring_und_koerperscan():
    """#508: keine Krankenhaus-Zeichen mehr, der Scannerring hängt über der Liege."""
    js = _js()
    teil = js[js.index("// #508: Krankenstation"):js.index("// Kiste wie im Hangarbild")]
    assert "Scannerring" in teil and "Körperscan" in teil and "kreuz" not in teil.lower() and "kissen" not in teil.lower()


def test_liege_stellt_sich_mit_der_klappe_ein_und_stoesst_nirgends_an():
    """#511: Zu liegt sie flach, offen ist die Lehne oben und das Beinteil unten. Wand, Boden und Kisten bleiben frei."""
    stufen = _modell("""
const l = m.getObjectByName("Liege"), w = n => m.getObjectByName(n).rotation.z, raus = [];
for (const auf of [0, 0.35, 0.7, 1, 0]) { klappeStellen(THREE, m, auf); const p = punkte(l), g = a => [Math.min(...p.map(a)), Math.max(...p.map(a))];
  raus.push({ lehne:w("Lehne"), bein:w("Beinteil"), bogen:m.getObjectByName("Scanbogen").position.x, x:g(v => v.x), y:g(v => v.y), z:g(v => v.z) }); }
console.log(JSON.stringify(raus));""")
    zu, start, halb, offen, wieder = stufen
    assert zu["lehne"] == start["lehne"] == wieder["lehne"] == 0 and 0 < halb["lehne"] < offen["lehne"] and offen["lehne"] > 0.7
    assert 0 < halb["bein"] < offen["bein"] and zu["bogen"] < halb["bogen"] < offen["bogen"]
    for s in stufen:
        assert s["x"][1] < -0.416 and s["x"][0] > -0.75, s["x"]      # Rückwand und Rampe
        assert s["y"][0] > -0.107 and s["y"][1] < 0.215, s["y"]      # Boden und Scannerring
        assert max(-s["z"][0], s["z"][1]) < 0.15, s["z"]             # Kisten beginnen bei 0,155


def test_labor_und_rechnerplatz_im_stil_der_krankenstation():
    """#515: Probenkammer links, Hologramm rechts, und das Modell bleibt klein genug für das Tablet."""
    kammer, holo, punktzahl = _modell("""
const ort = n => m.getObjectByName(n).position.z;
console.log(JSON.stringify([ort("Probenkammer"), ort("Hologramm"), punkte(m).length]));""")
    assert -0.30 < kammer < -0.10 and 0.10 < holo < 0.30 and punktzahl < 155000


def test_positionslichter_rechts_gruen_links_rot_und_nicht_wie_codex():
    """#523: Lampen mit Fassung und Kuppel auf der Außenhaut. Das Grün darf nicht als Farbe von Codex gelesen werden."""
    werte = _modell("""
const licht = n => { const o=m.getObjectByName(n), h={}; o.material.emissive.getHSL(h);
  return {z:o.position.z, aussen:Math.max(...punkte(o).map(v => Math.abs(v.z))), ton:h.h*360, klar:o.material.transparent}; };
const h={}; new THREE.Color("#46d17a").getHSL(h);
let fassungen=0; m.traverse(o => { fassungen += o.name === "Lampenfassung"; });
console.log(JSON.stringify({r:licht("Positionslicht rechts"), l:licht("Positionslicht links"), codex:h.h*360, fassungen}));
""")
    assert werte["r"]["z"] > 0 > werte["l"]["z"] and werte["fassungen"] == 2
    assert werte["r"]["klar"] and 0.50 < werte["r"]["aussen"] < 0.54
    assert 150 < werte["r"]["ton"] < 175 and werte["l"]["ton"] < 15
    assert werte["r"]["ton"] - werte["codex"] > 15


def test_orbit_shuttle_leuchtet_satt_in_der_programmfarbe():
    js = _js()
    teil = js[js.index("function szene3dTeil("):js.index("function szene3dBogenBoden(")]
    assert "lichtschein(THREE" in teil and "scheine:scheine" in teil
    assert "lichtTon(ton)" in js[js.index("function szene3dZeichnen("):]
