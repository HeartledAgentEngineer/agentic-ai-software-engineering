"""Tests: Shuttle zeigt mit dem Triebwerk nach hinten (#194)."""


def _js():
    from orbitdesk import leitwarte_ui
    return leitwarte_ui.render_js()


def test_2d_triebwerk_leuchtet_hinten():
    js = _js()
    assert "cx.ellipse(-13.2 * g, gy * g" in js
    assert "cx.ellipse(0.4 * g, gy * g" not in js


def test_3d_triebwerk_leuchtet_hinten():
    """Die echten Kegel müssen vom Düsenaustritt bis zur Spitze rückwärts zeigen."""
    import shutil
    import subprocess
    from pathlib import Path

    import pytest
    from orbitdesk import leitwarte_ui

    js = _js()
    assert "strahl.position.set(-1.8,DUESE_Y,z)" in js
    node = shutil.which("node")
    if not node:
        pytest.skip("Für den Geometrietest ist Node.js erforderlich")
    vendor = Path(leitwarte_ui.__file__).parent / "vendor"
    # Echte Modell-, Flug- und Szenenfunktionen mit der mitgelieferten Three.js
    # ausführen. Nur die Ausgabe auf den Bildschirm wird ersetzt.
    modell = js[js.index("function shuttleModell("):js.index("// Eigene Kamera")]
    szene = js[js.index("function szene3dFarbwert("):js.index("function orbitZielPunkt(")]
    probe = """
const THREE = require('./three.min.js'), assert = require('node:assert/strict');
const farbe = () => '#16b777', el = () => ({style:{}}), orbitBanking = () => -0.31, bewegungRuhig = () => false;
const szene3d = {szene:new THREE.Scene(), kamera:new THREE.PerspectiveCamera(),
    renderer:{render(){}}, ringe:{}, teile:{}};
const szene3dRect={x:0,y:0,w:100,h:100,dpr:1,foto:false}, hangarFotoBereit=false, hoverShuttle=null;
const FELD_AUS=0.1, FELD_EIN=0.9;
const szene3dBahnKurve=()=>({getTangent:()=>kurs.clone(), getPoint:()=>new THREE.Vector3()});
let punkt, limit=false, kurs=new THREE.Vector3(1,0,0);
const kehreLage=k=>k;
const szene3dWeltPunkt=()=>punkt.clone(), ohneTreibstoff=()=>limit;
let ton='#46d17a'; const lichtFarbe=()=>limit?'':ton;
const s={kennung:'probe',fort:0.5,phase:0}, rect={x:0,y:0,w:100,h:100};
// #423: Der Kurs kommt aus der Bahn und der Kehre; nach links (gier = PI) gilt die Gegenrichtung.
let jetzt=1000;
punkt=new THREE.Vector3(0,0,0);
szene3dZeichnen(jetzt,rect,[s],1);
for(const [links,...xyz] of [[0,1,0,0],[1,1,0,0],[1,1,0.3,0.5],[0,1,0.4,-1.5]]) {
    kurs=new THREE.Vector3(...xyz).normalize();
    s.orbit=links ? {kehre:{p:0.5,dx:0,dz:0,gier:Math.PI,tiefe:0,flach:true}} : null;
    const v=kurs.clone().multiplyScalar(links ? -1 : 1);
    // #602: Im Stand liegt es waagerecht, egal wie schräg die Bahn dort ist. Erst im Flug folgt es ihr.
    for(let i=0;i<90;i++) { jetzt+=33; szene3dZeichnen(jetzt,rect,[s],1); }
    const nase=new THREE.Vector3(1,0,0).applyQuaternion(szene3d.teile.probe.gruppe.quaternion);
    assert.ok(Math.abs(nase.y)<0.01 && Math.abs(nase.z)<0.01, 'im Stand waagerecht');
    for(let i=0;i<90;i++) { jetzt+=33; punkt.addScaledVector(v,0.033); szene3dZeichnen(jetzt,rect,[s],1); }
    const teil=szene3d.teile.probe, gruppe=teil.gruppe;
    gruppe.updateMatrixWorld(true);
    const jets=gruppe.children.filter(m=>m.material===teil.duese);
    assert.deepEqual(jets.map(m=>m.position.z),[-DUESE_Z,DUESE_Z]);
    {
        assert.ok(teil.duese.uniforms.staerke.value>0);
        for(const m of jets) {
            const h=m.geometry.parameters.height/2;
            const start=m.localToWorld(new THREE.Vector3(0,-h,0));
            const ende=m.localToWorld(new THREE.Vector3(0,h,0));
            const duese=gruppe.localToWorld(new THREE.Vector3(-1,DUESE_Y,m.position.z));
            assert.ok(start.distanceTo(duese)<1e-6);
            assert.ok(ende.sub(start).normalize().dot(v)<-0.999);
        }
    }
}
limit=true;
punkt=new THREE.Vector3(1,1,1);
szene3dZeichnen(0,rect,[s],1);
assert.equal(szene3d.teile.probe.duese.uniforms.staerke.value,0);
for(const m of szene3d.teile.probe.materialien) {
    assert.equal(m.mat.color.getHSL({}).s,0);
    assert.equal(m.mat.emissiveIntensity,0);
}
limit=false;
szene3dZeichnen(0,rect,[s],1);
assert.ok(szene3d.teile.probe.materialien.every(m=>m.mat.name==='Licht' || m.mat.color.equals(m.farbe)));
// #443: Triebwerk und Lichter tragen die Programmfarbe; ohne arbeitendes Programm sind sie aus.
const licht=szene3d.teile.probe.materialien.find(m=>m.mat.name==='Licht').mat;
const satt=(f,soll)=>{const a=f.getHSL({}), b=new THREE.Color(soll).getHSL({}); assert.ok(Math.abs(a.h-b.h)<0.01 && a.s>0.99);};      // #523: gleicher Farbton, volle Sättigung
satt(licht.emissive,'#46d17a'); satt(szene3d.teile.probe.duese.uniforms.ton.value,'#46d17a');
assert.equal(szene3d.teile.probe.scheine.length,6); for(const l of szene3d.teile.probe.scheine) { satt(l.mat.color,'#46d17a'); } assert.ok(licht.emissiveIntensity>0);
ton='#5fb0ff'; szene3dZeichnen(0,rect,[s],1);
satt(licht.emissive,'#5fb0ff');
ton=''; for(let i=0;i<60;i++) szene3dZeichnen(jetzt+=33,rect,[s],1);
assert.equal(licht.emissiveIntensity,0); assert.ok(szene3d.teile.probe.duese.uniforms.staerke.value<0.01);
assert.ok(szene3d.teile.probe.scheine.every(l=>l.mat.opacity<0.01));
szene3dZeichnen(0,rect,[],1);
assert.equal(Object.keys(szene3d.teile).length,0);
"""
    subprocess.run([node, "-"], input=(modell + szene + probe).encode(),
                   cwd=vendor, check=True, timeout=60)
