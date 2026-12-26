"""Sicherheits- und End-to-End-Tests für `mobile_server.py` (M4a)."""
from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from orbitdesk import entscheidungen, mobile_server, uebersicht_modell as um


@pytest.fixture()
def server_umgebung(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    ordner = tmp_path / "daten"
    ordner.mkdir()
    monkeypatch.setattr("orbitdesk.signale.daten_ordner", lambda: ordner)
    pfad = ordner / "entscheidungen.json"
    token = mobile_server.token_laden_oder_erzeugen(ordner / "mobile-token.json")
    srv = mobile_server.server_erstellen(
        "127.0.0.1",
        0,
        token=token,
        entscheidungen_pfad=pfad,
        status_fn=lambda: {
            "lage": "Lage 1",
            "automatik": True,
            "kontingente": [],
            "themen": [{"thema": "orbitdesk", "master": "agy", "besitz": "agy", "aktivitaet": "aktiv", "auto": True}],
            "datenschutz_hinweise_anzahl": 0,
            "offene_entscheidungen": len(entscheidungen.offene_lesen(inkl_sensibel=False, pfad=pfad)),
        },
        zustellen_async=False,
    )
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    port = srv.server_address[1]
    yield f"http://127.0.0.1:{port}", token, pfad
    srv.shutdown()
    srv.server_close()
    thread.join(timeout=2)


def _anfrage(
    url: str,
    *,
    methode: str = "GET",
    token: str | None = None,
    body: bytes | None = None,
    extra_headers: dict[str, str] | None = None,
) -> tuple[int, dict[str, str], bytes]:
    headers: dict[str, str] = {}
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    if body is not None and "Content-Type" not in (extra_headers or {}):
        headers["Content-Type"] = "application/json"
    if extra_headers:
        headers.update(extra_headers)
    req = urllib.request.Request(url, data=body, headers=headers, method=methode)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=5) as resp:
            return resp.status, dict(resp.headers.items()), resp.read()
    except urllib.error.HTTPError as err:
        return err.code, dict(err.headers.items()), err.read()


def test_host_pruefen_lehnt_unspezifiziert_und_oeffentlich_ab() -> None:
    assert mobile_server.host_pruefen("127.0.0.1") == "127.0.0.1"
    assert mobile_server.host_pruefen("localhost") == "127.0.0.1"
    assert mobile_server.host_pruefen("::1") == "::1"
    assert mobile_server.host_pruefen("[::1]") == "::1"
    assert mobile_server.host_pruefen("100.64.12.34") == "100.64.12.34"  # Tailscale VPN
    assert mobile_server.host_pruefen("192.168.178.20") == "192.168.178.20"

    for verboten in ("0.0.0.0", "0.0.0.1", "::", "[::]", "0:0:0:0:0:0:0:0", "::ffff:0.0.0.0", "::ffff:127.0.0.1", "8.8.8.8", "example.com", ""):
        with pytest.raises(mobile_server.MobileServerFehler):
            mobile_server.host_pruefen(verboten)


def test_auth_csp_origin_host_und_body_limits(server_umgebung) -> None:
    basis, token, pfad = server_umgebung

    # GET / liefert HTML + strenge CSP ohne script-src unsafe-inline
    st, hdrs, raw = _anfrage(f"{basis}/")
    assert st == 200
    csp = hdrs.get("Content-Security-Policy", "")
    assert "script-src 'self'" in csp
    assert "unsafe-inline" not in csp.split("script-src", 1)[1].split(";", 1)[0]
    assert hdrs.get("X-Frame-Options") == "DENY"
    assert hdrs.get("X-Content-Type-Options") == "nosniff"
    assert b"/app.js" in raw

    # Ohne oder mit falschem Token -> 401
    assert _anfrage(f"{basis}/api/status")[0] == 401
    assert _anfrage(f"{basis}/api/status", token="falsch")[0] == 401
    assert _anfrage(f"{basis}/api/entscheidungen")[0] == 401

    # Fremde Origin auf POST -> 403
    k, _ = entscheidungen.einreichen(
        thema="orbitdesk",
        was="Testfrage",
        warum="Test",
        unveraendert="Alles",
        risiko="Keins",
        vorschlag="Ja",
        pfad=pfad,
    )
    st_orig, _, _ = _anfrage(
        f"{basis}/api/entscheidungen/{k.karte_id}/antworten",
        methode="POST",
        token=token,
        body=json.dumps({"entscheidung": "ja"}).encode("utf-8"),
        extra_headers={"Origin": "https://evil.example"},
    )
    assert st_orig == 403

    # Ungültige Karten-ID -> 400
    st_id, _, _ = _anfrage(
        f"{basis}/api/entscheidungen/../../etc/passwd/antworten",
        methode="POST",
        token=token,
        body=b'{"entscheidung":"ja"}',
    )
    assert st_id in (400, 404)
    st_id2, _, _ = _anfrage(
        f"{basis}/api/entscheidungen/ungueltige-id/antworten",
        methode="POST",
        token=token,
        body=b'{"entscheidung":"ja"}',
    )
    assert st_id2 == 400

    # Zu großer Body -> 413
    st_big, _, _ = _anfrage(
        f"{basis}/api/entscheidungen/{k.karte_id}/antworten",
        methode="POST",
        token=token,
        body=b"x" * (mobile_server.MAX_BODY_BYTES + 10),
    )
    assert st_big == 413

    # Falscher Content-Type -> 415
    st_ct, _, _ = _anfrage(
        f"{basis}/api/entscheidungen/{k.karte_id}/antworten",
        methode="POST",
        token=token,
        body=b'{"entscheidung":"ja"}',
        extra_headers={"Content-Type": "text/plain"},
    )
    assert st_ct == 415


def test_end_to_end_entscheidungen_und_sensibel_filter(server_umgebung) -> None:
    basis, token, pfad = server_umgebung

    k1, _ = entscheidungen.einreichen(
        thema="orbitdesk",
        was="M4a aktivieren?",
        warum="Handy-Wischen über VPN.",
        unveraendert="Desktop bleibt wie bisher.",
        risiko="Gering",
        vorschlag="Ja",
        kontext_ref="https://github.com/HeartledAgentEngineer/agentic-engineering-playground/issues/312",
        pfad=pfad,
    )
    k2, _ = entscheidungen.einreichen(
        thema="orbitdesk",
        was="Zweite Karte",
        warum="Reihenfolge testen",
        unveraendert="Alles",
        risiko="Keins",
        vorschlag="Ja",
        kontext_ref="javascript:alert(1)",
        pfad=pfad,
    )
    # Interne sensible Karte darf niemals über /api/entscheidungen ausgeliefert werden!
    k_sens, _ = entscheidungen.einreichen(
        thema="personal-ai-agent",
        was="Privat",
        warum="Nur Hermes",
        unveraendert="Alles",
        risiko="Keins",
        vorschlag="Ja",
        absender_werkzeug="hermes",
        erlaube_sensibel=True,
        pfad=pfad,
    )

    st, _, raw = _anfrage(f"{basis}/api/entscheidungen", token=token)
    assert st == 200
    karten = json.loads(raw)["karten"]
    assert [k["karte_id"] for k in karten] == [k1.karte_id, k2.karte_id]
    assert all("abruf_token_hash" not in k for k in karten)
    assert karten[0]["kontext_link_sicher"] is True
    assert karten[1]["kontext_link_sicher"] is False

    # Sensible Karte direkt beantworten -> 404 (unsichtbar!)
    st_sens, _, _ = _anfrage(
        f"{basis}/api/entscheidungen/{k_sens.karte_id}/antworten",
        methode="POST",
        token=token,
        body=json.dumps({"entscheidung": "ja"}).encode("utf-8"),
    )
    assert st_sens == 404

    # Später schiebt k1 ans Ende
    st_sp, _, _ = _anfrage(
        f"{basis}/api/entscheidungen/{k1.karte_id}/spaeter",
        methode="POST",
        token=token,
        body=b"{}",
    )
    assert st_sp == 200
    karten_nach_sp = json.loads(_anfrage(f"{basis}/api/entscheidungen", token=token)[2])["karten"]
    assert [k["karte_id"] for k in karten_nach_sp] == [k2.karte_id, k1.karte_id]

    # Antworten ("anders" mit Feedback) -> 200
    st_antw, _, raw_antw = _anfrage(
        f"{basis}/api/entscheidungen/{k1.karte_id}/antworten",
        methode="POST",
        token=token,
        body=json.dumps({"entscheidung": "anders", "feedback": "Bitte mit M4b zusammen zeigen."}).encode("utf-8"),
    )
    assert st_antw == 200
    assert json.loads(raw_antw)["karte"]["entscheidung"] == "anders"

    # Doppelte Antwort auf bereits entschiedene Karte -> 409 Conflict (kein Lost Update!)
    st_dup, _, _ = _anfrage(
        f"{basis}/api/entscheidungen/{k1.karte_id}/antworten",
        methode="POST",
        token=token,
        body=json.dumps({"entscheidung": "ja"}).encode("utf-8"),
    )
    assert st_dup == 409


def test_mobile_ui_html_und_js_sicherheitsvertrag(server_umgebung) -> None:
    basis, _token, _pfad = server_umgebung

    st_html, hdrs_html, raw_html = _anfrage(f"{basis}/")
    assert st_html == 200
    html = raw_html.decode("utf-8")
    assert "touch-action: none" in html
    assert '<script src="/app.js" defer></script>' in html
    assert "script-src 'self'" in hdrs_html.get("Content-Security-Policy", "")

    st_js, hdrs_js, raw_js = _anfrage(f"{basis}/app.js")
    assert st_js == 200
    assert "javascript" in hdrs_js.get("Content-Type", "")
    js = raw_js.decode("utf-8")
    assert "pointerdown" in js
    assert "textContent" in js
    assert "kontext_link_sicher === true" in js
    assert "innerHTML" not in js


def test_http_ansage_sortieren_und_sensibel_sperre(server_umgebung, monkeypatch: pytest.MonkeyPatch) -> None:
    basis, token, _pfad = server_umgebung
    monkeypatch.setattr("orbitdesk.orbi_sortierer._bekannte_themen_laden", lambda _b=None: {"orbitdesk", "typefree"})

    # Ohne Token -> 401
    st_unauth, _, _ = _anfrage(
        f"{basis}/api/ansage/sortieren",
        methode="POST",
        body=json.dumps({"text": "Bei OrbitDesk testen."}).encode("utf-8"),
    )
    assert st_unauth == 401

    # Sensible Ansage -> 400
    st_sens, _, _ = _anfrage(
        f"{basis}/api/ansage/sortieren",
        methode="POST",
        token=token,
        body=json.dumps({"text": "Bei personal-ai-agent bitte privat prüfen."}).encode("utf-8"),
    )
    assert st_sens == 400

    # Gültige gemischte Ansage -> 200 und sofort auf GET /api/entscheidungen sichtbar!
    st_ok, _, raw_ok = _anfrage(
        f"{basis}/api/ansage/sortieren",
        methode="POST",
        token=token,
        body=json.dumps({
            "text": "Bei typeFREE Hotkey prüfen. Für OrbitDesk neues Goal: Release vorbereiten.",
            "als_karten": True,
        }).encode("utf-8"),
    )
    assert st_ok == 200
    erg = json.loads(raw_ok)
    assert erg["erfolg"] is True
    assert len(erg["karten"]) == 2

    karten = json.loads(_anfrage(f"{basis}/api/entscheidungen", token=token)[2])["karten"]
    assert {k["thema"] for k in karten} == {"typefree", "orbitdesk"}




def test_http_status_liefert_die_echte_dashboard_aufnahme(tmp_path, monkeypatch):
    gemini = um.Abo(
        "Gemini",
        (
            um.Balken("Gemini", "Gemini Woche", 100, "100 % verbraucht", "#ff0000", "Reset am Sonntag", True),
            um.Balken("Gemini", "GPT/Claude Woche", 0, "unbekannt", "#888888", "", False),
        ),
        "gemessen 10:00",
        None,
        None,
    )
    oeffentlich = um.ThemaZeile("technik-test", "Codex", "codex", "Hermes",
                               "Codex", "Freigabe an", "codex", aktivitaet="Arbeitet")
    privat = um.ThemaZeile("privat-test", "Hermes", "hermes", "Hermes",
                          "Hermes", "Freigabe aus", "hermes", aktivitaet="Wartet")
    snap = um.Uebersicht(
        zeit="10:00", lage="Lage 1", lage_text="Lage 1", automatik=True, schwelle=80,
        abos=(gemini,), themen=(oeffentlich, privat), wartet=(), sitzungen=(), hinweise=(),
        repo=None, schreiben=False, schreib_hinweis="",
    )
    monkeypatch.setattr(um, "aufnehmen", lambda: snap)
    monkeypatch.setattr(mobile_server.chat_inspektor, "ist_sensibles_thema", lambda thema: thema == privat.thema)

    token = "test-token-nur-lokale-status-abnahme"
    pfad = tmp_path / "entscheidungen.json"
    server = mobile_server.server_erstellen("127.0.0.1", 0, token=token, entscheidungen_pfad=pfad)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        status, _, text = _anfrage(f"http://127.0.0.1:{server.server_address[1]}/api/status", token=token)
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)

    assert status == 200
    daten = json.loads(text)
    assert daten["lage"] == "Lage 1" and daten["automatik"] is True
    assert [thema["thema"] for thema in daten["themen"]] == ["technik-test"]
    assert daten["themen"][0]["status"] == daten["themen"][0]["aktivitaet"] == "Arbeitet"
    assert daten["datenschutz_hinweise_anzahl"] == 1
    assert daten["kontingente"][0]["fenster"] == [
        {"name": "Gemini Woche", "prozent": 100, "bekannt": True, "reset": "Reset am Sonntag"},
        {"name": "GPT/Claude Woche", "prozent": 0, "bekannt": False, "reset": ""},
    ]


def test_kontingente_messen_braucht_anmeldung_und_liefert_nur_zahlen(server_umgebung, monkeypatch) -> None:
    """#373: Der Knopf „Aktualisieren“ misst einmal und gibt die frischen Karten zurück."""
    basis, token, _ = server_umgebung
    laeufe: list[int] = []
    monkeypatch.setattr("orbitdesk.frischmessung.Frischmessung.messen", lambda self: laeufe.append(1) or True)
    monkeypatch.setattr(mobile_server.leitwarte_daten, "abos_lesen", lambda: [{"name": "Claude"}])
    monkeypatch.setattr(mobile_server.leitwarte_daten, "kontingente_lesen", lambda: [])
    ziel = f"{basis}/api/kontingente/messen"
    assert _anfrage(ziel, methode="POST", body=b"{}")[0] == 401 and laeufe == []
    status, _, rumpf = _anfrage(ziel, methode="POST", token=token, body=b"{}")
    assert status == 200 and laeufe == [1]
    assert json.loads(rumpf) == {"gemessen": True, "abos": [{"name": "Claude"}], "kontingente": []}
