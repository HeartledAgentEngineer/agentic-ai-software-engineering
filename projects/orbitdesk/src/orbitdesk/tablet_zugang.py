"""Zugang für ein einzelnes Gerät im privaten Tailscale-Netz, zum Ansehen oder mit `--steuern` zum Bedienen (#481).

`tailscale serve` nimmt die Verbindung an und reicht sie an diesen kleinen Dienst auf `127.0.0.1` weiter, nie an den
Webserver selbst: Der hielte das Gerät sonst für diesen PC. Der Dienst lässt nur die hier genannten Adressen durch.

- Seite, Bilder und Daten kommen vom Webserver. So zeigt das Gerät immer dieselbe Version wie der PC, und die Seite
  lädt sich nach einem Neustart des Webservers selbst neu. Ausgetauscht wird nur der Text der Anmeldung.
- Ohne `--steuern` nur `GET` und nur `ERLAUBT`. Mit `--steuern` kommen `STEUERN_LESEN` und `STEUERN_SENDEN` dazu:
  Orbi, Chats, Steuerung, Reihenfolge, Aufgaben. Die Oberfläche fragt vor Änderungen nach wie am PC („Ja“).
- Nie: Anmeldecode (gäbe den Schlüssel des PCs heraus), Terminal (freie Befehle auf dem PC), Live-Anruf (Mikrofon des
  PCs) und MCP.
- Nur das eingetragene Gerät: `tailscale serve` setzt dessen Adresse in `X-Forwarded-For`.
- Daten nur mit eigenem Geräteschlüssel. Gespeichert ist allein dessen Prüfsumme. Der Schlüssel des Webservers verlässt
  den PC nicht. Ein neuer Schlüssel macht den alten ungültig, `sperren` entfernt ihn sofort.
"""
from __future__ import annotations

import hashlib
import hmac
import http.client
import ipaddress
import json
import re
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Callable
from urllib.parse import parse_qs, urlsplit

from . import entscheidungen, hermes_kosten, leitwarte_ui, orbi_diktat, signale

STANDARD_PORT = 8766
SEITEN = frozenset({"/leitwarte", "/leitwarte.js", "/three.min.js", "/orbitdesk.ico", "/favicon.ico",
                    "/assets/hangar.jpg", "/assets/shuttle.png"})
DATEN = frozenset({"/api/version", "/api/board", "/api/aktivitaet", "/api/commits", "/api/hermes/kosten",
                   "/api/beschreibung"})
ERLAUBT = SEITEN | DATEN
STEUERN_LESEN = frozenset({"/api/steuerung", "/api/verwaltung", "/api/chat/mitlesen", "/api/entscheidungen",
                           "/api/orbi/hinweise", "/api/orbi/brain", "/api/orbi/verlauf", "/api/orbi/anruf"})
STEUERN_SENDEN = frozenset({"/api/steuerung", "/api/chat/senden", "/api/anzeige/chat", "/api/beschreibung", "/api/issue/aktion",
                            "/api/issue/folge", "/api/projekt/folge", "/api/kontingente/messen", "/api/board/neu",
                            "/api/orbi/frage", "/api/orbi/diktat", "/api/orbi/brain", "/api/orbi/starten", "/api/orbi/nachtrag/vorschau",
                            "/api/orbi/nachtrag/freigeben", "/api/orbi/nachtrag/status"})
_ENTSCHEIDUNG = re.compile(r"/api/entscheidungen/[a-f0-9]{32}/(antworten|spaeter)")
# Hier zählt der eigene Schlüssel des Geräts. Der des PCs soll nie auf dem Tablet eingegeben werden.
ANMELDETEXT = "Geräteschlüssel für dieses Tablet (nicht der Schlüssel des PCs):"
MAX_INHALT = 64 * 1024      # der Webserver prüft je Adresse strenger
WARTEN_LESEN_S, WARTEN_SENDEN_S = 25.0, 180.0      # Orbi denkt mitunter länger nach
MAX_FEHLVERSUCHE = 10
SPERRZEIT_S = 60.0
_ZEICHEN = "abcdefghjkmnpqrstuvwxyz23456789"      # ohne leicht verwechselbare Zeichen, zum Abtippen
_TAILSCALE = ipaddress.ip_network("100.64.0.0/10")
_KOPFZEILEN = ("Content-Type", "Content-Security-Policy", "X-Content-Type-Options", "Referrer-Policy",
               "X-Frame-Options", "Cache-Control")


def datei() -> Path:
    return signale.daten_ordner() / "tablet-zugang.json"


def _summe(schluessel: str) -> str:
    return hashlib.sha256(schluessel.encode("utf-8")).hexdigest()


def schluessel_anlegen(pfad: Path | None = None) -> str:
    """Legt einen neuen Geräteschlüssel an; der vorige gilt ab sofort nicht mehr."""
    neu = "-".join("".join(secrets.choice(_ZEICHEN) for _ in range(4)) for _ in range(4))
    entscheidungen.atomar_schreiben(pfad or datei(), json.dumps({"sha256": _summe(neu)}) + "\n")
    return neu


def sperren(pfad: Path | None = None) -> None:
    entscheidungen.atomar_schreiben(pfad or datei(), json.dumps({"sha256": ""}) + "\n")


def schluessel_gueltig(schluessel: str, pfad: Path | None = None) -> bool:
    """Liest bei jeder Anfrage neu, damit eine Sperre sofort wirkt; ohne lesbare Datei ist nichts gültig."""
    try:
        soll = json.loads((pfad or datei()).read_text(encoding="utf-8"))["sha256"]
    except (OSError, ValueError, KeyError, TypeError):
        return False
    return isinstance(soll, str) and len(soll) == 64 and hmac.compare_digest(_summe(schluessel), soll)


def schluessel_vorhanden(pfad: Path | None = None) -> bool:
    try:
        return len(json.loads((pfad or datei()).read_text(encoding="utf-8"))["sha256"]) == 64
    except (OSError, ValueError, KeyError, TypeError):
        return False


def geraet_pruefen(adresse: str) -> str:
    try:
        ip = ipaddress.ip_address(adresse.strip())
    except ValueError as fehler:
        raise ValueError("Das Gerät braucht eine Tailscale-Adresse, etwa 100.x.y.z.") from fehler
    if ip.version != 4 or ip not in _TAILSCALE:
        raise ValueError("Das Gerät braucht eine Tailscale-Adresse, etwa 100.x.y.z.")
    return str(ip)


class TabletZugang(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False      # Windows ließe sonst zwei Dienste auf demselben Port zu (#488)

    def __init__(self, geraet: str, port: int = STANDARD_PORT, *, ziel_port: int | None = None,
                 pfad: Path | None = None, ziel_token_fn: Callable[[], str] | None = None,
                 steuern: bool = False, umfang_fn: Callable[[], str] | None = None,
                 geraet_fn: Callable[[], str] | None = None) -> None:
        from . import mobile_server      # spät: der Webserver lädt über die Steuerung auch dieses Modul
        self.geraet = geraet_pruefen(geraet)
        self.ziel_port = ziel_port or mobile_server.STANDARD_PORT
        self.geraet_fn = geraet_fn or (lambda: self.geraet)
        self.umfang_fn = umfang_fn or (lambda: "bedienen" if steuern else "ansehen")      # je Anfrage neu gelesen (#488)
        self.pfad = pfad
        self.ziel_token_fn = ziel_token_fn or mobile_server.token_laden_oder_erzeugen
        self._fehlversuche: list[float] = []
        self._sperre = threading.Lock()
        super().__init__(("127.0.0.1", port), _Handler)

    @property
    def steuern(self) -> bool:
        return self.umfang_fn() == "bedienen"

    def anmelden(self, schluessel: str) -> int:
        """200 gültig, 401 falsch, 429 nach zu vielen falschen Versuchen. Der richtige Schlüssel geht immer."""
        if schluessel_gueltig(schluessel, self.pfad):
            return 200
        with self._sperre:
            jetzt = time.monotonic()
            self._fehlversuche = [t for t in self._fehlversuche if jetzt - t < SPERRZEIT_S]
            if len(self._fehlversuche) >= MAX_FEHLVERSUCHE:
                return 429
            if schluessel:
                self._fehlversuche.append(jetzt)
            return 401


class _Handler(BaseHTTPRequestHandler):
    server: TabletZugang
    server_version = "OrbitDesk"
    sys_version = ""
    timeout = 30

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002 - Signatur der Basisklasse
        return

    def _antwort(self, status: int, roh: bytes, kopf: dict[str, str]) -> None:
        try:
            self.send_response(status)
            for name, wert in kopf.items():
                self.send_header(name, wert)
            self.send_header("Content-Length", str(len(roh)))
            self.end_headers()
            self.wfile.write(roh)
        except OSError:
            return

    def _fehler(self, status: int, text: str) -> None:
        self._antwort(status, json.dumps({"fehler": text}, ensure_ascii=False).encode("utf-8"),
                      {"Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store"})

    def _geraet_ok(self) -> bool:
        return self.headers.get_all("X-Forwarded-For") == [self.server.geraet_fn()] and self.server.umfang_fn() != "aus"

    def do_GET(self) -> None:  # noqa: N802
        if not self._geraet_ok():
            self._fehler(403, "Dieses Gerät ist nicht freigegeben.")
            return
        teile = urlsplit(self.path)
        if teile.path == "/":
            self._antwort(302, b"", {"Location": "/leitwarte", "Cache-Control": "no-store"})
            return
        steuerbar = self.server.steuern and teile.path in STEUERN_LESEN
        if teile.path not in ERLAUBT and not steuerbar:
            self._fehler(403, "Nur am PC verfügbar.")
            return
        kopf = {"Host": f"127.0.0.1:{self.server.ziel_port}"}
        if teile.path in DATEN or steuerbar:
            if not self._angemeldet():
                return
            kopf["Authorization"] = "Bearer " + self.server.ziel_token_fn()
        frage = teile.query if steuerbar or teile.path in ("/api/commits", "/api/beschreibung") else ""
        if teile.path == "/api/hermes/kosten":        # nur die bekannten Zeiträume, sensible Chats bleiben eine Summe
            werte = parse_qs(teile.query)
            zeitraum, einer = werte.get("zeitraum", [""])[0], werte.get("chat", [""])[0]
            frage = "chat=" + einer if re.fullmatch(r"[0-9a-f]{12}", einer) else "zeitraum=" + (zeitraum if zeitraum in hermes_kosten.ZEITRAEUME else "woche")
        self._weiterreichen(teile.path + (f"?{frage}" if frage else ""), kopf)

    def _angemeldet(self) -> bool:
        auth = self.headers.get("Authorization") or ""
        status = self.server.anmelden(auth[7:].strip() if auth[:7].lower() == "bearer " else "")
        if status != 200:
            self._fehler(status, "Schlüssel ungültig." if status == 401 else "Zu viele Versuche, bitte eine Minute warten.")
        return status == 200

    def do_POST(self) -> None:  # noqa: N802
        self.close_connection = True      # ein nicht gelesener Inhalt darf nicht als nächste Anfrage gelten
        if not self.server.steuern:
            self._nur_ansehen()
            return
        if not self._geraet_ok():
            self._fehler(403, "Dieses Gerät ist nicht freigegeben.")
            return
        pfad = urlsplit(self.path).path
        if pfad not in STEUERN_SENDEN and not _ENTSCHEIDUNG.fullmatch(pfad):
            self._fehler(403, "Nur am PC verfügbar.")
            return
        herkunft = self.headers.get("Origin")      # nur die eigene Seite, keine fremde im selben Browser
        if herkunft is not None and herkunft.lower() != "https://" + (self.headers.get("Host") or "").lower():
            self._fehler(403, "Herkunft nicht erlaubt.")
            return
        if not self._angemeldet():
            return
        laenge = self.headers.get("Content-Length") or ""
        if self.headers.get("Transfer-Encoding") or not (laenge.isascii() and laenge.isdigit()):
            self._fehler(411, "Länge des Inhalts fehlt.")
            return
        if int(laenge) > (orbi_diktat.MAX_BYTES if pfad == "/api/orbi/diktat" else MAX_INHALT):
            self._fehler(413, "Inhalt zu groß.")
            return
        try:
            inhalt = self.rfile.read(int(laenge))
        except OSError:
            return
        if len(inhalt) != int(laenge):      # abgerissene Übertragung nie ausführen
            return
        if not self._geraet_ok() or not self.server.steuern:      # inzwischen gesperrt: nichts mehr ausführen (#488)
            self._fehler(403, "Dieses Gerät ist nicht freigegeben.")
            return
        if not self._angemeldet():
            return
        if pfad == "/api/steuerung" and not _steuerung_erlaubt(inhalt):
            self._fehler(403, "Den Tablet-Zugang schaltest du nur am PC.")
            return
        self._weiterreichen(pfad, {"Host": f"127.0.0.1:{self.server.ziel_port}", "Content-Type": self.headers.get("Content-Type") or "",
                                   "Authorization": "Bearer " + self.server.ziel_token_fn()}, inhalt)

    def _weiterreichen(self, ziel: str, kopf: dict[str, str], inhalt: bytes | None = None) -> None:
        verbindung = http.client.HTTPConnection("127.0.0.1", self.server.ziel_port,
                                                timeout=WARTEN_LESEN_S if inhalt is None else WARTEN_SENDEN_S)
        try:
            verbindung.request("GET" if inhalt is None else "POST", ziel, body=inhalt, headers=kopf)
            antwort = verbindung.getresponse()
            roh = antwort.read()
            weiter = {n: antwort.getheader(n) or "" for n in _KOPFZEILEN if antwort.getheader(n)}
            # Ein 401 von hier hieße für die Seite „Geräteschlüssel falsch“; gemeint wäre aber der des Webservers.
            status = 502 if antwort.status == 401 else antwort.status
            if ziel == "/leitwarte":
                roh = roh.replace(leitwarte_ui.ANMELDETEXT.encode("utf-8"), ANMELDETEXT.encode("utf-8"))
        except (OSError, http.client.HTTPException, ValueError):
            self._fehler(502, "OrbitDesk antwortet gerade nicht.")
            return
        finally:
            verbindung.close()
        self._antwort(status, roh, weiter)

    def _nur_ansehen(self) -> None:
        self.close_connection = True
        self._fehler(403, "Auf diesem Gerät nur zum Ansehen.")

    do_PUT = do_PATCH = do_DELETE = _nur_ansehen


def _steuerung_erlaubt(inhalt: bytes) -> bool:
    """Das Tablet darf den eigenen Zugang nicht ändern und keinen Schlüssel anlegen (#488). Unlesbares geht nicht weiter."""
    try:
        art = json.loads(inhalt)["art"]
    except (ValueError, KeyError, TypeError):
        return False
    return isinstance(art, str) and not art.startswith("tablet")


def cli(aktion: str, geraet: str | None, port: int, steuern: bool = False) -> int:
    if aktion == "schluessel":
        print(f"Neuer Geräteschlüssel (der alte gilt nicht mehr): {schluessel_anlegen()}")
        return 0
    if aktion == "sperren":
        sperren()
        print("Tablet-Zugang gesperrt.")
        return 0
    if aktion == "einrichten":
        from . import tablet_dienst
        try:
            neu = tablet_dienst.setzen(geraet=geraet, umfang="bedienen" if steuern else "ansehen")
        except (OSError, ValueError) as fehler:
            print(f"Nicht gespeichert: {fehler}")
            return 1
        print(f"Tablet-Zugang startet mit OrbitDesk, {tablet_dienst.UMFANG[neu['umfang']]}.")
        return 0
    try:
        server = TabletZugang(geraet or "", port, steuern=steuern)
    except (OSError, ValueError) as fehler:
        print(f"Tablet-Zugang nicht gestartet: {fehler}")
        return 1
    print(f"Tablet-Zugang für {server.geraet} auf 127.0.0.1:{server.server_address[1]}, "
          f"{'mit Bedienung' if steuern else 'nur zum Ansehen'}.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0
