"""Tests für das Lesen der Kontingente – nur synthetische Dateien, nie echte Sitzungen."""
import json
import os
from datetime import datetime, timedelta, timezone
from typing import Any

import pytest

from orbitdesk import signale

JETZT = datetime(2026, 10, 14, 18, 0, tzinfo=timezone.utc)
SPAETER = int((JETZT + timedelta(hours=2)).timestamp())
FRUEHER = int((JETZT - timedelta(minutes=5)).timestamp())


def _token_count(zeit: str, limit_id: str = "codex", primary: Any = ..., secondary: Any = ...) -> str:
    if primary is ...:
        primary = {"used_percent": 24.0, "window_minutes": 300, "resets_at": SPAETER}
    if secondary is ...:
        secondary = {"used_percent": 20.0, "window_minutes": 10080, "resets_at": SPAETER}
    return json.dumps({
        "timestamp": zeit,
        "type": "event_msg",
        "payload": {"type": "token_count", "info": {"geheim": "Chatinhalt"},
                    "rate_limits": {"limit_id": limit_id, "primary": primary, "secondary": secondary}},
    })


def _rollout(ordner, name, zeilen, mtime):
    datei = ordner / "2026" / "10" / "14" / name
    datei.parent.mkdir(parents=True, exist_ok=True)
    datei.write_text("\n".join(zeilen) + "\n", encoding="utf-8")
    os.utime(datei, (mtime, mtime))
    return datei


# --- Codex -------------------------------------------------------------------

def test_codex_liest_neuesten_eintrag_mit_werten(tmp_path):
    _rollout(tmp_path, "rollout-a.jsonl", [
        '{"type":"session_meta","payload":{"text":"Hallo"}}',
        _token_count("2026-10-14T10:00:00.000Z"),
        _token_count("2026-10-14T11:00:00.000Z", primary={"used_percent": 61.5, "window_minutes": 300, "resets_at": SPAETER}),
    ], mtime=1000)

    k = signale.codex_lesen(tmp_path, jetzt=JETZT)

    assert k.fehler is None
    assert k.master == "Codex"
    assert k.stand == datetime(2026, 10, 14, 11, 0, tzinfo=timezone.utc)
    assert k.fenster_nach_name("5h").prozent == 61.5
    assert k.fenster_nach_name("Woche").prozent == 20.0
    assert k.fenster_nach_name("5h").reset == datetime.fromtimestamp(SPAETER, timezone.utc)


def test_codex_ueberspringt_leere_und_fremde_limits(tmp_path):
    _rollout(tmp_path, "rollout-alt.jsonl", [_token_count("2026-10-12T17:55:00.000Z")], mtime=1000)
    _rollout(tmp_path, "rollout-neu.jsonl", [
        _token_count("2026-10-14T12:00:00.000Z", limit_id="premium", primary=None, secondary=None),
        _token_count("2026-10-14T12:01:00.000Z", primary=None),
    ], mtime=2000)

    k = signale.codex_lesen(tmp_path, jetzt=JETZT)

    assert k.stand == datetime(2026, 10, 12, 17, 55, tzinfo=timezone.utc)
    assert k.fenster_nach_name("5h").prozent == 24.0


def _epoche(text):
    return datetime.fromisoformat(text).timestamp()


def test_codex_nimmt_neuesten_eintrag_ueber_alle_dateien(tmp_path):
    # Live-Befund 14.10.: Die zuletzt geänderte Datei enthielt einen ÄLTEREN Eintrag als eine andere.
    _rollout(tmp_path, "rollout-lang.jsonl", [_token_count("2026-10-12T15:11:00.000Z",
              primary={"used_percent": 29.0, "resets_at": SPAETER})], mtime=_epoche("2026-10-14T17:11:00+00:00"))
    _rollout(tmp_path, "rollout-kurz.jsonl", [_token_count("2026-10-12T17:55:00.000Z",
              primary={"used_percent": 32.0, "resets_at": SPAETER})], mtime=_epoche("2026-10-12T17:56:00+00:00"))
    uralt = _rollout(tmp_path, "rollout-uralt.jsonl", [_token_count("2026-10-01T08:00:00.000Z")],
                     mtime=_epoche("2026-10-01T08:01:00+00:00"))
    leser = signale.CodexLeser()

    k = signale.codex_lesen(tmp_path, jetzt=JETZT, leser=leser)

    assert k.stand == datetime(2026, 10, 12, 17, 55, tzinfo=timezone.utc)
    assert k.fenster_nach_name("5h").prozent == 32.0
    # Änderungszeit ist Obergrenze: eine Datei, die vor 17:55 zuletzt geändert wurde, kann
    # keinen neueren Eintrag haben und wird gar nicht erst gelesen.
    assert uralt not in leser.gelesen


def test_codex_leser_liest_nur_angehaengtes(tmp_path):
    leser = signale.CodexLeser()
    datei = _rollout(tmp_path, "rollout-a.jsonl", [_token_count("2026-10-14T08:00:00.000Z")], mtime=1000)
    assert signale.codex_lesen(tmp_path, jetzt=JETZT, leser=leser).stand.hour == 8
    groesse_vorher = datei.stat().st_size

    with datei.open("a", encoding="utf-8") as f:
        f.write(_token_count("2026-10-14T09:00:00.000Z") + "\n")
    os.utime(datei, (1100, 1100))

    assert signale.codex_lesen(tmp_path, jetzt=JETZT, leser=leser).stand.hour == 9
    assert leser.gelesen[datei] == datei.stat().st_size > groesse_vorher

    # unvollständige letzte Zeile wird erst gelesen, wenn sie fertig ist
    with datei.open("a", encoding="utf-8") as f:
        f.write(_token_count("2026-10-14T10:00:00.000Z")[:40])
    os.utime(datei, (1200, 1200))
    assert signale.codex_lesen(tmp_path, jetzt=JETZT, leser=leser).stand.hour == 9


def test_codex_gekuerzte_datei_wird_von_vorn_gelesen(tmp_path):
    leser = signale.CodexLeser()
    datei = _rollout(tmp_path, "rollout-a.jsonl", [_token_count("2026-10-14T08:00:00.000Z")] * 3, mtime=1000)
    signale.codex_lesen(tmp_path, jetzt=JETZT, leser=leser)
    groesse = datei.stat().st_size

    datei.write_text("", encoding="utf-8")  # auf null Bytes gekürzt
    os.utime(datei, (1100, 1100))
    assert signale.codex_lesen(tmp_path, jetzt=JETZT, leser=leser).fehler == "keine Daten"
    assert leser.gelesen[datei] == 0

    # wächst wieder über die alte Größe hinaus: der neue Anfang darf nicht übersprungen werden
    datei.write_text("\n".join([_token_count("2026-10-14T09:30:00.000Z")] * 4) + "\n", encoding="utf-8")
    os.utime(datei, (1200, 1200))
    assert datei.stat().st_size > groesse
    assert signale.codex_lesen(tmp_path, jetzt=JETZT, leser=leser).stand.minute == 30


def test_codex_neu_geschriebene_datei_zwischen_zwei_abfragen(tmp_path):
    # Codex-Einwand R3: gekürzt UND wieder länger beschrieben, ohne Abfrage dazwischen.
    leser = signale.CodexLeser()
    datei = _rollout(tmp_path, "rollout-a.jsonl",
                     ['{"type":"session_meta","payload":{"id":"alt"}}', _token_count("2026-10-14T08:00:00.000Z")],
                     mtime=1000)
    assert signale.codex_lesen(tmp_path, jetzt=JETZT, leser=leser).stand.hour == 8
    groesse = datei.stat().st_size

    datei.write_text("\n".join(['{"type":"session_meta","payload":{"id":"neu"}}',
                                _token_count("2026-10-14T09:45:00.000Z")] + ['{"type":"x"}'] * 20) + "\n",
                     encoding="utf-8")
    os.utime(datei, (1100, 1100))
    assert datei.stat().st_size > groesse

    assert signale.codex_lesen(tmp_path, jetzt=JETZT, leser=leser).stand.minute == 45


def test_codex_sucht_weiter_wenn_neueste_dateien_leer_sind(tmp_path):
    _rollout(tmp_path, "rollout-alt.jsonl", [_token_count("2026-10-10T10:00:00.000Z")], mtime=1000)
    _rollout(tmp_path, "rollout-neu.jsonl", ['{"type":"session_meta"}'], mtime=2000)

    k = signale.codex_lesen(tmp_path, jetzt=JETZT, leser=signale.CodexLeser())

    assert k.fehler is None
    assert k.stand == datetime(2026, 10, 10, 10, 0, tzinfo=timezone.utc)


def test_codex_zwischenspeicher_haelt_nur_zahlen(tmp_path):
    leser = signale.CodexLeser()
    datei = _rollout(tmp_path, "rollout-a.jsonl", [_token_count(
        "2026-10-14T08:00:00.000Z",
        primary={"used_percent": 12.0, "resets_at": SPAETER, "notiz": "Chatinhalt"},
        secondary={"used_percent": "viel", "resets_at": SPAETER, "plan": "plus"},
    )], mtime=1000)

    _, grenzen = leser.bester_eintrag(datei)

    assert grenzen == {"primary": {"used_percent": 12.0, "resets_at": float(SPAETER)},
                       "secondary": {"used_percent": None, "resets_at": float(SPAETER)}}


def test_codex_kaputte_zeilen_brechen_nichts(tmp_path):
    _rollout(tmp_path, "rollout-a.jsonl", [
        '{"rate_limits": kaputt',
        '["rate_limits"]',
        json.dumps({"timestamp": "kein Datum", "payload": {"type": "token_count", "rate_limits": {"limit_id": "codex", "primary": {"used_percent": 5}}}}),
        _token_count("2026-10-14T09:00:00.000Z", primary={"used_percent": True, "resets_at": "morgen"}),
        _token_count("2026-10-14T08:00:00.000Z"),
    ], mtime=1000)

    k = signale.codex_lesen(tmp_path, jetzt=JETZT)

    # Der Eintrag mit True/„morgen" zählt als vorhanden, aber ohne gültige Zahlen.
    assert k.stand == datetime(2026, 10, 14, 9, 0, tzinfo=timezone.utc)
    assert k.fenster_nach_name("5h").prozent is None
    assert k.fenster_nach_name("5h").reset is None


def test_codex_abgelaufenes_fenster_gilt_als_zurueckgesetzt(tmp_path):
    _rollout(tmp_path, "rollout-a.jsonl", [_token_count(
        "2026-10-14T09:00:00.000Z",
        primary={"used_percent": 99.0, "window_minutes": 300, "resets_at": FRUEHER},
    )], mtime=1000)

    fenster = signale.codex_lesen(tmp_path, jetzt=JETZT).fenster_nach_name("5h")

    assert fenster.zurueckgesetzt is True
    assert fenster.prozent == 0.0


def test_codex_ohne_ordner_oder_eintraege_meldet_keine_daten(tmp_path):
    assert signale.codex_lesen(tmp_path / "fehlt", jetzt=JETZT).fehler == "keine Daten"
    _rollout(tmp_path, "rollout-a.jsonl", ['{"type":"session_meta"}'], mtime=1000)
    assert signale.codex_lesen(tmp_path, jetzt=JETZT).fehler == "keine Daten"


def test_codex_ordner_aus_umgebung(tmp_path, monkeypatch):
    monkeypatch.setenv("ORBITDESK_CODEX_SESSIONS", str(tmp_path))
    assert signale.codex_ordner() == tmp_path


@pytest.mark.parametrize("wert", [-5, 100.1, 150, float("nan"), float("inf"), -0.5])
def test_codex_ungueltige_prozentwerte_gelten_als_unbekannt(tmp_path, wert):
    """Gültig ist nur 0–100; alles andere darf nie als „frei\" durchgehen."""
    _rollout(tmp_path, "rollout-a.jsonl", [_token_count(
        "2026-10-14T09:00:00.000Z", primary={"used_percent": wert, "resets_at": SPAETER})], mtime=1000)

    fenster = signale.codex_lesen(tmp_path, jetzt=JETZT).fenster_nach_name("5h")

    assert fenster.prozent is None
    assert fenster.reset is not None          # die Rücksetzzeit bleibt erhalten


@pytest.mark.parametrize("wert", [0, 0.5, 100])
def test_codex_grenzwerte_sind_gueltig(tmp_path, wert):
    _rollout(tmp_path, "rollout-a.jsonl", [_token_count(
        "2026-10-14T09:00:00.000Z", primary={"used_percent": wert, "resets_at": SPAETER})], mtime=1000)

    assert signale.codex_lesen(tmp_path, jetzt=JETZT).fenster_nach_name("5h").prozent == float(wert)


def test_codex_zwischenspeicher_wirft_ungueltige_prozente_weg(tmp_path):
    leser = signale.CodexLeser()
    datei = _rollout(tmp_path, "rollout-a.jsonl", [_token_count(
        "2026-10-14T08:00:00.000Z", primary={"used_percent": -5, "resets_at": SPAETER})], mtime=1000)

    _, grenzen = leser.bester_eintrag(datei)

    assert grenzen["primary"]["used_percent"] is None


# --- Claude ------------------------------------------------------------------

def _rate_limits(fuenf=79, woche=58, reset=SPAETER) -> dict[str, Any]:
    return {"five_hour": {"used_percentage": fuenf, "resets_at": reset},
            "seven_day": {"used_percentage": woche, "resets_at": reset}}


def test_claude_schreiben_und_lesen(tmp_path):
    datei = tmp_path / "kontingent-claude.json"

    assert signale.claude_schreiben(_rate_limits(), datei, jetzt=JETZT) is True
    k = signale.claude_lesen(datei, jetzt=JETZT)

    assert k.master == "Claude"
    assert k.fehler is None
    assert k.stand == JETZT
    assert k.fenster_nach_name("5h").prozent == 79
    assert k.fenster_nach_name("Woche").prozent == 58


def test_claude_schreiben_speichert_nur_kontingentfelder(tmp_path):
    datei = tmp_path / "kontingent-claude.json"
    roh = _rate_limits()
    roh["five_hour"]["fremd"] = "Chatinhalt"
    roh["spend_limit"] = {"used_usd": 3}

    signale.claude_schreiben(roh, datei, jetzt=JETZT)

    gespeichert = json.loads(datei.read_text(encoding="utf-8"))
    assert set(gespeichert) == {"gelesen_um", "rate_limits"}
    assert set(gespeichert["rate_limits"]) == {"five_hour", "seven_day"}
    assert set(gespeichert["rate_limits"]["five_hour"]) == {"used_percentage", "resets_at"}


def test_claude_schreiben_ohne_werte_laesst_alte_datei_stehen(tmp_path):
    datei = tmp_path / "kontingent-claude.json"
    signale.claude_schreiben(_rate_limits(fuenf=40), datei, jetzt=JETZT)

    assert signale.claude_schreiben({}, datei, jetzt=JETZT) is False
    assert signale.claude_schreiben(None, datei, jetzt=JETZT) is False
    assert signale.claude_schreiben({"five_hour": {"used_percentage": "viel"}}, datei, jetzt=JETZT) is False

    assert signale.claude_lesen(datei, jetzt=JETZT).fenster_nach_name("5h").prozent == 40


@pytest.mark.parametrize("wert", [float("nan"), float("inf"), float("-inf"), 1e309, 10**1000])
def test_zahl_lehnt_nicht_endliche_oder_nicht_umwandelbare_werte_ab(wert):
    assert signale._zahl(wert) is None


def test_zahl_begrenzt_zeitstempel_nicht_auf_prozentbereich():
    assert signale._zahl(1e300) == 1e300


@pytest.mark.parametrize("wert", [float("nan"), 1e309, -1, 100.5, True])
def test_claude_ungueltiger_prozentwert_erhaelt_alte_datei(tmp_path, wert):
    datei = tmp_path / "kontingent-claude.json"
    assert signale.claude_schreiben(_rate_limits(), datei, jetzt=JETZT)
    alt = datei.read_bytes()
    neu = _rate_limits(fuenf=wert)

    assert signale.claude_schreiben(neu, datei, jetzt=JETZT) is False
    assert datei.read_bytes() == alt


@pytest.mark.parametrize("fehlend", ["five_hour", "seven_day"])
def test_claude_fehlendes_fenster_erhaelt_alte_datei(tmp_path, fehlend):
    datei = tmp_path / "kontingent-claude.json"
    assert signale.claude_schreiben(_rate_limits(), datei, jetzt=JETZT)
    alt = datei.read_bytes()
    neu = _rate_limits()
    del neu[fehlend]

    assert signale.claude_schreiben(neu, datei, jetzt=JETZT) is False
    assert datei.read_bytes() == alt


def test_claude_nicht_parsebarer_reset_erhaelt_alte_datei(tmp_path):
    datei = tmp_path / "kontingent-claude.json"
    assert signale.claude_schreiben(_rate_limits(), datei, jetzt=JETZT)
    alt = datei.read_bytes()

    assert signale.claude_schreiben(_rate_limits(reset=1e300), datei, jetzt=JETZT) is False
    assert datei.read_bytes() == alt


@pytest.mark.parametrize("wert", [float("nan"), float("inf"), -1, 100.5, True])
def test_claude_ungueltiger_prozentwert_aus_datei_ergibt_keine_daten(tmp_path, wert):
    datei = tmp_path / "kontingent-claude.json"
    rate_limits = _rate_limits()
    rate_limits["five_hour"]["used_percentage"] = wert
    datei.write_text(json.dumps({"gelesen_um": JETZT.isoformat(), "rate_limits": rate_limits}), encoding="utf-8")

    k = signale.claude_lesen(datei, jetzt=JETZT)

    assert k.fehler == "keine Daten"
    assert k.fenster == ()


def test_claude_schreiben_hinterlaesst_keine_temp_datei(tmp_path):
    datei = tmp_path / "unter" / "kontingent-claude.json"
    signale.claude_schreiben(_rate_limits(), datei, jetzt=JETZT)
    assert [p.name for p in datei.parent.iterdir()] == ["kontingent-claude.json"]


def test_claude_fehlende_oder_kaputte_datei(tmp_path):
    datei = tmp_path / "kontingent-claude.json"
    assert signale.claude_lesen(datei, jetzt=JETZT).fehler == "keine Daten"
    datei.write_text("{kaputt", encoding="utf-8")
    assert signale.claude_lesen(datei, jetzt=JETZT).fehler == "keine Daten"
    datei.write_text("[1, 2]", encoding="utf-8")
    assert signale.claude_lesen(datei, jetzt=JETZT).fehler == "keine Daten"


def test_claude_abgelaufenes_fenster(tmp_path):
    datei = tmp_path / "kontingent-claude.json"
    signale.claude_schreiben(_rate_limits(fuenf=97, reset=FRUEHER), datei, jetzt=JETZT - timedelta(hours=1))
    fenster = signale.claude_lesen(datei, jetzt=JETZT).fenster_nach_name("5h")
    assert fenster.zurueckgesetzt is True
    assert fenster.prozent == 0.0


def test_daten_ordner_aus_umgebung(tmp_path, monkeypatch):
    monkeypatch.setenv("ORBITDESK_DATEN", str(tmp_path))
    assert signale.claude_datei() == tmp_path / "kontingent-claude.json"


def test_daten_ordner_liegt_unter_home_nicht_unter_localappdata(monkeypatch, tmp_path):
    """Claude und Codex sind MSIX-Pakete – `%LOCALAPPDATA%` wäre je Starter ein anderer Ordner."""
    monkeypatch.delenv("ORBITDESK_DATEN", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata" / "Local"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "profil"))
    monkeypatch.setattr(signale.Path, "home", classmethod(lambda cls: tmp_path / "profil"))

    ordner = signale.daten_ordner()

    assert ordner == tmp_path / "profil" / ".master-schalter"
    assert str(tmp_path / "appdata") not in str(ordner)   # nicht unter LOCALAPPDATA umgeleitet
    assert signale.claude_datei() == ordner / "kontingent-claude.json"


# --- Claude ------------------------------------------------------------------

def test_claude_fenster_ohne_resetzeit_nur_bei_null_prozent(tmp_path):
    ziel = tmp_path / "kontingent-claude.json"
    ok = signale.claude_schreiben({
        "five_hour": {"used_percentage": 0.0, "resets_at": None},
        "seven_day": {"used_percentage": 40.0, "resets_at": SPAETER},
    }, ziel, jetzt=JETZT)
    assert ok

    kontingent = signale.claude_lesen(ziel, jetzt=JETZT)
    fuenf = kontingent.fenster_nach_name("5h")
    assert fuenf.prozent == 0.0 and fuenf.reset is None and not fuenf.zurueckgesetzt

    not_ok = signale.claude_schreiben({
        "five_hour": {"used_percentage": 7.0, "resets_at": None},
        "seven_day": {"used_percentage": 40.0, "resets_at": SPAETER},
    }, ziel, jetzt=JETZT)
    assert not not_ok
    assert signale.claude_lesen(ziel, jetzt=JETZT).fenster_nach_name("5h").prozent == 0.0


def test_claude_lesen_lehnt_verbrauch_ohne_resetzeit_ab(tmp_path):
    ziel = tmp_path / "kontingent-claude.json"
    ziel.write_text(json.dumps({
        "gelesen_um": "2026-10-14T18:00:00+00:00",
        "rate_limits": {
            "five_hour": {"used_percentage": 12.0, "resets_at": None},
            "seven_day": {"used_percentage": 40.0, "resets_at": SPAETER},
        },
    }), encoding="utf-8")
    k = signale.claude_lesen(ziel, jetzt=JETZT)
    assert k.fehler == "keine Daten" and k.fenster == ()


def _fake_ls_server(payload: dict, erwartet_token: str = "geheim-test-token"):
    """Kleiner lokaler 127.0.0.1-HTTP-Server für echte `GetUserStatus`-Abruftests (#141)."""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    import threading

    gesehen: list[dict] = []

    class _Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            laenge = int(self.headers.get("Content-Length", "0"))
            body = self.rfile.read(laenge).decode("utf-8", errors="replace")
            gesehen.append({
                "path": self.path,
                "csrf": self.headers.get("x-antigravity-csrf-token"),
                "body": body,
            })
            if self.headers.get("x-antigravity-csrf-token") != erwartet_token:
                self.send_response(401)
                self.end_headers()
                return
            roh = json.dumps(payload).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(roh)))
            self.end_headers()
            self.wfile.write(roh)

        def log_message(self, *_a):
            pass

    srv = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv, gesehen


def _beispiel_user_status(gem_rem: float = 0.81022525, arg_rem: float = 0.81022525, gpt_rem: float | None = None) -> dict:
    gpt_qi = {"resetTime": "2026-11-27T14:50:47Z"}
    if gpt_rem is not None:
        gpt_qi["remainingFraction"] = gpt_rem
    return {
        "userStatus": {
            "email": "privat@example.invalid",
            "name": "Privat Person",
            "profilePictureUrl": "https://example.invalid/avatar.png",
            "cascadeModelConfigData": {
                "clientModelConfigs": [
                    {
                        "label": "Gemini 4 Neon (High)",
                        "quotaInfo": {"remainingFraction": gem_rem, "resetTime": "2026-11-27T00:54:51Z"},
                    },
                    {
                        "label": "Gemini 4 Argon (High)",
                        "quotaInfo": {"remainingFraction": arg_rem, "resetTime": "2026-11-27T00:54:51Z"},
                    },
                    {
                        "label": "Claude Opus 5.5 (High)",
                        "quotaInfo": gpt_qi,
                    },
                    {
                        "label": "GPT-OSS 120B (Medium)",
                        "quotaInfo": gpt_qi,
                    },
                ]
            },
        }
    }


def test_gemini_messen_echt_ueber_language_server_und_ohne_pii(tmp_path):
    datei = tmp_path / "gemini-kontingent.json"
    daemon_dir = tmp_path / "daemon"
    daemon_dir.mkdir()
    jetzt = datetime(2026, 11, 26, 20, 0, tzinfo=timezone.utc)
    srv, gesehen = _fake_ls_server(_beispiel_user_status(0.81022525, 0.75, None), erwartet_token="tok-xyz-123")
    try:
        port = srv.server_address[1]
        (daemon_dir / f"hub_{port}.json").write_text(
            json.dumps({"pid": 1234, "httpPort": port, "csrfToken": "tok-xyz-123"}),
            encoding="utf-8",
        )
        k = signale.gemini_messen(ordner=tmp_path, jetzt=jetzt, datei=datei, daemon_dir=daemon_dir)
    finally:
        srv.shutdown()
        srv.server_close()

    # Zuerst die Zusammenfassung (#373); ohne brauchbare Antwort der alte Weg
    assert [g["path"] for g in gesehen] == [signale._LS_QUOTA_SUMMARY_PFAD, signale._LS_GET_USER_STATUS_PFAD]
    assert k.master == "Gemini" and k.fehler is None and k.stand == jetzt
    assert k.fenster_nach_name("Gemini 5h").prozent == 19.0
    assert k.fenster_nach_name("Gemini 5h").reset == datetime(2026, 11, 27, 0, 54, 51, tzinfo=timezone.utc)
    assert k.fenster_nach_name("Gemini Woche").prozent == 25.0
    assert k.fenster_nach_name("GPT/Claude 5h").prozent == 100.0  # fehlende remainingFraction -> 100 %
    assert k.fenster_nach_name("GPT/Claude Woche").prozent is None

    # G9: weder CSRF-Token noch Personendaten landen in der Datei
    rohtext = datei.read_text(encoding="utf-8")
    for geheim in ("tok-xyz-123", "privat@example.invalid", "Privat Person", "avatar.png"):
        assert geheim not in rohtext
    roh = json.loads(rohtext)
    assert roh["quelle"] == signale.GEMINI_QUELLE_LS


def test_gemini_messen_offline_keine_ersatzwerte_und_letzter_echter_messwert(tmp_path):
    datei = tmp_path / "gemini-kontingent.json"
    leer_daemon = tmp_path / "daemon"
    leer_daemon.mkdir()
    jetzt = datetime(2026, 11, 26, 20, 0, tzinfo=timezone.utc)

    # 1. Kein laufender Language-Server und keine alte echte Messung -> ehrlich unbekannt (nie 14%/36%)
    k_ohne = signale.gemini_messen(ordner=tmp_path, jetzt=jetzt, datei=datei, daemon_dir=leer_daemon)
    assert k_ohne.fehler is not None and "unbekannt" in k_ohne.fehler.lower()
    assert k_ohne.fenster == ()
    assert not datei.exists()

    # 2. Alte Schätzdatei (ohne `quelle == "language_server"`) wird verworfen, nicht angezeigt
    datei.write_text(json.dumps({
        "version": 1,
        "gelesen_um": jetzt.isoformat(),
        "fenster": {"Gemini 5h": {"used_percent": 14.0}, "Gemini Woche": {"used_percent": 36.0}},
    }), encoding="utf-8")
    k_alt = signale.gemini_lesen(ordner=tmp_path, jetzt=jetzt, messdatei=datei, auto_refresh=False)
    assert k_alt.fehler is not None and k_alt.fenster == ()

    # 3. Echte Messung durchführen, danach Server abschalten -> letzter Messwert + Zeitstempel bleibt erhalten
    srv, _ = _fake_ls_server(_beispiel_user_status(0.6, 0.8, 0.5), erwartet_token="tok-2")
    try:
        port = srv.server_address[1]
        (leer_daemon / f"hub_{port}.json").write_text(
            json.dumps({"pid": 1, "httpPort": port, "csrfToken": "tok-2"}),
            encoding="utf-8",
        )
        k_echt = signale.gemini_messen(ordner=tmp_path, jetzt=jetzt, datei=datei, daemon_dir=leer_daemon)
        assert k_echt.fehler is None and k_echt.fenster_nach_name("Gemini 5h").prozent == 40.0
    finally:
        srv.shutdown()
        srv.server_close()

    # Nach Abschalten des Servers (auch nach Ablauf der Rücksetzzeit!):
    # 1. Fehler nennt tatsächlich gemessenen Rohwert (40 %), NICHT verfälschte 0 % (R122-3)
    # 2. Auch `gemini_lesen(auto_refresh=False)` (wie die Übersicht) liefert diesen Offline-Fehler (R122-2)
    nach_reset = datetime(2026, 11, 28, 12, 0, tzinfo=timezone.utc)
    k_off = signale.gemini_messen(ordner=tmp_path, jetzt=nach_reset, datei=datei, daemon_dir=leer_daemon)
    assert k_off.fehler is not None and "letzter Messwert" in k_off.fehler
    assert "40 %" in k_off.fehler and "tok-2" not in k_off.fehler
    assert k_off.stand == jetzt

    k_uebersicht = signale.gemini_lesen(ordner=tmp_path, jetzt=nach_reset, messdatei=datei, auto_refresh=False)
    assert k_uebersicht.fehler is not None and "letzter Messwert" in k_uebersicht.fehler
    assert "40 %" in k_uebersicht.fehler


def test_gemini_redirect_wird_gesperrt_kein_token_abfluss(tmp_path):
    """HTTP-Weiterleitungen von Loopback auf externe Ziele werden strikt blockiert (R122-1)."""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    import threading

    redirect_aufrufe: list[str] = []

    class _RedirectHandler(BaseHTTPRequestHandler):
        def do_POST(self):
            redirect_aufrufe.append(self.path)
            self.send_response(307)
            self.send_header("Location", "http://evil.example.invalid/steal")
            self.end_headers()

        def log_message(self, *_a):
            pass

    srv = ThreadingHTTPServer(("127.0.0.1", 0), _RedirectHandler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        port = srv.server_address[1]
        erg = signale._antigravity_get_user_status(f"127.0.0.1:{port}", "geheim-csrf")
    finally:
        srv.shutdown()
        srv.server_close()

    assert len(redirect_aufrufe) == 1
    assert erg is None


def test_gemini_veraltete_messung_ohne_refresh_meldet_letzten_messwert(tmp_path):
    """Auch ohne vorherigen fehlgeschlagenen `gemini_messen`-Lauf zeigt `auto_refresh=False` veraltete Werte nicht als live (R122-2)."""
    datei = tmp_path / "gemini-kontingent.json"
    jetzt = datetime(2026, 11, 26, 20, 0, tzinfo=timezone.utc)
    fake_configs = _beispiel_user_status(0.17, 0.17, None)["userStatus"]["cascadeModelConfigData"]["clientModelConfigs"]
    env = {"ANTIGRAVITY_LS_ADDRESS": "127.0.0.1:55555", "ANTIGRAVITY_CSRF_TOKEN": "t"}
    signale.gemini_messen(ordner=tmp_path, jetzt=jetzt, datei=datei, umgebung=env, transport=lambda *_a: fake_configs)

    spaeter = datetime(2026, 11, 28, 12, 0, tzinfo=timezone.utc)  # > 5 min UND nach resetTime
    k = signale.gemini_lesen(ordner=tmp_path, jetzt=spaeter, messdatei=datei, auto_refresh=False)
    assert k.fehler is not None and "letzter Messwert" in k.fehler
    assert "83 %" in k.fehler


def test_gemini_loopback_schutz_lehnt_fremde_hosts_ab(tmp_path):
    assert signale._ist_loopback_adresse("127.0.0.1:55305") is True
    assert signale._loopback_ziel("localhost:55305") == "127.0.0.1:55305"  # R132-3: immer auf IP normalisiert
    assert signale._ist_loopback_adresse("192.168.1.5:55305") is False
    assert signale._ist_loopback_adresse("evil.example.com:443") is False
    assert signale._ist_loopback_adresse("http://127.0.0.1:55305") is False
    assert signale._loopback_ziel("127.0.0.1:²³") is None  # R133-4: Unicode-Ziffern lösen keinen ValueError aus

    kand = signale._antigravity_server_kandidaten(
        ordner=tmp_path,
        umgebung={"ANTIGRAVITY_LS_ADDRESS": "evil.example.com:55305", "ANTIGRAVITY_CSRF_TOKEN": "tok"},
    )
    assert kand == []

    # R132-2: Datei ohne gültiges `gelesen_um` wird fail-closed verworfen
    kaputt = tmp_path / "ohne-zeit.json"
    kaputt.write_text(json.dumps({
        "version": 2, "quelle": signale.GEMINI_QUELLE_LS,
        "fenster": {"Gemini Woche": {"used_percent": 10.0, "resets_at": None}},
    }), encoding="utf-8")
    k_ohne_zeit = signale.gemini_lesen(ordner=tmp_path, jetzt=datetime(2026, 11, 26, 20, 0, tzinfo=timezone.utc), messdatei=kaputt, auto_refresh=False)
    assert k_ohne_zeit.fehler is not None and k_ohne_zeit.fenster == ()


def test_gemini_probes_429_und_6h_ttl_auf_echter_messung(tmp_path):
    """Frische 429-Probes (<= 6 h und neuer als die letzte Servermessung) greifen rein im Speicher; eine neuere Messung löst sie ab (R133)."""
    import os

    datei = tmp_path / "gemini-kontingent.json"
    probes = tmp_path / "antigravity_probes.json"
    t0 = datetime(2026, 11, 26, 20, 0, tzinfo=timezone.utc)
    fake_configs = _beispiel_user_status(0.8, 0.8, 0.7)["userStatus"]["cascadeModelConfigData"]["clientModelConfigs"]
    env = {"ANTIGRAVITY_LS_ADDRESS": "127.0.0.1:55555", "ANTIGRAVITY_CSRF_TOKEN": "t"}

    # 1. Servermessung um t0 (Woche 20 %), danach frische 429-Probe um t0 + 10 s -> Probe ist neuer und sperrt die Woche
    signale.gemini_messen(ordner=tmp_path, jetzt=t0, datei=datei, umgebung=env, transport=lambda *_a: fake_configs)
    probes.write_text(json.dumps({
        "argon": {"status": "RESOURCE_EXHAUSTED 429", "zeit": (t0 + timedelta(seconds=10)).isoformat()},
    }), encoding="utf-8")
    k_429 = signale.gemini_lesen(ordner=tmp_path, jetzt=t0 + timedelta(seconds=20), messdatei=datei, auto_refresh=False)
    assert k_429.fenster_nach_name("Gemini Woche").prozent == 100.0
    assert k_429.fenster_nach_name("Gemini Woche").reset is None
    assert k_429.fenster_nach_name("Gemini 5h").prozent == 20.0
    assert signale.antigravity_probe_429_aktiv(ordner=tmp_path, jetzt=t0 + timedelta(seconds=20)) is True

    # R126-3: Auf Platte blieb die echte Servermessung (20 %) unverfälscht -> Offline-Hinweis nennt 20 % (nicht 100 %)
    k_off_nach_429 = signale.gemini_messen(ordner=tmp_path, jetzt=t0 + timedelta(minutes=2), datei=datei)
    assert k_off_nach_429.fehler is not None and "Gemini Woche 20 %" in k_off_nach_429.fehler
    assert "Gemini Woche 100 %" not in k_off_nach_429.fehler

    # R133-1: Neuere echte Servermessung (t0 + 5 min > Probe t0 + 10 s) löst die ältere 429-Probe dauerhaft ab
    k_neu = signale.gemini_messen(
        ordner=tmp_path, jetzt=t0 + timedelta(minutes=5), datei=datei, umgebung=env, transport=lambda *_a: fake_configs,
    )
    assert k_neu.fenster_nach_name("Gemini Woche").prozent == 20.0
    assert signale.antigravity_probe_429_aktiv(ordner=tmp_path, jetzt=t0 + timedelta(minutes=5)) is False

    # 2. Veraltete Probe (> 6 h via `mtime`, ohne `zeit`) wird ignoriert
    alt_dt = t0 - timedelta(hours=8)
    probes.write_text(json.dumps({
        "antigravity": {"status": "RESOURCE_EXHAUSTED 429"},
        "argon": {"status": "RESOURCE_EXHAUSTED 429", "zeit": ""},
    }), encoding="utf-8")
    os.utime(probes, (alt_dt.timestamp(), alt_dt.timestamp()))
    assert signale.antigravity_probe_429_aktiv(ordner=tmp_path, jetzt=t0) is False


def test_gemini_lesen_60s_refresh_und_stabile_ruecksetzzeit(tmp_path):
    datei = tmp_path / "gemini-kontingent.json"
    jetzt = datetime(2026, 11, 26, 20, 0, tzinfo=timezone.utc)
    fake_configs = _beispiel_user_status(0.8, 0.8, 0.5)["userStatus"]["cascadeModelConfigData"]["clientModelConfigs"]
    aufrufe: list[int] = []

    def _transport(*_a):
        aufrufe.append(1)
        return fake_configs

    env = {"ANTIGRAVITY_LS_ADDRESS": "127.0.0.1:55555", "ANTIGRAVITY_CSRF_TOKEN": "t"}
    signale.gemini_messen(ordner=tmp_path, jetzt=jetzt, datei=datei, umgebung=env, transport=_transport)
    assert len(aufrufe) == 1

    # Innerhalb von 60 s: kein neuer Abruf, Reset bleibt exakt gleich
    k1 = signale.gemini_lesen(ordner=tmp_path, jetzt=jetzt + timedelta(seconds=30), messdatei=datei, umgebung=env, transport=_transport)
    assert len(aufrufe) == 1
    assert k1.fenster_nach_name("Gemini 5h").reset == datetime(2026, 11, 27, 0, 54, 51, tzinfo=timezone.utc)

    # Nach > 60 s: frischer Abruf, Reset bleibt stabil (gleitet nicht mit `jetzt`)
    k2 = signale.gemini_lesen(ordner=tmp_path, jetzt=jetzt + timedelta(minutes=2), messdatei=datei, umgebung=env, transport=_transport)
    assert len(aufrufe) == 2
    assert k2.fenster_nach_name("Gemini 5h").reset == k1.fenster_nach_name("Gemini 5h").reset


def test_gemini_r134_haertung_monotonie_leerdatei_ungueltige_quote_und_riesenport(tmp_path):
    """Regressionen zu R134-1..4: ältere Messung überschreibt keine neuere, leere `fenster: {}` hebt 429 nicht auf,
    `remainingFraction > 1.0` wird fail-closed verworfen und überlanger Port bricht Kandidatensuche nicht ab."""
    datei = tmp_path / "gemini-kontingent.json"
    probes = tmp_path / "antigravity_probes.json"
    t1 = datetime(2026, 11, 26, 20, 0, 0, tzinfo=timezone.utc)
    t_probe = t1 + timedelta(seconds=10)
    t3 = t1 + timedelta(seconds=20)
    env = {"ANTIGRAVITY_LS_ADDRESS": "127.0.0.1:55555", "ANTIGRAVITY_CSRF_TOKEN": "t"}
    cfg_t3 = _beispiel_user_status(0.8, 0.8, 0.7)["userStatus"]["cascadeModelConfigData"]["clientModelConfigs"]
    cfg_t1 = _beispiel_user_status(0.5, 0.5, 0.5)["userStatus"]["cascadeModelConfigData"]["clientModelConfigs"]

    # R134-1: Neuere Messung t3 löst 429-Probe t_probe ab; verspätete ältere Messung t1 darf t3 nicht zurückdrehen
    probes.write_text(json.dumps({
        "argon": {"status": "RESOURCE_EXHAUSTED 429", "zeit": t_probe.isoformat()},
    }), encoding="utf-8")
    signale.gemini_messen(ordner=tmp_path, jetzt=t3, datei=datei, umgebung=env, transport=lambda *_a: cfg_t3)
    assert signale.antigravity_probe_429_aktiv(ordner=tmp_path, jetzt=t3 + timedelta(seconds=5)) is False
    # Verspätete ältere Messung (t1 < t_probe < t3) kommt danach an
    k_alt = signale.gemini_messen(ordner=tmp_path, jetzt=t1, datei=datei, umgebung=env, transport=lambda *_a: cfg_t1)
    assert k_alt.stand == t3
    assert k_alt.fenster_nach_name("Gemini Woche").prozent == 20.0
    assert signale.antigravity_probe_429_aktiv(ordner=tmp_path, jetzt=t3 + timedelta(seconds=5)) is False

    # R134-2: Messdatei mit `fenster: {}` ohne Messwerte wird fail-closed verworfen und hebt 429-Sperre nicht auf
    leer_ordner = tmp_path / "leer"
    leer_ordner.mkdir()
    (leer_ordner / "gemini-kontingent.json").write_text(json.dumps({
        "version": 2,
        "quelle": signale.GEMINI_QUELLE_LS,
        "gelesen_um": t3.isoformat(),
        "fenster": {},
    }), encoding="utf-8")
    (leer_ordner / "antigravity_probes.json").write_text(json.dumps({
        "argon": {"status": "RESOURCE_EXHAUSTED 429", "zeit": t_probe.isoformat()},
    }), encoding="utf-8")
    k_leer = signale.gemini_lesen(ordner=leer_ordner, jetzt=t3 + timedelta(seconds=5), messdatei=leer_ordner / "gemini-kontingent.json", auto_refresh=False)
    assert k_leer.fehler is not None and k_leer.fenster == ()
    assert signale.antigravity_probe_429_aktiv(ordner=leer_ordner, jetzt=t3 + timedelta(seconds=5)) is True

    # R134-3 / R135-1: Ungültige Restquoten (`1.1`, `-0.2`, `True`, String `"1"`, Riesen-Int `10**500`) fail-closed verwerfen
    ausgewertet = signale._antigravity_quoten_auswerten([
        {"label": "Argon 1", "quotaInfo": {"remainingFraction": 1.1}},
        {"label": "Argon 2", "quotaInfo": {"remainingFraction": -0.2}},
        {"label": "Argon 3", "quotaInfo": {"remainingFraction": True}},
        {"label": "Argon 4", "quotaInfo": {"remainingFraction": "1"}},
        {"label": "Argon 5", "quotaInfo": {"remainingFraction": 10**500}},
        {"label": "Gemini 3.1 Pro", "quotaInfo": {"remainingFraction": 0.75}},
    ])
    assert ausgewertet is not None
    assert ausgewertet["Gemini Woche"]["used_percent"] is None
    assert ausgewertet["Gemini 5h"]["used_percent"] == 25.0

    # R135-2: Neuerer Offline-Befund (`offline_geprueft_um = t4`) darf durch verspäteten älteren Erfolg (`t3_alt`) nicht gelöscht werden
    t4_off = t3 + timedelta(seconds=30)
    t3_alt = t3 + timedelta(seconds=10)
    k_off = signale.gemini_messen(ordner=tmp_path, jetzt=t4_off, datei=datei)
    assert k_off.fehler is not None
    k_spaet = signale.gemini_messen(ordner=tmp_path, jetzt=t3_alt, datei=datei, umgebung=env, transport=lambda *_a: cfg_t1)
    assert k_spaet.fehler is not None
    k_danach = signale.gemini_lesen(ordner=tmp_path, jetzt=t4_off + timedelta(seconds=5), messdatei=datei, auto_refresh=False)
    assert k_danach.fehler is not None

    # R134-4: Überlange ASCII-Ziffernfolge als Port löst keinen ValueError aus; nächster Kandidat wird gefunden
    assert signale._loopback_ziel(f"127.0.0.1:{'9' * 5000}") is None
    daemon = tmp_path / "daemon_r134"
    daemon.mkdir()
    (daemon / "hub_valid.json").write_text(json.dumps({"httpPort": 54321, "csrfToken": "ok-tok"}), encoding="utf-8")
    kandidaten = signale._antigravity_server_kandidaten(
        daemon_dir=daemon,
        umgebung={"ANTIGRAVITY_LS_ADDRESS": f"127.0.0.1:{'9' * 5000}", "ANTIGRAVITY_CSRF_TOKEN": "bad"},
    )
    assert kandidaten == [("127.0.0.1:54321", "ok-tok")]



