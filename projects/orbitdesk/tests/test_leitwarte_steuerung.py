"""#111: Steuerung im Glaspult – dieselben Schaltaktionen wie Tk/Tray, zweistufig, Routen nur am PC."""
from __future__ import annotations

import json
import shutil
import subprocess
import threading
import urllib.error
import urllib.request
from dataclasses import replace
from pathlib import Path

import pytest

from orbitdesk import anzeige, leitwarte_steuerung as ls, leitwarte_ui, mobile_server, modi
from orbitdesk import uebersicht_modell as um

TOKEN = "s" * 40   # pii-schranke: erlaubt (synthetisches Test-Token)


def _zeile(thema: str, master: str = "kontingent") -> um.ThemaZeile:
    return um.ThemaZeile(thema=thema, master=um.MASTER_TEXTE[master], besitz="", pruefer="Automatisch",
                         ausfuehrer="Workflow", auto="", master_wert=master)


def _snap(tmp_path: Path, **felder) -> um.Uebersicht:
    (tmp_path / ".git").mkdir(exist_ok=True)       # schreibbares Repo wie im Hauptarbeitsbaum
    basis = replace(um.leer("test"), automatik=False, kaskade_rueckweg=False, schwelle=97, repo=tmp_path,
                    schreiben=True, schreib_hinweis="", wechsel_pruefbar=True,
                    themen=(_zeile("orbitdesk"), _zeile("typefree", "claude")))
    return replace(basis, **felder)


def test_stand_liefert_schalter_wahl_und_themen(tmp_path):
    stand = ls.stand(lambda: _snap(tmp_path))
    assert stand["automatik"] is False and stand["schwelle"] == 97 and stand["schwellen"] == list(anzeige.SCHWELLEN)
    assert [w["wert"] for w in stand["wahl"]["master"]] == list(um.MASTER_WERTE)
    assert [(t["thema"], t["master_wert"]) for t in stand["themen"]] == [("orbitdesk", "kontingent"),
                                                                        ("typefree", "claude")]
    json.dumps(stand)                                  # muss als JSON auslieferbar sein


def test_automatik_erst_rueckfrage_dann_nach_ja_geschrieben(tmp_path):
    aufnehmen = lambda: _snap(tmp_path, automatik=anzeige.automatik_an())   # noqa: E731 - frischer Stand je Aufruf
    frage = ls.ausfuehren({"art": "automatik", "wert": True}, aufnehmen)
    assert frage["wartet"] is True and "Automatik einschalten" in frage["frage"]
    assert anzeige.automatik_an() is False             # Rückfrage schreibt nichts
    fertig = ls.ausfuehren({"art": "automatik", "wert": True, "bestaetigt": True}, aufnehmen)
    assert fertig["ok"] is True and fertig["wartet"] is False and anzeige.automatik_an() is True
    with pytest.raises(ls.SteuerFehler, match="schon an"):
        ls.ausfuehren({"art": "automatik", "wert": True, "bestaetigt": True}, aufnehmen)


def test_schwelle_nur_erlaubte_werte(tmp_path):
    aufnehmen = lambda: _snap(tmp_path, schwelle=anzeige.schwelle())   # noqa: E731
    with pytest.raises(ls.SteuerFehler, match="Schwelle"):
        ls.ausfuehren({"art": "schwelle", "wert": 42, "bestaetigt": True}, aufnehmen)
    assert ls.ausfuehren({"art": "schwelle", "wert": 90, "bestaetigt": True}, aufnehmen)["ok"] is True
    assert anzeige.schwelle() == 90


def test_master_je_thema_nutzt_master_setzen(tmp_path, monkeypatch):
    aufrufe = []
    monkeypatch.setattr(modi, "master_setzen", lambda thema, wert, **kw: aufrufe.append((thema, wert)))
    frage = ls.ausfuehren({"art": "master", "thema": "orbitdesk", "wert": "codex"}, lambda: _snap(tmp_path))
    assert "auf Codex stellen" in frage["frage"] and aufrufe == []
    fertig = ls.ausfuehren({"art": "master", "thema": "orbitdesk", "wert": "codex", "bestaetigt": True},
                           lambda: _snap(tmp_path))
    assert fertig["ok"] is True and aufrufe == [("orbitdesk", "codex")]


def test_themen_gesperrt_bei_laufender_uebergabe_oder_unpruefbarem_register(tmp_path, monkeypatch):
    monkeypatch.setattr(modi, "master_setzen", lambda *a, **kw: pytest.fail("darf nicht schreiben"))
    anfrage = {"art": "master", "thema": "orbitdesk", "wert": "codex", "bestaetigt": True}
    with pytest.raises(ls.SteuerFehler, match="Übergabe läuft"):
        ls.ausfuehren(anfrage, lambda: _snap(tmp_path, wechsel_themen=("orbitdesk",)))
    with pytest.raises(ls.SteuerFehler, match="nicht prüfbar"):
        ls.ausfuehren(anfrage, lambda: _snap(tmp_path, wechsel_pruefbar=False))


def test_unbekannt_und_ungueltig_werden_abgelehnt(tmp_path):
    aufnehmen = lambda: _snap(tmp_path)   # noqa: E731
    for anfrage, muster in (({"art": "loeschen"}, "Unbekannte Aktion"),
                            ({"art": "master", "thema": "gibtsnicht", "wert": "codex"}, "nicht bekannt"),
                            ({"art": "master", "thema": "orbitdesk", "wert": "ki"}, "Unbekannte Masterrolle"),
                            ({"art": "alle", "wert": "alles"}, "Sammelaktion"),
                            ({"art": "automatik", "wert": "ja"}, "true/false")):
        with pytest.raises(ls.SteuerFehler, match=muster):
            ls.ausfuehren(anfrage, aufnehmen)


# --- Routen ---------------------------------------------------------------------------------------------

@pytest.fixture()
def server():
    anfragen = []
    srv = mobile_server.OrbitDeskWebServer(
        "127.0.0.1", 0, token=TOKEN, status_fn=lambda: {"themen": []}, board_fn=lambda: {},
        steuerung_stand_fn=lambda: {"automatik": False},
        steuerung_fn=lambda body: anfragen.append(body) or {"wartet": True, "frage": "Sicher?"})
    faden = threading.Thread(target=srv.serve_forever, daemon=True)
    faden.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", anfragen
    srv.shutdown()
    srv.server_close()


def _rufen(url, methode="GET", body=None, token: str | None = TOKEN, kopf=None):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    if body is not None:
        headers["Content-Type"] = "application/json"
    headers.update(kopf or {})
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None,
                                 headers=headers, method=methode)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=5) as antwort:
            return antwort.status, json.loads(antwort.read() or b"{}")
    except urllib.error.HTTPError as fehler:
        return fehler.code, json.loads(fehler.read() or b"{}")


def test_routen_lesen_und_rueckfrage(server):
    basis, anfragen = server
    assert _rufen(basis + "/api/steuerung") == (200, {"automatik": False})
    code, antwort = _rufen(basis + "/api/steuerung", "POST", {"art": "automatik", "wert": True})
    assert code == 200 and antwort["frage"] == "Sicher?" and anfragen == [{"art": "automatik", "wert": True}]


def test_routen_schuetzen_token_origin_und_pc(server, monkeypatch):
    basis, anfragen = server
    assert _rufen(basis + "/api/steuerung", token=None)[0] == 401
    assert _rufen(basis + "/api/steuerung", "POST", {"art": "automatik"}, token=None)[0] == 401
    assert _rufen(basis + "/api/steuerung", "POST", {"art": "automatik"},
                  kopf={"Origin": "http://fremd.example"})[0] == 403
    monkeypatch.setattr(mobile_server._OrbitDeskHandler, "_vom_pc", lambda self: False)   # z. B. Handy im Netz
    assert _rufen(basis + "/api/steuerung", "POST", {"art": "automatik"})[0] == 403
    assert anfragen == []


def test_steuerfehler_wird_400(monkeypatch):
    srv = mobile_server.OrbitDeskWebServer(
        "127.0.0.1", 0, token=TOKEN, status_fn=lambda: {"themen": []}, board_fn=lambda: {},
        steuerung_fn=lambda body: (_ for _ in ()).throw(ls.SteuerFehler("Automatik ist schon an.")))
    faden = threading.Thread(target=srv.serve_forever, daemon=True)
    faden.start()
    try:
        code, antwort = _rufen(f"http://127.0.0.1:{srv.server_address[1]}/api/steuerung", "POST", {"art": "automatik"})
        assert code == 400 and antwort["fehler"] == "Automatik ist schon an."
    finally:
        srv.shutdown()
        srv.server_close()


# --- Oberfläche -----------------------------------------------------------------------------------------

def test_oberflaeche_hat_steuerkarte_und_limit_frage():
    html, js = leitwarte_ui.render_html(), leitwarte_ui.render_js()
    assert 'id="steuerung-knopf"' in html
    for name in ("function steuerungOeffnen(", "function steuerAktion(", "function limitFrage(", "/api/steuerung"):
        assert name in js, name


def test_js_syntax():
    node = shutil.which("node")
    if node is None:
        pytest.skip("node fehlt")
    subprocess.run([node, "--check", "-"], input=leitwarte_ui.render_js(), text=True, encoding="utf-8", check=True,
                   capture_output=True)


def test_frueh_abgewiesener_post_liest_den_inhalt_und_antwortet_sauber(server):
    # Abweisung vor dem Lesen des Inhalts setzte unter Windows die Verbindung zurück (WinError 10053/10054)
    basis, anfragen = server
    gross = {"art": "automatik", "fueller": "x" * (mobile_server.MAX_BODY_BYTES - 100)}
    for _ in range(20):    # vor dem Fix bei 150 Wiederholungen 3 von 3 Läufen rot
        assert _rufen(basis + "/api/steuerung", "POST", gross, token=None)[0] == 401
        assert _rufen(basis + "/api/steuerung", "POST", gross, kopf={"Origin": "http://fremd.example"})[0] == 403
    assert anfragen == []


def test_stand_wird_vorgehalten_und_nach_bestaetigter_aktion_erneuert():
    srv = mobile_server.OrbitDeskWebServer(
        "127.0.0.1", 0, token=TOKEN, status_fn=lambda: {"themen": []}, board_fn=lambda: {},
        steuerung_fn=lambda body: {"wartet": not body.get("bestaetigt"), "ok": True})
    assert srv.steuerung_vorhalter is not None and srv.steuerung_stand_fn == srv.steuerung_vorhalter.holen

    class Zaehler:
        laeufe = 0

        def vorwaermen(self):
            Zaehler.laeufe += 1

    srv.steuerung_vorhalter = Zaehler()
    faden = threading.Thread(target=srv.serve_forever, daemon=True)
    faden.start()
    try:
        url = f"http://127.0.0.1:{srv.server_address[1]}/api/steuerung"
        assert _rufen(url, "POST", {"art": "automatik", "wert": True})[0] == 200
        assert Zaehler.laeufe == 0                      # Rückfrage ändert nichts
        assert _rufen(url, "POST", {"art": "automatik", "wert": True, "bestaetigt": True})[0] == 200
        assert Zaehler.laeufe == 1
    finally:
        srv.shutdown()
        srv.server_close()


def test_warnungen_nennen_datenschutz_nur_als_anzahl(tmp_path):
    from dataclasses import replace
    from orbitdesk import uebersicht_modell as um
    snap = replace(um.leer("test"), hinweise=(
        "Hinweis (Datenschutz): Sensibles Thema 'geheim-a' steht auf agy statt hermes",
        "Hinweis (Datenschutz): Sensibles Thema 'geheim-b' steht auf claude statt hermes",
        "Hinweis: Themenprofile unlesbar", "Gemerkt: 3 Themen"))
    texte = ls.warnungen(snap)
    assert texte == ["Datenschutz: 2 sensible Projekte stehen nicht auf Hermes. Bitte unten beim Projekt ändern.",
                     "Themenprofile unlesbar"]
    assert ls.stand(lambda: snap, lambda: [], lambda: {})["warnungen"] == texte
    assert "d.warnungen" in leitwarte_ui.render_js()
