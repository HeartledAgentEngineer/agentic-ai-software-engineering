"""#200: Projekte ziehen und einklappen, Aufgaben an jede Stelle ziehen, Grenze für gleichzeitige Arbeit."""
from __future__ import annotations

import json
import shutil
import subprocess

import pytest

from orbitdesk import issue_reihenfolge as ir, leitwarte_bindung as lb, leitwarte_orbi as lo, leitwarte_ui, mobile_server, projekt_folge as pf

TOKEN = "p" * 40   # pii-schranke: erlaubt (synthetisches Test-Token)


@pytest.fixture(autouse=True)
def pfad(tmp_path, monkeypatch):
    monkeypatch.setattr(ir, "PFAD", tmp_path / "folge.sqlite")


def _board(*arbeiten):
    return {"themen": [{"thema": p} for p in ("alpha", "beta", "gamma")],
            "worktrees": [{"name": f"wt-{p}", "branch": "", "projekt": ""} for p in ("alpha", "beta", "gamma")],
            "issues": [{"nummer": n, "titel": f"Alpha v0.1.{n}: T", "labels": ["projekt:alpha"], "url": ""} for n in (1, 2, 3, 4)]
            + [{"nummer": 9, "titel": "Beta v0.1.9: T", "labels": ["projekt:beta"], "url": ""}],
            "aktivitaet": [{"thema": p, "harness": "claude"} for p in arbeiten]}


# --- Speicher -------------------------------------------------------------------------------------------

def test_standard_ohne_datei_und_ohne_schreiben():
    assert pf.lesen(_board()) == {"folge": [], "zu": [], "grenze": 3, "arbeiten": 0, "weiter": []}
    assert not ir.PFAD.exists()


def test_ordnen_einklappen_und_grenze_bleiben_gespeichert():
    pf.aendern({"folge": ["beta", "alpha", "gamma"]})
    pf.aendern({"projekt": "alpha", "zu": True})
    pf.aendern({"projekt": "delta", "zu": True})                 # nur eingeklappt: hat keinen festen Platz
    pf.aendern({"grenze": 2})
    pf.aendern({"folge": ["gamma", "beta"]})                     # #438: nicht genannt, behält den Platz
    assert pf.lesen({}) == {"folge": ["gamma", "alpha", "beta"], "zu": ["alpha", "delta"], "grenze": 2, "arbeiten": 0, "weiter": []}
    pf.aendern({"projekt": "alpha", "zu": False})
    assert pf.lesen({})["zu"] == ["delta"]


@pytest.mark.parametrize("anfrage", [{}, [], {"folge": []}, {"folge": "alpha"}, {"folge": ["a", "a"]}, {"folge": ["../x"]}, {"folge": [1]},
                                     {"projekt": "alpha"}, {"projekt": "alpha", "zu": 1}, {"projekt": "", "zu": True},
                                     {"grenze": 0}, {"grenze": 6}, {"grenze": True}, {"grenze": "3"}, {"grenze": 2, "folge": ["a"]}])
def test_ungueltiges_wird_abgelehnt_und_nichts_gespeichert(anfrage):
    with pytest.raises(ValueError):
        pf.aendern(anfrage)
    assert not ir.PFAD.exists()


# --- Aufgaben verschieben --------------------------------------------------------------------------------

@pytest.mark.parametrize("nummer, vor, erwartet", [(4, 1, [4, 1, 2, 3]), (1, None, [2, 3, 4, 1]), (1, 4, [2, 3, 1, 4]), (2, 3, [1, 2, 3, 4])])
def test_aufgabe_an_jede_stelle(nummer, vor, erwartet):
    folge = ir.verschieben(_board(), nummer, vor)
    assert folge["alpha"] == erwartet and folge["beta"] == [9] and ir.lesen(_board())["alpha"] == erwartet


@pytest.mark.parametrize("nummer, vor", [(1, 9), (1, 1), (77, 1), ("1", 2), (1, True)])
def test_fremdes_projekt_und_unbekanntes_werden_abgelehnt(nummer, vor):
    with pytest.raises(ValueError):
        ir.verschieben(_board(), nummer, vor)
    assert ir.lesen(_board())["alpha"] == [1, 2, 3, 4]


def test_laufende_aufgabe_laesst_sich_nicht_verschieben():
    board = _board()
    board["worktrees"][0].update(branch="feat/alpha-t-2", projekt="alpha")
    with pytest.raises(ValueError, match="belegt"):
        ir.verschieben(board, 2, 1)
    assert ir.verschieben(board, 4, 1)["alpha"] == [4, 1, 3]


# --- Grenze -----------------------------------------------------------------------------------------------

def test_grenze_zaehlt_nur_arbeitende_projekte():
    board = _board("beta", "beta")
    board["aktivitaet"] += [{"thema": "gamma", "harness": "codex", "ruht": True}, {"thema": "delta", "harness": ""},
                            {"thema": "eta", "harness": "claude", "bestaetigt": False}]
    assert pf.arbeitende(board) == {"beta"}


def test_grenze_zaehlt_dieselben_projekte_die_die_anzeige_nennt():
    board = {"belegungen": {"alpha": {"status": "aktiv", "harness": "claude"}, "beta": {"status": "unbekannt", "harness": ""}},
             "aktivitaet": [{"thema": "alpha", "harness": "claude"}],
             "chatstand": [{"thema": "gamma", "harness": "codex", "ruht": False}, {"thema": "delta", "harness": "codex", "ruht": True}]}
    assert pf.arbeitende(board) == {"alpha", "gamma"} and pf.lesen(board)["arbeiten"] == 2


def test_unlesbare_ablage_laesst_die_vorgabe_gelten():
    ir.PFAD.write_bytes(b"keine Datenbank" * 100)
    assert pf.sperren(_board("beta", "gamma"))("alpha") == ""
    assert "höchstens 3" in pf.sperren(_board("beta", "gamma", "delta"))("alpha")


def test_volle_grenze_sperrt_den_start_mit_grund_und_laesst_laufende_weiter():
    pf.aendern({"grenze": 2})
    board = _board("beta", "gamma")
    karte = lb.issue_stand(board)["karten"]["1"]
    assert karte["startklar"] is False and "arbeitende Projekte: 2, eingestellt sind höchstens 2" in karte["grund"]
    with pytest.raises(lo.FrageFehler, match="höchstens 2"):
        lo.starten(1, "claude", board=board, vorschlagen_fn=lambda *a: pytest.fail("darf nicht starten"))
    assert pf.sperren(board)("beta") == ""                         # arbeitet schon: nimmt keinen weiteren Platz
    pf.aendern({"grenze": 3})
    assert lb.issue_stand(board)["karten"]["1"]["startklar"] is True


# --- Routen -----------------------------------------------------------------------------------------------

def test_routen_ordnen_und_verschieben(monkeypatch):
    import threading
    import urllib.error
    import urllib.request
    srv = mobile_server.OrbitDeskWebServer("127.0.0.1", 0, token=TOKEN, status_fn=lambda: {"themen": []}, board_fn=_board)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def post(pfad, body, token=TOKEN):
        req = urllib.request.Request(f"http://127.0.0.1:{srv.server_address[1]}{pfad}", data=json.dumps(body).encode(), method="POST",
                                     headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
        try:
            with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=5) as a:
                return a.status, json.loads(a.read())
        except urllib.error.HTTPError as fehler:
            return fehler.code, json.loads(fehler.read() or b"{}")

    try:
        assert post("/api/projekt/folge", {"folge": ["beta", "alpha"]})[1]["projektfolge"]["folge"] == ["beta", "alpha"]
        assert post("/api/projekt/folge", {"grenze": 9})[0] == 400
        assert post("/api/projekt/folge", {"grenze": 2}, token="falsch")[0] == 401
        assert post("/api/issue/folge", {"nummer": 4, "vor": 1})[1]["reihenfolge"]["alpha"] == [4, 1, 2, 3]
        assert post("/api/issue/folge", {"vorher": 4, "nachher": 1})[1]["reihenfolge"]["alpha"] == [1, 4, 2, 3]
        assert post("/api/issue/folge", {"nummer": 4, "vor": 9})[0] == 409
        assert srv.leitwartenstand()["projektfolge"]["folge"] == ["beta", "alpha"]
    finally:
        srv.shutdown()
        srv.server_close()


# --- Oberfläche --------------------------------------------------------------------------------------------

def test_neue_stelle_beim_ziehen():
    node = shutil.which("node")
    if node is None:
        pytest.skip("node fehlt")
    js = leitwarte_ui.render_js()
    start = js.index("  function anStelle(")
    code = js[start:js.index("\n  }", start) + 4] + """
console.log(JSON.stringify([anStelle(["a","b","c"], "c", "a", false), anStelle(["a","b","c"], "a", "b", true),
  anStelle(["a","b","c"], "a", "c", true), anStelle(["a","b"], "a", "weg", true)]));"""
    r = subprocess.run([node, "-"], input=code, capture_output=True, encoding="utf-8", timeout=20)
    assert r.returncode == 0, r.stderr[-500:]
    assert json.loads(r.stdout) == [["c", "a", "b"], ["b", "a", "c"], ["b", "c", "a"], ["a", "b"]]


def test_oberflaeche_ziehen_einklappen_tastatur_und_ueberblick():
    html, js = leitwarte_ui.render_html(), leitwarte_ui.render_js()
    assert 'id="issue-ueberblick"' in html
    dock = js[js.index("  function dockZeigen("):]
    assert "if (ziehen) { return; }" in dock[:200]                 # die Liste springt nicht unter der Maus weg
    for teil in ('"aria-expanded"', "ev.altKey", "projektRang(a.p) - projektRang(b.p)", '"Projekte gleichzeitig"', '" von höchstens "'):
        assert teil in js, teil


def test_alter_oder_unvollstaendiger_stand_klappt_nichts_um():
    """#528: Der letzte Klick gilt, bis der Server ihn bestätigt hat."""
    node = shutil.which("node")
    if node is None:
        pytest.skip("node fehlt")
    js = leitwarte_ui.render_js()
    code = "var board = { projektfolge: { zu: [] } }, warten = [], meldung = '';" + """
function token() { return ""; } function dockZeigen() {} function fehlerZeigen(t) { meldung = t; }
function fetch() { return new Promise(function (gut) { warten.push(function (ok, x) { gut({ ok: ok, json: function () { return Promise.resolve(x); } }); }); }); }
function ruhe() { return new Promise(function (r) { setTimeout(r, 5); }); }
""" + js[js.index("  var folgeLauf ="):js.index("  function anStelle(")] + """
function holen(seit, b) { board = folgeBewahren(b, board, seit); return JSON.stringify(board.projektfolge.zu); }
function klick(zu) { var vorher = board.projektfolge; board.projektfolge = { zu: zu }; folgeSenden("/x", {}, "projektfolge", vorher); }
(async function () {
  var aus = [], seit = Object.assign({}, folgeLauf);
  klick(["a"]);
  aus.push(holen(seit, { projektfolge: { zu: [] } }));                        // vor dem Klick abgerufen
  aus.push(holen(Object.assign({}, folgeLauf), { projektfolge: { zu: [] } }));   // Speichern läuft noch
  warten.shift()(true, { projektfolge: { zu: ["a"] } }); await ruhe();
  aus.push(holen(seit, { projektfolge: { zu: [] } }));                        // alter Stand kommt erst nach der Bestätigung
  aus.push(holen(Object.assign({}, folgeLauf), {}));                          // Einstellung fehlt in der Antwort
  aus.push(holen(Object.assign({}, folgeLauf), { projektfolge: { zu: ["b"] } }));   // anderes Gerät hat geändert
  klick(["a", "b"]); klick(["a"]);
  warten.shift()(true, { projektfolge: { zu: ["a", "b"] } }); await ruhe();
  aus.push(JSON.stringify(board.projektfolge.zu));                            // überholte Antwort
  warten.shift()(true, { projektfolge: { zu: ["a"] } }); await ruhe();
  klick([]); warten.shift()(false, { fehler: "gesperrt" }); await ruhe();
  aus.push(JSON.stringify(board.projektfolge.zu), meldung);                   // Fehler stellt zurück
  console.log(JSON.stringify(aus));
})();"""
    r = subprocess.run([node, "-"], input=code, capture_output=True, encoding="utf-8", timeout=20)
    assert r.returncode == 0, r.stderr[-500:]
    assert json.loads(r.stdout) == ['["a"]', '["a"]', '["a"]', '["a"]', '["b"]', '["a"]', '["a"]', "gesperrt"]
    assert "boardUebernehmen(folgeBewahren(b, board, seit))" in js
