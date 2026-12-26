"""#269: Derselbe Orbi-Verlauf für das Handy. Erfundene Gespräche, kein Modell, kein Versand."""
from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from orbitdesk import leitwarte_orbi as lo, mcp_server as ms, orbi_sitzung, sprach_agent
from test_mcp_http import TOKEN, _rpc, server  # noqa: F401


@pytest.fixture(autouse=True)
def frei(monkeypatch):
    monkeypatch.setattr(sprach_agent, "stt_blockiert_grund", lambda **k: "gesperrt" if "geheimprojekt" in (k.get("text") or "").lower() else None)
    ms._ANFRAGEN.clear()
    ms._VERGESSEN.clear()


@pytest.fixture
def sitzung(monkeypatch):
    s = orbi_sitzung.Sitzung()
    monkeypatch.setattr(orbi_sitzung, "_SITZUNG", s)
    return s


def sagen(s, frage, antwort="Antwort", **felder):
    lauf = orbi_sitzung.neuer_lauf()
    s._verlauf_anhaengen(lauf, {"aeusserung": frage, "antwort": antwort, "schritte": [{"werkzeug": "intern", "ergebnis": "Schrittgeheimnis"}], **felder})
    return lauf


def rufen(name, **args):
    antwort = ms.handle_rpc_anfrage({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}}, erlaubt=ms.FERN_ERLAUBT)
    return json.loads(antwort["result"]["content"][0]["text"]) if "result" in antwort else antwort["error"]


def test_nur_mit_token(server, sitzung):  # noqa: F811
    sagen(sitzung, "Hallo")
    ruf = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "orbitdesk_orbi_verlauf", "arguments": {}}}
    assert _rpc(server, ruf, token=None)[0] == 401 and _rpc(server, ruf, token="x" * 40)[0] == 401
    status, antwort = _rpc(server, ruf, token=TOKEN)
    assert status == 200 and "Hallo" in antwort["result"]["content"][0]["text"]


def test_reihenfolge_kennungen_und_fortsetzung(sitzung):
    for n in range(3):
        sagen(sitzung, f"Frage {n}", f"Antwort {n}")
    alles = rufen("orbitdesk_orbi_verlauf")
    assert [e["text"] for e in alles["eintraege"]] == ["Frage 0", "Antwort 0", "Frage 1", "Antwort 1", "Frage 2", "Antwort 2"]
    assert [e["rolle"] for e in alles["eintraege"]] == ["nutzer", "orbi"] * 3 and all(e["zeit"] for e in alles["eintraege"])
    assert len({e["id"] for e in alles["eintraege"]}) == 6 and rufen("orbitdesk_orbi_verlauf") == alles
    gesehen, nach, mehr = [], "", True
    while mehr:
        teil = rufen("orbitdesk_orbi_verlauf", nach=nach, limit=1)
        gesehen += teil["eintraege"]
        nach, mehr = teil["weiter"], teil["mehr"]
    assert gesehen == alles["eintraege"]
    leer = rufen("orbitdesk_orbi_verlauf", nach=nach)
    assert leer["eintraege"] == [] and leer["weiter"] == nach and not leer["neu_beginnen"]


@pytest.mark.parametrize("args", [dict(nach="quatsch"), dict(nach="../x"), dict(nach=5), dict(limit="viele"), dict(limit=True)])
def test_ungueltige_angaben(sitzung, args):
    assert rufen("orbitdesk_orbi_verlauf", **args)["code"] == -32000


@pytest.mark.parametrize("limit, wechsel", [(0, 1), (-3, 1), (999, 10)])
def test_grenzen_von_limit(sitzung, limit, wechsel):
    for n in range(12):
        sagen(sitzung, f"F{n}")
    assert len(rufen("orbitdesk_orbi_verlauf", limit=limit)["eintraege"]) == 2 * wechsel


def test_text_vom_handy_steht_im_selben_verlauf(sitzung, monkeypatch):
    def antworten(text, on_sentence, cancel, *, lauf):
        lauf.weg = ("llm", "-")
        sitzung._verlauf_anhaengen(lauf, {"aeusserung": text, "antwort": "Mach ich", "schritte": []})
        return "Mach ich"
    monkeypatch.setattr(orbi_sitzung, "antworten", antworten)
    kennung = rufen("orbitdesk_orbi", text="Vom Handy")["eintrag_id"]
    assert lo.verlauf(traces_fn=lambda: [])["verlauf"][0]["aeusserung"] == "Vom Handy"
    assert rufen("orbitdesk_orbi_verlauf")["eintraege"][0]["id"] == kennung + "-u"


def test_unfertiges_fehlt_bis_es_fertig_ist(sitzung):
    sagen(sitzung, "Vorher")
    lauf = sagen(sitzung, "Dauert", "")
    lauf.eintrag["antwort"] = "Halber Sa"
    sagen(sitzung, "Danach")
    stand = rufen("orbitdesk_orbi_verlauf")
    assert stand["laeuft"] and [e["text"] for e in stand["eintraege"]] == ["Vorher", "Antwort"] and "Halber" not in json.dumps(stand)
    lauf.eintrag.update(antwort="Ganzer Satz", fertig=True)
    rest = rufen("orbitdesk_orbi_verlauf", nach=stand["weiter"])
    assert not rest["laeuft"] and [e["text"] for e in rest["eintraege"]] == ["Dauert", "Ganzer Satz", "Danach", "Antwort"]


def test_antworten_setzt_fertig_auch_bei_fehler(sitzung, monkeypatch):
    def bricht(text, on, cancel, *, lauf, **k):
        sitzung._verlauf_anhaengen(lauf, {"aeusserung": text, "antwort": "", "schritte": []})
        assert not lauf.eintrag["fertig"]
        raise RuntimeError("Modell weg")
    monkeypatch.setattr(sitzung, "_antworten", bricht)
    with pytest.raises(RuntimeError):
        sitzung.antworten("Frage", lambda s: None)
    assert sitzung.verlauf[0]["fertig"] and sitzung.verlauf[0]["zeit_antwort"]


def test_wartet_nicht_auf_die_sperre(sitzung):
    sagen(sitzung, "Hallo")
    gehalten, fertig = threading.Event(), threading.Event()

    def halten():
        with sitzung._sperre:
            gehalten.set()
            fertig.wait(5)
    faden = threading.Thread(target=halten)
    faden.start()
    gehalten.wait(5)
    ergebnis = []
    leser = threading.Thread(target=lambda: ergebnis.append(rufen("orbitdesk_orbi_verlauf")), daemon=True)
    leser.start()
    leser.join(2)
    fertig.set()
    faden.join(5)
    assert ergebnis and len(ergebnis[0]["eintraege"]) == 2


@pytest.mark.parametrize("frage, antwort, felder", [
    ("Was macht X?", "GEHEIMTEXT", dict(nur_lokal=True)), ("GEHEIMTEXT", orbi_sitzung.LOKAL_VORGELESEN, {}),
    ("Geheimprojekt GEHEIMTEXT", "ok", {}), ("Und?", "Im Geheimprojekt GEHEIMTEXT", {})])
def test_lokales_und_sensibles_geht_ohne_text_hinaus(sitzung, frage, antwort, felder):
    sagen(sitzung, frage, antwort, **felder)
    sagen(sitzung, "Danach")
    stand = rufen("orbitdesk_orbi_verlauf")
    assert "GEHEIMTEXT" not in json.dumps(stand) and "Schrittgeheimnis" not in json.dumps(stand) and "intern" not in json.dumps(stand)
    assert [e.get("nur_pc", False) for e in stand["eintraege"]] == [True, True, False, False] and stand["eintraege"][0]["text"] == ""


def test_direkte_antwort_hat_dieselbe_grenze(sitzung, monkeypatch):
    """Codex-Prüfung: `orbitdesk_orbi` gab den lokal vorgelesenen Chattext selbst zurück."""
    monkeypatch.setattr(sprach_agent, "ist_lokaler_lesebefehl", lambda t: True)
    monkeypatch.setattr(sprach_agent, "lesebefehl_name", lambda t: "chat")
    monkeypatch.setattr(sprach_agent, "befehl_verarbeiten", lambda t: "GEHEIMTEXT aus dem Chat")
    antwort = rufen("orbitdesk_orbi", text="Lies vor")
    assert antwort["nur_pc"] and antwort["antwort"] == lo.NUR_PC and "GEHEIMTEXT" not in json.dumps(antwort)
    for felder in (dict(nur_lokal=True), dict(antwort="Geheimprojekt GEHEIMTEXT"), dict(quellen=["GEHEIMTEXT"], nicht_fern=True)):
        monkeypatch.setattr(lo, "frage", lambda text: {"antwort": "GEHEIMTEXT", "weg": "llm", "schritte": ["GEHEIMTEXT"], **felder})
        assert "GEHEIMTEXT" not in json.dumps(rufen("orbitdesk_orbi", text="Und?"))


def test_thema_im_abgeschnittenen_teil_sperrt_trotzdem(sitzung):
    lauf, eintrag = orbi_sitzung.neuer_lauf(), {"aeusserung": "Und?", "antwort": "", "schritte": []}
    orbi_sitzung._antwort_merken(eintrag, "GEHEIMTEXT " + "wort " * 100 + "Geheimprojekt")
    assert "Geheimprojekt" not in eintrag["antwort"]
    sitzung._verlauf_anhaengen(lauf, eintrag)
    assert "GEHEIMTEXT" not in json.dumps(rufen("orbitdesk_orbi_verlauf"))


def test_grund_eines_fehlschlags_bleibt_am_pc(sitzung, monkeypatch):
    from orbitdesk import orbi_planer
    plan = SimpleNamespace(fortsetzen="", startprojekt="", startnummer=0, nur_lesend=False, schritte=[])
    schritt = SimpleNamespace(zusammenfassung=lambda: {"werkzeug": "x"})
    aus = orbi_planer.Ausfuehrung()
    aus.ergebnisse.append((schritt, orbi_planer.Ergebnis(False, "GEHEIMTEXT aus einer Ausnahme")))
    monkeypatch.setattr(orbi_planer, "ausfuehren", lambda p: aus)
    monkeypatch.setattr(sprach_agent, "kontext_neu_anstossen", lambda: None)
    monkeypatch.setattr(sitzung, "_antworten", lambda text, on_sentence, cancel, *, lauf, **k: sitzung._ausfuehren(
        plan, orbi_sitzung._Ausgabe(on_sentence, cancel, {"aeusserung": text, "antwort": "", "schritte": []}, lauf)))
    direkt = rufen("orbitdesk_orbi", text="ja")
    stand = rufen("orbitdesk_orbi_verlauf")
    assert direkt["antwort"] == lo.FEHLER_FERN and "GEHEIMTEXT" not in json.dumps([direkt, stand])
    assert [e["text"] for e in stand["eintraege"]] == ["ja", lo.FEHLER_FERN] and "GEHEIMTEXT" in sitzung.verlauf[-1]["antwort"]


def test_nicht_pruefbar_heisst_nicht_hinaus(sitzung, monkeypatch):
    sagen(sitzung, "GEHEIMTEXT")

    def kaputt(**_k):
        raise OSError("GEHEIMTEXT")
    monkeypatch.setattr(sprach_agent, "stt_blockiert_grund", kaputt)
    assert "GEHEIMTEXT" not in json.dumps(rufen("orbitdesk_orbi_verlauf"))
    monkeypatch.setattr(lo, "fern_verlauf", kaputt)
    assert "GEHEIMTEXT" not in json.dumps(rufen("orbitdesk_orbi_verlauf"))


def test_zurueckgenommener_satz_und_neustart(sitzung):
    sagen(sitzung, "Bleibt")
    weg = sagen(sitzung, "Halber Sprachsatz")
    alt = rufen("orbitdesk_orbi_verlauf")
    with sitzung._sperre:
        assert sitzung._zuruecknehmen(weg)
    assert rufen("orbitdesk_orbi_verlauf")["vorhanden"] == alt["vorhanden"][:1]
    sitzung.zuruecksetzen()
    sagen(sitzung, "Neu")
    neu = rufen("orbitdesk_orbi_verlauf", nach=alt["weiter"])
    assert neu["neu_beginnen"] and neu["eintraege"][0]["text"] == "Neu" and neu["eintraege"][0]["id"] not in {e["id"] for e in alt["eintraege"]}


def test_board_kommt_im_webserver_aus_dem_vorrat(monkeypatch):
    """Neu lesen dauert bis zu einer Minute, das Handy wartet höchstens 15 Sekunden."""
    from orbitdesk import leitwarte_daten
    monkeypatch.setattr(leitwarte_daten, "board_daten", lambda *a, **k: pytest.fail("nicht neu lesen"))
    vorrat = {"issues": [], "gelandet": [{"nummer": 3}], "stand_alter_s": 3600, "aktivitaet": ["PC-intern"], "kosten": {"usd": 5}}
    ruf = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "orbitdesk_board", "arguments": {}}}
    stand = json.loads(ms.handle_rpc_anfrage(ruf, erlaubt=ms.FERN_ERLAUBT, board_fn=lambda: vorrat)["result"]["content"][0]["text"])
    alter = datetime.now(timezone.utc) - datetime.fromisoformat(stand["abgerufen"])
    assert set(stand) == {"issues", "gelandet", "stand_alter_s", "abgerufen"} and 3500 < alter.total_seconds() < 3700


# --- Wiederholte Anfragen ---------------------------------------------------------------------------------

@pytest.fixture
def orbi(monkeypatch):
    o = SimpleNamespace(rufe=[], tor=None, fehler=None)

    def frage(text):
        o.rufe.append(text)
        if o.tor:
            o.tor.wait(5)
        if o.fehler:
            raise o.fehler
        return {"antwort": f"zu {text}"}
    monkeypatch.setattr(lo, "frage", frage)
    return o


def test_dieselbe_kennung_wirkt_nur_einmal(orbi):
    erste, zweite = (rufen("orbitdesk_orbi", text="ja", anfrage_id="handy-0001") for _ in range(2))
    assert orbi.rufe == ["ja"] and zweite == {**erste, "wiederholt": True}
    assert rufen("orbitdesk_orbi", text="nein", anfrage_id="handy-0001")["code"] == -32000 and orbi.rufe == ["ja"]
    rufen("orbitdesk_orbi", text="ja")
    rufen("orbitdesk_orbi", text="ja", anfrage_id="handy-0002")
    assert len(orbi.rufe) == 3 and rufen("orbitdesk_orbi", text="ja", anfrage_id="kurz")["code"] == -32000


def test_gleichzeitig_und_noch_nicht_fertig(orbi, monkeypatch):
    monkeypatch.setattr(ms, "ANFRAGE_WARTEN_S", 0.05)
    orbi.tor = threading.Event()
    erste = []
    faden = threading.Thread(target=lambda: erste.append(rufen("orbitdesk_orbi", text="ja", anfrage_id="handy-0001")))
    faden.start()
    while not orbi.rufe:
        pass
    assert rufen("orbitdesk_orbi", text="ja", anfrage_id="handy-0001") == {"laeuft": True}
    orbi.tor.set()
    faden.join(5)
    assert erste == [{"antwort": "zu ja"}] and rufen("orbitdesk_orbi", text="ja", anfrage_id="handy-0001")["wiederholt"] and orbi.rufe == ["ja"]


def test_auch_nach_einem_fehler_wirkt_die_kennung_nicht_noch_einmal(orbi):
    orbi.fehler = RuntimeError("GEHEIMTEXT")
    erste = rufen("orbitdesk_orbi", text="ja", anfrage_id="handy-0001")
    orbi.fehler = None
    assert rufen("orbitdesk_orbi", text="ja", anfrage_id="handy-0001") == erste and orbi.rufe == ["ja"]
    assert erste["message"] == lo.FEHLER_FERN


def test_uraltes_ja_bestaetigt_keinen_neuen_plan(orbi, monkeypatch):
    monkeypatch.setattr(ms, "ANFRAGEN_MAX", 2)
    rufen("orbitdesk_orbi", text="ja", anfrage_id="handy-alt1")
    for n in range(5):
        rufen("orbitdesk_orbi", text="x", anfrage_id=f"handy-000{n}")
    assert "schon bearbeitet" in rufen("orbitdesk_orbi", text="ja", anfrage_id="handy-alt1")["message"] and orbi.rufe.count("ja") == 1


def test_speicher_waechst_nicht_und_vergisst_nichts_laufendes(orbi, monkeypatch):
    monkeypatch.setattr(ms, "ANFRAGEN_MAX", 3)
    for n in range(9):
        rufen("orbitdesk_orbi", text="x", anfrage_id=f"handy-000{n}")
    assert len(ms._ANFRAGEN) == 3
    for k in list(ms._ANFRAGEN):
        ms._ANFRAGEN[k] = ("", ms.Future())
    assert "laufende" in rufen("orbitdesk_orbi", text="x", anfrage_id="handy-9999")["message"] and len(orbi.rufe) == 9


def test_auftrag_starten_doppelt_gesendet_startet_einmal(monkeypatch):
    rufe = []
    monkeypatch.setattr(ms, "tool_board", lambda a: {})
    monkeypatch.setattr(lo, "starten", lambda nummer, harness, board: rufe.append(nummer) or {"wartet": True})
    for _ in range(2):
        assert rufen("orbitdesk_auftrag_starten", issue=12, anfrage_id="handy-0001")["wartet"]
    assert rufe == [12]
