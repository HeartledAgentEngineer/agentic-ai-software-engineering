"""#434: Knopf „Aktualisieren“ am Pult und die Ursache des veralteten Stands."""
from __future__ import annotations

import json
import shutil
import subprocess
import threading
from pathlib import Path

import pytest

from orbitdesk import leitwarte_daten as ld, leitwarte_ui

REPO = Path(".")


def _runner(antworten):
    def lauf(befehl, cwd):
        if befehl[0] == "gh":
            return antworten(befehl)
        return ""
    return lauf


@pytest.fixture(autouse=True)
def _leer(monkeypatch, tmp_path):
    monkeypatch.setenv("ORBITDESK_DATEN", str(tmp_path))
    monkeypatch.setattr(ld, "_sichern", lambda *a: None)
    monkeypatch.setattr(ld, "_gesichert", lambda *a: None)
    ld._cache.clear()
    yield
    ld._cache.clear()


def test_verwerfen_fragt_github_neu_und_behaelt_den_alten_stand_bei_stoerung():
    rufe = []

    def antworten(befehl):
        rufe.append(befehl[1])
        if len(rufe) > 3:
            raise OSError("keine Verbindung")
        return json.dumps([dict(number=len(rufe), title="T", headRefName="feat/a-1")])

    runner, uhr = _runner(antworten), (lambda: 100.0)
    lesen = lambda: [p["number"] for p in ld._gh_json("pr", "number", REPO, runner, uhr)]  # noqa: E731
    assert lesen() == [1] and lesen() == [1] and len(rufe) == 1
    ld.github_verwerfen(REPO)
    assert lesen() == [2]
    ld.github_verwerfen(REPO)
    lesen()
    ld.github_verwerfen(REPO)
    assert lesen() == [3], "GitHub fehlt: der letzte Stand bleibt"
    ld.github_verwerfen(Path("anderes"))


def test_mehrere_klicks_sind_ein_lauf_und_ein_alter_lauf_zaehlt_nicht():
    tor, begonnen, laeufe = threading.Event(), threading.Event(), []

    def lesen():
        laeufe.append(len(laeufe) + 1)
        begonnen.set()
        tor.wait(5)
        return {"n": laeufe[-1]}

    v = ld.Vorhalter(lesen)
    v.vorwaermen()                              # dieser Lauf begann vor dem Klick
    assert begonnen.wait(5)
    vorher, ergebnis = [], []
    klicks = [threading.Thread(target=lambda: ergebnis.append(v.neu(lambda: vorher.append(1)))) for _ in range(4)]
    for k in klicks:
        k.start()
    while v._neu is None:
        pass
    threading.Timer(0.2, tor.set).start()
    for k in klicks:
        k.join(5)
    assert ergebnis == [True] * 4 and vorher == [1]
    assert len(laeufe) == 2 and v.holen()["n"] == 2


def test_gescheiterter_lauf_laesst_den_alten_stand_stehen():
    folge = iter([{"n": 1}])
    v = ld.Vorhalter(lambda: next(folge))
    assert v.holen()["n"] == 1
    assert v.neu() is False and v.holen()["n"] == 1 and v._neu is None


def _node(code: str):
    node = shutil.which("node")
    if not node:
        pytest.skip("node fehlt")
    r = subprocess.run([node, "-"], input=code, capture_output=True, encoding="utf-8", timeout=20)
    assert r.returncode == 0, r.stderr[-1500:]
    return json.loads(r.stdout)


def test_stand_bleibt_unter_einer_minute_ohne_dauerabruf():
    js = leitwarte_ui.render_js()
    planen = js[js.index("  var ladenUhr = null"):js.index('  document.addEventListener("visibilitychange", function () { if (!document.hidden && board)')]
    erg = _node("""
var jetzt = 0, naechster = 0, laden = 0; function clearTimeout() {} function setTimeout(f, ms) { naechster = ms; }
""" + planen + """
// Nachbildung des Servers: alter Stand sofort, Erneuerung im Hintergrund dauert DAUER Sekunden.
var e = [6, 18].map(function (dauer) {
  var stand = 0, fertig = null, hoechst = 0, abrufe = 0; jetzt = 0; ladenKurz = 0;
  while (jetzt < 3600) {
    if (fertig !== null && jetzt >= fertig) { stand = fertig; fertig = null; }
    var alter = jetzt - stand; abrufe++;
    if (alter > 20 && fertig === null) { fertig = jetzt + dauer; }
    ladenPlanen(alter); hoechst = Math.max(hoechst, alter + naechster / 1000); jetzt += naechster / 1000;
  }
  return [hoechst, abrufe];
});
console.log(JSON.stringify(e));""")
    for hoechst, abrufe in erg:
        assert hoechst < 60 and abrufe < 3600 / 5


def test_knopf_zeigt_arbeit_uhrzeit_und_fehlendes_github():
    js = leitwarte_ui.render_js()
    teil = js[js.index("  var standNeuLaeuft = false;"):js.index("  function boardUebernehmen(b) {")]
    erg = _node("""
var board = null, meldung = [], k = { klassen: {}, classList: { toggle(n, an) { k.klassen[n] = an; } }, addEventListener(n, f) { this.klick = f; } };
var el = () => k, uhrzeit = () => "08:31", token = () => "t", fehlerZeigen = t => meldung.push(t), rufe = 0, antwort;
var folgeLauf = {}, folgeBewahren = b => b, boardUebernehmen = b => { board = b; standKnopfZeigen(); };
var fetch = (url, o) => { rufe++; return new Promise(f => setTimeout(() => f({ ok: true, json: async () => antwort }), 5)); };
""" + teil + """
(async function () {
  var e = []; antwort = { neu_gelesen: true, stand_alter_s: 0, fehler: [] };
  k.klick(); k.klick(); k.klick(); e.push(k.textContent, k.disabled); await new Promise(f => setTimeout(f, 30));
  e.push(rufe, k.textContent, k.disabled, meldung.length);
  antwort = { neu_gelesen: true, stand_alter_s: 0, fehler: ["prs: TimeoutExpired"] }; k.klick(); await new Promise(f => setTimeout(f, 30));
  e.push(k.textContent, k.klassen.warn, meldung[0].split(".")[0]); console.log(JSON.stringify(e));
})();""")
    assert erg == ["↻ liest neu …", True, 1, "↻ Stand 08:31", False, 0, "↻ Stand 08:31 · ohne GitHub", True, "GitHub antwortet nicht"]
