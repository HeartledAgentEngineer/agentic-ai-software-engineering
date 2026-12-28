"""#375: Hermes-Kosten vollständig aus dem Aufruf-Protokoll, mit Verbrauch je Chat."""
import json
import os
import shutil
import sqlite3
import subprocess
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from threading import Thread

import pytest

from orbitdesk import chat_inspektor, hermes_kosten as hk, leitwarte_ui, mobile_server

TOKEN = "kosten-test-token-0123456789abcdef"  # pii-schranke: erlaubt
JETZT = datetime(2026, 12, 22, 15, 0).astimezone()
PREISE = {"m/a": {"prompt": 1e-6, "completion": 2e-6, "cache_read": 1e-7, "cache_write": 1e-6}}


def zeile(sid, tage=0, *, art="aufruf", model="m/a", ein=1_000_000, aus=0, cache=0):
    return json.dumps({"art": art, "ts": (JETZT - timedelta(days=tage)).timestamp(), "session_id": sid, "model": model, "platform": "cli",
                       "input_tokens": ein, "output_tokens": aus, "cache_read_tokens": cache, "cache_write_tokens": 0}) + "\n"


@pytest.fixture
def quelle(tmp_path, monkeypatch):
    log, preise, db = tmp_path / "api_calls.jsonl", tmp_path / "preise.json", tmp_path / "state.db"
    log.write_text(zeile("s1") + zeile("s1", art="nebenaufruf", ein=0, aus=500_000) + zeile("s2", 3, cache=1_000_000) + zeile("s3", 21)
                   + zeile("s4", 40) + zeile("s1", art="fehler") + "kaputt\n" + zeile("s2", model="ohne/preis"), encoding="utf-8")
    preise.write_text(json.dumps({"geholt": JETZT.timestamp(), "preise": PREISE}), encoding="utf-8")
    c = sqlite3.connect(db)
    c.execute("create table sessions(id text, title text, source text, parent_session_id text)")
    c.executemany("insert into sessions values(?,?,?,?)",
                  [("s1", "Alpha bauen", "cli", None), ("s2", "Geheimes Thema", "desktop", None), ("s3", None, "cron", "s1")])
    c.commit(); c.close()
    monkeypatch.setattr(chat_inspektor, "_ist_sensibler_kontext", lambda t: "Geheim" in (t or ""))
    return hk.Kosten(log, preise, db, eigene_preise=tmp_path / "eigen.json", uhr=lambda: JETZT)


def test_summen_je_zeitraum(quelle):
    s = quelle.summen()
    assert s["heute"]["usd"] == pytest.approx(2.0) and s["heute"]["aufrufe"] == 3
    assert s["woche"]["usd"] == pytest.approx(3.1)
    assert s["monat"]["usd"] == pytest.approx(4.1)      # 1.12. ist drin, 12.11. nicht
    assert s["gesamt"]["usd"] == pytest.approx(5.1)
    assert s["heute"]["ohne_preis"] == 1


def test_chats_mit_titel_und_verborgenem_sensiblen(quelle):
    d = quelle.chats("gesamt")
    assert [c["titel"] for c in d["chats"]] == ["Alpha bauen", "Ohne Titel", "Gelöschter Chat"]
    assert d["chats"][0]["usd"] == pytest.approx(2.0) and d["chats"][0]["tokens"] == 1_500_000
    assert d["sensibel"]["anzahl"] == 1 and d["sensibel"]["usd"] == pytest.approx(1.1)
    assert "Geheim" not in json.dumps(d) and '"s2"' not in json.dumps(d)
    assert sum(c["usd"] for c in d["chats"]) + d["sensibel"]["usd"] == pytest.approx(d["summe"]["usd"])


def test_ohne_datenbank_bleibt_die_zuordnung_verborgen(quelle):
    """Lässt sich nicht prüfen, ob ein Chat sensibel ist, erscheint kein Chat einzeln."""
    quelle.db.unlink()
    d = quelle.chats("gesamt")
    assert d["chats"] == [] and d["summe"]["usd"] == pytest.approx(5.1) and "nicht lesbar" in d["hinweis"]


@pytest.mark.parametrize("eltern", ["s2", "geloescht"])
def test_unterchat_eines_sensiblen_oder_unbekannten_chats_bleibt_verborgen(quelle, eltern):
    with sqlite3.connect(quelle.db) as c:
        c.execute("update sessions set title='Harmloser Name', parent_session_id=? where id='s3'", (eltern,))
    d = quelle.chats("gesamt")
    assert "Harmloser Name" not in json.dumps(d) and d["sensibel"]["anzahl"] == 2


def test_ohne_elternspalte_erscheint_kein_chat_einzeln(quelle):
    with sqlite3.connect(quelle.db) as c:
        c.execute("alter table sessions drop column parent_session_id")
    assert quelle.chats("gesamt")["chats"] == [] and quelle.chats("gesamt")["summe"]["aufrufe"] == 6


def test_neu_begonnenes_protokoll_wird_auch_erkannt_wenn_es_groesser_ist(quelle, tmp_path):
    quelle.summen()
    neu = tmp_path / "neu.jsonl"
    neu.write_text(zeile("s1") * 20, encoding="utf-8")
    neu.replace(quelle.log)
    assert quelle.summen()["gesamt"]["aufrufe"] == 20


def test_liest_nur_neue_vollstaendige_zeilen(quelle):
    quelle.summen()
    stand = quelle._stelle
    with quelle.log.open("a", encoding="utf-8") as f:
        f.write(zeile("s1") + zeile("s1")[:30])
    assert quelle.summen()["heute"]["usd"] == pytest.approx(3.0) and quelle._stelle > stand
    with quelle.log.open("a", encoding="utf-8") as f:
        f.write(zeile("s1")[30:])
    assert quelle.summen()["heute"]["usd"] == pytest.approx(4.0)
    quelle.log.write_text(zeile("s1"), encoding="utf-8")   # neu begonnenes Protokoll
    assert quelle.summen()["gesamt"]["usd"] == pytest.approx(1.0)


def test_ohne_protokoll_keine_null_als_messwert(tmp_path):
    k = hk.Kosten(tmp_path / "x", tmp_path / "y", tmp_path / "z", eigene_preise=tmp_path / "e")
    assert k.summen() is None and k.chats("heute")["grund"]


def test_preise_werden_ohne_schluessel_geholt(quelle):
    rufe = []

    def holen(url):
        rufe.append(url)
        return {"data": [{"id": "m/a", "pricing": {"prompt": "0.000002", "completion": "0"}}]}
    assert quelle.preise_auffrischen(holen) is False and not rufe            # Hermes-Liste ist frisch
    quelle.preise_datei.unlink()
    assert quelle.preise_auffrischen(holen) is True and rufe == [hk.PREIS_URL]
    assert quelle.summen()["gesamt"]["usd"] > 0

    def kaputt(url):
        raise OSError("offline")
    quelle.eigene_preise.write_text(json.dumps({"geholt": 0, "preise": PREISE}), encoding="utf-8")
    assert quelle.preise_auffrischen(kaputt) is False                         # alte Preise bleiben nutzbar
    assert quelle.summen()["gesamt"]["usd"] == pytest.approx(5.1)


def test_route_nur_mit_token(quelle, monkeypatch):
    monkeypatch.setattr(hk, "standard", lambda: quelle)
    srv = mobile_server.server_erstellen("127.0.0.1", 0, token=TOKEN, board_fn=lambda: {})
    Thread(target=srv.serve_forever, daemon=True).start()
    try:
        url = f"http://127.0.0.1:{srv.server_address[1]}/api/hermes/kosten?zeitraum="
        with pytest.raises(urllib.error.HTTPError) as fehler:
            urllib.request.urlopen(url + "gesamt", timeout=5)
        assert fehler.value.code == 401
        with urllib.request.urlopen(urllib.request.Request(url + "gesamt", headers={"Authorization": f"Bearer {TOKEN}"}), timeout=5) as a:
            assert len(json.loads(a.read())["chats"]) == 3
        with urllib.request.urlopen(urllib.request.Request(url + "quatsch", headers={"Authorization": f"Bearer {TOKEN}"}), timeout=5) as a:
            assert json.loads(a.read())["zeitraum"] == "woche"
    finally:
        srv.shutdown(); srv.server_close()


def test_karte_oeffnet_die_liste():
    html, js = leitwarte_ui.render_html(), leitwarte_ui.render_js()
    assert 'id="kosten-fenster"' in html and 'id="kosten-zeitraum"' in html
    assert "/api/hermes/kosten?zeitraum=" in js
    assert "Umsatzsteuer" in html and "geschätzt" in html and 'id="kosten-zeitwahl"' in html
    assert ".kont { pointer-events:auto; }" in html      # sonst faengt die Buehne jeden Tipp auf die Karte ab
    from orbitdesk.hermes_kosten import ZEITRAEUME
    assert all(f'data-zeitraum="{z}"' in html for z in ZEITRAEUME)      # jeder Zeitraum steht zur Auswahl


def test_aufschluesselung_je_modell_und_unbekanntes_bleibt_unbekannt(quelle):
    ohne = json.loads(zeile("s1", model="ohne/preis", ein=10))
    for feld in ("cache_read_tokens", "cache_write_tokens", "output_tokens"):
        ohne.pop(feld)
    luecke = json.loads(zeile("s1", ein=5, cache=20))
    luecke.pop("output_tokens")
    with quelle.log.open("a", encoding="utf-8") as f:
        f.write(json.dumps(ohne) + "\n" + json.dumps(luecke) + "\n")
    d = quelle.chats("heute")
    chat = next(c for c in d["chats"] if c["titel"] == "Alpha bauen")
    a, b = chat["je_modell"]
    assert a == {"modell": "m/a", "aufrufe": 3, "eingabe": 1_000_025, "zwischenspeicher": 20, "ausgabe": 500_000, "lueckenhaft": True,
                 "usd": pytest.approx(2.000007), "usd_eingabe": pytest.approx(1.000005), "usd_zwischenspeicher": pytest.approx(0.000002),
                 "usd_ausgabe": pytest.approx(1.0)}
    assert b == {"modell": "ohne/preis", "aufrufe": 1, "eingabe": None, "zwischenspeicher": None, "ausgabe": None, "lueckenhaft": False, "usd": None,
                 "usd_eingabe": None, "usd_zwischenspeicher": None, "usd_ausgabe": None}
    assert "ohne/preis" in json.dumps(d) and "Geheim" not in json.dumps(d)
    assert sum(m["usd"] or 0 for m in chat["je_modell"]) == pytest.approx(chat["usd"])


def test_ganze_karte_und_zeile_klappen_auf():
    js = leitwarte_ui.render_js()
    for teil in ('box.addEventListener("click", kostenOeffnen)', "Alle Chats ›", "Eingabe neu", "Zwischenspeicher", "Vor der Messung", '"unbekannt"',
                 "% des Verbrauchs in diesem Zeitraum", 'setAttribute("aria-expanded"'):
        assert teil in js, teil


def _tage(zeitraum, jetzt):
    ab, bis = hk.grenzen(zeitraum, jetzt.astimezone())
    return datetime.fromtimestamp(ab), None if bis == float("inf") else datetime.fromtimestamp(bis)


@pytest.mark.parametrize("zeitraum, jetzt, ab, bis", [
    ("letzter_monat", datetime(2027, 1, 1, 0, 5), datetime(2026, 12, 1), datetime(2027, 1, 1)),      # Jahreswechsel
    ("letzter_monat", datetime(2027, 3, 31, 9), datetime(2027, 2, 1), datetime(2027, 3, 1)),         # kurzer Februar
    ("jahr", datetime(2027, 1, 1, 0, 5), datetime(2027, 1, 1), None),
    ("letztes_jahr", datetime(2027, 1, 1, 0, 5), datetime(2026, 1, 1), datetime(2027, 1, 1)),
    ("diese_woche", datetime(2027, 1, 3, 23), datetime(2026, 12, 28), None),                          # Sonntag gehört zur Woche ab Montag
    ("letzte_woche", datetime(2027, 1, 3, 23), datetime(2026, 12, 21), datetime(2026, 12, 28)),
    ("gestern", datetime(2026, 10, 26, 8), datetime(2026, 10, 25), datetime(2026, 10, 26)),           # Tag der Zeitumstellung, 25 Stunden
    ("woche", datetime(2026, 10, 27, 8), datetime(2026, 10, 21), None),
    ("tage30", datetime(2026, 12, 30, 8), datetime(2026, 12, 1), None),
    ("tage90", datetime(2026, 12, 30, 8), datetime(2026, 10, 2), None),
    ("h24", datetime(2026, 12, 22, 15, 7), datetime(2026, 12, 21, 15, 5), None),
    ("h48", datetime(2026, 12, 22, 15, 7), datetime(2026, 12, 20, 15, 5), None),
    ("stunde", datetime(2026, 12, 22, 15, 7), datetime(2026, 12, 22, 14, 5), None),
    ("min15", datetime(2026, 12, 22, 15, 7), datetime(2026, 12, 22, 14, 50), None),
    ("std3", datetime(2026, 12, 22, 15, 7), datetime(2026, 12, 22, 12, 5), None),
    ("jahr_roll", datetime(2026, 12, 22, 15, 7), datetime(2025, 12, 23), None),
])
def test_grenzen_der_zeitraeume(zeitraum, jetzt, ab, bis):
    assert _tage(zeitraum, jetzt) == (ab, bis)


def test_karte_und_liste_nennen_dieselbe_summe(quelle):
    summen = quelle.summen()
    assert set(summen) == set(hk.ZEITRAEUME)
    for z in hk.ZEITRAEUME:
        assert quelle.chats(z)["summe"] == summen[z], z
    assert summen["h48"]["usd"] == pytest.approx(2.0) and summen["letzter_monat"]["usd"] == pytest.approx(1.0) and summen["gestern"]["aufrufe"] == 0
    with quelle.log.open("a", encoding="utf-8") as f:
        f.write(zeile("s1"))
    assert quelle.summen()["heute"]["usd"] == pytest.approx(3.0)      # gemerkte Summe wird bei neuen Zeilen verworfen


def test_chats_ohne_protokollierten_aufruf_stehen_dabei_sensible_nicht(quelle):
    with sqlite3.connect(quelle.db) as c:
        c.execute("alter table sessions add column started_at real")
        c.executemany("insert into sessions values(?,?,?,?,?)",
                      [("s8", "Alter Chat", "cli", None, (JETZT - timedelta(days=2)).timestamp()), ("s9", "Geheimer Chat", "cli", None, JETZT.timestamp())])
    d = quelle.chats("woche")
    alt = next(c for c in d["chats"] if c["titel"] == "Alter Chat")
    assert alt["aufrufe"] == 0 and alt["usd"] == 0 and alt["je_modell"] == []
    assert "Geheimer" not in json.dumps(d) and d["sensibel"]["anzahl"] == 2
    assert "Alter Chat" not in json.dumps(quelle.chats("heute")) and quelle.chats("gesamt")["seit"] == "2026-11-12"
    assert d["seit"] == ""


def test_einzelner_chat_ueber_alle_zeitraeume_sensible_nie(quelle):
    """#507: Die Einzelabfrage nennt dieselben Werte wie die Liste und verrät nichts über sensible Chats."""
    for z in hk.ZEITRAEUME:
        for c in quelle.chats(z)["chats"]:
            einer = quelle.einzeln(c["kennung"])["zeitraeume"]
            assert set(einer) == set(hk.ZEITRAEUME) and {k: einer[z][k] for k in ("usd", "tokens", "aufrufe", "je_modell")} == {k: c[k] for k in ("usd", "tokens", "aufrufe", "je_modell")}
    alpha = next(c for c in quelle.chats("gesamt")["chats"] if c["titel"] == "Alpha bauen")
    assert quelle.einzeln(alpha["kennung"])["zeitraeume"]["gestern"]["aufrufe"] == 0
    assert quelle.einzeln(quelle.kennung("s2")) is None and quelle.einzeln("000000000000") is None
    quelle.db.unlink()
    assert quelle.einzeln(alpha["kennung"]) is None


def test_eurokurs_mit_datum_oder_gar_nicht(quelle):
    antwort = "<Cube time='2026-12-22'><Cube currency='USD' rate='1.0695'/><Cube currency='JPY' rate='173.21'/></Cube>"
    rufe = []
    assert quelle.kurs() is None and quelle.chats("heute")["kurs"] is None
    assert quelle.kurs_auffrischen(lambda url: rufe.append(url) or antwort) is True and rufe == [hk.KURS_URL]
    assert quelle.kurs() == {"wert": 1.0695, "datum": "2026-12-22"} == quelle.chats("heute")["kurs"]
    assert quelle.kurs_auffrischen(lambda url: 1 / 0) is False                # Kurs von heute liegt vor: kein Abruf
    quelle.uhr = lambda: JETZT + timedelta(days=4)
    assert quelle.kurs_auffrischen(lambda url: "<html>gestört</html>") is False and quelle.kurs()["wert"] == 1.0695      # Feiertage
    quelle.uhr = lambda: JETZT + timedelta(days=hk.KURS_ALTER_TAGE + 1)
    assert quelle.kurs() is None                                               # veraltet: lieber Dollar


def test_karte_schaltet_zeitraum_und_waehrung():
    node = shutil.which("node")
    if not node:
        pytest.skip("node fehlt")
    js = leitwarte_ui.render_js()
    code = "var kostenKurs = null;" + js[js.index("  function usd("):js.index("  function passt(")] + js[js.index("  var KOSTEN_AUFSCHLAG"):js.index("  function kostenModelle(")]
    code += """
      const aus = [euroUndDollar(20.51), euro(0.004)]; kostenKurs = { wert: 1.0695, datum: "2026-12-24" };
      aus.push(euroUndDollar(20.51), euro(0.004), euro(0), euro(2139), kostenBetrag(null)); console.log(JSON.stringify(aus));"""
    r = subprocess.run([node, "-"], input=code, capture_output=True, encoding="utf-8", timeout=20)
    assert r.returncode == 0, r.stderr[-800:]
    assert json.loads(r.stdout) == ["$20.51", "< $0.01", "25,48 € ($20.51)", "< 0,01 €", "0,00 €", "2.657,04 €", "unbekannt"]
    assert "orbitdesk_kostenzeitraum" in js and "ev.stopPropagation(); setzen(naechster.id" in js


@pytest.fixture
def mit_vorgeschichte(quelle):
    """Ein Chat vor dem Protokoll, zwei Aufrufe mit echter Abrechnung und der Schlüsselstand von OpenRouter (#524)."""
    c = sqlite3.connect(quelle.db)
    c.execute("drop table sessions")
    c.execute("create table sessions(id text, title text, source text, parent_session_id text, model text, started_at real, last_activity_at real, "
              "billing_provider text, input_tokens int, cache_read_tokens int, cache_write_tokens int, output_tokens int, api_call_count int, estimated_cost_usd real)")
    def tag(n):
        return (JETZT - timedelta(days=n)).timestamp()
    c.executemany("insert into sessions values(?,?,?,?,?,?,?,?,?,?,?,?,?,?)", [
        ("alt", "Früher Chat", "cli", None, "m/a", tag(80), tag(79), "openrouter", 1000, 5000, 0, 100, 7, 4.0),
        ("alt2", "Geheimes Früher", "cli", None, "m/a", tag(80), tag(78), "openrouter", 10, 0, 0, 0, 1, 1.0),
        ("azure", "Anderer Anbieter", "cli", None, "m/a", tag(80), tag(79), "azure", 10, 0, 0, 0, 1, 9.0),
        ("s1", "Alpha bauen", "cli", None, "m/a", tag(40), tag(0), "openrouter", 10, 0, 0, 0, 1, 50.0)])
    c.commit(); c.close()
    with quelle.log.open("a", encoding="utf-8") as f:
        f.write(json.dumps(dict(json.loads(zeile("s1", model="ohne/preis")), kennung="gen-1")) + "\n")
        f.write(json.dumps(dict(json.loads(zeile("s1", cache=1_000_000)), kennung="gen-2")) + "\n")
    quelle.abrechnung.write_text("zeit_utc;kosten_usd;kennung\nx;0.5;gen-1\nx;3,3;gen-2\n", encoding="utf-8")
    quelle.schluesselstand.write_text("Schluessel;Verbrauch USD\nandere;999\nHermes Agent;20,000000\n", encoding="utf-8-sig")
    os.utime(quelle.schluesselstand, (tag(41), tag(41)))      # abgelesen, bevor das Protokoll begann
    return quelle


def test_vor_der_messung_schliesst_die_luecke_zum_schluesselstand(mit_vorgeschichte):
    q = mit_vorgeschichte
    s, d = q.summen(), q.chats("gesamt")
    assert d["vorher"] == pytest.approx(15.0)      # 20 am Schlüssel, davon 4 + 1 in bekannten Chats
    assert s["gesamt"]["usd"] == pytest.approx(5.1 + 20 + 3.8) == d["summe"]["usd"]
    assert sum(c["usd"] for c in d["chats"]) + d["sensibel"]["usd"] + d["vorher"] == pytest.approx(d["summe"]["usd"])
    alt = next(c for c in d["chats"] if c["titel"] == "Früher Chat")
    assert (alt["usd"], alt["aufrufe"], alt["tokens"]) == (pytest.approx(4.0), 7, 6100)
    assert "Geheim" not in json.dumps(d)


def test_vor_der_messung_nur_in_zeitraeumen_die_alles_davor_enthalten(mit_vorgeschichte):
    q = mit_vorgeschichte
    assert {z for z in hk.ZEITRAEUME if q.chats(z)["vorher"]} == {"tage90", "jahr_roll", "jahr", "gesamt"}
    for z in hk.ZEITRAEUME:
        assert q.summen()[z]["usd"] == q.chats(z)["summe"]["usd"]


def test_abgerechnete_aufrufe_zaehlen_mit_dem_echten_betrag(mit_vorgeschichte):
    alpha = next(c for c in mit_vorgeschichte.chats("heute")["chats"] if c["titel"] == "Alpha bauen")
    je = {m["modell"]: m for m in alpha["je_modell"]}
    assert je["ohne/preis"]["usd"] == pytest.approx(0.5) and alpha["ohne_preis"] == 0
    assert je["m/a"]["usd"] == pytest.approx(2.0 + 3.3)      # 2,0 geschätzt, 3,3 statt geschätzter 1,1 abgerechnet
    assert je["m/a"]["usd_zwischenspeicher"] == pytest.approx(0.3)
    for m in je.values():
        assert m["usd_eingabe"] + m["usd_zwischenspeicher"] + m["usd_ausgabe"] == pytest.approx(m["usd"])


def test_ohne_schluesselstand_bleiben_die_alten_chats(mit_vorgeschichte):
    mit_vorgeschichte.schluesselstand.unlink()
    d = mit_vorgeschichte.chats("gesamt")
    assert d["vorher"] == 0 and any(c["titel"] == "Früher Chat" for c in d["chats"])


def ablesen(q, usd, zeit, **mehr):
    q.verbrauch_datei.write_text(json.dumps({"verbrauch_usd": usd, "zeit": zeit, **mehr}), encoding="utf-8")


def test_laufender_abgleich_zeigt_was_noch_keinem_chat_gehoert(mit_vorgeschichte):
    q = mit_vorgeschichte
    vorher, jetzt = q.summen()["gesamt"]["usd"], q.uhr().timestamp()
    assert q.chats("gesamt")["abgleich"] is None
    ablesen(q, vorher + 2.5, jetzt)
    d = q.chats("gesamt")
    assert d["abgleich"]["offen"] == pytest.approx(2.5) and d["abgleich"]["usd"] == pytest.approx(vorher + 2.5)
    assert d["summe"]["usd"] == pytest.approx(vorher + 2.5) == q.summen()["gesamt"]["usd"]
    assert q.chats("heute")["abgleich"] is None and q.chats("woche")["abgleich"] is None
    for z in hk.ZEITRAEUME:
        assert q.summen()[z]["usd"] == pytest.approx(q.chats(z)["summe"]["usd"])


def test_schaetzung_ueber_der_abrechnung_kuerzt_nichts(mit_vorgeschichte):
    q = mit_vorgeschichte
    vorher = q.summen()["gesamt"]["usd"]
    ablesen(q, vorher - 1, q.uhr().timestamp())
    d = q.chats("gesamt")
    assert d["abgleich"]["offen"] == pytest.approx(-1) and d["summe"]["usd"] == pytest.approx(vorher)


def test_spaetere_aufrufe_zaehlen_nicht_gegen_eine_alte_ablesung(mit_vorgeschichte):
    q = mit_vorgeschichte
    q.summen()
    ablesen(q, 20.0, q._beginn - 1)      # abgelesen, bevor der erste Aufruf protokolliert war
    assert q.chats("gesamt")["abgleich"]["offen"] == pytest.approx(0, abs=1e-6)


@pytest.mark.parametrize("inhalt", ["", "[]", "{}", '{"verbrauch_usd": "7", "zeit": 1}', '{"verbrauch_usd": true, "zeit": 1}',
                                    '{"verbrauch_usd": -1, "zeit": 1}', '{"verbrauch_usd": NaN, "zeit": 1}', '{"verbrauch_usd": 5, "zeit": 99999999999}'])
def test_unbrauchbare_ablesung_aendert_nichts(mit_vorgeschichte, inhalt):
    q = mit_vorgeschichte
    vorher = q.summen()["gesamt"]["usd"]
    q.verbrauch_datei.write_text(inhalt, encoding="utf-8")
    assert q.chats("gesamt")["abgleich"] is None and q.summen()["gesamt"]["usd"] == vorher
