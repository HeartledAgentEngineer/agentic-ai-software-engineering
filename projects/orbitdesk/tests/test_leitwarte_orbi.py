"""Tests für den Orbi-Seitenchat der Web-Leitwarte (Issue #407, Epic #383)."""
from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace

import pytest

from orbitdesk import leitwarte_orbi as lo
from orbitdesk import leitwarte_ui, mobile_server

TOKEN = "t" * 40


def _fake_antworten(text, on_sentence, cancel, *, lauf):
    lauf.weg = ("planer", "-")
    lauf.eintrag = {"schritte": [{"werkzeug": "master_setzen", "args": {"geheim": "x"}, "ergebnis": "ok"}]}
    on_sentence("Plan steht.")
    return "Plan steht. Soll ich?"


def test_frage_liefert_antwort_weg_und_werkzeuge_ohne_argumente():
    erg = lo.frage("  Setz orbitdesk auf Codex  ", antworten_fn=_fake_antworten, lauf_fn=SimpleNamespace)
    assert erg == {"antwort": "Plan steht. Soll ich?", "weg": "planer", "intent": "-",
                   "schritte": [{"werkzeug": "master_setzen", "ergebnis": "ok"}]}


@pytest.mark.parametrize("text", ["", "   ", "x" * (lo.TEXT_MAX + 1)])
def test_frage_lehnt_leere_und_zu_lange_eingabe_ab(text):
    with pytest.raises(lo.FrageFehler):
        lo.frage(text, antworten_fn=_fake_antworten, lauf_fn=SimpleNamespace)


def test_verlauf_uebernimmt_nur_technische_tracefelder():
    traces = [{"zeit": "z", "quelle": "voice", "brain_provider": "gemini", "ergebnis": "leer", "text": "WORTLAUT"}]
    verlauf = [{"aeusserung": "Hallo", "antwort": "Hi", "schritte": [{"werkzeug": "w", "args": {"a": 1}}]}]
    erg = lo.verlauf(verlauf_fn=lambda: verlauf, traces_fn=lambda: traces)
    assert erg["traces"] == [{"zeit": "z", "quelle": "voice", "brain_provider": "gemini", "ergebnis": "leer"}]
    assert erg["verlauf"] == [{"aeusserung": "Hallo", "antwort": "Hi", "schritte": [{"werkzeug": "w", "ergebnis": ""}]}]


@pytest.fixture()
def server(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr("orbitdesk.signale.daten_ordner", lambda: tmp_path)
    srv = mobile_server.server_erstellen(
        "127.0.0.1", 0, token=TOKEN, status_fn=lambda: {}, zustellen_async=False,
        orbi_frage_fn=lambda text: lo.frage(text, antworten_fn=_fake_antworten, lauf_fn=SimpleNamespace),
        orbi_verlauf_fn=lambda: {"verlauf": [], "traces": []},
    )
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()
    srv.server_close()
    thread.join(timeout=2)


def _post(url: str, body: dict, *, token: str | None = TOKEN, origin: str | None = None) -> tuple[int, dict]:
    kopf = {"Content-Type": "application/json"}
    if token:
        kopf["Authorization"] = f"Bearer {token}"
    kopf["Origin"] = origin or url.split("/api")[0]
    anfrage = urllib.request.Request(url, data=json.dumps(body).encode(), headers=kopf, method="POST")
    oeffner = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with oeffner.open(anfrage, timeout=5) as antwort:
            return antwort.status, json.loads(antwort.read())
    except urllib.error.HTTPError as fehler:
        return fehler.code, json.loads(fehler.read() or b"{}")


def test_http_frage_mit_token_und_eigener_herkunft(server):
    status, daten = _post(server + "/api/orbi/frage", {"text": "Status?"})
    assert status == 200 and daten["weg"] == "planer" and daten["schritte"][0]["werkzeug"] == "master_setzen"


def test_http_frage_abgesichert(server):
    assert _post(server + "/api/orbi/frage", {"text": "x"}, token=None)[0] == 401
    assert _post(server + "/api/orbi/frage", {"text": "x"}, origin="https://boese.example")[0] == 403
    assert _post(server + "/api/orbi/frage", {"text": ""})[0] == 400
    assert _post(server + "/api/orbi/frage", {"text": 5})[0] == 400


def test_http_verlauf_nur_mit_token(server):
    oeffner = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with pytest.raises(urllib.error.HTTPError) as fehler:
        oeffner.open(server + "/api/orbi/verlauf", timeout=5)
    assert fehler.value.code == 401
    anfrage = urllib.request.Request(server + "/api/orbi/verlauf", headers={"Authorization": f"Bearer {TOKEN}"})
    with oeffner.open(anfrage, timeout=5) as antwort:
        assert json.loads(antwort.read()) == {"verlauf": [], "traces": []}


def test_chat_panel_ist_eingebaut():
    html, js = leitwarte_ui.render_html(), leitwarte_ui.render_js()
    assert 'id="orbi-form"' in html and 'id="orbi-log"' in html
    assert 'fetch("/api/orbi/frage"' in js and "/api/orbi/verlauf" in js and "innerHTML" not in js
