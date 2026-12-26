"""#373: Wochenlimits aus Antigravity, frischere Messung und der Knopf „Aktualisieren“."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest

from orbitdesk import frischmessung, kaskade, leitwarte_daten, leitwarte_ui, signale

JETZT = datetime(2026, 12, 22, 21, 0, tzinfo=timezone.utc)


def _antwort(**anpassen):
    def bucket(kennung, rest, reset=None):
        b = {"bucketId": kennung, "remainingFraction": rest}
        if reset:
            b["resetTime"] = reset
        return {**b, **anpassen.get(kennung.replace("-", "_"), {})}
    return {"response": {"groups": [
        {"displayName": "Gemini Models", "buckets": [
            bucket("gemini-weekly", 0.9684268, "2026-12-28T12:50:10Z"),
            bucket("gemini-5h", 1, "2026-12-23T01:36:03Z")]},
        {"displayName": "Claude and GPT models", "buckets": [bucket("3p-weekly", 0.75), bucket("3p-5h", 1)]},
    ]}}


@pytest.fixture
def server(monkeypatch):
    """Ersetzt nur die HTTP-Anfrage; die Auswertung läuft echt."""
    def setzen(antwort):
        monkeypatch.setattr(signale, "_antigravity_abfrage", lambda *a: antwort)
        return signale._antigravity_quota_summary("127.0.0.1:5000", "test")
    return setzen


def test_beide_wochenlimits_werden_je_gruppe_gelesen(server):
    werte = server(_antwort())
    assert werte["Gemini Woche"] == {"used_percent": 3.2, "resets_at": "2026-12-28T12:50:10+00:00"}
    assert werte["Gemini 5h"]["used_percent"] == 0.0
    assert werte["GPT/Claude Woche"] == {"used_percent": 25.0, "resets_at": None}
    assert werte["GPT/Claude 5h"]["used_percent"] == 0.0
    assert not [name for name in werte if "argon" in name.lower()]


def test_weggelassener_rest_heisst_aufgebraucht_nur_mit_reset(server):
    antwort = _antwort()
    del antwort["response"]["groups"][0]["buckets"][0]["remainingFraction"]   # Protobuf lässt 0 weg
    del antwort["response"]["groups"][1]["buckets"][0]["remainingFraction"]   # kein Reset: nichts gemessen
    werte = server(antwort)
    assert werte["Gemini Woche"]["used_percent"] == 100.0
    assert werte["GPT/Claude Woche"]["used_percent"] is None


@pytest.mark.parametrize("falsch", [{"remainingFraction": "1"}, {"remainingFraction": 1.5}, {"disabled": True}])
def test_ungueltiger_wert_wird_nie_geschaetzt(server, falsch):
    assert server(_antwort(gemini_weekly=falsch))["Gemini Woche"]["used_percent"] is None


@pytest.mark.parametrize("antwort", [None, {}, {"response": {}}, {"response": {"groups": [None, {"buckets": 3}]}}])
def test_unbekannte_antwort_faellt_auf_den_alten_weg_zurueck(server, antwort):
    assert server(antwort) is None


def _messen(tmp_path, **wege):
    (tmp_path / "agy-server.json").write_text(json.dumps(
        {"env": {"ANTIGRAVITY_LS_ADDRESS": "127.0.0.1:5000", "ANTIGRAVITY_CSRF_TOKEN": "test"}}), encoding="utf-8")
    return signale.gemini_messen(ordner=tmp_path, jetzt=JETZT, datei=tmp_path / "gemini-kontingent.json", **wege)


def test_messung_nimmt_zuerst_die_zusammenfassung(tmp_path, server):
    werte = server(_antwort())
    k = _messen(tmp_path, zusammenfassung=lambda *_: werte, transport=lambda *_: pytest.fail("alter Weg benutzt"))
    assert k.fehler is None and k.fenster_nach_name("Gemini Woche").prozent == 3.2
    assert k.fenster_nach_name("GPT/Claude Woche").prozent == 25.0


def test_antigravity_ist_mit_wochenwert_wieder_als_ziel_frei(tmp_path, server):
    """Ohne Wochenwert galt Antigravity als unbekannt und wurde bei einem Limit nie gewählt."""
    werte = server(_antwort())
    k = _messen(tmp_path, zusammenfassung=lambda *_: werte)
    stand = kaskade.harness_verfuegbarkeit("agy", jetzt=JETZT, schwelle=95, gemini=k, agy_konfiguriert=True, agy_probe_429=False)
    assert stand.zustand == kaskade.FREI
    voll = {**werte, "Gemini Woche": {"used_percent": 97.0, "resets_at": "2026-12-28T12:50:10+00:00"}}
    k = _messen(tmp_path, zusammenfassung=lambda *_: voll)
    stand = kaskade.harness_verfuegbarkeit("agy", jetzt=JETZT, schwelle=95, gemini=k, agy_konfiguriert=True, agy_probe_429=False)
    assert stand.zustand == kaskade.LIMIT and "Gemini Woche" in stand.grund


# --- Knopf „Aktualisieren“ -------------------------------------------------------------------------

@pytest.fixture
def messwege(monkeypatch):
    gelaufen: list[str] = []
    monkeypatch.setattr(frischmessung.signale, "gemini_messen", lambda: gelaufen.append("agy"))
    monkeypatch.setattr(frischmessung.codex_messen, "messen", lambda: gelaufen.append("codex"))
    monkeypatch.setattr(frischmessung.claude_messen, "messen", lambda: gelaufen.append("claude"))
    monkeypatch.setattr(frischmessung, "claude_darf", lambda: True)
    return gelaufen


def test_knopf_misst_alle_und_bremst_doppelklicks(messwege):
    zeit = [100.0]
    f = frischmessung.Frischmessung(uhr=lambda: zeit[0])
    assert f.messen() is True and sorted(messwege) == ["agy", "claude", "codex"]
    zeit[0] += 5
    assert f.messen() is False and len(messwege) == 3
    zeit[0] += 15
    assert f.messen() is True and len(messwege) == 6


def test_gescheiterte_messung_haelt_die_anderen_nicht_auf(messwege, monkeypatch):
    def kaputt():
        raise RuntimeError("Netz weg")
    monkeypatch.setattr(frischmessung.codex_messen, "messen", kaputt)
    assert frischmessung.Frischmessung().messen() is True
    assert sorted(messwege) == ["agy", "claude"]


@pytest.mark.parametrize("stand_alter, fehler_alter, kategorie, erwartet", [
    (20, None, "", False),        # Wert ist frisch
    (90, None, "", True),
    (290, 120, "http", False),    # Server hat gerade abgelehnt: nicht nachbohren
    (900, 400, "http", True),
    (900, 30, "netz", True),      # kein Nein des Servers
])
def test_claude_wird_nicht_in_eine_sperre_getrieben(monkeypatch, stand_alter, fehler_alter, kategorie, erwartet):
    monkeypatch.setattr(signale, "claude_lesen", lambda jetzt: signale.Kontingent(
        "Claude", stand=JETZT - timedelta(seconds=stand_alter)))
    zeit = JETZT - timedelta(seconds=fehler_alter or 0)
    monkeypatch.setattr(signale, "messfehler_lesen", lambda: {} if fehler_alter is None else {
        "claude": signale.Messfehler("claude", kategorie, "Text", zeit, zeit)})
    assert frischmessung.claude_darf(JETZT) is erwartet


def test_vorhalter_uebernimmt_frische_kontingente_sofort():
    v = leitwarte_daten.Vorhalter(lambda: {"abos": ["alt"], "issues": [1]})
    v.ergaenzen(abos=["zu frueh"])          # noch kein Stand: nichts zu ergänzen
    assert v.holen()["abos"] == ["alt"]
    v.ergaenzen(abos=["neu"])
    assert v.holen()["abos"] == ["neu"] and v.holen()["issues"] == [1]


def test_karte_zeigt_alter_knopf_und_keine_leeren_balken():
    js = leitwarte_ui.render_js()
    assert '"/api/kontingente/messen"' in js
    assert "return b.bekannt !== false;" in js
    assert "messKnopf(kopf, abo);" in js
    html = leitwarte_ui.render_html()
    # Die Kartenleiste laesst Klicks durch; der Knopf muss sie sich zurueckholen (in der Browserprobe war er tot).
    regel = html[html.index("    .kont-neu {"):]
    assert "pointer-events:auto" in regel[:regel.index("}")]
    assert "Argon" not in js + html
