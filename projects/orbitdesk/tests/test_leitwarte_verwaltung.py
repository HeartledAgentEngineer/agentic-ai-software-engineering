"""#402: Funktionen aus den alten Fenstern im Hauptfenster (Übergabe von Hand, Ziele, neue Chats, Löschen, Orbi)."""
from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from dataclasses import replace
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from orbitdesk import (anzeige, assistent, chat_discovery, chat_register, fenster_modell as fm, leitwarte_steuerung as ls,
                             leitwarte_ui, leitwarte_verwaltung as lv, mobile_server, orbi_proaktiv, uebersicht_modell as um, ziele)

JETZT = datetime(2026, 12, 23, 12, 0, tzinfo=timezone.utc)
SENSIBEL = "personal-ai-agent"


def _chat(werkzeug, kennung, titel, vorschlag=None):
    chat = chat_register.Chat(**{**dict.fromkeys(chat_register.Chat.__dataclass_fields__), "werkzeug": werkzeug, "kennung": kennung,
                                 "titel": titel, "zuletzt": JETZT})
    return fm.ChatInfo(chat, vorschlag, "gebunden", "ruht")


@pytest.fixture()
def moment(monkeypatch):
    m = fm.Momentaufnahme(
        JETZT, themen=(fm.ThemaZeile("orbitdesk", "Claude Code", "claude", "ja", True), fm.ThemaZeile(SENSIBEL, "Hermes", "hermes", "ja", False)),
        chats=(_chat("claude", "c-alt", "Alter Chat", "orbitdesk"), _chat("codex", "x-neu", "Neuer Chat"), _chat("hermes", "h-1", "Notizen", SENSIBEL)),
        vorgaenge=(fm.VorgangZeile("v1", "orbitdesk", "Claude → Codex", "wartet", "", True, True, "Text"),
                   fm.VorgangZeile("v2", "orbitdesk", "Claude → Codex", "fertig", "", False, False),
                   fm.VorgangZeile("v3", SENSIBEL, "Hermes → Claude", "wartet", "", True, True)))
    monkeypatch.setattr(fm, "aufnehmen", lambda jetzt=None: m)
    return m


def _snap(tmp_path, **felder):
    (tmp_path / ".git").mkdir(exist_ok=True)
    z = um.ThemaZeile(thema="orbitdesk", master="Claude Code", besitz="", pruefer="", ausfuehrer="", auto="", master_wert="claude")
    return replace(um.leer("test"), automatik=False, repo=tmp_path, schreiben=True, wechsel_pruefbar=True,
                   themen=(z, replace(z, thema=SENSIBEL)), **felder)


def _los(tmp_path, art, thema=None, wert=None, ja=False, **felder):
    return ls.ausfuehren({"art": art, "thema": thema, "wert": wert, "bestaetigt": ja}, lambda: _snap(tmp_path, **felder))


def _ids(moment):
    return {c["programm"]: c["id"] for c in lv.daten("uebergabe")["chats"]}


# --- Übergabe von Hand --------------------------------------------------------------------------------------------

def test_seite_ohne_sitzungskennung_und_ohne_sensible_projekte(moment):
    d = lv.daten("uebergabe")
    text = json.dumps(d, ensure_ascii=False)
    assert "c-alt" not in text and "x-neu" not in text and SENSIBEL not in text and "Notizen" not in text
    assert [p["thema"] for p in d["projekte"]] == ["orbitdesk"] and [v["id"] for v in d["vorgaenge"]] == ["v1", "v2"]
    assert d["chats"][0]["vorschlag"] == "orbitdesk"


def test_uebergabe_erst_nach_ja_mit_den_gewaehlten_chats(tmp_path, moment, monkeypatch):
    aufrufe = []
    monkeypatch.setattr(assistent, "uebergeben", lambda thema, ziel, **k: aufrufe.append((thema, ziel, k)) or SimpleNamespace(
        thema=thema, phase="abgabe_angefragt"))
    monkeypatch.setattr(fm.chat_zuordnung, "bestaetigen", lambda *a: aufrufe.append(a))
    ids = _ids(moment)
    wert = {"ziel": "codex", "von": ids["claude"], "nach": ids["codex"], "art": "warten"}
    frage = _los(tmp_path, "uebergeben", "orbitdesk", wert)
    assert frage["wartet"] and "Alter Chat" in frage["frage"] and "zu Ende" in frage["frage"] and aufrufe == []
    assert _los(tmp_path, "uebergeben", "orbitdesk", wert, True)["ok"] is True
    thema, ziel, k = aufrufe[0]
    assert (thema, ziel, k["abgabe_modus"]) == ("orbitdesk", "codex", "warten")
    assert (k["von_chat"].kennung, k["nach_chat"].kennung) == ("c-alt", "x-neu")
    assert aufrufe[1] == ("codex", "x-neu", "orbitdesk")


@pytest.mark.parametrize("aendern, text", [
    ({"von": None}, "alten Chat"), ({"nach": "erfunden"}, "gibt es nicht mehr"), ({"ziel": "beamen"}, "Ziel"),
    ({"von": "", "art": "warten"}, "Abwarten"), ({"art": "sofort"}, "erforderlich")])
def test_unvollstaendige_uebergabe_wird_erklaert(tmp_path, moment, aendern, text):
    ids = _ids(moment)
    with pytest.raises(ls.SteuerFehler, match=text):
        _los(tmp_path, "uebergeben", "orbitdesk", {"ziel": "codex", "von": ids["claude"], "nach": ids["codex"], **aendern})


def test_sensibles_projekt_und_laufender_wechsel_gesperrt(tmp_path, moment):
    wert = {"ziel": "claude", "von": "", "nach": ""}
    with pytest.raises(ls.SteuerFehler, match="Hermes"):
        _los(tmp_path, "uebergeben", SENSIBEL, wert)
    with pytest.raises(ls.SteuerFehler, match="Übergabe läuft"):
        _los(tmp_path, "uebergeben", "orbitdesk", wert, wechsel_themen=("orbitdesk",))


def test_abbrechen_nur_solange_es_geht(tmp_path, moment, monkeypatch):
    weg = []
    monkeypatch.setattr(fm, "abbrechen", lambda i: weg.append(i) or fm.Ergebnis(True, "abgebrochen"))
    assert _los(tmp_path, "abbrechen", wert="v1")["wartet"] and weg == []
    assert _los(tmp_path, "abbrechen", wert="v1", ja=True)["ok"] and weg == ["v1"]
    for falsch in ("v2", "v3", None):
        with pytest.raises(ls.SteuerFehler, match="nicht mehr"):
            _los(tmp_path, "abbrechen", wert=falsch, ja=True)


# --- Ziele, Löschen, Chats ----------------------------------------------------------------------------------------

def test_ziel_speichern_aendern_loeschen(tmp_path):
    neu = lv.daten("ziel", "orbitdesk")
    assert neu["revision"] is None
    wert = {"titel": "Eins", "ziel": "Alles in einem Fenster", "abnahme": ["läuft", " "], "entscheidungen": [], "schritt": "bauen", "revision": None}
    assert _los(tmp_path, "ziel", "orbitdesk", wert)["wartet"] and ziele.goal_lesen("orbitdesk") is None
    assert _los(tmp_path, "ziel", "orbitdesk", wert, True)["ok"] is True
    stand = lv.daten("ziel", "orbitdesk")
    assert stand["ziel"] == "Alles in einem Fenster" and stand["abnahme"] == ["läuft"]
    with pytest.raises(ls.SteuerFehler, match="inzwischen geändert"):
        _los(tmp_path, "ziel", "orbitdesk", wert, True)                       # alte Fassung überschreibt nichts
    ziele.goal_anlegen_oder_aktualisieren("orbitdesk", titel="Eins", zieltext="x", status=ziele.STATUS_BLOCKIERT, laufende_arbeit="Fenster",
                                          belegter_fortschritt=["A"], erwartete_revision=stand["revision"])
    jetzt = lv.daten("ziel", "orbitdesk")
    assert _los(tmp_path, "ziel", "orbitdesk", {**wert, "revision": jetzt["revision"]}, True)["ok"] is True
    g = ziele.goal_lesen("orbitdesk")
    assert (g.status, g.laufende_arbeit, g.belegter_fortschritt) == (ziele.STATUS_BLOCKIERT, "Fenster", ["A"])   # nicht Gezeigtes bleibt
    assert _los(tmp_path, "ziel_loeschen", "orbitdesk", ja=True)["ok"] and ziele.goal_lesen("orbitdesk") is None
    with pytest.raises(ls.SteuerFehler, match="kein Ziel"):
        _los(tmp_path, "ziel_loeschen", "orbitdesk", ja=True)


def test_ziel_sensibler_oder_ungueltiger_projekte_bleibt_zu(tmp_path):
    for thema in (SENSIBEL, "../weg", ""):
        with pytest.raises(um.AktionAbgelehnt):
            lv.daten("ziel", thema)
    with pytest.raises(ls.SteuerFehler, match="leer"):
        _los(tmp_path, "ziel", "orbitdesk", {"titel": "x", "ziel": " ", "revision": None})


def test_projekt_loeschen_erst_nach_ja(tmp_path, monkeypatch):
    weg = []
    monkeypatch.setattr(assistent, "thema_vollstaendig_loeschen", lambda t: weg.append(t) or (True, "gelöscht"))
    frage = _los(tmp_path, "projekt_loeschen", "orbitdesk")
    assert "nicht rückgängig" in frage["frage"] and "Code" in frage["frage"] and weg == []
    assert _los(tmp_path, "projekt_loeschen", "orbitdesk", ja=True)["ok"] and weg == ["orbitdesk"]
    with pytest.raises(ls.SteuerFehler, match="gibt es nicht"):
        _los(tmp_path, "projekt_loeschen", "fremd", ja=True)
    with pytest.raises(ls.SteuerFehler, match="Sensible Projekte"):
        _los(tmp_path, "projekt_loeschen", SENSIBEL, ja=True)
    assert weg == ["orbitdesk"]


def test_neuen_chat_uebernehmen(tmp_path, monkeypatch):
    from orbitdesk import sprach_agent
    monkeypatch.setattr(chat_discovery, "neue_themen_vorschlaege", lambda bestehende_themen: [
        chat_discovery.ChatVorschlag("garten", "Garten planen", "Codex", "geheim-1", "heute"),
        chat_discovery.ChatVorschlag("x", f"Thema {SENSIBEL}", "Hermes", "geheim-2", "heute")])
    monkeypatch.setattr(sprach_agent, "chat_in_orbitdesk_uebernehmen", lambda *a: (True, " ".join(a)))
    chats = lv.daten("chats")["chats"]
    assert [c["thema"] for c in chats] == ["garten"] and "geheim" not in json.dumps(chats)
    assert _los(tmp_path, "chat_uebernehmen", wert=chats[0]["id"])["wartet"]
    assert _los(tmp_path, "chat_uebernehmen", wert=chats[0]["id"], ja=True)["text"] == "garten Garten planen Codex"


def test_erkannten_chat_verbinden(tmp_path, monkeypatch):
    from orbitdesk import chat_erkennung, chat_inspektor, chat_zuordnung
    neu, alt = "11111111-1111-4111-8111-111111111111", "22222222-2222-4222-8222-222222222222"
    monkeypatch.setattr(chat_erkennung, "schreibende", lambda: [
        {"harness": "Claude", "sitzung": neu, "thema": ""}, {"harness": "Codex", "sitzung": alt, "thema": "garten"}])
    monkeypatch.setattr(chat_inspektor, "gebundene_sitzungen", lambda t=None, harness=None: [("orbitdesk", "claude", alt)])
    getan = []
    monkeypatch.setattr(chat_zuordnung, "bestaetigen", lambda *a: getan.append(("neu", *a)))
    monkeypatch.setattr(chat_zuordnung, "aufheben", lambda *a: getan.append(("alt", *a)))
    kennung = chat_erkennung.kennung("Claude", neu)
    frage = _los(tmp_path, "chat_verbinden", "orbitdesk", kennung)
    assert frage["wartet"] and "ersetzt den bisherigen" in frage["frage"] and neu not in json.dumps(frage) and not getan
    assert "ist verbunden" in _los(tmp_path, "chat_verbinden", "orbitdesk", kennung, ja=True)["text"]
    assert getan == [("neu", "claude", neu, "orbitdesk"), ("alt", "claude", alt)]
    for thema, wert, grund in ((SENSIBEL, kennung, "kein Chat"), ("orbitdesk", "falsch", "gibt es nicht mehr"),
                               ("orbitdesk", chat_erkennung.kennung("Codex", alt), "gehört schon")):
        with pytest.raises(ls.SteuerFehler, match=grund):
            _los(tmp_path, "chat_verbinden", thema, wert, ja=True)


# --- Orbi ---------------------------------------------------------------------------------------------------------

def test_orbi_einstellungen(tmp_path):
    assert _los(tmp_path, "stimme", wert="erinome")["ok"] and anzeige.stimme_lesen() == "erinome"
    assert _los(tmp_path, "hinweise", wert="stumm")["ok"] and anzeige.proaktiv_modus_lesen() == "stumm"
    for art, lesen in (("sensibel", anzeige.sensibel_modus_lesen), ("master_folgt", anzeige.master_folgt_lesen)):
        neu = not lesen()
        assert _los(tmp_path, art, wert=neu)["wartet"] and lesen() is not neu
        assert _los(tmp_path, art, wert=neu, ja=True)["ok"] and lesen() is neu
    for art, wert in (("stimme", "x"), ("hinweise", None), ("sensibel", "ja")):
        with pytest.raises(ls.SteuerFehler):
            _los(tmp_path, art, wert=wert, ja=True)
    assert lv.orbi_stand()["stimme"] == "erinome"


class _Halt:
    def __init__(self, takte):
        self.takte = takte

    def wait(self, _s):
        self.takte -= 1
        return self.takte < 0


@pytest.mark.parametrize("modus, anruf, erwartet", [("voice", False, ["fertig"]), ("voice", True, []), ("banner", False, []), ("stumm", False, [])])
def test_vorlesen_nur_wenn_gewaehlt_und_kein_anruf(modus, anruf, erwartet):
    anzeige.proaktiv_modus_setzen(modus)
    gesagt = []
    waechter = SimpleNamespace(pruefen=lambda: [SimpleNamespace(meldung="fertig")], zuruecksetzen=lambda: None)
    engine = SimpleNamespace(ist_am_sprechen=lambda: False, sprechen=lambda text, async_play: gesagt.append(text))
    lv.vorlesen(_Halt(1), lambda: anruf, waechter=waechter, engine=engine)
    assert gesagt == erwartet


# --- Server und Oberfläche ----------------------------------------------------------------------------------------

@pytest.fixture()
def server(monkeypatch):
    monkeypatch.setattr(orbi_proaktiv, "hinweise", lambda: {"hinweise": [{"text": "a"}], "fehler": {}})
    srv = mobile_server.server_erstellen("127.0.0.1", 0, token="t" * 40, board_fn=lambda: {})
    srv.steuerung_fn, srv.steuerung_vorhalter = (lambda b: {"laenge": len(b["wert"])}), None
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.shutdown()
    srv.server_close()


def _holen(srv, pfad, daten=None, token="t" * 40):
    anfrage = urllib.request.Request(f"http://127.0.0.1:{srv.server_address[1]}{pfad}", data=daten and json.dumps(daten).encode(),
                                     headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(anfrage, timeout=15) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as f:
        return f.code, json.loads(f.read())


def test_seite_nur_angemeldet_und_nur_am_pc(server, moment, monkeypatch):
    assert _holen(server, "/api/verwaltung?teil=uebergabe")[0] == 200
    assert _holen(server, "/api/verwaltung?teil=uebergabe", token="falsch")[0] == 401
    assert _holen(server, "/api/verwaltung?teil=geheim") == (400, {"fehler": "Diese Seite gibt es nicht."})
    monkeypatch.setattr(mobile_server._OrbitDeskHandler, "_vom_pc", lambda self: False)
    assert _holen(server, "/api/verwaltung?teil=uebergabe")[0] == 403


def test_langes_ziel_passt_in_die_anfrage_und_hinweise_aus_wirkt_sofort(server):
    assert _holen(server, "/api/steuerung", {"wert": "x" * 20000}) == (200, {"laenge": 20000})
    assert _holen(server, "/api/steuerung", {"wert": "x" * 70000})[0] == 413
    assert _holen(server, "/api/orbi/hinweise")[1]["hinweise"]
    anzeige.proaktiv_modus_setzen("stumm")
    assert _holen(server, "/api/orbi/hinweise")[1]["hinweise"] == []


ALT = {   # Funktion der alten Fenster -> Stelle im Hauptfenster
    "Übergabe starten": 'steuerAktion("uebergeben"', "Warten statt Frist": '"erst wenn der alte Chat fertig ist"', "Abbrechen": 'steuerAktion("abbrechen"',
    "Jetzt weiter": 'steuerAktion("fortsetzen", null, v.id)', "Text kopieren": '"Nachricht kopieren"', "Goals speichern": 'steuerAktion("ziel", d.thema',
    "Goal löschen": 'steuerAktion("ziel_loeschen"', "Neue Chats": 'steuerAktion("chat_uebernehmen"', "Thema löschen": 'steuerAktion("projekt_loeschen"',
    "Stimme": 'steuerAktion("stimme"', "Proaktive Hinweise": 'steuerAktion("hinweise"', "Sensibel-Modus": 'd.orbi.sensibel, "sensibel"',
    "Master folgt Sitzung": 'd.orbi.master_folgt, "master_folgt"', "Automatikwechsel rückgängig": 'steuerAktion("master_folgt_zurueck"',
    "Entscheidungen": '"/api/entscheidungen/" + encodeURIComponent(k.karte_id)',
}


@pytest.mark.parametrize("alt", ALT)
def test_jede_alte_funktion_hat_einen_neuen_platz(alt):
    assert ALT[alt] in leitwarte_ui.render_js()


def test_sensible_projekte_loescht_nur_der_befehl(umgebung, monkeypatch, capsys):
    from orbitdesk import chat_inspektor, cli, orbi_planer, paare
    monkeypatch.setattr(chat_inspektor, "ist_sensibles_thema", lambda t: t == umgebung.thema)
    da = lambda: any(p.thema == umgebung.thema for p in paare.lesen())  # noqa: E731
    assert assistent.thema_vollstaendig_loeschen(umgebung.thema)[0] is False and da()
    assert orbi_planer._loesch_thema({"thema": umgebung.thema}).ok is False and da()
    assert cli.main(["thema-loeschen", umgebung.thema]) == 0 and da() and "--ja" in capsys.readouterr().out
    assert cli.main(["thema-loeschen", umgebung.thema, "--ja"]) == 0 and not da()
