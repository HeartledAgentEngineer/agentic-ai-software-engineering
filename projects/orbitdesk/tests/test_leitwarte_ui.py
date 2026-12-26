"""Tests für die Kosmos-Seite der Web-Leitwarte (Issue #402, Epic #383)."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from orbitdesk import leitwarte_ui, mobile_server


def _anfrage(url: str, token: str | None = None) -> tuple[int, dict[str, str], bytes]:
    kopf = {"Authorization": f"Bearer {token}"} if token else {}
    oeffner = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with oeffner.open(urllib.request.Request(url, headers=kopf), timeout=5) as antwort:
            return antwort.status, dict(antwort.headers.items()), antwort.read()
    except urllib.error.HTTPError as fehler:
        return fehler.code, dict(fehler.headers.items()), fehler.read()


@pytest.fixture()
def server(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr("orbitdesk.signale.daten_ordner", lambda: tmp_path)
    token = "t" * 40
    board = {"themen": [{"thema": "orbitdesk", "master": "claude"}], "worktrees": [], "prs": [], "issues": [],
             "wechsel": [], "sensibel_anzahl": 0, "fehler": []}
    srv = mobile_server.server_erstellen("127.0.0.1", 0, token=token, status_fn=lambda: {},
                                         board_fn=lambda: board, zustellen_async=False)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", token
    srv.shutdown()
    srv.server_close()
    thread.join(timeout=2)


def test_seite_und_skript_mit_csp_ohne_inline_skript(server):
    url, _ = server
    status, kopf, roh = _anfrage(url + "/leitwarte")
    html = roh.decode("utf-8")
    assert status == 200 and "script-src 'self'" in kopf["Content-Security-Policy"]
    assert '<script src="/leitwarte.js?v=20261222A"></script>' in html
    assert not re.search(r"<script(?![^>]*\bsrc=)", html)          # kein Inline-Skript
    status, kopf, roh = _anfrage(url + "/leitwarte.js")
    assert status == 200 and kopf["Content-Type"].startswith("application/javascript")
    assert roh.decode("utf-8") == leitwarte_ui.render_js()


def test_board_nur_mit_token(server):
    url, token = server
    assert _anfrage(url + "/api/board")[0] == 401
    status, _, roh = _anfrage(url + "/api/board", token=token)
    assert status == 200 and b"orbitdesk" in roh


def test_skript_setzt_nur_text_und_laedt_nichts_fremdes():
    js = leitwarte_ui.render_js()
    assert "innerHTML" not in js and "outerHTML" not in js and "eval(" not in js
    assert re.findall(r"https?://", js) == []                        # kein CDN, keine fremden Adressen
    assert 'fetch("/api/board"' in js and "sessionStorage" in js


@pytest.mark.skipif(shutil.which("node") is None, reason="node nicht installiert")
def test_skript_ist_gueltiges_javascript(tmp_path: Path):
    datei = tmp_path / "leitwarte.js"
    datei.write_text(leitwarte_ui.render_js(), encoding="utf-8")
    lauf = subprocess.run(["node", "--check", str(datei)], capture_output=True, text=True, timeout=60)
    assert lauf.returncode == 0, lauf.stderr


def test_lokale_hangar_und_shuttle_assets(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr("orbitdesk.signale.daten_ordner", lambda: tmp_path)
    token = "t" * 40
    srv = mobile_server.server_erstellen("127.0.0.1", 0, token=token, status_fn=lambda: {}, board_fn=lambda: {},
                                         zustellen_async=False)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    try:
        basis = f"http://127.0.0.1:{srv.server_address[1]}"
        assert _anfrage(basis + "/assets/hangar.jpg")[0] == 404
        assert _anfrage(basis + "/assets/shuttle.png")[0] == 404
        assert _anfrage(basis + "/assets/../secret.txt")[0] == 404

        assets = tmp_path / "assets"
        assets.mkdir()
        (assets / "hangar.jpg").write_bytes(b"\xff\xd8\xff\xd9")
        (assets / "shuttle.png").write_bytes(b"\x89PNG\r\n\x1a\n")

        status, kopf, roh = _anfrage(basis + "/assets/hangar.jpg")
        assert status == 200 and kopf["Content-Type"] == "image/jpeg" and roh == b"\xff\xd8\xff\xd9"
        assert "img-src 'self'" in kopf["Content-Security-Policy"]

        status2, kopf2, roh2 = _anfrage(basis + "/assets/shuttle.png")
        assert status2 == 200 and kopf2["Content-Type"] == "image/png" and roh2.startswith(b"\x89PNG")
    finally:
        srv.shutdown()
        srv.server_close()
        thread.join(timeout=2)


def test_panorama_layout_qhd_skalierung_und_funkspruch():
    html = leitwarte_ui.render_html()
    js = leitwarte_ui.render_js()
    # QHD-/FHD-Skalierung, kompakte Kopfleiste, Antigravity doppelt breit, Dropdown statt Scrollleiste, Schaufensterrepo
    assert "width:min(1560px, calc(100vw - 300px))" in html
    assert "grid-template-columns:1fr 1fr 2fr 1fr" in html
    assert 'id="projekt-wahl"' in html
    assert 'id="schaufenster-box"' in html and 'id="sf-update"' in html
    assert 'id="laufend-toggle"' in html and 'id="dock-laufend"' in html
    # Funkspruch-Plaketten, Richtungskorrektur, farbloses Limit-Treiben & Turnaround-Knopf
    assert "funkspruchPlakette" in js and "plakettenAuswahl" in js
    assert "grayscale(1)" in js
    assert "Manuell übergeben" in js and "Worktree aufräumen & nächste Runde" in js
    assert "kont-balken-grid" in js


def test_api_version_und_auto_reload():
    from orbitdesk import __version__

    token = "v" * 40
    srv = mobile_server.server_erstellen("127.0.0.1", 0, token=token, status_fn=lambda: {}, board_fn=lambda: {},
                                         zustellen_async=False)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    try:
        basis = f"http://127.0.0.1:{srv.server_address[1]}"
        assert _anfrage(basis + "/api/version")[0] == 401
        status, _kopf, roh = _anfrage(basis + "/api/version", token=token)
        daten = json.loads(roh.decode("utf-8"))
        assert status == 200
        assert daten["version"] == __version__
        assert len(daten["start_id"]) == 12
    finally:
        srv.shutdown()
        srv.server_close()
        thread.join(timeout=2)

    js = leitwarte_ui.render_js()
    assert "versionPruefen" in js and '"/api/version"' in js and "location.reload()" in js


def test_hangar_ohne_zusaetzliche_sternschicht():
    from orbitdesk import leitwarte_ui
    js = leitwarte_ui.render_js()
    assert 'hangarBild.src = "/assets/hangar.jpg"' in js
    assert "shuttleModell(THREE,true)" in js and "shuttleModell(THREE,false)" in js
    assert "kondensstreifenZeichnen(" in js and "duesenPositionen(" in js
    assert "sterne.push(" not in js and "sterne.forEach(" not in js
    assert "sternGeo" not in js and "new THREE.Points(" not in js


def test_letzter_nachtrag_liest_beleg_beim_klick():
    """Browserprobe #341: Die Detailkarte entsteht vor dem Versand; ein beim Zeichnen gemerkter Beleg ist danach veraltet
    und überschrieb beim Wiederaufruf den neuen. Der Knopf muss den Beleg erst beim Klick aus sessionStorage lesen."""
    from orbitdesk import leitwarte_ui
    js = leitwarte_ui.render_js()
    assert "ansehen.onclick = function () { nachtragOeffnen(z, id); };" not in js
    assert "nachtragOeffnen(z, belegJetzt(z) || id)" in js
