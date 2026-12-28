"""Antigravity-Transport über `agentapi` (`language_server.exe agentapi`): Gespräche anlegen und wecken.

Antigravity übergibt seinen Kindprozessen (insbesondere den Hooks aus `hooks.json`) die Verbindungsdaten
zum lokalen Language-Server über Umgebungsvariablen (`ANTIGRAVITY_AGENTAPI_EXE`, `ANTIGRAVITY_LS_ADDRESS`,
`ANTIGRAVITY_CSRF_TOKEN`, `ANTIGRAVITY_PROJECT_ID`, `ANTIGRAVITY_APP_DATA_DIR`). Damit auch Prozesse außerhalb
des Antigravity-Prozessbaums (wie `leiste.py` oder ein externes `masterwechsel`-Kommando) bei einem
Kontingent-Limit automatisch neue Antigravity-Gespräche anlegen und benachrichtigen können, merkt
`umgebung_merken()` diese lokalen Laufzeitvariablen atomar in `<daten_ordner>/agy-server.json`.

Sicherheitsregeln:
* Der CSRF-Token und Pfade aus `agy-server.json` werden niemals ausgegeben, geloggt oder in Fehlermeldungen
  übernommen.
* `language_server.exe` wird immer direkt als Liste (`shell=False`) mit dem Unterbefehl `agentapi` gestartet
  (wie im offiziellen Antigravity-Sidecar-SDK dokumentiert), niemals über `cmd.exe` / `agentapi.bat`.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
from collections.abc import Mapping
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from . import modi, protokoll, signale, umgebungsvariablen, zustand

SERVER_DATEI = "agy-server.json"
TIMEOUT_SEKUNDEN = 45
ENV_SCHLUESSEL = (
    "ANTIGRAVITY_AGENTAPI_EXE",
    "ANTIGRAVITY_LS_ADDRESS",
    "ANTIGRAVITY_CSRF_TOKEN",
    "ANTIGRAVITY_PROJECT_ID",
    "ANTIGRAVITY_APP_DATA_DIR",
    "ANTIGRAVITY_CLI_BIN_DIR",
)
UUID_MUSTER = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
Lauf = Callable[[list[str], dict[str, str], int], tuple[int, str]]
# #547: Antigravity zählt Gemini und GPT/Claude getrennt. Das Modell steht beim Anlegen fest, ein laufender Chat lässt sich nicht umstellen.
# Sonnet statt Opus, weil das zweite Kontingent klein ist.
MODELL_JE_GRUPPE = {"gemini": "pro", "claude": "claude-sonnet-5-5-medium"}


def chats_datei() -> Path:
    return signale.daten_ordner() / "agy_chats.json"


def _chats_lesen() -> dict[str, str]:
    try:
        roh = json.loads(chats_datei().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {k: g for k, g in roh.items() if g in MODELL_JE_GRUPPE} if isinstance(roh, dict) else {}


def chat_gruppe(kennung: str) -> str:
    """Welches Kontingent dieser Chat verbraucht. Ohne Vermerk Gemini, denn nur OrbitDesk legt Chats mit Claude an."""
    return _chats_lesen().get(kennung, "gemini")


def chat_gruppe_merken(kennung: str, gruppe: str) -> None:
    """Vor der ersten Nutzung vermerken. Fehler gehen an den Aufrufer: Ohne Vermerk gälte der Chat als Gemini."""
    if gruppe not in MODELL_JE_GRUPPE:
        raise ValueError(f"Unbekannte Antigravity-Gruppe: {gruppe!r}")
    with zustand.sperre():
        signale._atomar_schreiben(chats_datei(), json.dumps({**_chats_lesen(), kennung: gruppe}))


def server_pfad(datei: Path | None = None) -> Path:
    return datei if datei is not None else signale.daten_ordner() / SERVER_DATEI


def umgebung_merken(umgebung: Mapping[str, str] | None = None, datei: Path | None = None) -> bool:
    """Lokale Antigravity-Verbindungsdaten atomar speichern, falls Adresse und Token vorliegen. Wirft nie."""
    try:
        quelle = os.environ if umgebung is None else umgebung
        adresse = quelle.get("ANTIGRAVITY_LS_ADDRESS", "").strip()
        token = quelle.get("ANTIGRAVITY_CSRF_TOKEN", "").strip()
        if not adresse or not token:
            return False
        gesammelt = {
            k: quelle[k].strip()
            for k in ENV_SCHLUESSEL
            if isinstance(quelle.get(k), str) and quelle[k].strip()
        }
        pfad = server_pfad(datei)
        pfad.parent.mkdir(parents=True, exist_ok=True)
        inhalt = json.dumps(
            {"version": 1, "zeit": datetime.now(timezone.utc).isoformat(), "env": gesammelt},
            ensure_ascii=False,
            indent=2,
        )
        signale._atomar_schreiben(pfad, inhalt)
        return True
    except Exception:  # noqa: BLE001 - darf niemals einen Hook oder CLI-Aufruf stören
        return False


def umgebung_lesen(datei: Path | None = None) -> dict[str, str]:
    """Gespeicherte Antigravity-Umgebungsvariablen lesen; bei fehlender oder defekter Datei `{}`."""
    try:
        roh = json.loads(server_pfad(datei).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(roh, dict) or not isinstance(roh.get("env"), dict):
        return {}
    return {
        k: v.strip()
        for k, v in roh["env"].items()
        if k in ENV_SCHLUESSEL and isinstance(v, str) and v.strip()
    }


def _standard_exe() -> str | None:
    """Standardpfad von `language_server.exe` unter Windows, falls vorhanden."""
    lokal = os.environ.get("LOCALAPPDATA", "").strip()
    if lokal:
        kandidat = Path(lokal) / "Programs" / "antigravity" / "resources" / "bin" / "language_server.exe"
        if kandidat.is_file():
            return str(kandidat)
    return None


def _befehl_und_umgebung(umgebung: Mapping[str, str] | None = None,
                         datei: Path | None = None) -> tuple[list[str], dict[str, str]] | None:
    """`(Befehlspräfix, Prozessumgebung)` für `agentapi` oder `None`, wenn nicht verfügbar.

    Gelesen wird aus `umgebung` (falls ausdrücklich übergeben) oder aus `agy-server.json` im aktuellen
    `daten_ordner()`. Dadurch lösen Tests mit eigenem `ORBITDESK_DATEN` niemals versehentlich echte
    `language_server.exe`-Aufrufe aus der Elternprozess-Umgebung aus.
    """
    gespeichert = dict(umgebung) if umgebung is not None else umgebung_lesen(datei)
    if not (gespeichert.get("ANTIGRAVITY_LS_ADDRESS", "").strip()
            and gespeichert.get("ANTIGRAVITY_CSRF_TOKEN", "").strip()):
        # Automatischer Refresh, falls im laufenden Prozess echte Antigravity-Daten vorliegen
        if (umgebung is None and not umgebungsvariablen.lesen("DATEN")
                and os.environ.get("ANTIGRAVITY_LS_ADDRESS", "").strip()
                and os.environ.get("ANTIGRAVITY_CSRF_TOKEN", "").strip()):
            umgebung_merken(os.environ, datei)
            gespeichert = umgebung_lesen(datei)
        else:
            return None
    if not (gespeichert.get("ANTIGRAVITY_LS_ADDRESS", "").strip()
            and gespeichert.get("ANTIGRAVITY_CSRF_TOKEN", "").strip()):
        return None
    exe = gespeichert.get("ANTIGRAVITY_AGENTAPI_EXE", "").strip()
    if not exe or not Path(exe).is_file():
        exe = _standard_exe() or ""
    if not exe:
        return None
    basis = dict(os.environ)
    basis.update(gespeichert)
    return [exe, "agentapi"], basis


def _standard_lauf(befehl: list[str], umgebung: dict[str, str], timeout: int) -> tuple[int, str]:
    ergebnis = subprocess.run(
        befehl,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        env=umgebung,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        check=False,
    )
    return ergebnis.returncode, ergebnis.stdout or ""


def _kennung_aus_daten(daten: object) -> str | None:
    """Extrahiert eine gültige Sitzungskennung aus der JSON-Antwort von `agentapi`."""
    if isinstance(daten, dict):
        for schluessel in ("conversationId", "conversation_id", "cascadeId", "cascade_id", "id"):
            wert = daten.get(schluessel)
            if isinstance(wert, str) and modi.VORGANG_ID_MUSTER.fullmatch(wert.strip()):
                return wert.strip()
        for wert in daten.values():
            treffer = _kennung_aus_daten(wert)
            if treffer is not None:
                return treffer
    elif isinstance(daten, list):
        for element in daten:
            treffer = _kennung_aus_daten(element)
            if treffer is not None:
                return treffer
    elif isinstance(daten, str):
        treffer = UUID_MUSTER.search(daten)
        if treffer is not None:
            wert = treffer.group(0)
            if modi.VORGANG_ID_MUSTER.fullmatch(wert):
                return wert
    return None


def _kennung_aus_ausgabe(ausgabe: str) -> str | None:
    text = ausgabe.strip()
    if not text:
        return None
    try:
        daten = json.loads(text)
    except ValueError:
        return _kennung_aus_daten(text)
    if isinstance(daten, dict) and daten.get("error"):
        return None
    return _kennung_aus_daten(daten)


STATUS_GEWECKT = "GEWECKT"
STATUS_POSTFACH_BEREIT = "POSTFACH_BEREIT"
STATUS_NICHT_ERREICHBAR = "NICHT_ERREICHBAR"
STATUS_VERBINDUNG_FEHLT = "VERBINDUNG_FEHLT"
STATUS_FEHLER = "FEHLER"
STATUS_UNKLAER = "UNKLAER"


def verbindungsstatus(datei: Path | None = None) -> dict[str, object]:
    """Prüft den Status der gespeicherten Antigravity-Verbindung."""
    env = umgebung_lesen(datei)
    adresse = env.get("ANTIGRAVITY_LS_ADDRESS", "").strip()
    token = bool(env.get("ANTIGRAVITY_CSRF_TOKEN", "").strip())
    exe = env.get("ANTIGRAVITY_AGENTAPI_EXE", "").strip()
    if not exe or not Path(exe).is_file():
        exe = _standard_exe() or ""
    exe_vorhanden = bool(exe and Path(exe).is_file())
    konfiguriert = bool(adresse and token and exe_vorhanden)
    return {
        "konfiguriert": konfiguriert,
        "adresse": adresse,
        "token_vorhanden": token,
        "exe_vorhanden": exe_vorhanden,
    }


def verbindung_auffrischen(
    *,
    datei: Path | None = None,
    ordner: Path | None = None,
    daemon_dir: Path | None = None,
    umgebung: Mapping[str, str] | None = None,
    pruefer: signale.AntigravityStatusTransport | None = None,
) -> dict[str, str] | None:
    """Sucht einen erreichbaren lokalen Antigravity-Language-Server (`127.0.0.1`) und aktualisiert `agy-server.json`.

    Prüft die Kandidaten aus `signale._antigravity_server_kandidaten` (Umgebung, gespeicherte Datei,
    `hub_*.json`) per `GetUserStatus`. Bleibt bei gesetztem `ORBITDESK_DATEN` ohne explizites
    `daemon_dir`/`ordner` isoliert (kein Zugriff auf `%USERPROFILE%`). Gibt die bereinigte Umgebung zurück
    oder `None`, wenn kein erreichbarer Server gefunden wurde.
    """
    ziel_datei = server_pfad(datei)
    ziel_ordner = ordner if ordner is not None else (datei.parent if datei is not None else None)
    abruf = pruefer or signale._antigravity_get_user_status
    kandidaten = signale._antigravity_server_kandidaten(
        ordner=ziel_ordner, daemon_dir=daemon_dir, umgebung=umgebung
    )
    for adresse, csrf in kandidaten:
        try:
            ergebnis = abruf(adresse, csrf, signale._LS_TIMEOUT_SEKUNDEN)
        except Exception:  # noqa: BLE001 - defekte Probe darf die Kandidatensuche nicht abbrechen
            continue
        if ergebnis is None:
            continue
        neu = umgebung_lesen(ziel_datei)
        neu["ANTIGRAVITY_LS_ADDRESS"] = adresse
        neu["ANTIGRAVITY_CSRF_TOKEN"] = csrf
        exe = neu.get("ANTIGRAVITY_AGENTAPI_EXE", "").strip()
        if not exe or not Path(exe).is_file():
            std = _standard_exe()
            if std:
                neu["ANTIGRAVITY_AGENTAPI_EXE"] = std
        try:
            gespeichert = umgebung_merken(neu, ziel_datei)
        except OSError as fehler:
            gespeichert = False
            protokoll.schreiben("", "", "agy_server_merken_fehler", type(fehler).__name__)
        else:
            if not gespeichert:
                protokoll.schreiben("", "", "agy_server_merken_fehler", "nicht_gespeichert")
        return neu
    return None


def _adresse_und_token(env: Mapping[str, str]) -> tuple[str, str]:
    return env.get("ANTIGRAVITY_LS_ADDRESS", "").strip(), env.get("ANTIGRAVITY_CSRF_TOKEN", "").strip()


def _senden_einmal(befehl: list[str], env: dict[str, str], lauf: Lauf | None) -> str:
    try:
        code, ausgabe = (lauf or _standard_lauf)(befehl, env, TIMEOUT_SEKUNDEN)
    except subprocess.TimeoutExpired:
        return "unklar"
    except OSError:
        return "nicht_erreichbar"
    if code != 0:
        return "fehler"
    if ausgabe.strip():
        try:
            daten = json.loads(ausgabe.strip())
            if isinstance(daten, dict) and daten.get("error"):
                return "fehler"
        except ValueError:
            pass
    return "ok"


def _send_befehl_bauen(
    praefix: list[str],
    kennung: str,
    text: str,
    *,
    titel: str = "",
    als_user: bool = False,
    modell: str | None = None,
) -> list[str]:
    befehl = [*praefix, "send-message"]
    if titel.strip():
        befehl.extend(["--title", titel.strip()])
    if als_user:
        befehl.append("--as-user")
        if isinstance(modell, str) and modell.strip():
            befehl.extend(["--model", modell.strip()])
    befehl.extend([kennung, text])
    return befehl


def nachricht_senden(kennung: str, text: str, *, titel: str = "", lauf: Lauf | None = None,
                     umgebung: Mapping[str, str] | None = None, datei: Path | None = None,
                     daemon_dir: Path | None = None,
                     pruefer: signale.AntigravityStatusTransport | None = None,
                     als_user: bool = False,
                     modell: str | None = None) -> str:
    """Nachricht an ein bestehendes Antigravity-Gespräch senden (`ok` | `verbindung_fehlt` | `nicht_erreichbar` | `fehler` | `unklar`).

    Hinweis zu `--as-user` (belegt per `language_server.exe agentapi send-message --help`):
    Antigravity unterstützt `--as-user [--model=...]` offiziell nur für registrierte Sidecars.
    Wird `als_user=True` gesetzt und lehnt der lokale Server `--as-user` ab (Fehler statt `ok`/`unklar`),
    fällt `nachricht_senden` automatisch einmal auf den regulären `send-message`-Aufruf zurück, damit
    die Zustellung niemals an fehlenden Sidecar-Rechten scheitert.

    Bei fehlender oder veralteter `agy-server.json` (Fehler/`nicht_erreichbar`, niemals bei Timeout `unklar`)
    sucht der Aufruf genau einmal über `verbindung_auffrischen` nach einem erreichbaren lokalen Server und
    wiederholt nur, wenn sich Adresse oder Token geändert haben.
    """
    if not isinstance(kennung, str) or modi.VORGANG_ID_MUSTER.fullmatch(kennung) is None:
        return "fehler"
    if not isinstance(text, str) or not text.strip():
        return "fehler"
    bereits_aufgefrischt = False
    vorbereitet = _befehl_und_umgebung(umgebung, datei)
    if vorbereitet is None and lauf is None and umgebung is None:
        frisch = verbindung_auffrischen(datei=datei, daemon_dir=daemon_dir, pruefer=pruefer)
        bereits_aufgefrischt = True
        if frisch is not None:
            vorbereitet = _befehl_und_umgebung(frisch, datei)
    if vorbereitet is None and lauf is None:
        return "verbindung_fehlt"
    praefix, env = vorbereitet if vorbereitet is not None else (["agentapi"], dict(umgebung or {}))
    befehl = _send_befehl_bauen(praefix, kennung, text, titel=titel, als_user=als_user, modell=modell)
    erg = _senden_einmal(befehl, env, lauf)
    if als_user and erg == "fehler":
        # Fallback ohne --as-user (z. B. wenn Prozess kein Antigravity-Sidecar ist)
        fallback_befehl = _send_befehl_bauen(praefix, kennung, text, titel=titel, als_user=False)
        erg = _senden_einmal(fallback_befehl, env, lauf)
    if erg in ("ok", "unklar") or umgebung is not None or bereits_aufgefrischt:
        return erg
    alt_paar = _adresse_und_token(env)
    frisch = verbindung_auffrischen(datei=datei, daemon_dir=daemon_dir, pruefer=pruefer)
    if frisch is None or _adresse_und_token(frisch) == alt_paar:
        return erg
    neu_vorbereitet = _befehl_und_umgebung(frisch, datei)
    if neu_vorbereitet is None and lauf is None:
        return erg
    neu_praefix, neu_env = neu_vorbereitet if neu_vorbereitet is not None else (["agentapi"], dict(frisch))
    neu_befehl = _send_befehl_bauen(neu_praefix, kennung, text, titel=titel, als_user=als_user, modell=modell)
    erg_neu = _senden_einmal(neu_befehl, neu_env, lauf)
    if als_user and erg_neu == "fehler":
        erg_neu = _senden_einmal(_send_befehl_bauen(neu_praefix, kennung, text, titel=titel, als_user=False), neu_env, lauf)
    return erg_neu


def uebergabe_prompt(thema: str, laufend: str, *, quelle: str = "dem bisherigen Programm") -> str:
    """Startauftrag für ein automatisch angelegtes Antigravity-Gespräch mit sichtbarer Herkunft & Hop-Kette."""
    q_sauber = re.sub(r"[\x00-\x1f\x7f]", "", (quelle or "").strip())[:32] or "dem bisherigen Programm"
    zeit = datetime.now(timezone.utc).isoformat(timespec="seconds")
    return (
        f":Übergabe | Von: {q_sauber} | An: Antigravity ({thema}) | Zeit: {zeit}\n"
        f"Kette: {q_sauber} → Antigravity\n"
        f"Hinweis: Bitte spiegle diese Herkunft sichtbar in der Kopfzeile deiner Antwort.\n"
        f"Nachricht von OrbitDesk:\n"
        f"Automatische Übergabe des Themas „{thema}“ an Antigravity (agy) von {q_sauber}. Grund: Nutzungslimit.\n"
        f"1. Bitte hole sofort dein Postfach mit `masterwechsel postfach agy <deine-Conversation-ID>` ab "
        f"(deine Conversation-ID steht in `<user_information>`) und bestätige den Vorgang mit "
        f"`masterwechsel quittieren <vorgang-id> neu`.\n"
        f"2. Lies `AGENTS.md` sowie die laufende Übergabe `{laufend}` und führe das Thema als neuer Master weiter."
    )


def _neues_gespraech_einmal(befehl: list[str], env: dict[str, str], lauf: Lauf | None) -> tuple[str | None, bool]:
    """Führt `new-conversation` einmal aus; liefert `(conversation_id | None, timeout_aufgetreten)`."""
    try:
        code, ausgabe = (lauf or _standard_lauf)(befehl, env, TIMEOUT_SEKUNDEN)
    except subprocess.TimeoutExpired:
        return None, True
    except OSError:
        return None, False
    if code != 0:
        return None, False
    return _kennung_aus_ausgabe(ausgabe), False


def neues_gespraech(thema: str, laufend: str, *, modell: str = "pro", lauf: Lauf | None = None,
                    umgebung: Mapping[str, str] | None = None, datei: Path | None = None,
                    daemon_dir: Path | None = None,
                    pruefer: signale.AntigravityStatusTransport | None = None) -> str | None:
    """Neues Antigravity-Gespräch für `thema` anlegen und dessen `conversationId` zurückgeben (sonst `None`).

    Bei fehlender oder veralteter `agy-server.json` (nicht bei Timeout!) frischt der Aufruf die Verbindung
    genau einmal auf und wiederholt nur, wenn ein neuer Server gefunden wurde.
    """
    bereits_aufgefrischt = False
    vorbereitet = _befehl_und_umgebung(umgebung, datei)
    if vorbereitet is None and lauf is None and umgebung is None:
        frisch = verbindung_auffrischen(datei=datei, daemon_dir=daemon_dir, pruefer=pruefer)
        bereits_aufgefrischt = True
        if frisch is not None:
            vorbereitet = _befehl_und_umgebung(frisch, datei)
    if vorbereitet is None and lauf is None:
        return None
    praefix, env = vorbereitet if vorbereitet is not None else (["agentapi"], dict(umgebung or {}))
    titel = f"Thema: {thema}"
    prompt = uebergabe_prompt(thema, laufend)
    befehl = [*praefix, "new-conversation", f"--model={modell}", f"--title={titel}", prompt]
    kennung, war_timeout = _neues_gespraech_einmal(befehl, env, lauf)
    if kennung is not None or war_timeout or umgebung is not None or bereits_aufgefrischt:
        return kennung
    alt_paar = _adresse_und_token(env)
    frisch = verbindung_auffrischen(datei=datei, daemon_dir=daemon_dir, pruefer=pruefer)
    if frisch is None or _adresse_und_token(frisch) == alt_paar:
        return None
    neu_vorbereitet = _befehl_und_umgebung(frisch, datei)
    if neu_vorbereitet is None and lauf is None:
        return None
    neu_praefix, neu_env = neu_vorbereitet if neu_vorbereitet is not None else (["agentapi"], dict(frisch))
    neu_befehl = [*neu_praefix, "new-conversation", f"--model={modell}", f"--title={titel}", prompt]
    kennung_neu, _ = _neues_gespraech_einmal(neu_befehl, neu_env, lauf)
    return kennung_neu
