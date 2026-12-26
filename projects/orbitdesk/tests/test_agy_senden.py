"""Tests für `agy_senden` und die Weck-Integration im Wechselassistenten (`assistent.py`)."""
from __future__ import annotations

import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import pytest

from orbitdesk import agy_senden, assistent, besitz, modi, paare, postfach, protokoll
from orbitdesk import assistent_vorgaenge as av
from orbitdesk.assistent import ChatRef

THEMA = "engineering"
LAUFEND = paare.laufend_bilden(THEMA)
KENNUNG_AGY = "12345678-1234-4234-8234-1234567890ab"
KENNUNG_CODEX = "GEHEIM-CODEX-1234"
THREAD_CODEX = "015accde-1234-7000-8000-000000000000"
CODEX_MARKE = besitz.zeile(besitz.CODEX, "20261001T000000Z-abcd1234", "2026-10-01T00:00:00+00:00")


@pytest.fixture
def umgebung(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    daten = tmp_path / "daten"
    monkeypatch.setenv("ORBITDESK_DATEN", str(daten))
    monkeypatch.setenv("ORBITDESK_REPO", str(repo))
    paare.setzen(THEMA, THREAD_CODEX, LAUFEND, aktiv=True)
    marke_datei = repo / besitz.pfad(repo, LAUFEND)
    marke_datei.parent.mkdir(parents=True, exist_ok=True)
    marke_datei.write_text(CODEX_MARKE, encoding="utf-8")
    modi.master_setzen(THEMA, "codex", repo=repo)
    return repo


# --- agy_senden Tests -----------------------------------------------------------------

def test_verbindungsstatus_leer(tmp_path):
    datei = tmp_path / "agy-server.json"
    status = agy_senden.verbindungsstatus(datei)
    assert status["konfiguriert"] is False
    assert status["adresse"] == ""
    assert status["token_vorhanden"] is False


def test_verbindungsstatus_vollstaendig(tmp_path):
    datei = tmp_path / "agy-server.json"
    exe = tmp_path / "language_server.exe"
    exe.write_text("stub", encoding="utf-8")
    env = {
        "ANTIGRAVITY_AGENTAPI_EXE": str(exe),
        "ANTIGRAVITY_LS_ADDRESS": "127.0.0.1:4295",
        "ANTIGRAVITY_CSRF_TOKEN": "geheim-token-123",
    }
    agy_senden.umgebung_merken(env, datei)
    status = agy_senden.verbindungsstatus(datei)
    assert status["konfiguriert"] is True
    assert status["adresse"] == "127.0.0.1:4295"
    assert status["token_vorhanden"] is True
    assert status["exe_vorhanden"] is True


def test_nachricht_senden_ohne_verbindung_liefert_verbindung_fehlt(tmp_path):
    datei = tmp_path / "nicht-existent.json"
    erg = agy_senden.nachricht_senden(KENNUNG_AGY, "Hallo", datei=datei)
    assert erg == "verbindung_fehlt"


def test_nachricht_senden_mit_attrappe_ok():
    aufrufe = []

    def lauf(befehl: list[str], env: dict[str, str], timeout: int) -> tuple[int, str]:
        aufrufe.append(befehl)
        return 0, "{}"

    erg = agy_senden.nachricht_senden(KENNUNG_AGY, "Hallo Welt", titel="Test", lauf=lauf)
    assert erg == "ok"
    assert len(aufrufe) == 1
    assert aufrufe[0][:3] == ["agentapi", "send-message", "--title"]
    assert aufrufe[0][3] == "Test"
    assert aufrufe[0][4] == KENNUNG_AGY
    assert aufrufe[0][5] == "Hallo Welt"


def test_nachricht_senden_timeout_liefert_unklar():
    def lauf(befehl: list[str], env: dict[str, str], timeout: int) -> tuple[int, str]:
        raise subprocess.TimeoutExpired(cmd=befehl, timeout=timeout)

    erg = agy_senden.nachricht_senden(KENNUNG_AGY, "Hallo Welt", lauf=lauf)
    assert erg == "unklar"


def test_nachricht_senden_oserror_liefert_nicht_erreichbar():
    def lauf(befehl: list[str], env: dict[str, str], timeout: int) -> tuple[int, str]:
        raise OSError("Verbindungsaufbau fehlgeschlagen")

    erg = agy_senden.nachricht_senden(KENNUNG_AGY, "Hallo Welt", lauf=lauf)
    assert erg == "nicht_erreichbar"


# --- Integration im Assistenten -------------------------------------------------------

def test_assistent_uebergabe_an_agy_mit_erfolgreichem_wecken(umgebung):
    weck_aufrufe = []

    def agy_lauf(befehl: list[str], env: dict[str, str], timeout: int) -> tuple[int, str]:
        weck_aufrufe.append(befehl)
        return 0, "{}"

    # Abgabe durch alten Master Codex überspringen (kein alter Chat übergeben)
    vorgang = assistent.uebergeben(
        THEMA, "agy", nach_chat=ChatRef("agy", KENNUNG_AGY),
        repo=umgebung, agy_transport=agy_lauf
    )

    assert vorgang.phase == "im_postfach"
    assert len(weck_aufrufe) == 1
    assert KENNUNG_AGY in weck_aufrufe[0]

    # Protokoll prüfen
    eintraege = protokoll.lesen()
    weck_eintrag = [e for e in eintraege if e.get("vorgang") == vorgang.id and e.get("entscheidung") == "weckversuch"]
    assert len(weck_eintrag) == 1
    assert weck_eintrag[0]["grund"] == "agy:ok"


def test_assistent_uebergabe_an_agy_wenn_wecken_nicht_erreichbar(umgebung):
    def agy_lauf_fehler(befehl: list[str], env: dict[str, str], timeout: int) -> tuple[int, str]:
        raise OSError("Port geschlossen")

    vorgang = assistent.uebergeben(
        THEMA, "agy", nach_chat=ChatRef("agy", KENNUNG_AGY),
        repo=umgebung, agy_transport=agy_lauf_fehler
    )

    # Postfach liegt bereit, aber der Fehler im Weckversuch ist transparent dokumentiert
    assert vorgang.phase == "im_postfach"
    assert vorgang.fehler == "Chat-Wecken: nicht_erreichbar (Postfach bereit)"

    eintraege = protokoll.lesen()
    weck_eintrag = [e for e in eintraege if e.get("vorgang") == vorgang.id and e.get("entscheidung") == "weckversuch"]
    assert len(weck_eintrag) == 1
    assert weck_eintrag[0]["grund"] == "agy:nicht_erreichbar"


# --- Selbstheilung bei veraltetem Port & 45-s-Timeout (#276) --------------------------

def _hub_schreiben(daemon_dir: Path, port: int, token: str) -> None:
    daemon_dir.mkdir(parents=True, exist_ok=True)
    (daemon_dir / f"hub_{port}.json").write_text(
        json.dumps({"httpPort": port, "csrfToken": token}), encoding="utf-8"
    )


def test_timeout_sekunden_ist_45_und_wird_durchgereicht():
    gesehen: list[int] = []

    def lauf(befehl: list[str], env: dict[str, str], timeout: int) -> tuple[int, str]:
        gesehen.append(timeout)
        return 0, "{}"

    assert agy_senden.TIMEOUT_SEKUNDEN == 45
    assert agy_senden.nachricht_senden(KENNUNG_AGY, "Hallo", lauf=lauf) == "ok"
    assert gesehen == [45]


def test_nachricht_senden_heilt_veraltete_agy_server_json_ueber_hub_datei(tmp_path):
    datei = tmp_path / "agy-server.json"
    daemon_dir = tmp_path / "daemon"
    exe = tmp_path / "language_server.exe"
    exe.write_text("stub", encoding="utf-8")
    agy_senden.umgebung_merken(
        {
            "ANTIGRAVITY_AGENTAPI_EXE": str(exe),
            "ANTIGRAVITY_LS_ADDRESS": "127.0.0.1:54123",
            "ANTIGRAVITY_CSRF_TOKEN": "token-alt",
            "ANTIGRAVITY_PROJECT_ID": "proj-bleibt",
        },
        datei,
    )
    _hub_schreiben(daemon_dir, 64016, "token-neu")

    versuche: list[tuple[str, str]] = []

    def lauf(befehl: list[str], env: dict[str, str], timeout: int) -> tuple[int, str]:
        adr = env.get("ANTIGRAVITY_LS_ADDRESS", "")
        tok = env.get("ANTIGRAVITY_CSRF_TOKEN", "")
        versuche.append((adr, tok))
        if adr == "127.0.0.1:64016" and tok == "token-neu":
            return 0, "{}"
        return 1, '{"error":"connection refused"}'

    def pruefer(adr: str, csrf: str, timeout: float):
        return [{"label": "Gemini 4", "quotaInfo": {"remainingFraction": 0.5}}] if adr == "127.0.0.1:64016" else None

    erg = agy_senden.nachricht_senden(
        KENNUNG_AGY, "Weckruf", datei=datei, daemon_dir=daemon_dir, lauf=lauf, pruefer=pruefer
    )

    assert erg == "ok"
    assert versuche == [("127.0.0.1:54123", "token-alt"), ("127.0.0.1:64016", "token-neu")]
    gelesen = agy_senden.umgebung_lesen(datei)
    assert gelesen["ANTIGRAVITY_LS_ADDRESS"] == "127.0.0.1:64016"
    assert gelesen["ANTIGRAVITY_CSRF_TOKEN"] == "token-neu"
    assert gelesen["ANTIGRAVITY_PROJECT_ID"] == "proj-bleibt"


def test_nachricht_senden_wiederholt_nicht_bei_timeout_unklar(tmp_path):
    datei = tmp_path / "agy-server.json"
    daemon_dir = tmp_path / "daemon"
    exe = tmp_path / "language_server.exe"
    exe.write_text("stub", encoding="utf-8")
    agy_senden.umgebung_merken(
        {"ANTIGRAVITY_AGENTAPI_EXE": str(exe), "ANTIGRAVITY_LS_ADDRESS": "127.0.0.1:54123",
         "ANTIGRAVITY_CSRF_TOKEN": "token-alt"},
        datei,
    )
    _hub_schreiben(daemon_dir, 64016, "token-neu")
    aufrufe = []
    pruef_aufrufe = []

    def lauf(befehl: list[str], env: dict[str, str], timeout: int) -> tuple[int, str]:
        aufrufe.append(env.get("ANTIGRAVITY_LS_ADDRESS"))
        raise subprocess.TimeoutExpired(cmd=befehl, timeout=timeout)

    def pruefer(adr: str, csrf: str, timeout: float):
        pruef_aufrufe.append(adr)
        return [{"label": "Gemini 4", "quotaInfo": {"remainingFraction": 0.5}}]

    erg = agy_senden.nachricht_senden(
        KENNUNG_AGY, "Weckruf", datei=datei, daemon_dir=daemon_dir, lauf=lauf, pruefer=pruefer
    )

    assert erg == "unklar"
    assert aufrufe == ["127.0.0.1:54123"]
    assert pruef_aufrufe == []


def test_nachricht_senden_wiederholt_nicht_bei_unveraenderter_adresse(tmp_path):
    datei = tmp_path / "agy-server.json"
    daemon_dir = tmp_path / "daemon"
    exe = tmp_path / "language_server.exe"
    exe.write_text("stub", encoding="utf-8")
    agy_senden.umgebung_merken(
        {"ANTIGRAVITY_AGENTAPI_EXE": str(exe), "ANTIGRAVITY_LS_ADDRESS": "127.0.0.1:64016",
         "ANTIGRAVITY_CSRF_TOKEN": "token-gleich"},
        datei,
    )
    _hub_schreiben(daemon_dir, 64016, "token-gleich")
    aufrufe = []

    def lauf(befehl: list[str], env: dict[str, str], timeout: int) -> tuple[int, str]:
        aufrufe.append(env.get("ANTIGRAVITY_LS_ADDRESS"))
        return 1, '{"error":"internal"}'

    erg = agy_senden.nachricht_senden(
        KENNUNG_AGY, "Weckruf", datei=datei, daemon_dir=daemon_dir, lauf=lauf,
        pruefer=lambda adr, csrf, t: [{"label": "Gemini 4", "quotaInfo": {"remainingFraction": 0.5}}],
    )

    assert erg == "fehler"
    assert aufrufe == ["127.0.0.1:64016"]


def test_neues_gespraech_heilt_veraltete_adresse_und_wiederholt_nicht_bei_timeout(tmp_path):
    datei = tmp_path / "agy-server.json"
    daemon_dir = tmp_path / "daemon"
    exe = tmp_path / "language_server.exe"
    exe.write_text("stub", encoding="utf-8")
    agy_senden.umgebung_merken(
        {"ANTIGRAVITY_AGENTAPI_EXE": str(exe), "ANTIGRAVITY_LS_ADDRESS": "127.0.0.1:54123",
         "ANTIGRAVITY_CSRF_TOKEN": "token-alt"},
        datei,
    )
    _hub_schreiben(daemon_dir, 64016, "token-neu")
    versuche = []

    def lauf(befehl: list[str], env: dict[str, str], timeout: int) -> tuple[int, str]:
        adr = env.get("ANTIGRAVITY_LS_ADDRESS", "")
        versuche.append(adr)
        if adr == "127.0.0.1:64016":
            return 0, json.dumps({"response": {"conversationId": KENNUNG_AGY}})
        return 1, ""

    def pruefer(adr: str, csrf: str, timeout: float):
        return [{"label": "Gemini 4", "quotaInfo": {"remainingFraction": 0.5}}] if adr == "127.0.0.1:64016" else None

    neue_id = agy_senden.neues_gespraech(
        "weiterbildung", paare.laufend_bilden("weiterbildung"),
        datei=datei, daemon_dir=daemon_dir, lauf=lauf, pruefer=pruefer,
    )
    assert neue_id == KENNUNG_AGY
    assert versuche == ["127.0.0.1:54123", "127.0.0.1:64016"]
    assert agy_senden.umgebung_lesen(datei)["ANTIGRAVITY_LS_ADDRESS"] == "127.0.0.1:64016"

    # Bei Timeout kein zweiter Aufruf (verhindert doppelte Antigravity-Chats).
    timeout_versuche = []

    def lauf_timeout(befehl: list[str], env: dict[str, str], timeout: int) -> tuple[int, str]:
        timeout_versuche.append(env.get("ANTIGRAVITY_LS_ADDRESS"))
        raise subprocess.TimeoutExpired(cmd=befehl, timeout=timeout)

    assert agy_senden.neues_gespraech(
        "weiterbildung", paare.laufend_bilden("weiterbildung"),
        datei=datei, daemon_dir=daemon_dir, lauf=lauf_timeout, pruefer=pruefer,
    ) is None
    assert timeout_versuche == ["127.0.0.1:64016"]


def test_gemini_messen_synchronisiert_agy_server_json_auf_lebenden_server(tmp_path):
    from orbitdesk import signale

    daten = tmp_path / "daten"
    daten.mkdir()
    daemon_dir = tmp_path / "daemon"
    server_datei = daten / agy_senden.SERVER_DATEI
    agy_senden.umgebung_merken(
        {"ANTIGRAVITY_LS_ADDRESS": "127.0.0.1:54123", "ANTIGRAVITY_CSRF_TOKEN": "token-alt"},
        server_datei,
    )
    _hub_schreiben(daemon_dir, 64016, "token-neu")

    def transport(adr: str, csrf: str, timeout: float):
        if adr == "127.0.0.1:64016" and csrf == "token-neu":
            return [
                {"label": "Gemini 4 Neon", "quotaInfo": {"remainingFraction": 0.4, "resetTime": "2026-12-07T20:00:00Z"}},
                {"label": "Orchestrator (Argon)", "quotaInfo": {"remainingFraction": 0.4, "resetTime": "2026-12-07T20:00:00Z"}},
            ]
        return None

    kontingent = signale.gemini_messen(
        ordner=daten,
        datei=daten / "gemini-kontingent.json",
        jetzt=datetime(2026, 12, 7, 18, 0, tzinfo=timezone.utc),
        daemon_dir=daemon_dir,
        transport=transport,
    )

    assert kontingent.fehler is None
    gelesen = agy_senden.umgebung_lesen(server_datei)
    assert gelesen["ANTIGRAVITY_LS_ADDRESS"] == "127.0.0.1:64016"
    assert gelesen["ANTIGRAVITY_CSRF_TOKEN"] == "token-neu"


def test_verbindung_auffrischen_bleibt_trotz_schreibfehler_nutzbar(tmp_path, monkeypatch):
    datei = tmp_path / "agy-server.json"
    daemon_dir = tmp_path / "daemon"
    _hub_schreiben(daemon_dir, 64016, "token-neu")

    def kaputtes_merken(*_args, **_kwargs):
        raise OSError("schreibgeschützt")

    monkeypatch.setattr(agy_senden, "umgebung_merken", kaputtes_merken)
    erg = agy_senden.verbindung_auffrischen(
        datei=datei,
        daemon_dir=daemon_dir,
        pruefer=lambda adr, csrf, t: [{"label": "Gemini 4", "quotaInfo": {"remainingFraction": 0.5}}],
    )
    assert erg is not None
    assert erg["ANTIGRAVITY_LS_ADDRESS"] == "127.0.0.1:64016"
    assert erg["ANTIGRAVITY_CSRF_TOKEN"] == "token-neu"


def test_nachricht_senden_bei_fehlender_datei_probt_genau_einmal(tmp_path, monkeypatch):
    datei = tmp_path / "agy-server.json"
    daemon_dir = tmp_path / "daemon"
    exe = tmp_path / "language_server.exe"
    exe.write_text("stub", encoding="utf-8")
    _hub_schreiben(daemon_dir, 64016, "token-neu")
    monkeypatch.setattr(agy_senden, "_standard_exe", lambda: str(exe))

    pruef_aufrufe = []
    sende_aufrufe = []

    def pruefer(adr: str, csrf: str, timeout: float):
        pruef_aufrufe.append(adr)
        return [{"label": "Gemini 4", "quotaInfo": {"remainingFraction": 0.5}}]

    def fake_lauf(befehl: list[str], env: dict[str, str], timeout: int) -> tuple[int, str]:
        sende_aufrufe.append(env.get("ANTIGRAVITY_LS_ADDRESS"))
        return 1, '{"error":"not found"}'

    monkeypatch.setattr(agy_senden, "_standard_lauf", fake_lauf)
    erg = agy_senden.nachricht_senden(
        KENNUNG_AGY, "Weckruf", datei=datei, daemon_dir=daemon_dir, pruefer=pruefer
    )

    assert erg == "fehler"
    assert pruef_aufrufe == ["127.0.0.1:64016"]
    assert sende_aufrufe == ["127.0.0.1:64016"]


def test_gemini_messen_sync_schreibt_nicht_neben_abweichende_quotendatei(tmp_path, monkeypatch):
    from orbitdesk import signale

    daten = tmp_path / "daten"
    daten.mkdir()
    anderer = tmp_path / "extern"
    anderer.mkdir()
    daemon_dir = tmp_path / "daemon"
    _hub_schreiben(daemon_dir, 64016, "token-neu")
    monkeypatch.setenv("ORBITDESK_DATEN", str(daten))

    def transport(adr: str, csrf: str, timeout: float):
        return [
            {"label": "Gemini 4 Neon", "quotaInfo": {"remainingFraction": 0.4, "resetTime": "2026-12-07T20:00:00Z"}},
            {"label": "Orchestrator (Argon)", "quotaInfo": {"remainingFraction": 0.4, "resetTime": "2026-12-07T20:00:00Z"}},
        ]

    kontingent = signale.gemini_messen(
        datei=anderer / "custom-gemini.json",
        jetzt=datetime(2026, 12, 7, 18, 0, tzinfo=timezone.utc),
        daemon_dir=daemon_dir,
        transport=transport,
    )

    assert kontingent.fehler is None
    assert not (anderer / agy_senden.SERVER_DATEI).exists()
    assert not (daten / agy_senden.SERVER_DATEI).exists()
