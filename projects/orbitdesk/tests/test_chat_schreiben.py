"""#371: Nachricht an genau den gezeigten Chat, nur auf ausdrückliches Absenden."""
import json
import urllib.error
import urllib.request
from threading import Thread
from types import SimpleNamespace

import pytest

from orbitdesk import chat_inspektor, chat_mitlesen as cm, chat_nachricht, leitwarte_ui, mobile_server

SID = "11111111-0000-4000-8000-000000000001"
TOKEN = "schreiben-test-token-0123456789abcdef"  # pii-schranke: erlaubt


@pytest.fixture
def versand(tmp_path, monkeypatch):
    datei = tmp_path / "chat.jsonl"
    datei.write_text("", encoding="utf-8")
    aufrufe, ergebnis = [], SimpleNamespace(ok=True, status="eingereiht")
    monkeypatch.setattr(cm, "_datei", lambda h, s: datei)
    monkeypatch.setattr(chat_inspektor, "gebundene_sitzungen",
                        lambda thema=None, *, harness=None, **k: [("probe", "claude", SID)] if thema == "probe" and harness in (None, "claude") else [])

    def senden(*a, **k):
        aufrufe.append((a, k))
        if isinstance(ergebnis.status, Exception):
            raise ergebnis.status
        return ergebnis
    monkeypatch.setattr(chat_nachricht, "senden", senden)
    return aufrufe, ergebnis


def test_geht_an_die_gebundene_sitzung(versand):
    aufrufe, _ = versand
    erg = cm.senden("probe", "claude", SID, "  Bitte Tests zeigen ")
    assert erg["ok"] and "nächsten Schritt" in erg["meldung"]
    assert aufrufe[0][0] == ("claude", SID, "probe", "Bitte Tests zeigen") and len(aufrufe) == 1


@pytest.mark.parametrize("thema, sitzung, text, teil", [
    ("probe", "fremd-0001", "Hallo", "gewechselt"), ("fremd", SID, "Hallo", "Kein Chat"), ("probe", SID, "  ", "2.000"),
    ("probe", SID, "x" * 2001, "2.000"), ("probe", SID, None, "Ungültig"), ("probe", None, "Hallo", "Ungültig")])
def test_ohne_sicheres_ziel_wird_nichts_gesendet(versand, thema, sitzung, text, teil):
    with pytest.raises(cm.NichtGesendet, match=teil):
        cm.senden(thema, "", sitzung, text)
    assert not versand[0]


def test_sensibles_thema_bleibt_gesperrt(versand, monkeypatch):
    monkeypatch.setattr(chat_inspektor, "ist_sensibles_thema", lambda t: True)
    with pytest.raises(cm.NichtGesendet, match="Hermes"):
        cm.senden("probe", "", SID, "Hallo")
    assert not versand[0]


@pytest.mark.parametrize("ok, status", [(False, "fehler"), (True, "unbekannt"), (True, OSError("x"))])
def test_unklare_zustellung_wird_nicht_als_erfolg_gemeldet(versand, ok, status):
    versand[1].ok, versand[1].status = ok, status
    erg = cm.senden("probe", "", SID, "Hallo")
    assert not erg["ok"] and "nicht bestätigt" in erg["meldung"] and len(versand[0]) == 1


def test_route_mit_token_und_ablehnung(versand):
    srv = mobile_server.server_erstellen("127.0.0.1", 0, token=TOKEN, board_fn=lambda: {})
    Thread(target=srv.serve_forever, daemon=True).start()
    try:
        def ruf(daten, token=TOKEN):
            r = urllib.request.Request(f"http://127.0.0.1:{srv.server_address[1]}/api/chat/senden", data=json.dumps(daten).encode(),
                                       headers={"Content-Type": "application/json", **({"Authorization": f"Bearer {token}"} if token else {})})
            try:
                with urllib.request.urlopen(r, timeout=5) as a:
                    return a.status, json.loads(a.read())
            except urllib.error.HTTPError as e:
                return e.code, json.loads(e.read())
        gut = dict(thema="probe", harness="claude", sitzung=SID, text="Hallo")
        assert ruf(gut, token=None)[0] == 401 and not versand[0]
        assert ruf({**gut, "sitzung": "fremd-0001"})[0] == 409 and not versand[0]
        assert ruf(gut)[1]["ok"] and len(versand[0]) == 1
    finally:
        srv.shutdown(); srv.server_close()


def test_feld_steht_unter_dem_chat_und_terminal_ist_eingeklappt():
    html, js = leitwarte_ui.render_html(), leitwarte_ui.render_js()
    assert html.index('id="mitlesen-liste"') < html.index('id="chat-text"') < html.index('id="terminal-auf"') < html.index('id="terminal-bereich"')
    assert "#terminal-bereich:not(.auf) { display:none; }" in html
    assert 'e.key === "Enter" && !e.shiftKey' in js
    assert js.count('"/api/chat/senden"') == 1


def test_keine_funktion_ist_doppelt_vergeben():
    """In v0.10.60 überschrieb eine zweite `uhrzeit` die erste; Orbis Nachrichten verloren ihre Uhrzeit."""
    import re
    from collections import Counter
    namen = Counter(re.findall(r"^  (?:async )?function (\w+)", leitwarte_ui.render_js(), re.M))
    assert [n for n, zahl in namen.items() if zahl > 1] == []


@pytest.mark.parametrize("geweckt", [True, False])
def test_codex_quittung_pro_chat_auch_nach_wiederoeffnen(tmp_path, monkeypatch, geweckt):
    from datetime import datetime, timezone
    from orbitdesk import codex_daemon, codex_senden

    datei = tmp_path / "synthetisch.jsonl"
    datei.write_text("", encoding="utf-8")
    monkeypatch.setattr(cm, "_datei", lambda h, s: datei)
    monkeypatch.setattr(chat_inspektor, "agent_ausfuehrungs_status", lambda *a, **k: {"status": "rechnet"})
    monkeypatch.setattr(chat_inspektor, "gebundene_sitzungen", lambda t, **k: [(t, "codex", SID)] if t == "probe" else [])
    monkeypatch.setattr(codex_senden, "programm", lambda: "codex")
    monkeypatch.setattr(codex_daemon, "sicherstellen", lambda exe: None)
    aufrufe = []

    def queue(args, **kw):
        aufrufe.append(args[args.index("--message") + 1])
        return SimpleNamespace(returncode=0, stderr="" if geweckt else "warning: could not resume thread")

    monkeypatch.setattr(codex_senden.subprocess, "run", queue)
    monkeypatch.setattr(chat_nachricht, "codex_rollout_pruefen", lambda *a, **k: False)
    vorher = cm.stand("probe", "codex")
    gesendet = cm.senden("probe", "codex", SID, "Nur Testinhalt")
    status = "eingereiht" if geweckt else "wartet_auf_weckung"
    assert gesendet["ok"] and gesendet["status"] == status
    neu = cm.stand("probe", "codex", marke=vorher["marke"])
    assert neu["unveraendert"] and neu["auftrag"]["status"] == status
    assert "Nur Testinhalt" not in str(neu["auftrag"]) and neu["auftrag"]["zeit"]
    assert cm.stand("probe", "codex")["auftrag"] == neu["auftrag"]

    def zeile(text):
        return json.dumps({"timestamp": datetime.now(timezone.utc).isoformat(), "type": "event_msg",
                           "payload": {"type": "user_message", "message": text}}) + "\n"

    datei.write_text(zeile("anderer Text"), encoding="utf-8")
    assert cm.stand("probe", "codex")["auftrag"]["status"] == status
    datei.write_text(zeile(aufrufe[0]), encoding="utf-8")
    assert cm.stand("probe", "codex")["auftrag"]["status"] == "angekommen"
    monkeypatch.setattr(chat_inspektor, "gebundene_sitzungen", lambda t, **k: [(t, "codex", SID[:-1] + "8")])
    assert not cm.stand("probe", "codex").get("auftrag")
    assert len(aufrufe) == 1
