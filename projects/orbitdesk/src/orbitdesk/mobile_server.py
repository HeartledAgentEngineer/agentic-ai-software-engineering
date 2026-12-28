"""Geschützter lokaler HTTP-API-Server für OrbitDesk Mobile & Touch-Wisch-UI (Meilenstein M4a).

Sicherheits- und Datenschutzgrenzen (fail-closed, Plan M4 Fassung 3):
- Bindung standardmäßig `127.0.0.1`; `0.0.0.0`, `::`, unnormalisierte Unspecified-Formen und
  öffentliche IP-Adressen werden grundsätzlich abgelehnt. Erlaubt sind ausschließlich Loopback
  (`127.0.0.1`, `::1`, `localhost`) oder eine explizite private/VPN-Einzel-IP (RFC 1918,
  Tailscale `100.64.0.0/10`, IPv6 ULA).
- Kein Dateisystem-Serving: ausschließlich fest verdrahtete Routen (`/`, `/app.js`, `/leitwarte`, `/leitwarte.js`, `/api/status`,
  `/api/board`, `/api/mcp` (POST, MCP-Allowlist), `/api/orbi/frage` (POST), `/api/anmelden` (POST, Einmal-Code, nur Loopback), `/api/orbi/verlauf`, `/api/orbi/hinweise`, `/api/entscheidungen`, `/api/entscheidungen/<id>/antworten`, `/api/entscheidungen/<id>/spaeter`).
- Alle `/api/*`-Endpunkte verlangen `Authorization: Bearer <token>` mit konstantzeitigem Vergleich
  (`hmac.compare_digest`), `Host`-Header-Allowlist (DNS-Rebinding-Schutz) und auf `POST` zusätzlich
  `Origin`/`Referer`-Prüfung, `Content-Type: application/json` sowie hartes 8-KB-Body-Limit (`413`).
- Sensible Themen werden auf `/api/entscheidungen` strikt ausgeschlossen (`inkl_sensibel=False`)
  und auf `/api/status` ausschließlich als aggregierte Zahl gemeldet.
- CSP ohne `'unsafe-inline'` für Skripte (`script-src 'self'`).
"""
from __future__ import annotations

import hmac
import ipaddress
import json
import os
import re
import secrets
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable
from urllib.parse import parse_qs, urlparse

from . import anzeige, beschreibung, chat_inspektor, chat_mitlesen, entscheidungen, hermes_kosten, issue_aktionen, kaskade, klartext, leitwarte_aktivitaet, leitwarte_anruf, leitwarte_daten, leitwarte_orbi, leitwarte_start, leitwarte_steuerung, leitwarte_ui, leitwarte_verwaltung, mcp_server, orbi_brain, orbi_proaktiv, mobile_ui, orbi_sortierer, programmsymbol, signale, terminal_backend, uebersicht_modell as um, zustand

STANDARD_HOST = "127.0.0.1"
STANDARD_PORT = 8765
MAX_BODY_BYTES = 8192
STEUERUNG_BODY_BYTES = 65536      # #402: Projektziele sind länger als eine Schaltanfrage

_KARTE_ID_RE = re.compile(r"^[a-f0-9]{32}$")
_ANTWORT_PFAD_RE = re.compile(r"^/api/entscheidungen/([^/]+)/antworten$")
_TERMINAL_RE = re.compile(r"^/api/terminal/([0-9a-f]{12})(?:/(input|stop))?$")
_SPAETER_PFAD_RE = re.compile(r"^/api/entscheidungen/([^/]+)/spaeter$")
_ERLAUBTE_IPV4_NETZE = (
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("100.64.0.0/10"),  # RFC 6598 / Tailscale VPN
)
_ERLAUBTE_IPV6_NETZE = (
    ipaddress.ip_network("::1/128"),
    ipaddress.ip_network("fc00::/7"),  # IPv6 Unique Local (ULA)
)

_CSP_HEADER = (
    "default-src 'self'; "
    "img-src 'self'; "
    "style-src 'unsafe-inline'; "
    "script-src 'self'; "
    "connect-src 'self'; "
    "frame-ancestors 'none'"
)

_MAX_ASSET_BYTES = 5 * 1024 * 1024
_SERVER_START_ID = secrets.token_hex(6)
_ERLAUBTE_ASSETS: dict[str, tuple[str, str]] = {
    "/assets/hangar.jpg": ("hangar.jpg", "image/jpeg"),
    "/assets/shuttle.png": ("shuttle.png", "image/png"),
}


class MobileServerFehler(Exception):
    """Konfigurations-, Host- oder Token-Fehler des lokalen OrbitDesk-Webservers."""


def codex_fortsetzen(board: dict, ziel: dict) -> str:
    """Nur den registrierten Chat eines eindeutig aktiven Codex-Flugs öffnen."""
    from . import leitwarte_bindung
    fehler = terminal_backend.TerminalFehler("Kein eindeutig aktiver Codex-Chat. Bitte Stand aktualisieren.")
    if not isinstance(ziel, dict) or not isinstance(ziel.get("thema"), str):
        raise fehler
    thema = ziel["thema"]
    platz = leitwarte_bindung.belegungen(board).get(thema)
    if (not platz or platz.get("nur_anzeige") or platz["status"] != "aktiv" or platz["harness"].lower() != "codex"
            or any(not platz[k] or platz[k] != ziel.get(k) for k in ("branch", "worktree"))
            or chat_inspektor.ist_sensibles_thema(thema)):
        raise fehler
    chat = chat_inspektor.gebundene_sitzung(thema, harness="codex")
    if not chat or chat[0] != "codex" or not re.fullmatch(
            r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}", chat[1], re.I):
        raise fehler
    return chat[1]


def _terminal_start(body, stand):
    programm = str(body.get("programm", ""))
    resume = str(body.get("resume") or "") or None
    cwd = None
    if "arbeit" in body:
        if programm != "codex" or resume:
            raise terminal_backend.TerminalFehler("Ungültiges Ziel für die Fortsetzung.")
        try:
            board = stand()
        except Exception as exc:
            raise terminal_backend.TerminalFehler("Arbeitsstand nicht prüfbar.") from exc
        ziel = body["arbeit"]
        resume = codex_fortsetzen(board, ziel)
        try:
            baeume = leitwarte_daten.worktrees_lesen(leitwarte_daten.repo_wurzel(), lokal=True)
        except Exception as exc:
            raise terminal_backend.TerminalFehler("Arbeitskopie nicht prüfbar.") from exc
        treffer = [w["pfad"] for w in baeume if w["name"] == ziel["worktree"]
                   and w["branch"] == ziel["branch"] and not w.get("gesperrt")]
        if len(treffer) != 1 or not Path(treffer[0]).is_dir():
            raise terminal_backend.TerminalFehler("Arbeitskopie nicht verfügbar.")
        cwd = treffer[0]
    elif programm == "codex" and resume:
        raise terminal_backend.TerminalFehler("Codex bitte über den aktiven Flug fortsetzen.")
    return terminal_backend.starte(programm, umgebung=dict(os.environ), resume=resume, cwd=cwd)


def token_datei() -> Path:
    return signale.daten_ordner() / "mobile-token.json"


def three_js_bytes() -> bytes | None:
    """Liest die lokale Three.js-Datei (MIT) aus dem Paket; None, wenn sie fehlt (#154)."""
    try:
        return (Path(__file__).parent / "vendor" / "three.min.js").read_bytes()
    except OSError:
        return None


def host_pruefen(host: str) -> str:
    """Normalisiert und prüft die Bind-Adresse; erlaubt nur Loopback oder private/VPN-Einzel-IP."""
    if not isinstance(host, str) or not host.strip():
        raise MobileServerFehler("Host darf nicht leer sein.")
    roh = host.strip()
    if roh.lower() == "localhost":
        return "127.0.0.1"
    if roh.startswith("[") and roh.endswith("]"):
        roh = roh[1:-1]
    try:
        ip = ipaddress.ip_address(roh)
    except ValueError as fehler:
        raise MobileServerFehler(
            "Nur Loopback (127.0.0.1 / ::1 / localhost) oder eine explizite private/VPN-IP ist erlaubt."
        ) from fehler
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped is not None:
            raise MobileServerFehler("IPv4-gemappte IPv6-Adressen sind gesperrt.")
        if any(ip in netz for netz in _ERLAUBTE_IPV6_NETZE):
            return str(ip)
        raise MobileServerFehler("Nur Loopback (::1) oder private ULA-Adressen (fc00::/7) sind erlaubt.")
    if any(ip in netz for netz in _ERLAUBTE_IPV4_NETZE):
        return str(ip)
    raise MobileServerFehler("Nur Loopback (127.0.0.1) oder explizite private/VPN-IPs sind erlaubt.")


def token_laden_oder_erzeugen(pfad: Path | None = None) -> str:
    """Liest das 256-Bit-Zugriffs-Token oder legt es atomar mit 0o600 an."""
    ziel = pfad if pfad is not None else token_datei()
    with zustand.sperre():
        if ziel.exists():
            try:
                daten = json.loads(ziel.read_text(encoding="utf-8"))
                tok = daten.get("token") if isinstance(daten, dict) else None
                if isinstance(tok, str) and len(tok) >= 32:
                    return tok
            except (OSError, json.JSONDecodeError):
                pass
        neu = secrets.token_urlsafe(32)
        entscheidungen.atomar_schreiben(ziel, json.dumps({"token": neu}, ensure_ascii=False, indent=2) + "\n")
        try:
            os.chmod(ziel, 0o600)
        except OSError:
            pass
        return neu


def status_zusammenfassung(*, entscheidungen_pfad: Path | None = None) -> dict[str, Any]:
    """Liefert eine kompakte, datenschutzsichere Statusübersicht ohne sensible Inhalte oder Chat-IDs."""
    try:
        snap = um.aufnehmen()
        kontingente = [
            {
                "name": k.name,
                "fenster": [
                    {
                        "name": f.fenster,
                        "prozent": f.prozent,
                        "bekannt": f.bekannt,
                        "reset": f.reset,
                    }
                    for f in k.balken
                ],
                "fehler": k.fehler or "",
            }
            for k in snap.abos
        ]
        themen = [
            {
                "thema": z.thema,
                "master": z.master,
                "besitz": z.besitz,
                "aktivitaet": z.aktivitaet,
                "status": z.aktivitaet,
                "auto": z.auto,
            }
            for z in snap.themen
            if not chat_inspektor.ist_sensibles_thema(z.thema)
        ]
        datenschutz_anzahl = len(snap.themen) - len(themen)
        lage = snap.lage or "unbekannt"
        automatik = snap.automatik
    except Exception:  # noqa: BLE001 - robuste Fallback-Struktur
        kontingente = []
        themen = []
        datenschutz_anzahl = 0
        lage = "unbekannt"
        automatik = None
    try:
        offene = entscheidungen.offene_lesen(inkl_sensibel=False, pfad=entscheidungen_pfad)
    except Exception:  # noqa: BLE001 - robuste Fallback-Struktur
        offene = []
    return {
        "lage": lage,
        "automatik": automatik,
        "kontingente": kontingente,
        "themen": themen,
        "datenschutz_hinweise_anzahl": datenschutz_anzahl,
        "offene_entscheidungen": len(offene),
    }


def _standard_html() -> str:
    return (
        "<!doctype html><html lang='de'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width,initial-scale=1'>"
        "<title>OrbitDesk Mobile</title></head>"
        "<body style='background:#1f1e1d;color:#ececec;font-family:system-ui,sans-serif;padding:24px'>"
        "<h1>OrbitDesk Mobile API aktiv</h1>"
        "<p>Authentifizierte API-Endpunkte: <code>/api/status</code> und <code>/api/entscheidungen</code>.</p>"
        "<script src='/app.js'></script></body></html>"
    )


def _standard_js() -> str:
    return "// OrbitDesk Mobile Client (wird in M4b durch die Touch-Wisch-Oberflaeche erweitert)\n"


def _erlaubte_hosts_bauen(host: str, port: int) -> set[str]:
    basis = {host.lower()}
    if host in ("127.0.0.1", "::1"):
        basis.update({"127.0.0.1", "localhost", "[::1]"})
    elif ":" in host:
        basis.add(f"[{host.lower()}]")
    alle = set(basis)
    for h in list(basis):
        alle.add(f"{h}:{port}")
    return alle


class OrbitDeskWebServer(ThreadingHTTPServer):
    """Geschützter lokaler ThreadingHTTPServer für OrbitDesk Mobile."""

    daemon_threads = True
    allow_reuse_address = True

    def __init__(
        self,
        host: str,
        port: int,
        *,
        token: str,
        entscheidungen_pfad: Path | None = None,
        status_fn: Callable[[], dict[str, Any]] | None = None,
        html_fn: Callable[[], str] | None = None,
        js_fn: Callable[[], str] | None = None,
        zustellen_async: bool = True,
        board_fn: Callable[[], dict[str, Any]] | None = None,
        orbi_frage_fn: Callable[[str], dict[str, Any]] | None = None,
        orbi_verlauf_fn: Callable[[], dict[str, Any]] | None = None,
        hinweise_fn: Callable[[], dict[str, Any]] | None = None,
        anruf: leitwarte_anruf.Anruf | None = None,
        starten_fn: Callable[..., dict[str, Any]] | None = None,
        steuerung_stand_fn: Callable[[], dict[str, Any]] | None = None,
        steuerung_fn: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
    ) -> None:
        sauber_host = host_pruefen(host)
        if isinstance(port, bool) or not isinstance(port, int) or not (0 <= port <= 65535):
            raise MobileServerFehler("Port muss zwischen 0 und 65535 liegen.")
        if not isinstance(token, str) or len(token) < 32:
            raise MobileServerFehler("Token muss mindestens 32 Zeichen lang sein.")
        self.gebundener_host = sauber_host
        self.token = token
        self.entscheidungen_pfad = entscheidungen_pfad
        self.status_fn = status_fn or (lambda: status_zusammenfassung(entscheidungen_pfad=entscheidungen_pfad))
        # #96: das echte Board wird vorgehalten (sofortige Antwort, Erneuerung im Hintergrund)
        self.board_vorhalter = None if board_fn else leitwarte_daten.Vorhalter(lambda: leitwarte_daten.board_daten(
            leitwarte_daten.repo_wurzel(), themen_fn=lambda: self.status_fn().get("themen", []),
            kontingent_fn=leitwarte_daten.kontingente_lesen, abos_fn=leitwarte_daten.abos_lesen,
            kosten_fn=lambda: dict(leitwarte_daten.kosten_lesen(), hermes=hermes_kosten.standard().summen(), kurs=hermes_kosten.standard().kurs()),
            aktivitaet_fn=leitwarte_aktivitaet.aktivitaeten, gelandet=True))
        from . import chat_erkennung
        from .leitwarte_live import Signale
        self.erkannt_vorhalter = leitwarte_daten.Vorhalter(chat_erkennung.standard, max_alter_s=10.0)
        self.board_fn = board_fn or self.board_vorhalter.holen
        self.signale = None if board_fn else Signale(
            self.board_fn, baeume=lambda: leitwarte_daten._filtern(
                leitwarte_daten.worktrees_lesen(leitwarte_daten.repo_wurzel()))[0],
            erkannt=lambda: self.erkannt_vorhalter.ohne_warten().get("liste", []),
            technik=lambda: self.erkannt_vorhalter.ohne_warten().get("technik", []),
            kandidaten=lambda: self.erkannt_vorhalter.ohne_warten().get("kandidaten", []))
        self.orbi_frage_fn = orbi_frage_fn or (lambda text, *vorschlag: leitwarte_orbi.frage(text, *vorschlag, board_fn=self.orbi_stand))
        if orbi_frage_fn is None:
            # #201: Orbi bekommt den belegten Zustand aus dem vorgehaltenen Board.
            from . import orbi_fakten, orbi_sitzung as _orbi_sitzung
            _orbi_sitzung.fakten_setzen(lambda: orbi_fakten.fakten_text(self.board_fn()))
        self.orbi_verlauf_fn = orbi_verlauf_fn or leitwarte_orbi.verlauf
        gesammelt = hinweise_vorhalten(lambda: orbi_proaktiv.hinweise())
        self.hinweise_fn = hinweise_fn or (lambda: {"hinweise": [], "fehler": {}}      # #402: „Hinweise: aus“ gilt sofort
                                           if anzeige.proaktiv_modus_lesen() == "stumm" else gesammelt())
        self.anruf = anruf or leitwarte_anruf.Anruf(board_fn=self.orbi_stand)   # #101: Live-Anruf mit Orbi (Mikrofon nur am PC)
        self.starten_fn = starten_fn or leitwarte_orbi.starten   # #103: Auftrag aus der Karte (wartet auf „ja“)
        # #111: Schalter (Automatik, Schwelle, Master je Thema …) – dieselben Aktionen wie Tk/Tray, zweistufig
        # Aufnahme aller Quellen dauert Sekunden: vorhalten wie das Board, nach jeder Aktion im Hintergrund erneuern
        self.steuerung_vorhalter = None if steuerung_stand_fn else leitwarte_daten.Vorhalter(leitwarte_steuerung.stand)
        self.steuerung_stand_fn = steuerung_stand_fn or self.steuerung_vorhalter.holen
        self.steuerung_fn = steuerung_fn or leitwarte_steuerung.ausfuehren
        from .frischmessung import Frischmessung
        self.frischmessung = Frischmessung()   # #373: Knopf „Aktualisieren“ an den Kontingentkarten
        self.html_fn = html_fn or mobile_ui.render_html
        self.js_fn = js_fn or mobile_ui.render_js
        from .orbi_nachtrag import Nachtraege
        self.nachtraege = Nachtraege()
        self.zustellen_async = zustellen_async
        super().__init__((sauber_host, port), _OrbitDeskHandler)
        effektiver_port = int(self.server_address[1])
        self.erlaubte_hosts = _erlaubte_hosts_bauen(sauber_host, effektiver_port)


    def orbi_stand(self, *, timeout_s: float = 8.0) -> dict:
        """Statusfragen dürfen auf den Boardabruf warten, Karten bleiben sofort verfügbar."""
        from .orbi_status import MAX_ALTER_S
        board = self.leitwartenstand()
        alter = board.get("stand_alter_s") or 0
        if alter <= MAX_ALTER_S or self.board_vorhalter is None:
            return board
        status = self.board_vorhalter.aktualisierung(timeout_s, max_alter_s=MAX_ALTER_S)
        if status == "frisch":
            return self.leitwartenstand()
        return dict(board, aktualisierung=status)

    def neu_lesen(self) -> bool:
        """Knopf „Aktualisieren“ (#434): GitHub, Arbeitsordner, Branches und Chats neu lesen. Ändert nichts."""
        if self.board_vorhalter is None:
            return True
        self.erkannt_vorhalter.neu()
        return self.board_vorhalter.neu(lambda: leitwarte_daten.github_verwerfen(leitwarte_daten.repo_wurzel()))

    def leitwartenstand(self) -> dict:
        """Ein Lesepfad für Issue-Karten, Chat und Live-Anruf."""
        from . import claude_wecken, codex_ziel, folgestart, issue_reihenfolge, landung, orbi_anstoss, projekt_folge, weiter_wenn_frei, zusammenhang
        board = self.signale.board() if getattr(self, "signale", None) else self.board_fn()
        if (board.get("stand_alter_s") or 0) > 60 and board.get("belegungen"):
            from .leitwarte_bindung import belegungen
            board = dict(board, belegungen=belegungen(board))
        try:
            if auftraege := folgestart.status():
                board = dict(board, folgestarts=klartext.ergaenzen(folgestart.anreichern(auftraege, board)))
            if wartende := claude_wecken.wartende():
                board = dict(board, chat_wartet=klartext.ergaenzen(wartende))
            if anstoesse := orbi_anstoss.status():
                board = dict(board, anstoesse=anstoesse)
            if ziele := codex_ziel.status():
                board = dict(board, codexziele=ziele)
            if landungen := landung.status():
                board = dict(board, landungen=klartext.ergaenzen(landungen))
            if warten := weiter_wenn_frei.status():
                board = dict(board, weiterfrei=klartext.ergaenzen(warten))
            if uebergaben := zusammenhang.stufen(board):
                board = dict(board, uebergaben=klartext.ergaenzen(uebergaben))
            folge = issue_reihenfolge.lesen(board)
            if folge:
                board = dict(board, reihenfolge=folge)
            board = dict(board, projektfolge=projekt_folge.lesen(board))
        except (OSError, issue_reihenfolge.sqlite3.Error):
            board = dict(board, fehler=[*(board.get("fehler") or []), "Reihenfolge nicht verfügbar"])
        if "issues" in board:
            from .leitwarte_bindung import issue_stand
            from .leitwarte_technik import karten_sperren
            board = dict(board, issue_stand=karten_sperren(issue_stand(board), board.get("technik") or {}))
        return board


HINWEISE_ALTER_S = 45.0


def hinweise_vorhalten(fn: Callable[[], dict[str, Any]]) -> Callable[[], dict[str, Any]]:
    """Hinweise wie das Board vorhalten: nie zwei Laeufe zugleich, auch nicht bei vielen offenen Fenstern (#357)."""
    return leitwarte_daten.Vorhalter(fn, max_alter_s=HINWEISE_ALTER_S).holen


class _OrbitDeskHandler(BaseHTTPRequestHandler):
    server: OrbitDeskWebServer
    timeout = 10

    def version_string(self) -> str:
        return "OrbitDesk"

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002 - BaseHTTPRequestHandler-Signatur
        # Niemals Token oder Roh-Header ins Log schreiben
        return

    def _sicherheits_header(self) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", _CSP_HEADER)

    def _inhalt_verwerfen(self) -> None:
        """Ungelesenen POST-Inhalt lesen und verwerfen, bevor geantwortet wird.

        Antwortet der Server (z. B. 401/403), ohne den angekündigten Inhalt gelesen zu haben, setzt Windows beim
        Schließen die Verbindung zurück; der Aufrufer sieht dann einen Abbruch statt der Antwort (#111).
        """
        if self.command != "POST" or getattr(self, "_inhalt_gelesen", False):
            return
        self._inhalt_gelesen = True
        try:
            clen = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return
        if 0 < clen <= MAX_BODY_BYTES:
            try:
                self.rfile.read(clen)
            except OSError:
                return

    def _sende_json(self, status: int, daten: dict[str, Any]) -> None:
        roh = json.dumps(daten, ensure_ascii=False).encode("utf-8")
        self._inhalt_verwerfen()
        try:
            self.send_response(status)
            self._sicherheits_header()
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(roh)))
            self.end_headers()
            self.wfile.write(roh)
        except (BrokenPipeError, ConnectionResetError, OSError):
            return

    def _sende_bytes(self, status: int, roh: bytes, content_type: str, *, cache: str = "no-store") -> None:
        try:
            self.send_response(status)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Cache-Control", cache)
            self.send_header("Content-Security-Policy", _CSP_HEADER)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(roh)))
            self.end_headers()
            self.wfile.write(roh)
        except (BrokenPipeError, ConnectionResetError, OSError):
            return

    def _sende_text(self, status: int, text: str, content_type: str) -> None:
        roh = text.encode("utf-8")
        try:
            self.send_response(status)
            self._sicherheits_header()
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(roh)))
            self.end_headers()
            self.wfile.write(roh)
        except (BrokenPipeError, ConnectionResetError, OSError):
            return

    def _host_erlaubt(self) -> bool:
        host_hdr = (self.headers.get("Host") or "").strip().lower()
        return host_hdr in self.server.erlaubte_hosts

    def _bearer_ok(self) -> bool:
        auth = self.headers.get("Authorization") or ""
        if len(auth) < 8 or auth[:7].lower() != "bearer ":
            return False
        geliefert = auth[7:]
        return hmac.compare_digest(geliefert, self.server.token)

    def _anmelden(self) -> None:
        if str(self.client_address[0]) not in ("127.0.0.1", "::1") or not self._origin_ok():
            self._sende_json(HTTPStatus.FORBIDDEN, {"fehler": "Anmeldung nur am PC selbst."})
            return
        body, err_code, err_msg = self._json_body_lesen()
        if err_code is not None or body is None:
            self._sende_json(err_code or HTTPStatus.BAD_REQUEST, {"fehler": err_msg})
            return
        if not leitwarte_start.code_einloesen(body.get("code")):
            self._sende_json(HTTPStatus.UNAUTHORIZED, {"fehler": "Code ungültig oder abgelaufen."})
            return
        self._sende_json(HTTPStatus.OK, {"token": self.server.token})

    def _vom_pc(self) -> bool:
        return str(self.client_address[0]) in ("127.0.0.1", "::1")

    def _origin_ok(self) -> bool:
        host_hdr = (self.headers.get("Host") or "").strip().lower()
        for hdr_name in ("Origin", "Referer"):
            wert = (self.headers.get(hdr_name) or "").strip()
            if not wert:
                continue
            try:
                parsed = urlparse(wert)
            except ValueError:
                return False
            if parsed.scheme not in ("http", "https"):
                return False
            if (parsed.netloc or "").lower() != host_hdr:
                return False
        return True

    def _json_body_lesen(self, grenze: int = MAX_BODY_BYTES) -> tuple[dict[str, Any] | None, int | None, str]:
        ctype = (self.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
        if ctype != "application/json":
            return None, HTTPStatus.UNSUPPORTED_MEDIA_TYPE, "Content-Type muss application/json sein."
        clen_raw = self.headers.get("Content-Length")
        if clen_raw is None:
            return None, HTTPStatus.LENGTH_REQUIRED, "Content-Length fehlt."
        try:
            clen = int(clen_raw)
        except ValueError:
            return None, HTTPStatus.BAD_REQUEST, "Ungültiger Content-Length-Header."
        if clen < 0 or clen > grenze:
            return None, HTTPStatus.REQUEST_ENTITY_TOO_LARGE, f"Body überschreitet {grenze} Bytes."
        self._inhalt_gelesen = True
        daten = self.rfile.read(clen) if clen > 0 else b"{}"
        if len(daten) > grenze:
            return None, HTTPStatus.REQUEST_ENTITY_TOO_LARGE, f"Body überschreitet {grenze} Bytes."
        try:
            obj = json.loads(daten.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return None, HTTPStatus.BAD_REQUEST, "Ungültiges JSON."
        if not isinstance(obj, dict):
            return None, HTTPStatus.BAD_REQUEST, "JSON-Body muss ein Objekt sein."
        return obj, None, ""

    def _antwort_zustellen_bg(self, karte: entscheidungen.Entscheidungskarte) -> None:
        def _lauf() -> None:
            try:
                entscheidungen.antwort_zustellen(karte)
            except Exception:  # noqa: BLE001 - Best-Effort im Hintergrund
                pass

        if self.server.zustellen_async:
            threading.Thread(target=_lauf, daemon=True, name="orbitdesk-mobile-zustellung").start()
        else:
            _lauf()

    def do_GET(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler
        if not self._host_erlaubt():
            self._sende_json(HTTPStatus.FORBIDDEN, {"fehler": "Host nicht erlaubt."})
            return
        pfad = urlparse(self.path).path
        if pfad == "/":
            self._sende_text(HTTPStatus.OK, self.server.html_fn(), "text/html; charset=utf-8")
            return
        if pfad == "/leitwarte":
            self._sende_text(HTTPStatus.OK, leitwarte_ui.render_html(), "text/html; charset=utf-8")
            return
        if pfad == "/leitwarte.js":
            self._sende_text(HTTPStatus.OK, leitwarte_ui.render_js(), "application/javascript; charset=utf-8")
            return
        if pfad == "/three.min.js":
            # Three.js lokal aus dem Paket (MIT); kein CDN, CSP bleibt script-src 'self' (#154).
            roh = three_js_bytes()
            if roh is None:
                self._sende_json(HTTPStatus.NOT_FOUND, {"fehler": "Three.js nicht vorhanden."})
                return
            self._sende_bytes(HTTPStatus.OK, roh, "application/javascript; charset=utf-8",
                              cache="private, max-age=86400")
            return
        if pfad in ("/orbitdesk.ico", "/favicon.ico"):
            roh = programmsymbol.ico_bytes()
            if roh is None:
                self._sende_json(HTTPStatus.NOT_FOUND, {"fehler": "Symbol nicht vorhanden."})
                return
            self._sende_bytes(HTTPStatus.OK, roh, "image/x-icon", cache="private, max-age=86400")
            return
        if pfad in _ERLAUBTE_ASSETS:
            datei_name, mime = _ERLAUBTE_ASSETS[pfad]
            try:
                assets_ordner = (signale.daten_ordner() / "assets").resolve()
                datei_pfad = (assets_ordner / datei_name).resolve()
                if datei_pfad.parent != assets_ordner or not datei_pfad.is_file():
                    self._sende_json(HTTPStatus.NOT_FOUND, {"fehler": "Asset nicht vorhanden."})
                    return
                if datei_pfad.stat().st_size > _MAX_ASSET_BYTES:
                    self._sende_json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"fehler": "Asset zu groß."})
                    return
                roh = datei_pfad.read_bytes()
            except OSError:
                self._sende_json(HTTPStatus.NOT_FOUND, {"fehler": "Asset nicht lesbar."})
                return
            self._sende_bytes(HTTPStatus.OK, roh, mime, cache="private, max-age=3600")
            return
        if pfad == "/app.js":
            self._sende_text(HTTPStatus.OK, self.server.js_fn(), "application/javascript; charset=utf-8")
            return
        if pfad == "/api/version":
            if not self._bearer_ok():
                self._sende_json(HTTPStatus.UNAUTHORIZED, {"fehler": "Nicht autorisiert."})
                return
            from . import __version__
            self._sende_json(HTTPStatus.OK, {"version": __version__, "start_id": _SERVER_START_ID})
            return
        m_terminal = _TERMINAL_RE.match(pfad)
        if m_terminal:
            if not self._bearer_ok():
                self._sende_json(HTTPStatus.UNAUTHORIZED, {"fehler": "Nicht autorisiert."})
                return
            try:
                seit = int(parse_qs(urlparse(self.path).query).get("seit", ["0"])[0])
            except ValueError:
                seit = 0
            try:
                self._sende_json(HTTPStatus.OK, terminal_backend.lies(m_terminal.group(1), seit))
            except terminal_backend.TerminalFehler as fehler:
                self._sende_json(HTTPStatus.NOT_FOUND, {"fehler": str(fehler)})
            return
        if pfad == "/api/status":
            if not self._bearer_ok():
                self._sende_json(HTTPStatus.UNAUTHORIZED, {"fehler": "Nicht autorisiert."})
                return
            try:
                self._sende_json(HTTPStatus.OK, self.server.status_fn())
            except Exception:  # noqa: BLE001 - saubere 500-Antwort statt Verbindungsabbruch
                self._sende_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"fehler": "Status konnte nicht geladen werden."})
            return
        if pfad == "/api/aktivitaet":
            if not self._bearer_ok():
                self._sende_json(HTTPStatus.UNAUTHORIZED, {"fehler": "Nicht autorisiert."})
                return
            try:
                daten = self.server.signale.kurz() if self.server.signale else None
                if daten is None:
                    self._sende_json(HTTPStatus.SERVICE_UNAVAILABLE, {"fehler": "Board noch nicht geladen."})
                else:
                    self._sende_json(HTTPStatus.OK, daten)
            except Exception:
                self._sende_json(HTTPStatus.SERVICE_UNAVAILABLE, {"fehler": "Aktivität nicht verfügbar."})
            return
        if pfad == "/api/board":
            if not self._bearer_ok():
                self._sende_json(HTTPStatus.UNAUTHORIZED, {"fehler": "Nicht autorisiert."})
                return
            try:
                board = self.server.leitwartenstand()
                self._sende_json(HTTPStatus.OK, board)
            except Exception:  # noqa: BLE001 - saubere 500-Antwort statt Verbindungsabbruch
                self._sende_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"fehler": "Board konnte nicht geladen werden."})
            return
        if pfad == "/api/steuerung":   # #111: Schaltzustand (nur lesen)
            if not self._bearer_ok():
                self._sende_json(HTTPStatus.UNAUTHORIZED, {"fehler": "Nicht autorisiert."})
                return
            try:
                self._sende_json(HTTPStatus.OK, self.server.steuerung_stand_fn())
            except Exception:  # noqa: BLE001 - saubere 500-Antwort statt Verbindungsabbruch
                self._sende_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"fehler": "Steuerung konnte nicht gelesen werden."})
            return
        if pfad == "/api/verwaltung":   # #402: Chattitel und Zieltexte, deshalb nur am PC selbst
            if not self._bearer_ok():
                self._sende_json(HTTPStatus.UNAUTHORIZED, {"fehler": "Nicht autorisiert."})
                return
            if not self._vom_pc():
                self._sende_json(HTTPStatus.FORBIDDEN, {"fehler": "Nur am PC selbst."})
                return
            frage = {k: v[0][:100] for k, v in parse_qs(urlparse(self.path).query).items()}
            try:
                self._sende_json(HTTPStatus.OK, leitwarte_verwaltung.daten(frage.get("teil", ""), frage.get("thema", "")))
            except um.AktionAbgelehnt as fehler:
                self._sende_json(HTTPStatus.BAD_REQUEST, {"fehler": str(fehler)})
            except Exception:  # noqa: BLE001 - saubere Antwort statt Verbindungsabbruch, ohne Inhalt
                self._sende_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"fehler": "Seite konnte nicht geladen werden."})
            return
        if pfad == "/api/chat/mitlesen":   # #360: laufenden Chat eines Projekts nur lesen
            if not self._bearer_ok():
                self._sende_json(HTTPStatus.UNAUTHORIZED, {"fehler": "Nicht autorisiert."})
                return
            frage = {k: v[0][:200] for k, v in parse_qs(urlparse(self.path).query).items()}
            try:
                self._sende_json(HTTPStatus.OK, chat_mitlesen.stand(
                    frage.get("thema", ""), frage.get("harness", ""), marke=frage.get("marke", "")))
            except Exception:  # noqa: BLE001 - saubere Antwort statt Verbindungsabbruch, ohne Inhalt
                self._sende_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"fehler": "Chat konnte nicht gelesen werden."})
            return
        if pfad == "/api/beschreibung":   # #437: Text eines Issues oder Pull Requests, nur gelesen
            if not self._bearer_ok():
                self._sende_json(HTTPStatus.UNAUTHORIZED, {"fehler": "Nicht autorisiert."})
                return
            wahl = parse_qs(urlparse(self.path).query)
            try:
                self._sende_json(HTTPStatus.OK, beschreibung.lesen(
                    wahl.get("art", [""])[0], wahl.get("nummer", [""])[0], repo=leitwarte_daten.repo_wurzel()))
            except ValueError as fehler:
                self._sende_json(HTTPStatus.BAD_REQUEST, {"fehler": str(fehler)})
            except Exception:  # noqa: BLE001 - saubere Antwort statt Verbindungsabbruch
                self._sende_json(HTTPStatus.SERVICE_UNAVAILABLE, {"fehler": "GitHub antwortet gerade nicht."})
            return
        if pfad == "/api/commits":   # #451: Commits einer Aufgabe, nur lokal gelesen
            if not self._bearer_ok():
                self._sende_json(HTTPStatus.UNAUTHORIZED, {"fehler": "Nicht autorisiert."})
                return
            ordner = parse_qs(urlparse(self.path).query).get("ordner", [""])[0][:200]
            try:
                self._sende_json(HTTPStatus.OK, leitwarte_daten.commits_der_aufgabe(leitwarte_daten.repo_wurzel(), ordner))
            except Exception:  # noqa: BLE001 - saubere Antwort statt Verbindungsabbruch, ohne Inhalt
                self._sende_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"fehler": "Commits konnten nicht gelesen werden."})
            return
        if pfad == "/api/hermes/kosten":   # #375: Verbrauch je Chat, nur Zahlen und Titel
            if not self._bearer_ok():
                self._sende_json(HTTPStatus.UNAUTHORIZED, {"fehler": "Nicht autorisiert."})
                return
            frage = parse_qs(urlparse(self.path).query)
            zeitraum, einer = frage.get("zeitraum", [""])[0][:20], frage.get("chat", [""])[0][:20]
            try:
                if einer:      # #507: ein Chat über alle Zeiträume
                    stand = hermes_kosten.standard().einzeln(einer)
                    self._sende_json(HTTPStatus.OK if stand else HTTPStatus.NOT_FOUND, stand or {"fehler": "Chat nicht gefunden."})
                    return
                self._sende_json(HTTPStatus.OK, hermes_kosten.standard().chats(zeitraum))
            except Exception:  # noqa: BLE001 - saubere Antwort statt Verbindungsabbruch, ohne Inhalt
                self._sende_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"fehler": "Kosten konnten nicht gelesen werden."})
            return
        if pfad == "/api/orbi/hinweise":
            if not self._bearer_ok():
                self._sende_json(HTTPStatus.UNAUTHORIZED, {"fehler": "Nicht autorisiert."})
                return
            try:
                self._sende_json(HTTPStatus.OK, self.server.hinweise_fn())
            except Exception:  # noqa: BLE001
                self._sende_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"fehler": "Hinweise konnten nicht geladen werden."})
            return
        if pfad == "/api/orbi/brain":   # #198: welcher Harness ist Orbis Gehirn
            if not self._bearer_ok():
                self._sende_json(HTTPStatus.UNAUTHORIZED, {"fehler": "Nicht autorisiert."})
                return
            self._sende_json(HTTPStatus.OK, {"modus": anzeige.brain_modus_lesen(),
                                             "profile": list(orbi_brain.BRAIN_PROFILE)})
            return
        if pfad == "/api/orbi/verlauf":
            if not self._bearer_ok():
                self._sende_json(HTTPStatus.UNAUTHORIZED, {"fehler": "Nicht autorisiert."})
                return
            try:
                self._sende_json(HTTPStatus.OK, self.server.orbi_verlauf_fn())
            except Exception:  # noqa: BLE001
                self._sende_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"fehler": "Verlauf konnte nicht geladen werden."})
            return
        if pfad == "/api/orbi/anruf":   # #101: Zustand und neue Gesprächszeilen des Live-Anrufs
            if not self._bearer_ok():
                self._sende_json(HTTPStatus.UNAUTHORIZED, {"fehler": "Nicht autorisiert."})
                return
            if not self._vom_pc():
                self._sende_json(HTTPStatus.FORBIDDEN, {"fehler": "Anruf nur am PC selbst."})
                return
            try:
                ab = int((parse_qs(urlparse(self.path).query).get("ab") or ["0"])[0])
            except ValueError:
                ab = 0
            self._sende_json(HTTPStatus.OK, self.server.anruf.stand(ab))
            return
        if pfad == "/api/entscheidungen":
            if not self._bearer_ok():
                self._sende_json(HTTPStatus.UNAUTHORIZED, {"fehler": "Nicht autorisiert."})
                return
            try:
                karten = entscheidungen.offene_lesen(inkl_sensibel=False, pfad=self.server.entscheidungen_pfad)
            except Exception:  # noqa: BLE001 - saubere 500-Antwort statt Verbindungsabbruch
                self._sende_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"fehler": "Karten konnten nicht geladen werden."})
                return
            liste = []
            for k in karten:
                eintrag = k.als_oeffentliches_dict()
                eintrag["kontext_link_sicher"] = entscheidungen.kontext_ref_ist_sicherer_link(k.kontext_ref)
                liste.append(eintrag)
            self._sende_json(HTTPStatus.OK, {"karten": liste})
            return
        self._sende_json(HTTPStatus.NOT_FOUND, {"fehler": "Route nicht gefunden."})

    def _auftragsstand(self) -> dict[str, Any]:
        """Die reservierten Arbeitskopien für Start und Sortierung frisch prüfen."""
        from . import folgestart
        board = dict(self.server.signale.board() if self.server.signale else self.server.board_fn(),
                     folgestarts=folgestart.status())
        if self.server.board_vorhalter is None:
            return board
        baeume = leitwarte_daten.worktrees_lesen(leitwarte_daten.repo_wurzel())
        if not baeume:
            raise RuntimeError("Arbeitsbaum nicht prüfbar")
        # Die Belegung ist damit frisch belegt; nur dieser eine Fehler ist erledigt (#367).
        return {**board, "worktrees": baeume,
                "fehler": [f for f in board.get("fehler") or [] if not str(f).startswith("worktrees:")]}

    def do_POST(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler
        if not self._host_erlaubt():
            self._sende_json(HTTPStatus.FORBIDDEN, {"fehler": "Host nicht erlaubt."})
            return
        pfad = urlparse(self.path).path
        if pfad == "/api/anmelden":   # #440: Einmal-Code gegen Token, nur vom PC selbst (Loopback)
            self._anmelden()
            return
        if not self._bearer_ok():
            self._sende_json(HTTPStatus.UNAUTHORIZED, {"fehler": "Nicht autorisiert."})
            return
        if not self._origin_ok():
            self._sende_json(HTTPStatus.FORBIDDEN, {"fehler": "Origin/Referer nicht erlaubt."})
            return

        if pfad == "/api/auftrag/chat":
            if not self._vom_pc():
                self._sende_json(HTTPStatus.FORBIDDEN, {"fehler": "Zuordnung nur am PC."})
                return
            body, err_code, err_msg = self._json_body_lesen()
            if err_code is not None or not isinstance(body, dict):
                self._sende_json(err_code or HTTPStatus.BAD_REQUEST, {"fehler": err_msg or "Ungültige Eingabe."})
                return
            if not self.server.signale:
                self._sende_json(HTTPStatus.SERVICE_UNAVAILABLE, {"fehler": "Signal nicht verfügbar."})
                return
            from . import auftrag_chat
            try:
                antwort = self.server.signale.auftrag_chat_setzen(body)
            except auftrag_chat.AuftragChatFehler as fehler:
                self._sende_json(HTTPStatus.CONFLICT, {"fehler": str(fehler)})
                return
            except Exception:
                self._sende_json(HTTPStatus.SERVICE_UNAVAILABLE, {"fehler": "Zuordnung gerade nicht möglich."})
                return
            self._sende_json(HTTPStatus.OK, antwort)
            return
        if pfad == "/api/auftrag/chat/oeffnen":
            if not self._vom_pc():
                self._sende_json(HTTPStatus.FORBIDDEN, {"fehler": "Originalchat nur am PC öffnen."})
                return
            body, err_code, err_msg = self._json_body_lesen()
            if err_code is not None or not isinstance(body, dict):
                self._sende_json(err_code or HTTPStatus.BAD_REQUEST, {"fehler": err_msg or "Ungültige Eingabe."})
                return
            from . import auftrag_chat
            try:
                baeume = leitwarte_daten.worktrees_lesen(leitwarte_daten.repo_wurzel(), lokal=True)
                programm, sitzung_uuid, arbeits_pfad = auftrag_chat.original_chat_sitzung(body.get("ziel"), baeume)
                sitzung_id = terminal_backend.starte(programm, umgebung=dict(os.environ), resume=sitzung_uuid, cwd=arbeits_pfad)
            except auftrag_chat.AuftragChatFehler as fehler:
                self._sende_json(HTTPStatus.CONFLICT, {"fehler": str(fehler)})
                return
            except terminal_backend.TerminalFehler as fehler:
                self._sende_json(HTTPStatus.BAD_REQUEST, {"fehler": str(fehler)})
                return
            except Exception:
                self._sende_json(HTTPStatus.SERVICE_UNAVAILABLE, {"fehler": "Originalchat ließ sich nicht öffnen."})
                return
            self._sende_json(HTTPStatus.OK, {"id": sitzung_id, "programm": programm})
            return
        if pfad == "/api/anzeige/chat":
            if not self._vom_pc():
                self._sende_json(HTTPStatus.FORBIDDEN, {"fehler": "Zuordnung nur am PC."})
                return
            body, err_code, err_msg = self._json_body_lesen()
            if err_code is not None or not isinstance(body, dict):
                self._sende_json(err_code or HTTPStatus.BAD_REQUEST, {"fehler": "Ungültige Eingabe."})
                return
            try:
                ok = self.server.signale and self.server.signale.chat_anzeigen(body)
            except Exception:
                self._sende_json(HTTPStatus.SERVICE_UNAVAILABLE, {"fehler": "Signal nicht verfügbar."})
                return
            if not ok:
                self._sende_json(HTTPStatus.CONFLICT, {"fehler": "Zuordnung nicht mehr eindeutig. Karte neu öffnen."})
                return
            self._sende_json(HTTPStatus.OK, {"ok": True})
            return
        if pfad == "/api/terminal/start":
            body, err_code, err_msg = self._json_body_lesen()
            if err_code is not None or body is None:
                self._sende_json(err_code or HTTPStatus.BAD_REQUEST, {"fehler": err_msg})
                return
            try:
                sitzung_id = _terminal_start(body, self._auftragsstand)
            except terminal_backend.TerminalFehler as fehler:
                self._sende_json(HTTPStatus.BAD_REQUEST, {"fehler": str(fehler)})
                return
            self._sende_json(HTTPStatus.OK, {"id": sitzung_id,
                                             "programme": sorted(terminal_backend.ERLAUBTE_PROGRAMME)})
            return
        m_terminal = _TERMINAL_RE.match(pfad)
        if m_terminal:
            aktion = m_terminal.group(2)
            body, err_code, err_msg = self._json_body_lesen()
            if err_code is not None or body is None:
                self._sende_json(err_code or HTTPStatus.BAD_REQUEST, {"fehler": err_msg})
                return
            try:
                if aktion == "input":
                    antwort = terminal_backend.schreibe(m_terminal.group(1), str(body.get("text", "")),
                                                        str(body.get("taste") or ""))
                elif aktion == "stop":
                    antwort = terminal_backend.stoppe(m_terminal.group(1))
                else:
                    self._sende_json(HTTPStatus.NOT_FOUND, {"fehler": "Unbekannte Aktion."})
                    return
            except terminal_backend.TerminalFehler as fehler:
                self._sende_json(HTTPStatus.BAD_REQUEST, {"fehler": str(fehler)})
                return
            self._sende_json(HTTPStatus.OK, antwort)
            return

        m_antw = _ANTWORT_PFAD_RE.match(pfad)
        if m_antw:
            karte_id = m_antw.group(1)
            if not _KARTE_ID_RE.match(karte_id):
                self._sende_json(HTTPStatus.BAD_REQUEST, {"fehler": "Ungültige Karten-ID."})
                return
            body, err_code, err_msg = self._json_body_lesen()
            if err_code is not None or body is None:
                self._sende_json(err_code or HTTPStatus.BAD_REQUEST, {"fehler": err_msg})
                return
            entscheidung = body.get("entscheidung")
            feedback = body.get("feedback", "")
            if not isinstance(entscheidung, str) or not isinstance(feedback, str):
                self._sende_json(HTTPStatus.BAD_REQUEST, {"fehler": "Felder 'entscheidung' und 'feedback' müssen Texte sein."})
                return
            try:
                karte = entscheidungen.antworten(
                    karte_id,
                    entscheidung.strip().lower(),
                    feedback=feedback,
                    inkl_sensibel=False,
                    pfad=self.server.entscheidungen_pfad,
                )
            except entscheidungen.EntscheidungFehler as fehler:
                msg = str(fehler)
                if "bereits entschieden" in msg:
                    self._sende_json(HTTPStatus.CONFLICT, {"fehler": msg})
                elif "nicht gefunden" in msg:
                    self._sende_json(HTTPStatus.NOT_FOUND, {"fehler": msg})
                else:
                    self._sende_json(HTTPStatus.BAD_REQUEST, {"fehler": msg})
                return
            except Exception:  # noqa: BLE001 - saubere 500-Antwort
                self._sende_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"fehler": "Interner Fehler beim Speichern."})
                return
            self._antwort_zustellen_bg(karte)
            self._sende_json(HTTPStatus.OK, {"erfolg": True, "karte": karte.als_oeffentliches_dict()})
            return

        m_sp = _SPAETER_PFAD_RE.match(pfad)
        if m_sp:
            karte_id = m_sp.group(1)
            if not _KARTE_ID_RE.match(karte_id):
                self._sende_json(HTTPStatus.BAD_REQUEST, {"fehler": "Ungültige Karten-ID."})
                return
            body, err_code, err_msg = self._json_body_lesen()
            if err_code is not None or body is None:
                self._sende_json(err_code or HTTPStatus.BAD_REQUEST, {"fehler": err_msg})
                return
            try:
                karte = entscheidungen.spaeter(
                    karte_id,
                    inkl_sensibel=False,
                    pfad=self.server.entscheidungen_pfad,
                )
            except entscheidungen.EntscheidungFehler as fehler:
                msg = str(fehler)
                if "bereits entschieden" in msg:
                    self._sende_json(HTTPStatus.CONFLICT, {"fehler": msg})
                elif "nicht gefunden" in msg:
                    self._sende_json(HTTPStatus.NOT_FOUND, {"fehler": msg})
                else:
                    self._sende_json(HTTPStatus.BAD_REQUEST, {"fehler": msg})
                return
            except Exception:  # noqa: BLE001 - saubere 500-Antwort
                self._sende_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"fehler": "Interner Fehler beim Speichern."})
                return
            self._sende_json(HTTPStatus.OK, {"erfolg": True, "karte": karte.als_oeffentliches_dict()})
            return

        if pfad == "/api/mcp":
            body, err_code, err_msg = self._json_body_lesen()
            if err_code is not None or body is None:
                self._sende_json(err_code or HTTPStatus.BAD_REQUEST, {"fehler": err_msg})
                return
            if "id" not in body:   # JSON-RPC-Notification (z. B. notifications/initialized): angenommen, keine Antwort
                self._sende_text(HTTPStatus.ACCEPTED, "", "application/json; charset=utf-8")
                return
            self._sende_json(HTTPStatus.OK, mcp_server.handle_rpc_anfrage(body, erlaubt=mcp_server.FERN_ERLAUBT,
                                                                              board_fn=self.server.leitwartenstand))
            return
        if pfad == "/api/orbi/anruf":   # #101: Anruf starten/beenden; Mikrofon und Lautsprecher sind die des PCs
            if not self._vom_pc():
                self._sende_json(HTTPStatus.FORBIDDEN, {"fehler": "Anruf nur am PC selbst."})
                return
            body, err_code, err_msg = self._json_body_lesen()
            if err_code is not None or body is None:
                self._sende_json(err_code or HTTPStatus.BAD_REQUEST, {"fehler": err_msg})
                return
            aktion = body.get("aktion")
            if aktion not in ("start", "ende"):
                self._sende_json(HTTPStatus.BAD_REQUEST, {"fehler": "Feld 'aktion' muss 'start' oder 'ende' sein."})
                return
            try:
                stand = self.server.anruf.starten() if aktion == "start" else self.server.anruf.beenden()
            except Exception:  # noqa: BLE001 - saubere 500-Antwort statt Verbindungsabbruch
                self._sende_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"fehler": "Anruf konnte nicht geschaltet werden."})
                return
            self._sende_json(HTTPStatus.OK, stand)
            return
        if pfad == "/api/steuerung":   # #111: erst Rückfrage, nach „Ja“ (bestaetigt) ausführen – nur am PC selbst
            if not self._vom_pc():
                self._sende_json(HTTPStatus.FORBIDDEN, {"fehler": "Steuerung nur am PC selbst."})
                return
            body, err_code, err_msg = self._json_body_lesen(STEUERUNG_BODY_BYTES)
            if err_code is not None or body is None:
                self._sende_json(err_code or HTTPStatus.BAD_REQUEST, {"fehler": err_msg})
                return
            try:
                ergebnis = self.server.steuerung_fn(body)
                if ergebnis.get("wartet") is False and self.server.steuerung_vorhalter is not None:
                    self.server.steuerung_vorhalter.vorwaermen()   # neuer Stand im Hintergrund
            except leitwarte_steuerung.SteuerFehler as fehler:
                self._sende_json(HTTPStatus.BAD_REQUEST, {"fehler": str(fehler)})
                return
            except Exception:  # noqa: BLE001 - saubere 500-Antwort statt Verbindungsabbruch
                self._sende_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"fehler": "Aktion konnte nicht ausgeführt werden."})
                return
            self._sende_json(HTTPStatus.OK, ergebnis)
            return
        if pfad == "/api/orbi/starten":   # #103: Issue + Treibstoff -> ausstehender Auftrag, gesendet erst nach „ja“
            body, err_code, err_msg = self._json_body_lesen()
            if err_code is not None or body is None:
                self._sende_json(err_code or HTTPStatus.BAD_REQUEST, {"fehler": err_msg})
                return
            try:
                ergebnis = self.server.starten_fn(body.get("issue"), body.get("harness"), board=self._auftragsstand())
            except leitwarte_orbi.FrageFehler as fehler:
                self._sende_json(HTTPStatus.BAD_REQUEST, {"fehler": str(fehler)})
                return
            except Exception:  # noqa: BLE001 - saubere 500-Antwort statt Verbindungsabbruch
                self._sende_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"fehler": "Auftrag konnte nicht vorbereitet werden."})
                return
            self._sende_json(HTTPStatus.OK, ergebnis)
            return
        if pfad == "/api/issue/folge":
            from . import issue_reihenfolge
            body, err_code, err_msg = self._json_body_lesen()
            if err_code is not None or body is None:
                self._sende_json(err_code or HTTPStatus.BAD_REQUEST, {"fehler": err_msg})
                return
            try:
                if "nummer" in body:      # #200: an eine beliebige Stelle gezogen
                    folge = issue_reihenfolge.verschieben(self._auftragsstand(), body.get("nummer"), body.get("vor"))
                else:
                    folge = issue_reihenfolge.tauschen(self._auftragsstand(), body.get("vorher"), body.get("nachher"))
            except ValueError as fehler:
                self._sende_json(HTTPStatus.CONFLICT, {"fehler": str(fehler)})
                return
            except Exception:
                self._sende_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"fehler": "Sortierung nicht gespeichert."})
                return
            self._sende_json(HTTPStatus.OK, {"reihenfolge": folge})
            return
        if pfad == "/api/projekt/folge":   # #200: Projekte ordnen, einklappen, Grenze für gleichzeitige Arbeit
            from . import projekt_folge
            body, err_code, err_msg = self._json_body_lesen()
            if err_code is not None or body is None:
                self._sende_json(err_code or HTTPStatus.BAD_REQUEST, {"fehler": err_msg})
                return
            try:
                projekt_folge.aendern(body)
                stand = projekt_folge.lesen(self.server.leitwartenstand())
            except ValueError as fehler:
                self._sende_json(HTTPStatus.BAD_REQUEST, {"fehler": str(fehler)})
                return
            except Exception:  # noqa: BLE001 - saubere 500-Antwort statt Verbindungsabbruch
                self._sende_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"fehler": "Nicht gespeichert."})
                return
            self._sende_json(HTTPStatus.OK, {"projektfolge": stand})
            return
        if pfad == "/api/beschreibung":   # #437: nur auf ausdrücklichen Klick, nie über eine fremde Änderung hinweg
            body, err_code, err_msg = self._json_body_lesen(400_000)
            if err_code is not None or body is None:
                self._sende_json(err_code or HTTPStatus.BAD_REQUEST, {"fehler": err_msg})
                return
            try:
                stand = beschreibung.speichern(
                    body.get("art"), body.get("nummer"), titel=body.get("titel"), text=body.get("text"),
                    fassung=body.get("fassung"), repo=leitwarte_daten.repo_wurzel())
            except beschreibung.Konflikt as fehler:
                self._sende_json(HTTPStatus.CONFLICT, {"fehler": str(fehler), "stand": fehler.stand})
                return
            except ValueError as fehler:
                self._sende_json(HTTPStatus.BAD_REQUEST, {"fehler": str(fehler)})
                return
            except Exception:  # noqa: BLE001
                self._sende_json(HTTPStatus.SERVICE_UNAVAILABLE, {
                    "fehler": "GitHub hat nicht bestätigt. Dein Text bleibt hier stehen; bitte vor dem nächsten Versuch auf GitHub nachsehen."})
                return
            leitwarte_daten.github_verwerfen(leitwarte_daten.repo_wurzel())
            if self.server.board_vorhalter is not None:
                self.server.board_vorhalter.vorwaermen()
            self._sende_json(HTTPStatus.OK, stand)
            return
        if pfad == "/api/issue/aktion":   # #235: Issue schliessen oder umbenennen
            body, err_code, err_msg = self._json_body_lesen()
            if err_code is not None or body is None:
                self._sende_json(err_code or HTTPStatus.BAD_REQUEST, {"fehler": err_msg})
                return
            try:
                ergebnis = issue_aktionen.ausfuehren(
                    str(body.get("aktion") or ""), int(body.get("nummer") or 0),
                    wert=str(body.get("wert") or ""), repo=leitwarte_daten.repo_wurzel())
            except issue_aktionen.AktionsFehler as fehler:
                self._sende_json(HTTPStatus.BAD_REQUEST, {"fehler": str(fehler)})
                return
            except Exception:  # noqa: BLE001
                self._sende_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"fehler": "Aktion fehlgeschlagen."})
                return
            if self.server.board_vorhalter is not None:
                self.server.board_vorhalter.vorwaermen()
            self._sende_json(HTTPStatus.OK, ergebnis)
            return
        if pfad == "/api/kontingente/messen":   # #373: jetzt messen, nur Zahlen zurück
            try:
                gemessen = self.server.frischmessung.messen()
                frisch = {"abos": leitwarte_daten.abos_lesen(), "kontingente": leitwarte_daten.kontingente_lesen()}
            except Exception:  # noqa: BLE001 - saubere Antwort statt Verbindungsabbruch
                self._sende_json(HTTPStatus.SERVICE_UNAVAILABLE, {"fehler": "Messung nicht möglich."})
                return
            if self.server.board_vorhalter is not None:
                self.server.board_vorhalter.ergaenzen(**frisch)
            self._sende_json(HTTPStatus.OK, {"gemessen": gemessen, **frisch})
            return
        if pfad == "/api/board/neu":   # #434: alles neu lesen, nichts ändern
            try:
                gelungen = self.server.neu_lesen()
                self._sende_json(HTTPStatus.OK, dict(self.server.leitwartenstand(), neu_gelesen=gelungen))
            except Exception:  # noqa: BLE001 - saubere Antwort statt Verbindungsabbruch
                self._sende_json(HTTPStatus.SERVICE_UNAVAILABLE, {"fehler": "Der Stand lässt sich gerade nicht neu lesen."})
            return
        if pfad == "/api/orbi/brain":   # #198: Profil setzen
            body, err_code, err_msg = self._json_body_lesen()
            if err_code is not None or body is None:
                self._sende_json(err_code or HTTPStatus.BAD_REQUEST, {"fehler": err_msg})
                return
            try:
                anzeige.brain_modus_setzen(str(body.get("modus") or "auto"))
            except ValueError as fehler:
                self._sende_json(HTTPStatus.BAD_REQUEST, {"fehler": str(fehler)})
                return
            self._sende_json(HTTPStatus.OK, {"modus": anzeige.brain_modus_lesen(),
                                             "profile": list(orbi_brain.BRAIN_PROFILE)})
            return
        if pfad in ("/api/orbi/nachtrag/vorschau", "/api/orbi/nachtrag/freigeben", "/api/orbi/nachtrag/status"):
            body, err_code, err_msg = self._json_body_lesen()
            if err_code is not None or body is None:
                self._sende_json(err_code or HTTPStatus.BAD_REQUEST, {"fehler": "Ungültige Eingabe."})
                return
            from .orbi_nachtrag import Gesperrt
            try:
                kanal = self.server.nachtraege
                if pfad.endswith("/status"):
                    antwort = kanal.status(body.get("beleg"))
                elif pfad.endswith("/vorschau"):
                    antwort = kanal.vorschau(self._auftragsstand, body.get("ziel"), body.get("text"))
                else:
                    antwort = kanal.freigeben(self._auftragsstand, body.get("freigabe"), body.get("text"))
            except Gesperrt as exc:
                self._sende_json(HTTPStatus.CONFLICT, {"fehler": str(exc)})
                return
            except Exception:
                self._sende_json(HTTPStatus.SERVICE_UNAVAILABLE, {"fehler": "Ziel oder Versand nicht prüfbar."})
                return
            self._sende_json(HTTPStatus.OK, antwort)
            return

        if pfad == "/api/chat/senden":   # #371: Nachricht an den gezeigten Chat, nur auf ausdrückliches Absenden
            body, err_code, err_msg = self._json_body_lesen()
            if err_code is not None or body is None:
                self._sende_json(err_code or HTTPStatus.BAD_REQUEST, {"fehler": err_msg})
                return
            try:
                antwort = chat_mitlesen.senden(body.get("thema"), body.get("harness", ""), body.get("sitzung"), body.get("text"))
            except chat_mitlesen.NichtGesendet as exc:
                self._sende_json(HTTPStatus.CONFLICT, {"fehler": str(exc)})
                return
            except Exception:  # noqa: BLE001 - scheitert nur vor dem Versand
                self._sende_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"fehler": "Chat nicht prüfbar. Nichts gesendet."})
                return
            self._sende_json(HTTPStatus.OK, antwort)
            return

        if pfad == "/api/orbi/diktat":   # #525: Aufnahme -> Text. Nichts wird gespeichert, nichts an Orbi gesendet
            from . import orbi_diktat
            laenge = self.headers.get("Content-Length") or ""
            if (self.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower() != "audio/wav":
                self._sende_json(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, {"fehler": "Content-Type muss audio/wav sein."})
                return
            if not (laenge.isascii() and laenge.isdigit()) or int(laenge) > orbi_diktat.MAX_BYTES:
                self.close_connection = True
                self._sende_json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"fehler": f"Höchstens {orbi_diktat.HOECHSTENS_S} Sekunden am Stück."})
                return
            self._inhalt_gelesen = True
            try:
                self._sende_json(HTTPStatus.OK, {"text": orbi_diktat.umwandeln(self.rfile.read(int(laenge)))})
            except orbi_diktat.DiktatFehler as fehler:
                self._sende_json(fehler.status, {"fehler": str(fehler)})
            except Exception:  # noqa: BLE001 - saubere Antwort statt Verbindungsabbruch
                self._sende_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"fehler": "Die Aufnahme ließ sich nicht umwandeln."})
            return
        if pfad == "/api/orbi/frage":
            body, err_code, err_msg = self._json_body_lesen()
            if err_code is not None or body is None:
                self._sende_json(err_code or HTTPStatus.BAD_REQUEST, {"fehler": err_msg})
                return
            text = body.get("text")
            if not isinstance(text, str):
                self._sende_json(HTTPStatus.BAD_REQUEST, {"fehler": "Feld 'text' (string) erforderlich."})
                return
            try:
                vorschlag = body.get("vorschlag")      # #475: „ja“ gilt nur dem Vorschlag, den dieses Gerät zeigt
                self._sende_json(HTTPStatus.OK, self.server.orbi_frage_fn(text, *([vorschlag] if vorschlag and isinstance(vorschlag, str) else [])))
            except leitwarte_orbi.FrageFehler as fehler:
                self._sende_json(HTTPStatus.BAD_REQUEST, {"fehler": str(fehler)})
            except Exception:  # noqa: BLE001 - saubere 500-Antwort statt Verbindungsabbruch
                self._sende_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"fehler": "Orbi konnte nicht antworten."})
            return
        if pfad == "/api/ansage/sortieren":
            body, err_code, err_msg = self._json_body_lesen()
            if err_code is not None or body is None:
                self._sende_json(err_code or HTTPStatus.BAD_REQUEST, {"fehler": err_msg})
                return
            text = body.get("text")
            als_karten = body.get("als_karten", True)
            if not isinstance(text, str) or not isinstance(als_karten, bool):
                self._sende_json(
                    HTTPStatus.BAD_REQUEST,
                    {"fehler": "Felder 'text' (string) und optional 'als_karten' (bool) erforderlich."},
                )
                return
            try:
                vorschlaege = list(orbi_sortierer.sortieren(text, erlaube_sensibel=False))
                antwort: dict[str, Any] = {
                    "erfolg": True,
                    "vorschlaege": [v.als_dict() for v in vorschlaege],
                    "karten": [],
                    "unklar": [v.als_dict() for v in vorschlaege if v.typ == "unklar"],
                }
                if als_karten:
                    abgelegt = orbi_sortierer.als_entscheidungskarten(
                        vorschlaege,
                        erlaube_sensibel=False,
                        pfad=self.server.entscheidungen_pfad,
                    )
                    antwort["karten"] = abgelegt.get("karten", [])
                    antwort["unklar"] = abgelegt.get("unklar", [])
                self._sende_json(HTTPStatus.OK, antwort)
            except (orbi_sortierer.SortierFehler, entscheidungen.EntscheidungFehler) as fehler:
                self._sende_json(HTTPStatus.BAD_REQUEST, {"fehler": str(fehler)})
            except Exception:  # noqa: BLE001 - saubere 500-Antwort
                self._sende_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"fehler": "Sortierung fehlgeschlagen."})
            return

        self._sende_json(HTTPStatus.NOT_FOUND, {"fehler": "Route nicht gefunden."})


def server_erstellen(
    host: str = STANDARD_HOST,
    port: int = STANDARD_PORT,
    *,
    token: str | None = None,
    entscheidungen_pfad: Path | None = None,
    status_fn: Callable[[], dict[str, Any]] | None = None,
    html_fn: Callable[[], str] | None = None,
    js_fn: Callable[[], str] | None = None,
    zustellen_async: bool = True,
    board_fn: Callable[[], dict[str, Any]] | None = None,
    orbi_frage_fn: Callable[[str], dict[str, Any]] | None = None,
    orbi_verlauf_fn: Callable[[], dict[str, Any]] | None = None,
    hinweise_fn: Callable[[], dict[str, Any]] | None = None,
) -> OrbitDeskWebServer:
    """Erstellt einen konfigurierten `OrbitDeskWebServer` (startet noch nicht `serve_forever`)."""
    effektiver_token = token if token is not None else token_laden_oder_erzeugen()
    return OrbitDeskWebServer(
        host,
        port,
        token=effektiver_token,
        entscheidungen_pfad=entscheidungen_pfad,
        status_fn=status_fn,
        html_fn=html_fn,
        js_fn=js_fn,
        zustellen_async=zustellen_async,
        board_fn=board_fn,
        orbi_frage_fn=orbi_frage_fn,
        orbi_verlauf_fn=orbi_verlauf_fn,
        hinweise_fn=hinweise_fn,
    )
