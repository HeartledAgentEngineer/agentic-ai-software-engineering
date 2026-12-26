"""Orbi-Brain: Gemini-API (Free Tier) zuerst, bei erschöpftem Kontingent sofort OpenRouter (#150)."""
from __future__ import annotations

import io
import json
import urllib.error
from datetime import datetime, timedelta, timezone
from email.message import Message
from pathlib import Path
from types import SimpleNamespace

import pytest

from orbitdesk import orbi_brain, signale, sprach_agent


@pytest.fixture
def daten_env(tmp_path: Path, monkeypatch):
    daten = tmp_path / "daten"
    daten.mkdir()
    monkeypatch.setenv("ORBITDESK_DATEN", str(daten))
    for k in ("OPENROUTER_API_KEY", "OPENROUTER_TTS_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY", "OPENAI_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    return daten


def _utc(*teile: int) -> datetime:
    return datetime(*teile, tzinfo=timezone.utc)


def _codex(prozent: float) -> list[signale.AnbieterLimit]:
    return [
        signale.AnbieterLimit(
            anbieter="Codex",
            titel="OpenAI ChatGPT Plus (Codex)",
            fenster=(signale.Fenster("5h", prozent, None), signale.Fenster("Woche", prozent, None)),
            details={},
        )
    ]


TAGES_429 = json.dumps({
    "error": {
        "code": 429,
        "status": "RESOURCE_EXHAUSTED",
        "details": [{
            "@type": "type.googleapis.com/google.rpc.QuotaFailure",
            "violations": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}],
        }],
    }
})
MINUTEN_429_OPENAI = json.dumps([{
    "error": {
        "code": 429,
        "status": "RESOURCE_EXHAUSTED",
        "details": [
            {"violations": [{"quotaId": "GenerateRequestsPerMinutePerProjectPerModel-FreeTier"}]},
            {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "37s"},
        ],
    }
}])

GEMINI = orbi_brain.BrainWahl("gemini_fast", "gemini", "gemini-4-hydrogen", "Test")
OPENROUTER = orbi_brain.BrainWahl("openrouter_deepseek", "openrouter", "deepseek/deepseek-v4.1-flash", "Test")


# --- Reset-Zeitpunkt (Mitternacht Pacific Time) ------------------------------------------------

@pytest.mark.parametrize(
    ("jetzt", "erwartet"),
    [
        (_utc(2026, 11, 24, 12, 0), _utc(2026, 11, 25, 8, 0)),   # Winterzeit PST (UTC-8)
        (_utc(2026, 7, 1, 12, 0), _utc(2026, 7, 2, 7, 0)),       # Sommerzeit PDT (UTC-7)
        (_utc(2026, 3, 8, 7, 30), _utc(2026, 3, 8, 8, 0)),       # 7.3. 23:30 PST, Mitternacht noch PST
        (_utc(2026, 3, 8, 9, 0), _utc(2026, 3, 9, 7, 0)),        # 8.3. 01:00 PST, Umstellung um 2:00
        (_utc(2026, 10, 31, 20, 0), _utc(2026, 11, 1, 7, 0)),    # 31.10. PDT, Mitternacht noch PDT
        (_utc(2026, 11, 1, 10, 0), _utc(2026, 11, 2, 8, 0)),     # 1.11. 02:00 PST, nach der Umstellung
    ],
)
def test_naechste_mitternacht_pacific(jetzt: datetime, erwartet: datetime):
    assert orbi_brain.naechste_mitternacht_pacific(jetzt) == erwartet


def test_sommerzeitgrenzen_2026():
    beginn, ende = orbi_brain._us_sommerzeit_utc(2026)
    assert beginn == _utc(2026, 3, 8, 10, 0)   # 2. Sonntag im März, 2:00 PST
    assert ende == _utc(2026, 11, 1, 9, 0)     # 1. Sonntag im November, 2:00 PDT


# --- Fehler einordnen --------------------------------------------------------------------------

def test_kontingent_fehler_einordnung():
    tag = orbi_brain._kontingent_fehler(429, TAGES_429)
    assert tag is not None and tag.art == "tag"

    minute = orbi_brain._kontingent_fehler(429, MINUTEN_429_OPENAI)
    assert minute is not None and minute.art == "minute" and minute.retry_s == 37.0

    ohne_body = orbi_brain._kontingent_fehler(429, "")
    assert ohne_body is not None and ohne_body.art == "minute" and ohne_body.retry_s is None

    guthaben = orbi_brain._kontingent_fehler(402, "")
    assert guthaben is not None and guthaben.art == "guthaben"

    assert orbi_brain._kontingent_fehler(500, TAGES_429) is None
    assert orbi_brain._kontingent_fehler(400, "") is None


class _Antwort:
    def __init__(self, status: int, text: str = "", daten: object = None) -> None:
        self.status_code = status
        self.text = text
        self._daten = daten

    def json(self) -> object:
        return self._daten


def _fake_httpx(antwort: _Antwort) -> SimpleNamespace:
    class _Client:
        def __init__(self, timeout: float) -> None:
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_a) -> bool:
            return False

        def post(self, url, headers, json):  # noqa: A002 - Signatur wie httpx
            return antwort

    return SimpleNamespace(Client=_Client)


def test_http_weg_httpx_wirft_kontingent_nur_bei_gemini(monkeypatch):
    monkeypatch.setattr(orbi_brain, "httpx", _fake_httpx(_Antwort(429, TAGES_429)))
    env = {"GEMINI_API_KEY": "attrappe", "OPENROUTER_API_KEY": "attrappe"}
    with pytest.raises(orbi_brain.KontingentErschoepft) as info:
        orbi_brain._http_aufrufen({}, GEMINI, 1.0, env)
    assert info.value.art == "tag"

    # OpenRouter-429 bleibt ein gewöhnlicher Fehler (keine Gemini-Sperre)
    with pytest.raises(RuntimeError) as info2:
        orbi_brain._http_aufrufen({}, OPENROUTER, 1.0, env)
    assert not isinstance(info2.value, orbi_brain.KontingentErschoepft)


def test_http_weg_urllib_wirft_kontingent(monkeypatch):
    monkeypatch.setattr(orbi_brain, "httpx", None)

    def _urlopen(req, timeout):
        raise urllib.error.HTTPError(
            req.full_url, 429, "Too Many Requests", Message(), io.BytesIO(MINUTEN_429_OPENAI.encode())
        )

    monkeypatch.setattr(orbi_brain.urllib.request, "urlopen", _urlopen)
    with pytest.raises(orbi_brain.KontingentErschoepft) as info:
        orbi_brain._http_aufrufen({}, GEMINI, 1.0, {"GEMINI_API_KEY": "attrappe"})
    assert info.value.art == "minute" and info.value.retry_s == 37.0


def test_http_weg_leere_choices_ergeben_leeren_text(monkeypatch):
    monkeypatch.setattr(orbi_brain, "httpx", _fake_httpx(_Antwort(200, daten={"choices": []})))
    assert orbi_brain._http_aufrufen({}, GEMINI, 1.0, {"GEMINI_API_KEY": "attrappe"}) == ""


# --- Sperre merken -----------------------------------------------------------------------------

def test_sperre_setzen_lesen_ablauf_und_kaputte_datei(daten_env: Path):
    jetzt = _utc(2026, 11, 24, 12, 0)
    assert orbi_brain.gemini_sperre_lesen(jetzt) is None

    bis = orbi_brain.gemini_sperre_setzen("tag", jetzt=jetzt)
    assert bis == _utc(2026, 11, 25, 8, 0)
    sperre = orbi_brain.gemini_sperre_lesen(jetzt)
    assert sperre is not None and sperre["art"] == "tag" and sperre["bis"] == bis
    assert orbi_brain.gemini_sperre_lesen(bis) is None          # Reset erreicht → wieder frei

    bis_min = orbi_brain.gemini_sperre_setzen("minute", retry_s=37.0, jetzt=jetzt)
    assert bis_min == jetzt + timedelta(seconds=37)
    assert orbi_brain.gemini_sperre_setzen("minute", jetzt=jetzt) == jetzt + timedelta(seconds=60)

    (daten_env / orbi_brain.GEMINI_SPERRE_DATEINAME).write_text("{kaputt", encoding="utf-8")
    assert orbi_brain.gemini_sperre_lesen(jetzt) is None
    (daten_env / orbi_brain.GEMINI_SPERRE_DATEINAME).write_text("[]", encoding="utf-8")
    assert orbi_brain.gemini_sperre_lesen(jetzt) is None
    assert not list(daten_env.glob("*.tmp"))


# --- Router ------------------------------------------------------------------------------------

def test_router_folgt_api_sperre(daten_env: Path):
    w1 = orbi_brain.waehle_brain("api", limits=_codex(100.0))
    assert w1.profil == "gemini_fast"

    orbi_brain.gemini_sperre_setzen("tag")
    w2 = orbi_brain.waehle_brain("api", limits=_codex(100.0))
    assert w2.profil == "openrouter_deepseek"
    assert "Tageslimit" in w2.grund and "OpenRouter" in w2.grund

    # Ohne Gemini-Schlüssel geht es direkt zu OpenRouter, Sperre hin oder her
    (daten_env / orbi_brain.GEMINI_SPERRE_DATEINAME).unlink()
    w3 = orbi_brain.waehle_brain("api", limits=_codex(100.0), umgebung={"OPENROUTER_API_KEY": "x"})
    assert w3.profil == "openrouter_deepseek"


# --- Wechsel im selben Zug ---------------------------------------------------------------------

def _transport_mit_429(aufrufe: list):
    def _transport(payload, wahl, timeout):
        aufrufe.append((wahl.provider, payload))
        if wahl.provider == "gemini":
            raise orbi_brain.KontingentErschoepft("tag", status=429)
        return '{"art":"antwort","text":"ok"}'

    return _transport


@pytest.mark.parametrize("modus", ["api", "gemini_fast"])
def test_aufrufen_wechselt_bei_429_sofort_zu_openrouter(daten_env: Path, modus: str):
    aufrufe: list = []
    erg = orbi_brain.aufrufen(
        [{"role": "user", "content": "Status"}],
        modus=modus,
        json_mode=True,
        transport=_transport_mit_429(aufrufe),
        limits=_codex(100.0),
    )
    assert [p for p, _ in aufrufe] == ["gemini", "openrouter"]
    assert erg["provider"] == "openrouter" and erg["modell"] == "deepseek/deepseek-v4.1-flash"
    assert erg["ersatz_fuer"] == "gemini" and "OpenRouter" in erg["ersatz_grund"]
    assert "provider" not in aufrufe[0][1]                           # Gemini-Payload unverändert
    assert aufrufe[1][1]["provider"] == {"data_collection": "deny"}   # OpenRouter immer ohne Datensammlung
    assert aufrufe[1][1]["reasoning"] == {"enabled": False, "max_tokens": 0}
    assert aufrufe[1][1]["response_format"] == {"type": "json_object"}
    assert orbi_brain.gemini_sperre_lesen() is not None


def test_nach_sperre_kein_gemini_versuch_und_nach_reset_wieder_gemini(daten_env: Path):
    aufrufe: list = []
    transport = _transport_mit_429(aufrufe)
    orbi_brain.aufrufen([{"role": "user", "content": "Status"}], modus="api", transport=transport, limits=_codex(100.0))
    aufrufe.clear()

    erg = orbi_brain.aufrufen([{"role": "user", "content": "Status"}], modus="api", transport=transport, limits=_codex(100.0))
    assert [p for p, _ in aufrufe] == ["openrouter"]
    assert "ersatz_fuer" not in erg

    # Reset erreicht (Sperre abgelaufen) → Gemini ist wieder erste Wahl
    pfad = daten_env / orbi_brain.GEMINI_SPERRE_DATEINAME
    daten = json.loads(pfad.read_text(encoding="utf-8"))
    daten["bis"] = (datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat()
    pfad.write_text(json.dumps(daten), encoding="utf-8")
    aufrufe.clear()
    orbi_brain.aufrufen([{"role": "user", "content": "Status"}], modus="api", transport=transport, limits=_codex(100.0))
    assert [p for p, _ in aufrufe][0] == "gemini"


def test_ohne_ersatzroute_wird_fehler_weitergereicht(daten_env: Path, monkeypatch):
    gesendet: list = []

    def _http(payload, wahl, timeout, env):
        gesendet.append(wahl.provider)
        raise orbi_brain.KontingentErschoepft("tag", status=429)

    monkeypatch.setattr(orbi_brain, "_http_aufrufen", _http)
    with pytest.raises(orbi_brain.KontingentErschoepft):
        orbi_brain.aufrufen(
            [{"role": "user", "content": "Status"}],
            modus="api",
            umgebung={"GEMINI_API_KEY": "attrappe"},
            limits=_codex(100.0),
        )
    assert gesendet == ["gemini"]                       # kein Versuch ohne OpenRouter-Schlüssel
    assert orbi_brain.gemini_sperre_lesen() is not None  # Sperre trotzdem gemerkt


def test_sperre_nicht_speicherbar_trotzdem_kein_zweiter_gemini_versuch(daten_env: Path, monkeypatch):
    monkeypatch.setattr(orbi_brain, "gemini_sperre_setzen", lambda *a, **k: datetime.now(timezone.utc))
    aufrufe: list = []
    erg = orbi_brain.aufrufen(
        [{"role": "user", "content": "Status"}], modus="api", transport=_transport_mit_429(aufrufe), limits=_codex(100.0)
    )
    assert [p for p, _ in aufrufe] == ["gemini", "openrouter"]
    assert erg["provider"] == "openrouter"


def test_sperre_nicht_speicherbar_nutzt_verfuegbare_openai_route_vor_openrouter(daten_env: Path, monkeypatch):
    monkeypatch.setattr(orbi_brain, "gemini_sperre_setzen", lambda *a, **k: datetime.now(timezone.utc) + timedelta(hours=1))
    gesendet: list[str] = []

    def _http(payload, wahl, timeout, env):
        gesendet.append(wahl.provider)
        if wahl.provider == "gemini":
            raise orbi_brain.KontingentErschoepft("tag", status=429)
        return '{"art":"antwort","text":"ok"}'

    monkeypatch.setattr(orbi_brain, "_http_aufrufen", _http)
    erg = orbi_brain.aufrufen(
        [{"role": "user", "content": "Status"}],
        modus="api",
        umgebung={"GEMINI_API_KEY": "attrappe", "OPENAI_API_KEY": "attrappe"},
        limits=_codex(10.0),
    )
    assert gesendet == ["gemini", "openai"]
    assert erg["provider"] == "openai" and erg["modell"] == "gpt-6-luna"
    assert erg["ersatz_fuer"] == "gemini" and "Codex" in erg["ersatz_grund"]


def test_andere_gemini_fehler_bleiben_wie_bisher(daten_env: Path):
    def _transport(payload, wahl, timeout):
        raise RuntimeError("gemini HTTP 500")

    with pytest.raises(RuntimeError, match="HTTP 500"):
        orbi_brain.aufrufen([{"role": "user", "content": "Status"}], modus="api", transport=_transport, limits=_codex(100.0))
    assert orbi_brain.gemini_sperre_lesen() is None


# --- Datenschutz: fail-closed ------------------------------------------------------------------

def test_sensibilitaetspruefung_fail_closed(daten_env: Path, monkeypatch):
    def _kaputt(_text):
        raise RuntimeError("Prüfung defekt")

    monkeypatch.setattr(sprach_agent, "_thema_sensibel_im_text", _kaputt)
    aufrufe: list = []
    with pytest.raises(orbi_brain.DatenschutzSperre):
        orbi_brain.aufrufen(
            [{"role": "user", "content": "Status"}],
            modus="api",
            transport=lambda p, w, t: aufrufe.append(p) or "darf nie laufen",
        )
    assert aufrufe == []


# --- #387: leere Gemini-Antwort → Ersatzroute im selben Zug ------------------------------------

@pytest.mark.parametrize("modus", ["api", "gemini_fast"])
def test_leere_gemini_antwort_wechselt_zu_openrouter_ohne_sperre(daten_env: Path, modus: str):
    aufrufe: list = []

    def _transport(payload, wahl, timeout):
        aufrufe.append(wahl.provider)
        return "" if wahl.provider == "gemini" else "Zwei Chats arbeiten gerade."

    erg = orbi_brain.aufrufen(
        [{"role": "user", "content": "Was schaust du nach?"}],
        modus=modus,
        transport=_transport,
        limits=_codex(100.0),
    )
    assert aufrufe == ["gemini", "openrouter"]
    assert erg["text"] == "Zwei Chats arbeiten gerade."
    assert erg["provider"] == "openrouter" and erg["ersatz_fuer"] == "gemini"
    assert "leer" in erg["ersatz_grund"]
    assert orbi_brain.gemini_sperre_lesen() is None   # leere Antwort ist kein Kontingent-Ende


def test_leere_antwort_ohne_gemini_bleibt_leer(daten_env: Path):
    aufrufe: list = []

    def _transport(payload, wahl, timeout):
        aufrufe.append(wahl.provider)
        return ""

    erg = orbi_brain.aufrufen([{"role": "user", "content": "Status"}], modus="openrouter_deepseek",
                              transport=_transport, limits=_codex(100.0))
    assert aufrufe == ["openrouter"] and erg["text"] == ""
