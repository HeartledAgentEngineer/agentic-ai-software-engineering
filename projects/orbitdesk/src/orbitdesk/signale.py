"""Kontingente (Nutzungsgrenzen) von Claude Code und Codex lesen.

Codex wird aus lokalen Sitzungsdateien gelesen. `claude_messen` fragt den
Claude-Usage-Endpunkt ab und übergibt nur geprüfte Prozentwerte und
Rücksetzzeiten an `claude_schreiben`; `claude_lesen` bleibt Datei-Leser.

* Codex schreibt seine Kontingente in die eigenen Sitzungsdateien
  (`~/.codex/sessions/**/rollout-*.jsonl`, Ereignis `token_count`). Daraus
  werden ausschließlich Zahlen übernommen (Prozent, Rücksetzzeit, Zeitstempel);
  der Rest jeder Zeile wird im Speicher verworfen.
* `codex_messen` fragt Codex aktiv ab (ohne Tokenverbrauch) und übergibt nur geprüfte Prozentwerte und
  Rücksetzzeiten an `codex_schreiben` (`codex-kontingent.json`); `codex_lesen` nimmt den neueren Stand
  aus Sitzungsdateien und aktiver Messung.
* `claude_schreiben` legt nur Prozent und Rücksetzzeiten in
  `kontingent-claude.json` ab; `claude_lesen` liest und prüft sie.
* Scheiternde Messungen hinterlassen einen Eintrag in `messfehler.json` (`messfehler_setzen`/`_loeschen`,
  aufgerufen von `claude_messen.messen` und `codex_messen.messen`): feste Fehlerkategorie und fester Text,
  nie Rohdaten. `messfehler_lesen` zeigt ihn an (Master-Status, Übersicht).
"""
from __future__ import annotations

import json
import math
import os
import socket
import tempfile
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator

from . import umgebungsvariablen

CODEX_LIMIT_ID = "codex"
ANFANG_BYTES = 4096  # Dateianfang als Fingerabdruck: erkennt neu geschriebene Sitzungsdateien
CLAUDE_FENSTER = (("five_hour", "5h"), ("seven_day", "Woche"))
CODEX_FENSTER = ("5h", "Woche")
GEMINI_FENSTER = ("Gemini 5h", "Gemini Woche", "GPT/Claude 5h", "GPT/Claude Woche")
MESSUNG_ZUKUNFT = timedelta(minutes=1)  # Messzeit weiter in der Zukunft gilt nicht als „neuer“


@dataclass(frozen=True)
class Fenster:
    name: str                      # "5h" oder "Woche"
    prozent: float | None          # verbraucht, 0–100; None = unbekannt
    reset: datetime | None         # wann das Fenster zurückgesetzt wird
    zurueckgesetzt: bool = False   # Rücksetzzeit liegt in der Vergangenheit


@dataclass(frozen=True)
class Kontingent:
    master: str                    # "Claude" oder "Codex"
    fenster: tuple[Fenster, ...] = ()
    stand: datetime | None = None  # wann die Werte erhoben wurden
    fehler: str | None = None

    def fenster_nach_name(self, name: str) -> Fenster | None:
        f = next((f for f in self.fenster if f.name == name), None)
        if f is not None:
            return f
        if name == "5h":
            return next((f for f in self.fenster if "5h" in f.name), None)
        if name == "Woche":
            return next((f for f in self.fenster if "Woche" in f.name), None)
        return None


# --- Hilfen ------------------------------------------------------------------

def _zahl(wert: Any) -> float | None:
    if isinstance(wert, bool) or not isinstance(wert, (int, float)):
        return None
    try:
        zahl = float(wert)
    except (OverflowError, ValueError):
        return None
    return zahl if math.isfinite(zahl) else None


def _prozent(wert: Any) -> float | None:
    """Claude-Prozent zwischen 0 und 100; Zeitstempel verwenden weiter `_zahl`."""
    zahl = _zahl(wert)
    return zahl if zahl is not None and 0 <= zahl <= 100 else None


def _epoche(wert: Any) -> datetime | None:
    zahl = _zahl(wert)
    if zahl is None:
        return None
    try:
        return datetime.fromtimestamp(zahl, timezone.utc)
    except (OverflowError, OSError, ValueError):
        return None


def _iso(wert: Any) -> datetime | None:
    if not isinstance(wert, str):
        return None
    try:
        zeit = datetime.fromisoformat(wert.replace("Z", "+00:00"))
    except ValueError:
        return None
    return zeit if zeit.tzinfo else zeit.replace(tzinfo=timezone.utc)


def _fenster(name: str, roh: Any, prozent_feld: str, jetzt: datetime) -> Fenster:
    if not isinstance(roh, dict):
        return Fenster(name, None, None)
    # Gültig ist nur 0–100: negativ, über 100 oder nicht endlich heißt „unbekannt" – nie angenommene Freiheit.
    prozent = _prozent(roh.get(prozent_feld))
    reset = _epoche(roh.get("resets_at"))
    if reset is not None and reset <= jetzt:
        return Fenster(name, 0.0, reset, zurueckgesetzt=True)
    return Fenster(name, prozent, reset)


def daten_ordner() -> Path:
    """Datenordner festlegen.

    Liegt standardmäßig unter `%USERPROFILE%/.master-schalter/`. Bewusst **nicht** unter
    `%LOCALAPPDATA%`: Claude- und Codex-App sind MSIX-Pakete, ihre Kindprozesse werden von
    Windows in `AppData/Local/Packages/<App>/LocalCache/…` umgeleitet. Dort läse jeder
    Starter einen anderen Zustand (Autostart, Codex-Start, Claude-CLI). `ORBITDESK_DATEN`
    hat weiterhin Vorrang (Tests, Umlenkung).
    """
    eigen = umgebungsvariablen.lesen("DATEN")
    if eigen:
        return Path(eigen)
    return Path.home() / ".master-schalter"


# --- Codex -------------------------------------------------------------------

def codex_ordner() -> Path:
    eigen = umgebungsvariablen.lesen("CODEX_SESSIONS")
    return Path(eigen) if eigen else Path.home() / ".codex" / "sessions"


def _codex_eintrag(zeile: str) -> tuple[datetime, dict] | None:
    if '"rate_limits"' not in zeile:
        return None
    try:
        obj = json.loads(zeile)
    except ValueError:
        return None
    if not isinstance(obj, dict):
        return None
    nutzlast = obj.get("payload")
    if not isinstance(nutzlast, dict) or nutzlast.get("type") != "token_count":
        return None
    grenzen = nutzlast.get("rate_limits")
    if not isinstance(grenzen, dict) or grenzen.get("limit_id") != CODEX_LIMIT_ID:
        return None
    if not isinstance(grenzen.get("primary"), dict):
        return None  # z. B. leere Einträge ohne Werte
    zeit = _iso(obj.get("timestamp"))
    if zeit is None:
        return None
    return zeit, {name: _nur_zahlen(grenzen.get(name)) for name in ("primary", "secondary")}


def _nur_zahlen(roh: Any) -> dict | None:
    """Aus einem Codex-Fenster nur Prozent (0–100) und Rücksetzzeit behalten, alles andere verwerfen."""
    if not isinstance(roh, dict):
        return None
    return {"used_percent": _prozent(roh.get("used_percent")), "resets_at": _zahl(roh.get("resets_at"))}


class CodexLeser:
    """Merkt sich je Sitzungsdatei Leseposition und neuesten Eintrag.

    Sitzungsdateien wachsen nur am Ende und können zweistellige MB groß sein. Beim
    ersten Mal wird eine Datei ganz gelesen, danach nur noch der angehängte Teil.
    Eine unvollständige letzte Zeile bleibt liegen, bis sie mit Zeilenumbruch endet.
    """

    def __init__(self) -> None:
        self.gelesen: dict[Path, int] = {}
        self._bester: dict[Path, tuple[datetime, dict]] = {}
        self._anfang: dict[Path, bytes] = {}

    def _anfang_unveraendert(self, datei: Path) -> bool:
        gemerkt = self._anfang.get(datei, b"")
        try:
            with datei.open("rb") as f:
                return f.read(len(gemerkt)) == gemerkt
        except OSError:
            return False

    def bester_eintrag(self, datei: Path) -> tuple[datetime, dict] | None:
        try:
            groesse = datei.stat().st_size
        except OSError:
            return self._bester.get(datei)
        start = self.gelesen.get(datei, 0)
        # Gekürzt oder neu geschrieben (auch wenn sie dabei wieder länger wurde): von vorn.
        if start and (groesse < start or not self._anfang_unveraendert(datei)):
            start = 0
            self.gelesen[datei] = 0
            self._bester.pop(datei, None)
            self._anfang.pop(datei, None)
        if groesse > start:
            try:
                with datei.open("rb") as f:
                    f.seek(start)
                    neu = f.read(groesse - start)
            except OSError:
                return self._bester.get(datei)
            if start == 0:
                self._anfang[datei] = neu[:ANFANG_BYTES]
            ende = neu.rfind(b"\n")
            if ende >= 0:
                bester = self._bester.get(datei)
                for zeile in neu[:ende].split(b"\n"):
                    if b'"rate_limits"' not in zeile:
                        continue
                    eintrag = _codex_eintrag(zeile.decode("utf-8", errors="replace"))
                    if eintrag and (bester is None or eintrag[0] >= bester[0]):
                        bester = eintrag
                if bester:
                    self._bester[datei] = bester
                self.gelesen[datei] = start + ende + 1
        return self._bester.get(datei)


_STANDARD_LESER = CodexLeser()


def _codex_sitzungen(ordner: Path | None, jetzt: datetime, leser: CodexLeser | None) -> Kontingent:
    """Neuester gültiger Codex-Eintrag über alle Sitzungsdateien.

    Die Dateien werden nach Änderungszeit absteigend gelesen. Ein Eintrag wird geschrieben,
    bevor die Datei geändert ist; seine Zeit liegt also nie nach der Änderungszeit der Datei.
    Sobald der beste Eintrag mindestens so neu ist wie die Änderungszeit der nächsten Datei,
    kann keine ältere Datei mehr einen neueren Eintrag enthalten — dort endet die Suche.
    """
    ordner = ordner or codex_ordner()
    leser = leser or _STANDARD_LESER
    if not ordner.is_dir():
        return Kontingent("Codex", fehler="keine Daten")
    try:
        dateien = sorted(((p.stat().st_mtime, p) for p in ordner.rglob("rollout-*.jsonl")), reverse=True)
    except OSError:
        return Kontingent("Codex", fehler="keine Daten")
    bester: tuple[datetime, dict] | None = None
    for mtime, datei in dateien:
        if bester and bester[0] >= datetime.fromtimestamp(mtime, timezone.utc):
            break
        eintrag = leser.bester_eintrag(datei)
        if eintrag and (bester is None or eintrag[0] > bester[0]):
            bester = eintrag
    if bester is None:
        return Kontingent("Codex", fehler="keine Daten")
    zeit, grenzen = bester
    return Kontingent("Codex", (
        _fenster("5h", grenzen["primary"], "used_percent", jetzt),
        _fenster("Woche", grenzen["secondary"], "used_percent", jetzt),
    ), stand=zeit)


def codex_datei() -> Path:
    return daten_ordner() / "codex-kontingent.json"


def _codex_filtern(fenster: Any) -> dict:
    """Nur Prozent (0–100) und Rücksetzzeit beider Fenster übernehmen; sonst leer (= ungültig)."""
    if not isinstance(fenster, dict):
        return {}
    sauber: dict = {}
    for name in CODEX_FENSTER:
        roh = fenster.get(name)
        if not isinstance(roh, dict):
            return {}
        prozent = _prozent(roh.get("used_percent"))
        if prozent is None:
            return {}
        reset_roh = roh.get("resets_at")
        if reset_roh is None:
            # Kein offenes Fenster: ohne Rücksetzzeit gilt nur 0 %; mit Verbrauch bleibt es ungültig.
            if prozent != 0:
                return {}
            sauber[name] = {"used_percent": 0.0, "resets_at": None}
            continue
        reset = _zahl(reset_roh)
        if reset is None or _epoche(reset) is None:
            return {}
        sauber[name] = {"used_percent": prozent, "resets_at": reset}
    return sauber


def codex_schreiben(fenster: Any, datei: Path | None = None, jetzt: datetime | None = None) -> bool:
    """Speichert die aktiv gemessenen Codex-Kontingente; ohne gültige Werte bleibt die alte Datei stehen."""
    sauber = _codex_filtern(fenster)
    if len(sauber) != len(CODEX_FENSTER):
        return False
    jetzt = jetzt or datetime.now(timezone.utc)
    inhalt = json.dumps({"version": 1, "gelesen_um": jetzt.isoformat(), "fenster": sauber}, ensure_ascii=False)
    _atomar_schreiben(datei or codex_datei(), inhalt)
    return True


def codex_messung_lesen(datei: Path | None = None, jetzt: datetime | None = None) -> Kontingent | None:
    """Aktive Codex-Messung aus der Messdatei; `None`, wenn sie fehlt oder nicht gültig ist."""
    datei = datei or codex_datei()
    jetzt = jetzt or datetime.now(timezone.utc)
    try:
        roh = json.loads(datei.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(roh, dict):
        return None
    stand = _iso(roh.get("gelesen_um"))
    sauber = _codex_filtern(roh.get("fenster"))
    if stand is None or len(sauber) != len(CODEX_FENSTER):
        return None
    return Kontingent("Codex", tuple(_fenster(name, sauber[name], "used_percent", jetzt)
                                     for name in CODEX_FENSTER), stand=stand)


def codex_lesen(ordner: Path | None = None, jetzt: datetime | None = None,
                leser: CodexLeser | None = None, messdatei: Path | None = None) -> Kontingent:
    """Der neuere Codex-Stand aus Sitzungsdateien und aktiver Messung.

    Die Sitzungsdateien sind nur frisch, solange Codex arbeitet; die aktive Messung (`codex_messen`)
    deckt auch die Ruhezeiten ab. Ohne gültige Messdatei bleibt es beim Stand aus den Sitzungsdateien.
    Eine Messung mit Zeit deutlich in der Zukunft wird nie bevorzugt.
    """
    jetzt = jetzt or datetime.now(timezone.utc)
    sitzungen = _codex_sitzungen(ordner, jetzt, leser)
    messung = codex_messung_lesen(messdatei, jetzt)
    if messung is None or messung.stand is None or messung.stand > jetzt + MESSUNG_ZUKUNFT:
        return sitzungen
    if sitzungen.fehler or sitzungen.stand is None or messung.stand > sitzungen.stand:
        return messung
    return sitzungen


# --- Claude ------------------------------------------------------------------

def claude_datei() -> Path:
    return daten_ordner() / "kontingent-claude.json"


def _claude_filtern(rate_limits: Any) -> dict:
    """Nur Prozent und Rücksetzzeit der beiden Abo-Fenster übernehmen."""
    if not isinstance(rate_limits, dict):
        return {}
    sauber: dict = {}
    for schluessel, _ in CLAUDE_FENSTER:
        roh = rate_limits.get(schluessel)
        if not isinstance(roh, dict):
            return {}
        prozent = _prozent(roh.get("used_percentage"))
        reset_roh = roh.get("resets_at")
        if prozent is None:
            return {}
        if reset_roh is None:
            # Kein offenes Fenster: null nur bei 0 % (live 16.10.2026); mit Verbrauch bleibt es ungültig.
            if prozent != 0:
                return {}
            sauber[schluessel] = {"used_percentage": 0.0, "resets_at": None}
            continue
        reset = _zahl(reset_roh)
        if reset is None or _epoche(reset) is None:
            return {}
        sauber[schluessel] = {"used_percentage": prozent, "resets_at": reset}
    return sauber


SPERRE_PAUSEN_S = (0.005, 0.01, 0.02, 0.04, 0.08, 0.1)      # zusammen gut eine Viertelsekunde


def erneut_bei_sperre(tun: Callable[[], Any]) -> Any:
    """Windows sperrt eine Datei, während sie ausgetauscht oder gelesen wird. Kurz warten statt den Fehler als Ergebnis zu nehmen (#551)."""
    for pause in SPERRE_PAUSEN_S:
        try:
            return tun()
        except PermissionError:
            time.sleep(pause)
    return tun()


def _atomar_schreiben(datei: Path, inhalt: str) -> None:
    datei.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=datei.name + ".", suffix=".tmp", dir=datei.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(inhalt)
        erneut_bei_sperre(lambda: os.replace(tmp, datei))
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def claude_schreiben(rate_limits: Any, datei: Path | None = None, jetzt: datetime | None = None) -> bool:
    """Speichert die Claude-Kontingente; ohne gültige Werte bleibt die alte Datei stehen."""
    sauber = _claude_filtern(rate_limits)
    if len(sauber) != len(CLAUDE_FENSTER):
        return False
    jetzt = jetzt or datetime.now(timezone.utc)
    inhalt = json.dumps({"gelesen_um": jetzt.isoformat(), "rate_limits": sauber}, ensure_ascii=False)
    _atomar_schreiben(datei or claude_datei(), inhalt)
    return True


def claude_lesen(datei: Path | None = None, jetzt: datetime | None = None) -> Kontingent:
    datei = datei or claude_datei()
    jetzt = jetzt or datetime.now(timezone.utc)
    try:
        roh = json.loads(datei.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return Kontingent("Claude", fehler="keine Daten")
    except (OSError, ValueError):
        return Kontingent("Claude", fehler="keine Daten")
    if not isinstance(roh, dict) or not isinstance(roh.get("rate_limits"), dict):
        return Kontingent("Claude", fehler="keine Daten")
    grenzen = roh["rate_limits"]
    fenster = []
    for schluessel, name in CLAUDE_FENSTER:
        daten = grenzen.get(schluessel)
        if not isinstance(daten, dict):
            return Kontingent("Claude", fehler="keine Daten")
        prozent = _prozent(daten.get("used_percentage"))
        if prozent is None:
            return Kontingent("Claude", fehler="keine Daten")
        reset_roh = daten.get("resets_at")
        if reset_roh is None:
            if prozent != 0:
                return Kontingent("Claude", fehler="keine Daten")
            fenster.append(Fenster(name, 0.0, None))
            continue
        reset = _epoche(reset_roh)
        if reset is None:
            return Kontingent("Claude", fehler="keine Daten")
        if reset <= jetzt:
            fenster.append(Fenster(name, 0.0, reset, zurueckgesetzt=True))
        else:
            fenster.append(Fenster(name, prozent, reset))
    return Kontingent("Claude", tuple(
        fenster
    ), stand=_iso(roh.get("gelesen_um")))




# --- Gemini / Antigravity ----------------------------------------------------

GEMINI_QUELLE_LS = "language_server"
_LS_GET_USER_STATUS_PFAD = "/exa.language_server_pb.LanguageServerService/GetUserStatus"
_LS_QUOTA_SUMMARY_PFAD = "/exa.language_server_pb.LanguageServerService/RetrieveUserQuotaSummary"
# #373: `bucketId` der Zusammenfassung → Fenster in OrbitDesk („3p“ = Modelle anderer Anbieter: Claude und GPT)
_LS_BUCKET_FENSTER = {"gemini-5h": "Gemini 5h", "gemini-weekly": "Gemini Woche",
                      "3p-5h": "GPT/Claude 5h", "3p-weekly": "GPT/Claude Woche"}
_LS_TIMEOUT_SEKUNDEN = 2.0
AntigravityStatusTransport = Callable[[str, str, float], list[dict[str, Any]] | None]


def gemini_datei() -> Path:
    return daten_ordner() / "gemini-kontingent.json"


def _gemini_stand_lesen(
    datei: Path,
    jetzt: datetime,
) -> tuple[dict[str, Any], tuple[Fenster, ...], datetime, datetime] | None:
    """Liest den bestehenden gültigen Language-Server-Stand inkl. neuestem Zeitstempel (`max(gelesen_um, offline_geprueft_um)`)."""
    try:
        roh = json.loads(datei.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    geparst = _gemini_aus_rohtext(roh, jetzt, reset_auf_null=False)
    if geparst is None or not isinstance(roh, dict):
        return None
    fenster_roh, stand = geparst
    if stand is None:
        return None
    offline_stand = _iso(roh.get("offline_geprueft_um"))
    neuester = max(stand, offline_stand) if offline_stand is not None else stand
    return roh, fenster_roh, stand, neuester


def gemini_schreiben(
    sauber: dict,
    jetzt: datetime | None = None,
    datei: Path | None = None,
    *,
    quelle: str = GEMINI_QUELLE_LS,
    nur_wenn_neuer: bool = False,
) -> bool:
    jetzt = jetzt or datetime.now(timezone.utc)
    target = datei or gemini_datei()
    inhalt = json.dumps(
        {"version": 2, "quelle": quelle, "gelesen_um": jetzt.isoformat(), "fenster": sauber},
        ensure_ascii=False,
    )
    try:
        with _messfehler_sperre(target):
            if nur_wenn_neuer:
                vorhanden = _gemini_stand_lesen(target, jetzt)
                if vorhanden is not None and vorhanden[3] > jetzt:
                    # Weder neuere Messung noch neueren Offline-Befund durch verzögerten älteren Abruf überschreiben (R134-1/R135-2).
                    return False
            _atomar_schreiben(target, inhalt)
    except TimeoutError:
        return False
    return True


def _loopback_ziel(adresse: str) -> str | None:
    """Prüft und normalisiert ausschließlich `127.0.0.1:<port>` / `localhost:<port>` auf `127.0.0.1:<port>` (keine Namensauflösung)."""
    if not isinstance(adresse, str):
        return None
    sauber = adresse.strip()
    if not sauber or "://" in sauber or "/" in sauber or "@" in sauber or " " in sauber:
        return None
    host, sep, port_str = sauber.rpartition(":")
    if not sep or host.lower() not in ("127.0.0.1", "localhost"):
        return None
    if not port_str.isascii() or not port_str.isdigit() or len(port_str) > 5:
        return None
    port = int(port_str)
    if not (1 <= port <= 65535):
        return None
    return f"127.0.0.1:{port}"


def _ist_loopback_adresse(adresse: str) -> bool:
    """Erlaubt ausschließlich `127.0.0.1:<port>` oder `localhost:<port>` — nie fremde Hosts."""
    return _loopback_ziel(adresse) is not None


def _antigravity_server_kandidaten(
    *,
    ordner: Path | None = None,
    daemon_dir: Path | None = None,
    umgebung: Mapping[str, str] | None = None,
) -> list[tuple[str, str]]:
    """Findet lokale Antigravity-Language-Server-Kandidaten `(adresse, csrf)` ohne Token/Pfade zu loggen."""
    kandidaten: list[tuple[str, str]] = []
    gesehen: set[tuple[str, str]] = set()
    isoliert = bool(umgebungsvariablen.lesen("DATEN"))

    def _hinzufuegen(adresse: object, csrf: object) -> None:
        if not isinstance(adresse, str) or not isinstance(csrf, str):
            return
        ziel = _loopback_ziel(adresse)
        c = csrf.strip()
        if not c or ziel is None:
            return
        schluessel = (ziel, c)
        if schluessel not in gesehen:
            gesehen.add(schluessel)
            kandidaten.append(schluessel)

    # 1. Umgebungsvariablen (nur explizit übergeben oder im Produktivbetrieb ohne Test-Isolation)
    env_quelle: Mapping[str, str] | None = None
    if umgebung is not None:
        env_quelle = umgebung
    elif ordner is None and daemon_dir is None and not isoliert:
        env_quelle = os.environ
    if env_quelle is not None:
        _hinzufuegen(env_quelle.get("ANTIGRAVITY_LS_ADDRESS", ""), env_quelle.get("ANTIGRAVITY_CSRF_TOKEN", ""))

    # 2. Gemerkte Server-Datei (`agy-server.json`)
    server_pfade = [ordner / "agy-server.json"] if ordner is not None else [daten_ordner() / "agy-server.json"]
    for sp in server_pfade:
        if sp.is_file():
            try:
                roh = json.loads(sp.read_text(encoding="utf-8"))
                env_dict = roh.get("env") if isinstance(roh, dict) else None
                if isinstance(env_dict, dict):
                    _hinzufuegen(env_dict.get("ANTIGRAVITY_LS_ADDRESS", ""), env_dict.get("ANTIGRAVITY_CSRF_TOKEN", ""))
            except (OSError, ValueError):
                pass

    # 3. Daemon-Dateien (`hub_*.json`), jüngste zuerst
    ziel_daemon = daemon_dir
    if ziel_daemon is None:
        if ordner is not None:
            kand = ordner / "daemon"
            ziel_daemon = kand if kand.is_dir() else ordner
        elif not isoliert:
            ziel_daemon = Path.home() / ".gemini" / "antigravity" / "daemon"
    if ziel_daemon is not None and ziel_daemon.is_dir():
        try:
            dateien = sorted(
                ziel_daemon.glob("hub_*.json"),
                key=lambda p: p.stat().st_mtime if p.exists() else 0.0,
                reverse=True,
            )
        except OSError:
            dateien = []
        for hub_datei in dateien:
            try:
                daten = json.loads(hub_datei.read_text(encoding="utf-8"))
                if not isinstance(daten, dict):
                    continue
                port = daten.get("httpPort")
                token = daten.get("csrfToken")
                if isinstance(port, int) and not isinstance(port, bool) and token:
                    _hinzufuegen(f"127.0.0.1:{port}", str(token))
            except (OSError, ValueError):
                continue

    return kandidaten


def _port_offen(adresse: str, timeout: float = 0.3) -> bool:
    """Schnelle Vorprüfung: Alte Server-Einträge kosten sonst je rund zwei Sekunden (gemessen: 36 Einträge)."""
    ziel = _loopback_ziel(adresse)
    if ziel is None:
        return False
    try:
        with socket.create_connection(("127.0.0.1", int(ziel.rpartition(":")[2])), timeout=timeout):
            return True
    except OSError:
        return False


class _KeinRedirect(urllib.request.HTTPRedirectHandler):
    """Blockiert jede HTTP-Weiterleitung, damit CSRF-Token und Anfrage nie `127.0.0.1` verlassen."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise urllib.error.HTTPError(req.full_url, code, "Redirect gesperrt", headers, fp)


def _antigravity_abfrage(adresse: str, csrf: str, pfad: str, timeout: float) -> dict[str, Any] | None:
    """Eine lesende Anfrage an den lokalen Language-Server (`127.0.0.1`); jeder Fehler ergibt `None`."""
    ziel = _loopback_ziel(adresse)
    if ziel is None or not csrf:
        return None
    req = urllib.request.Request(
        f"http://{ziel}{pfad}",
        data=json.dumps({"metadata": {"ideName": "antigravity"}}).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Connect-Protocol-Version": "1",
            "x-antigravity-csrf-token": csrf,
        },
        method="POST",
    )
    # Proxy und Redirects explizit deaktivieren: Anfrage und CSRF-Token verlassen niemals Loopback.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _KeinRedirect())
    try:
        with opener.open(req, timeout=timeout) as resp:
            if getattr(resp, "status", 200) != 200:
                return None
            daten = json.loads(resp.read().decode("utf-8"))
    except (OSError, urllib.error.URLError, ValueError):
        return None
    return daten if isinstance(daten, dict) else None


def _antigravity_quota_summary(adresse: str, csrf: str, timeout: float = _LS_TIMEOUT_SEKUNDEN) -> dict[str, Any] | None:
    """5h- und Wochenlimit je Modellgruppe (#373) – dieselbe Quelle wie die Limit-Anzeige in Antigravity.

    Übernommen werden nur bekannte `bucketId` mit Restanteil und Reset-Zeit, nie Texte oder Kontodaten.
    """
    daten = _antigravity_abfrage(adresse, csrf, _LS_QUOTA_SUMMARY_PFAD, timeout)
    antwort = daten.get("response") if daten is not None else None
    gruppen = antwort.get("groups") if isinstance(antwort, dict) else None
    if not isinstance(gruppen, list):
        return None
    werte: dict[str, tuple[float, str | None]] = {}
    for gruppe in gruppen:
        buckets = gruppe.get("buckets") if isinstance(gruppe, dict) else None
        for b in buckets if isinstance(buckets, list) else ():
            name = _LS_BUCKET_FENSTER.get(str(b.get("bucketId"))) if isinstance(b, dict) else None
            if name is None or b.get("disabled"):
                continue
            reset_dt = _iso(b.get("resetTime")) if isinstance(b.get("resetTime"), str) else None
            if "remainingFraction" in b:
                rest = _zahl(b["remainingFraction"])
            else:
                # Protobuf lässt die 0 weg: aufgebraucht ist ein Fenster nur, wenn es auch einen Reset nennt.
                rest = 0.0 if reset_dt is not None else None
            if rest is None or not 0.0 <= rest <= 1.0:
                continue
            werte[name] = (round((1.0 - rest) * 100.0, 1), reset_dt.isoformat() if reset_dt else None)
    return _gemini_fenster_daten(werte) if werte else None


def _gemini_fenster_daten(werte: Mapping[str, tuple[float, str | None]]) -> dict[str, Any]:
    """Speicherform aller Fenster; ohne Messwert bleibt ein Fenster ausdrücklich leer."""
    sauber: dict[str, Any] = {
        name: {"used_percent": werte.get(name, (None, None))[0], "resets_at": werte.get(name, (None, None))[1]}
        for name in GEMINI_FENSTER
    }
    sauber["5h"], sauber["Woche"] = dict(sauber["Gemini 5h"]), dict(sauber["Gemini Woche"])
    return sauber


def _antigravity_get_user_status(adresse: str, csrf: str, timeout: float = _LS_TIMEOUT_SEKUNDEN) -> list[dict[str, Any]] | None:
    """Liest ausschließlich `clientModelConfigs` (`label`, `quotaInfo`) – Ersatzweg für ältere Antigravity-Stände."""
    daten = _antigravity_abfrage(adresse, csrf, _LS_GET_USER_STATUS_PFAD, timeout)
    if daten is None:
        return None
    us = daten.get("userStatus")
    if not isinstance(us, dict):
        return None
    cmc = us.get("cascadeModelConfigData")
    configs = cmc.get("clientModelConfigs") if isinstance(cmc, dict) else None
    if not isinstance(configs, list):
        return None
    # Strikt nur Modellnamen und Quotenfelder übernehmen — keinerlei Nutzer-/Kontodaten (G9).
    bereinigt: list[dict[str, Any]] = []
    for eintrag in configs:
        if not isinstance(eintrag, dict):
            continue
        qi = eintrag.get("quotaInfo")
        if not isinstance(qi, dict):
            continue
        label = eintrag.get("label") or (
            eintrag.get("modelOrAlias", {}).get("model") if isinstance(eintrag.get("modelOrAlias"), dict) else ""
        )
        if not isinstance(label, str) or not label.strip():
            continue
        bereinigt.append({
            "label": label.strip(),
            "quotaInfo": {
                k: qi[k] for k in ("remainingFraction", "resetTime") if k in qi
            },
        })
    return bereinigt


def _antigravity_quoten_auswerten(configs: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Überführt `clientModelConfigs` aus `GetUserStatus` in die OrbitDesk-Fenster ohne Schätzwerte."""
    gruppen: dict[str, tuple[float, str | None]] = {}
    for eintrag in configs:
        if not isinstance(eintrag, dict):
            continue
        qi = eintrag.get("quotaInfo")
        if not isinstance(qi, dict):
            continue
        label_roh = eintrag.get("label") or ""
        if not isinstance(label_roh, str) or not label_roh.strip():
            continue
        label = label_roh.lower()

        if "argon" in label:
            gruppe = "gemini_woche"   # ältere Stände meldeten das Wochenlimit über dieses Modell
        elif "claude" in label or "gpt" in label:
            gruppe = "gpt_claude"
        elif "gemini" in label or "orchestrator" in label:
            gruppe = "gemini"
        else:
            continue

        rem = qi.get("remainingFraction")
        if rem is None:
            # Antigravity lässt `remainingFraction` weg, wenn das Kontingent bei 0 % Rest (100 % verbraucht) liegt.
            verbraucht = 100.0
        else:
            # Nur echte JSON-Zahlen in [0.0, 1.0] akzeptieren (keine Strings/Bools, Overflow-sicher via `_zahl`, R135-1).
            rem_f = _zahl(rem)
            if rem_f is None or not (0.0 <= rem_f <= 1.0):
                continue
            verbraucht = round((1.0 - rem_f) * 100.0, 1)

        reset_roh = qi.get("resetTime")
        reset_dt = _iso(reset_roh) if isinstance(reset_roh, str) else None
        reset_iso = reset_dt.isoformat() if reset_dt is not None else None

        bisher = gruppen.get(gruppe)
        if bisher is None or verbraucht > bisher[0] or (verbraucht == bisher[0] and bisher[1] is None and reset_iso is not None):
            gruppen[gruppe] = (verbraucht, reset_iso)

    if not gruppen:
        return None

    namen = {"gemini": "Gemini 5h", "gemini_woche": "Gemini Woche", "gpt_claude": "GPT/Claude 5h"}
    return _gemini_fenster_daten({namen[gruppe]: wert for gruppe, wert in gruppen.items()})


def _gemini_aus_rohtext(
    roh: object,
    jetzt: datetime,
    *,
    reset_auf_null: bool = True,
) -> tuple[tuple[Fenster, ...], datetime | None] | None:
    """Liest nur echte Language-Server-Messungen aus `gemini-kontingent.json`; verwirft Alt-Schätzungen.

    Mit `reset_auf_null=False` bleiben die tatsächlich gemessenen Rohprozente unverändert (wichtig für
    den Offline-Hinweistext „letzter Messwert“, damit nach Reset-Ablauf nicht fälschlich „0 %“ entsteht).
    """
    if not isinstance(roh, dict) or roh.get("quelle") != GEMINI_QUELLE_LS:
        return None
    stand = _iso(roh.get("gelesen_um"))
    if stand is None:
        # Ohne gültigen Messzeitstempel fail-closed verwerfen (R132-2).
        return None
    fenster_daten = roh.get("fenster")
    if not isinstance(fenster_daten, dict):
        return None
    fenster: list[Fenster] = []
    hat_messwert = False
    for name in GEMINI_FENSTER:
        daten = fenster_daten.get(name)
        if isinstance(daten, dict):
            prozent = _prozent(daten.get("used_percent"))
            if prozent is not None:
                hat_messwert = True
            reset = _epoche(daten.get("resets_at")) or _iso(daten.get("resets_at"))
            if reset_auf_null and prozent is not None and reset is not None and reset <= jetzt:
                fenster.append(Fenster(name, 0.0, reset, zurueckgesetzt=True))
            else:
                fenster.append(Fenster(name, prozent, reset))
        else:
            fenster.append(Fenster(name, None, None))
    if not hat_messwert:
        # Leere Messdatei ohne jeden gültigen Fensterwert fail-closed verwerfen (R134-2).
        return None
    return tuple(fenster), stand


def _letzter_messwert_hinweis(fenster: tuple[Fenster, ...], stand: datetime | None) -> str:
    zeit = stand.astimezone().strftime("%d.%m. %H:%M") if stand is not None else "unbekannt"
    teile: list[str] = []
    for kurzname, f_name in (("Gemini 5h", "Gemini 5h"), ("Gemini Woche", "Gemini Woche"), ("GPT/Claude", "GPT/Claude 5h")):
        f = next((x for x in fenster if x.name == f_name), None)
        if f is not None and f.prozent is not None:
            teile.append(f"{kurzname} {round(f.prozent)} %")
    if teile:
        return f"Antigravity nicht aktiv – letzter Messwert {zeit}: {', '.join(teile)}"
    return f"Antigravity nicht aktiv – letzter Messwert {zeit}"


def _probes_zeitpunkte(probes_pfad: Path, jetzt: datetime) -> tuple[datetime | None, datetime | None]:
    """Liefert Zeitstempel frischer 429-Probes (TTL 6 h) → `(gemini_woche_429_zeit, antigravity_429_zeit)`."""
    if not probes_pfad.is_file():
        return None, None
    probe_ttl = timedelta(hours=6)
    try:
        probe_mtime = datetime.fromtimestamp(probes_pfad.stat().st_mtime, tz=timezone.utc)
        p_data = json.loads(probes_pfad.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None, None
    if not isinstance(p_data, dict):
        return None, None

    def _probe_zeit(eintrag: object) -> datetime | None:
        if not isinstance(eintrag, dict) or "429" not in str(eintrag.get("status", "")):
            return None
        if "zeit" in eintrag and eintrag.get("zeit") not in (None, ""):
            dt = _iso(eintrag.get("zeit"))
            return dt if (dt is not None and (jetzt - dt) <= probe_ttl) else None
        return probe_mtime if (jetzt - probe_mtime) <= probe_ttl else None

    return _probe_zeit(p_data.get("argon")), _probe_zeit(p_data.get("antigravity"))


def _probe_neuer_als_messung(probe_zeit: datetime | None, messung_stand: datetime | None) -> bool:
    """Eine frische 429-Probe gilt genau dann, wenn sie neuer als die letzte gültige Servermessung ist (R133)."""
    if probe_zeit is None:
        return False
    return messung_stand is None or probe_zeit > messung_stand


def antigravity_probe_429_aktiv(ordner: Path | None = None, jetzt: datetime | None = None) -> bool:
    """True, wenn eine frische (<= 6 h) 429-Sperre vorliegt, die neuer als die letzte gültige Servermessung ist."""
    jetzt = jetzt or datetime.now(timezone.utc)
    probes_pfad = (ordner / "antigravity_probes.json") if ordner else (daten_ordner() / "antigravity_probes.json")
    woche_z, ag_z = _probes_zeitpunkte(probes_pfad, jetzt)
    if woche_z is None and ag_z is None:
        return False
    # Nur eine vollständige, gültige Servermessung (inkl. `gelesen_um`) darf eine ältere Probe ablösen (R133-3).
    mess_pfad = (ordner / "gemini-kontingent.json") if ordner else gemini_datei()
    messung_stand: datetime | None = None
    try:
        roh = json.loads(mess_pfad.read_text(encoding="utf-8"))
        geparst = _gemini_aus_rohtext(roh, jetzt, reset_auf_null=False)
        if geparst is not None:
            messung_stand = geparst[1]
    except (OSError, ValueError):
        pass
    return _probe_neuer_als_messung(woche_z, messung_stand) or _probe_neuer_als_messung(ag_z, messung_stand)


def _probes_anwenden_auf_fenster(
    fenster: tuple[Fenster, ...],
    probes_pfad: Path,
    jetzt: datetime,
    messung_stand: datetime | None,
) -> tuple[Fenster, ...]:
    """Wendet frische 429-Probes (TTL 6 h, neuer als `messung_stand`) rein im Speicher mit `reset=None` an (R133)."""
    woche_z, ag_z = _probes_zeitpunkte(probes_pfad, jetzt)
    woche_aktiv = _probe_neuer_als_messung(woche_z, messung_stand) or _probe_neuer_als_messung(ag_z, messung_stand)
    ag_aktiv = _probe_neuer_als_messung(ag_z, messung_stand)
    if not (woche_aktiv or ag_aktiv):
        return fenster

    neu: list[Fenster] = []
    for f in fenster:
        if f.name == "Gemini Woche" and woche_aktiv:
            neu.append(Fenster("Gemini Woche", 100.0, None))
        elif f.name == "GPT/Claude 5h" and ag_aktiv:
            neu.append(Fenster("GPT/Claude 5h", 100.0, None))
        else:
            neu.append(f)
    return tuple(neu)


def gemini_messen(
    ordner: Path | None = None,
    jetzt: datetime | None = None,
    datei: Path | None = None,
    *,
    daemon_dir: Path | None = None,
    umgebung: Mapping[str, str] | None = None,
    transport: AntigravityStatusTransport | None = None,
    zusammenfassung: Callable[[str, str, float], dict[str, Any] | None] | None = None,
) -> Kontingent:
    """Misst Antigravity-/Gemini-Kontingente ausschließlich über den lokalen Language-Server.

    Zuerst `RetrieveUserQuotaSummary` (5h und Woche je Modellgruppe, #373), sonst `GetUserStatus` (nur 5h).

    Läuft kein Language-Server oder liefert er keine Quoten, werden **keine** Ersatz- oder Schätzwerte
    erzeugt (#141): OrbitDesk zeigt „unbekannt“ sowie ggf. den letzten echten Messwert mit Zeitstempel.
    """
    jetzt = jetzt or datetime.now(timezone.utc)
    target = datei or gemini_datei()
    echt = transport is None and zusammenfassung is None   # sonst sprechen Tests nie mit dem echten Server
    abruf = transport or (_antigravity_get_user_status if echt else (lambda *_: None))
    summe = zusammenfassung or (_antigravity_quota_summary if echt else (lambda *_: None))

    kandidaten = _antigravity_server_kandidaten(ordner=ordner, daemon_dir=daemon_dir, umgebung=umgebung)
    sauber: dict[str, Any] | None = None
    gefundene_verbindung: tuple[str, str] | None = None
    for adresse, csrf in kandidaten:
        if echt and not _port_offen(adresse):
            continue
        sauber = summe(adresse, csrf, _LS_TIMEOUT_SEKUNDEN)
        if sauber is not None:
            gefundene_verbindung = (adresse, csrf)
            break
        configs = abruf(adresse, csrf, _LS_TIMEOUT_SEKUNDEN)
        if configs:
            ausgewertet = _antigravity_quoten_auswerten(configs)
            if ausgewertet is not None:
                sauber = ausgewertet
                gefundene_verbindung = (adresse, csrf)
                break

    if sauber is None:
        # Kein laufender Language-Server oder keine Quoten -> nie schätzen, letzten echten Messwert bewahren
        # und Offline-Status atomar unter Sperre vermerken (überschreibt keinen neueren Mess-/Offline-Stand, R134-1/R135-2).
        try:
            with _messfehler_sperre(target):
                vorhanden = _gemini_stand_lesen(target, jetzt)
                if vorhanden is not None:
                    vorher_roh, fenster_roh, stand_alt, neuester = vorhanden
                    if neuester > jetzt:
                        return gemini_lesen(ordner=ordner, jetzt=neuester, messdatei=target, auto_refresh=False)
                    hinweis = _letzter_messwert_hinweis(fenster_roh, stand_alt)
                    aktualisiert = {**vorher_roh, "fehler": hinweis, "offline_geprueft_um": jetzt.isoformat()}
                    try:
                        _atomar_schreiben(target, json.dumps(aktualisiert, ensure_ascii=False))
                    except OSError:
                        pass
                    return Kontingent("Gemini", fenster_roh, stand=stand_alt, fehler=hinweis)
        except (OSError, TimeoutError):
            vorhanden = _gemini_stand_lesen(target, jetzt)
            if vorhanden is not None:
                _vorher_roh, fenster_roh, stand_alt, _neuester = vorhanden
                hinweis = _letzter_messwert_hinweis(fenster_roh, stand_alt)
                return Kontingent("Gemini", fenster_roh, stand=stand_alt, fehler=hinweis)
        return Kontingent("Gemini", fehler="Antigravity nicht erreichbar (unbekannt)")

    # Reine Servermessung unverfälscht und monoton speichern; frische 429-Probes greifen erst beim Lesen im Speicher (R126-3/R134-1).
    gemini_schreiben(sauber, jetzt=jetzt, datei=target, quelle=GEMINI_QUELLE_LS, nur_wenn_neuer=True)
    # Gefundene lebende Loopback-Verbindung best-effort in `agy-server.json` aktuell halten (#276).
    if gefundene_verbindung is not None:
        try:
            from . import agy_senden

            # Nur bei explizitem `ordner` oder Standard-Quotenpfad synchronisieren; ein abweichender
            # `datei`-Pfad ohne `ordner` bleibt bewusst ohne Seiteneffekt auf `agy-server.json`.
            server_datei = (
                ordner / agy_senden.SERVER_DATEI
                if ordner is not None
                else (
                    agy_senden.server_pfad()
                    if datei is None or datei.parent.resolve() == daten_ordner().resolve()
                    else None
                )
            )
            if server_datei is not None:
                aktuell_env = agy_senden.umgebung_lesen(server_datei)
                adr, tok = gefundene_verbindung
                if (aktuell_env.get("ANTIGRAVITY_LS_ADDRESS"), aktuell_env.get("ANTIGRAVITY_CSRF_TOKEN")) != (adr, tok):
                    neu_env = dict(aktuell_env)
                    neu_env["ANTIGRAVITY_LS_ADDRESS"] = adr
                    neu_env["ANTIGRAVITY_CSRF_TOKEN"] = tok
                    if not neu_env.get("ANTIGRAVITY_AGENTAPI_EXE") or not Path(neu_env["ANTIGRAVITY_AGENTAPI_EXE"]).is_file():
                        std_exe = agy_senden._standard_exe()
                        if std_exe:
                            neu_env["ANTIGRAVITY_AGENTAPI_EXE"] = std_exe
                    agy_senden.umgebung_merken(neu_env, server_datei)
        except Exception:  # noqa: BLE001 - Sync darf die Quotenmessung nie stören
            pass
    return gemini_lesen(ordner=ordner, jetzt=jetzt, messdatei=target, auto_refresh=False)


def gemini_initialisieren_wenn_noetig(jetzt: datetime | None = None) -> None:
    datei = gemini_datei()
    if not datei.exists():
        gemini_messen(jetzt=jetzt, datei=datei)


_GEMINI_VERALTET_OHNE_REFRESH = timedelta(minutes=5)


def gemini_lesen(
    ordner: Path | None = None,
    jetzt: datetime | None = None,
    messdatei: Path | None = None,
    *,
    auto_refresh: bool = True,
    daemon_dir: Path | None = None,
    umgebung: Mapping[str, str] | None = None,
    transport: AntigravityStatusTransport | None = None,
) -> Kontingent:
    messdatei = messdatei or gemini_datei()
    jetzt = jetzt or datetime.now(timezone.utc)
    try:
        roh = json.loads(messdatei.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        if auto_refresh:
            return gemini_messen(
                ordner=ordner, jetzt=jetzt, datei=messdatei,
                daemon_dir=daemon_dir, umgebung=umgebung, transport=transport,
            )
        return Kontingent("Gemini", fehler="keine Daten")

    geparst = _gemini_aus_rohtext(roh, jetzt)
    if geparst is None:
        # Veraltete Schätzdatei (ohne `quelle == "language_server"`) nie als echte Messung anzeigen.
        if auto_refresh:
            return gemini_messen(
                ordner=ordner, jetzt=jetzt, datei=messdatei,
                daemon_dir=daemon_dir, umgebung=umgebung, transport=transport,
            )
        return Kontingent("Gemini", fehler="Antigravity noch nicht gemessen (unbekannt)")

    fenster, st_zeit = geparst
    if auto_refresh and st_zeit and (jetzt - st_zeit) > timedelta(seconds=60):
        return gemini_messen(
            ordner=ordner, jetzt=jetzt, datei=messdatei,
            daemon_dir=daemon_dir, umgebung=umgebung, transport=transport,
        )
    gespeicherter_fehler = roh.get("fehler") if isinstance(roh, dict) else None
    if isinstance(gespeicherter_fehler, str) and gespeicherter_fehler.strip():
        roh_werte = _gemini_aus_rohtext(roh, jetzt, reset_auf_null=False)
        return Kontingent(
            "Gemini",
            roh_werte[0] if roh_werte is not None else fenster,
            stand=st_zeit,
            fehler=gespeicherter_fehler.strip(),
        )
    if not auto_refresh and st_zeit and (jetzt - st_zeit) > _GEMINI_VERALTET_OHNE_REFRESH:
        roh_werte = _gemini_aus_rohtext(roh, jetzt, reset_auf_null=False)
        basis = roh_werte[0] if roh_werte is not None else fenster
        return Kontingent("Gemini", basis, stand=st_zeit, fehler=_letzter_messwert_hinweis(basis, st_zeit))
    probes_pfad = (ordner / "antigravity_probes.json") if ordner else (daten_ordner() / "antigravity_probes.json")
    fenster = _probes_anwenden_auf_fenster(fenster, probes_pfad, jetzt, st_zeit)
    return Kontingent("Gemini", fenster, stand=st_zeit or jetzt)

# --- Messfehler-Status (`messfehler.json`) ------------------------------------

MESSFEHLER_QUELLEN = ("claude", "codex")
MESSFEHLER_TEXT_MAX = 200


@dataclass(frozen=True)
class Messfehler:
    """Seit wann die Messung einer Quelle ununterbrochen scheitert und woran (fester Text, keine Rohdaten)."""

    quelle: str            # "claude" | "codex"
    kategorie: str
    text: str
    seit: datetime         # erster Fehler der laufenden Serie
    zuletzt: datetime      # letzter fehlgeschlagener Versuch


def messfehler_datei() -> Path:
    return daten_ordner() / "messfehler.json"


def _messfehler_roh(datei: Path) -> dict[str, Any]:
    """Der Rohinhalt als Wörterbuch; fehlt die Datei oder ist sie kaputt, ist es leer."""
    try:
        roh = json.loads(datei.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return roh if isinstance(roh, dict) else {}


def _messfehler_eintrag(quelle: str, roh: Any) -> Messfehler | None:
    """Ein gültiger Eintrag oder `None`: alle vier Felder müssen stimmen, Zeiten müssen lesbar sein."""
    if not isinstance(roh, dict):
        return None
    kategorie, text = roh.get("kategorie"), roh.get("text")
    seit, zuletzt = _iso(roh.get("seit")), _iso(roh.get("zuletzt"))
    if not isinstance(kategorie, str) or not isinstance(text, str) or not text.strip():
        return None
    if seit is None or zuletzt is None:
        return None
    text = " ".join(text.split())[:MESSFEHLER_TEXT_MAX]    # eine Zeile, begrenzt
    return Messfehler(quelle, kategorie[:60], text, seit, zuletzt)


def messfehler_lesen(datei: Path | None = None) -> dict[str, Messfehler]:
    """Alle gültigen Einträge je Quelle. Keine Verfallsgrenze: ein Eintrag gilt, bis die Messung gelingt.

    Eine fehlende oder kaputte Datei ergibt ein leeres Ergebnis, ein einzelner kaputter Eintrag wird übergangen.
    """
    roh = _messfehler_roh(datei or messfehler_datei())
    gueltig = {}
    for quelle in MESSFEHLER_QUELLEN:
        eintrag = _messfehler_eintrag(quelle, roh.get(quelle))
        if eintrag is not None:
            gueltig[quelle] = eintrag
    return gueltig


@contextmanager
def _messfehler_sperre(datei: Path, frist: float = 5.0, takt: float = 0.05) -> Iterator[None]:
    """Exklusive Sperre `<datei>.lock` um Lesen-Ändern-Schreiben, damit sich Messwege nicht gegenseitig überschreiben.

    Bleibt sie `frist` Sekunden belegt, wird eine Ausnahme geworfen und das Update entfällt (der Aufrufer
    verschluckt sie; die nächste Messung derselben Quelle setzt den Eintrag wieder richtig).
    """
    from .zustand import _freigeben, _versuchen   # spät: zustand importiert signale
    pfad = datei.with_name(datei.name + ".lock")
    pfad.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(pfad, os.O_RDWR | os.O_CREAT, 0o666)
    try:
        ende = time.monotonic() + frist
        while not _versuchen(fd):
            if time.monotonic() >= ende:
                raise TimeoutError(f"Sperre auf {pfad.name} blieb {frist:g} s belegt")
            time.sleep(takt)
        try:
            yield
        finally:
            _freigeben(fd)
    finally:
        os.close(fd)


def messfehler_setzen(quelle: str, kategorie: str, text: str, jetzt: datetime | None = None,
                      datei: Path | None = None) -> None:
    """Fehler der Quelle atomar eintragen; `seit` bleibt beim ersten Fehler der Serie, `zuletzt` wird jetzt.

    Wirft nie: scheitert das Schreiben, bleibt die Messung davon unberührt (der Status ist nur Anzeige).
    """
    try:
        datei = datei or messfehler_datei()
        jetzt = jetzt or datetime.now(timezone.utc)
        with _messfehler_sperre(datei):
            roh = _messfehler_roh(datei)
            alt = _messfehler_eintrag(quelle, roh.get(quelle))
            roh[quelle] = {"kategorie": kategorie, "text": text,
                           "seit": (alt.seit if alt else jetzt).isoformat(), "zuletzt": jetzt.isoformat()}
            _atomar_schreiben(datei, json.dumps(roh, ensure_ascii=False, indent=2))
    except Exception:  # noqa: BLE001 - der Statusdatei-Fehler ändert nie das Messergebnis
        pass


def messfehler_loeschen(quelle: str, datei: Path | None = None) -> None:
    """Eintrag der Quelle nach gelungener Messung entfernen; ohne Eintrag wird nichts geschrieben. Wirft nie."""
    try:
        datei = datei or messfehler_datei()
        with _messfehler_sperre(datei):
            roh = _messfehler_roh(datei)
            if quelle not in roh:
                return
            del roh[quelle]
            _atomar_schreiben(datei, json.dumps(roh, ensure_ascii=False, indent=2))
    except Exception:  # noqa: BLE001
        pass


def alle_lesen(jetzt: datetime | None = None) -> list[Kontingent]:
    return [claude_lesen(jetzt=jetzt), codex_lesen(jetzt=jetzt)]


@dataclass(frozen=True)
class AnbieterLimit:
    anbieter: str
    titel: str
    fenster: tuple[Fenster, ...]
    details: dict[str, str]
    fehler: str | None = None
    stand: datetime | None = None


def alle_limits_lesen(jetzt: datetime | None = None) -> list[AnbieterLimit]:
    """Liefert aufgeschluesselte Verbrauchs- und Limitdaten fuer alle Plattformen (Gemini, Codex, Claude, OpenRouter)."""
    jetzt = jetzt or datetime.now(timezone.utc)
    ergebnis: list[AnbieterLimit] = []

    # 1. Claude
    cl = claude_lesen(jetzt=jetzt)
    ergebnis.append(AnbieterLimit(
        anbieter="Claude",
        titel="Anthropic Claude Pro",
        fenster=cl.fenster,
        details={
            "Plattform": "Anthropic Claude Pro",
            "5h-Fenster": f"{int(cl.fenster[0].prozent or 0)} % verbraucht" if len(cl.fenster) > 0 else "unbekannt",
            "Wochen-Fenster": f"{int(cl.fenster[1].prozent or 0)} % verbraucht" if len(cl.fenster) > 1 else "unbekannt",
            "Thinker-Modell": "Claude Opus 5.5",
            "Worker-Modell": "Claude Sonnet 5.5",
        },
        fehler=cl.fehler,
        stand=cl.stand,
    ))

    # 2. Codex
    cx = codex_lesen(jetzt=jetzt)
    ergebnis.append(AnbieterLimit(
        anbieter="Codex",
        titel="OpenAI ChatGPT Plus (Codex)",
        fenster=cx.fenster,
        details={
            "Plattform": "OpenAI ChatGPT Plus / Codex",
            "5h-Fenster": f"{int(cx.fenster[0].prozent or 0)} % verbraucht" if len(cx.fenster) > 0 else "unbekannt",
            "Wochen-Fenster": f"{int(cx.fenster[1].prozent or 0)} % verbraucht" if len(cx.fenster) > 1 else "unbekannt",
            "Thinker-Modell": "GPT-6 Sol",
            "Worker-Modell": "GPT-6 Luna",
        },
        fehler=cx.fehler,
        stand=cx.stand,
    ))

    # 3. Gemini / Antigravity
    gm = gemini_lesen(jetzt=jetzt)
    gem_f = gm.fenster_nach_name("Gemini 5h")
    woche_f = gm.fenster_nach_name("Gemini Woche")
    gpt_f = gm.fenster_nach_name("GPT/Claude 5h")
    gpt_woche_f = gm.fenster_nach_name("GPT/Claude Woche")

    def _fenster_detail(f: Fenster | None) -> str:
        if gm.fehler or f is None or f.prozent is None:
            return "unbekannt"
        if f.zurueckgesetzt:
            return "neu, nicht gemessen"
        return f"{round(f.prozent)} % verbraucht"

    # Wochenstatus direkt aus dem aufgelösten Fenster ableiten — einheitlich bei `zurueckgesetzt` und Rundung (R126/R128).
    if gm.fehler:
        woche_info = "unbekannt (Antigravity nicht aktiv)"
    elif woche_f is None or woche_f.prozent is None:
        woche_info = "unbekannt (keine Wochenquote gemeldet)"
    elif woche_f.zurueckgesetzt:
        woche_info = "neu, nicht gemessen"
    elif round(woche_f.prozent) >= 100:
        woche_info = "100 % verbraucht (Im Nutzungslimit)"
    else:
        woche_info = f"{round(woche_f.prozent)} % verbraucht (verfuegbar)"
    gem_details = {
        "Plattform": "Google Antigravity (lokaler Language-Server)",
        "Gemini-Wochenlimit": woche_info,
        "Gemini-Kontingent": _fenster_detail(gem_f),
        "GPT/Claude-Kontingent": _fenster_detail(gpt_f),
        "GPT/Claude-Wochenlimit": _fenster_detail(gpt_woche_f),
    }
    if gm.fehler:
        gem_details["Status"] = gm.fehler
    ergebnis.append(AnbieterLimit(
        anbieter="Gemini",
        titel="Google Antigravity & Gemini",
        # Bei Offline-Fehler nie alte Fenster als aktuelle Verbräuche weiterreichen (R123).
        fenster=() if gm.fehler else gm.fenster,
        details=gem_details,
        fehler=gm.fehler,
        stand=gm.stand,
    ))

    # 4. OpenRouter / DeepSeek Fallback
    ergebnis.append(AnbieterLimit(
        anbieter="OpenRouter",
        titel="OpenRouter API (DeepSeek V4.1)",
        fenster=(),
        details={
            "Plattform": "OpenRouter API (Kaskaden-Fallback)",
            "DeepSeek V4.1 Flash": "Aktiv fuer Lage 2A, 2B und 3",
            "Modell-Rollen": "Reviewer in Lage 2A/2B; Thinker/Reviewer/Worker in Lage 3",
            "Abrechnung": "Pay-per-Token (OpenRouter)",
        },
        fehler=None,
        stand=jetzt,
    ))

    return ergebnis
