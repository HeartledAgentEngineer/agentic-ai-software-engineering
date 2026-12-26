"""Knopf „🌐 OrbitDesk Web“ (Issue #440): Webserver bei Bedarf starten und die Leitwarte angemeldet öffnen.

Übersicht/Leiste und Webserver sind getrennte Prozesse. Der Knopf legt deshalb einen **Einmal-Code** in den
Datenordner (nur als SHA-256-Hash, `CODE_GUELTIG_S` Sekunden gültig) und öffnet `/leitwarte#code=…`. Die Seite
tauscht den Code per `POST /api/anmelden` (nur von Loopback) gegen das Bearer-Token und entfernt das Fragment sofort
aus der Adresszeile. Das Fragment geht nie an einen Server. Jeder Einlöseversuch verbraucht den Code.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import re
import socket
import threading
import time
import webbrowser
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from . import signale

CODE_GUELTIG_S = 60
HOST = "127.0.0.1"
START_WARTEN_S = 10.0


@dataclass(frozen=True)
class Ergebnis:
    ok: bool
    text: str


def _code_datei() -> Path:
    return signale.daten_ordner() / "leitwarte-code.json"


def _hash(code: str) -> str:
    return hashlib.sha256(code.encode("utf-8")).hexdigest()


def main() -> int:
    """`python -m orbitdesk.leitwarte_start`: OrbitDesk Web öffnen (Start über `orbitdesk.cmd`)."""
    ergebnis = oeffnen()
    print(ergebnis.text)
    return 0 if ergebnis.ok else 1


def code_erzeugen(*, datei: Path | None = None, uhr: Callable[[], float] = time.time) -> str:
    import secrets
    code = secrets.token_hex(16)
    signale._atomar_schreiben(datei or _code_datei(), json.dumps({"hash": _hash(code), "bis": uhr() + CODE_GUELTIG_S}))
    return code


_EINLOESEN_SPERRE = threading.Lock()
_BELEGT_VERSUCHE = 5            # kurz wiederholen, wenn z. B. der Virenscanner die frische Datei noch offen hält
_BELEGT_PAUSE_S = 0.02


def _bei_belegt_wiederholen(fn: Callable[[], Any]) -> Any:
    for versuch in range(_BELEGT_VERSUCHE):
        try:
            return fn()
        except PermissionError:
            if versuch == _BELEGT_VERSUCHE - 1:
                raise
            time.sleep(_BELEGT_PAUSE_S)
    return None


def code_einloesen(code: object, *, datei: Path | None = None, uhr: Callable[[], float] = time.time) -> bool:
    """True genau einmal für den gültigen, nicht abgelaufenen Code; jeder Versuch verbraucht ihn.

    Im Prozess nacheinander (#134): Unter Windows benennt ein Faden, der `code.json` schon geöffnet hatte, dieselbe
    Datei nach einer fremden Umbenennung erneut um – sie wanderte von Name zu Name, und niemand konnte sie lesen. Die
    Umbenennung bleibt als Schutz gegen einen zweiten Prozess.
    """
    import secrets
    pfad = datei or _code_datei()
    with _EINLOESEN_SPERRE:
        beansprucht = pfad.with_name(f"{pfad.name}.{secrets.token_hex(8)}.eingeloest")
        try:
            _bei_belegt_wiederholen(lambda: pfad.replace(beansprucht))
        except OSError:
            return False
        try:
            daten = json.loads(_bei_belegt_wiederholen(lambda: beansprucht.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            return False
        finally:
            try:
                _bei_belegt_wiederholen(beansprucht.unlink)
            except OSError:
                pass
    if not isinstance(daten, dict) or not isinstance(code, str) or not code:
        return False
    try:
        bis = float(daten.get("bis", 0))
    except (TypeError, ValueError):
        return False
    return hmac.compare_digest(str(daten.get("hash", "")), _hash(code)) and uhr() <= bis


def server_laeuft(port: int, host: str = HOST) -> bool:
    try:
        with socket.create_connection((host, port), timeout=0.5):
            return True
    except OSError:
        return False


def _app_browser() -> str | None:
    """Edge oder Chrome für ein eigenes App-Fenster (`--app=`), sonst None."""
    import os
    kandidaten = []
    for basis in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"), os.environ.get("LOCALAPPDATA")):
        if basis:
            kandidaten += [Path(basis) / "Microsoft" / "Edge" / "Application" / "msedge.exe",
                           Path(basis) / "Google" / "Chrome" / "Application" / "chrome.exe"]
    return next((str(k) for k in kandidaten if k.is_file()), None)


def ist_app_fenster(titel: str, klasse: str) -> bool:
    """Angemeldetes OrbitDesk-Fenster von Edge/Chrome. Ein Browser-Tab trägt hinter der Version noch den Browsernamen."""
    return klasse == "Chrome_WidgetWin_1" and re.fullmatch(r"OrbitDesk \d+\.\d+\.\d+", titel) is not None


def offenes_fenster() -> int | None:
    """Fensterkennung des offenen OrbitDesk-Fensters oder None (nur Windows, nur lesend)."""
    import ctypes
    from ctypes import wintypes
    try:
        user32 = ctypes.WinDLL("user32")
        treffer: list[int] = []

        def pruefen(hwnd: int, _: int) -> bool:
            if user32.IsWindowVisible(wintypes.HWND(hwnd)):
                titel, klasse = ctypes.create_unicode_buffer(256), ctypes.create_unicode_buffer(256)
                user32.GetWindowTextW(wintypes.HWND(hwnd), titel, 256)
                user32.GetClassNameW(wintypes.HWND(hwnd), klasse, 256)
                if ist_app_fenster(titel.value, klasse.value):
                    treffer.append(hwnd)
            return not treffer

        user32.EnumWindows(ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)(pruefen), 0)
        return treffer[0] if treffer else None
    except (AttributeError, OSError):
        return None


def nach_vorn(hwnd: int) -> bool:
    """Holt das Fenster nach vorn; Größe und Maximierung bleiben. False, wenn es inzwischen geschlossen ist."""
    import ctypes
    from ctypes import wintypes
    minimieren, wiederherstellen = 6, 9
    user32 = ctypes.WinDLL("user32")
    user32.GetForegroundWindow.restype = wintypes.HWND
    h = wintypes.HWND(hwnd)
    if not user32.IsWindow(h):
        return False
    if user32.IsIconic(h):
        user32.ShowWindow(h, wiederherstellen)
    user32.SetForegroundWindow(h)
    if user32.GetForegroundWindow() != hwnd:
        # Windows verweigert Hintergrundprogrammen den Vordergrund; ein wiederhergestelltes Fenster liegt trotzdem oben.
        user32.ShowWindow(h, minimieren)
        user32.ShowWindow(h, wiederherstellen)
    return True


def app_fenster_oeffnen(url: str) -> None:
    """Eigenes App-Fenster ohne Adresszeile (wie der ExamTrainer); Rückfall: Standardbrowser.

    Ist schon eines offen, kommt es nach vorn (#372). Es lädt sich nach einem Serverneustart selbst neu.
    """
    import subprocess
    programm = _app_browser()
    if programm is None:
        webbrowser.open(url)
        return
    offen = offenes_fenster()
    if offen is not None and nach_vorn(offen):
        return
    subprocess.Popen([programm, f"--app={url}"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, close_fds=True)


def server_starten() -> None:
    from . import uebersicht_modell
    uebersicht_modell.modul_starten("cli", "web")


def oeffnen(
    *,
    port: int | None = None,
    laeuft: Callable[[int], bool] = server_laeuft,
    starten: Callable[[], None] = server_starten,
    browser: Callable[[str], object] = app_fenster_oeffnen,
    warten_s: float = START_WARTEN_S,
    schlaf: Callable[[float], None] = time.sleep,
) -> Ergebnis:
    """Webserver bei Bedarf starten, dann `/leitwarte` mit frischem Einmal-Code im eigenen App-Fenster öffnen."""
    from . import mobile_server
    port = mobile_server.STANDARD_PORT if port is None else port
    if not laeuft(port):
        try:
            starten()
        except Exception as fehler:  # noqa: BLE001
            return Ergebnis(False, f"Webserver konnte nicht gestartet werden ({type(fehler).__name__}).")
        frist = warten_s
        while not laeuft(port):
            if frist <= 0:
                return Ergebnis(False, f"Webserver antwortet nicht auf Port {port}.")
            schlaf(0.5)
            frist -= 0.5
    code = code_erzeugen()
    browser(f"http://{HOST}:{port}/leitwarte#code={code}")
    return Ergebnis(True, "OrbitDesk Web geöffnet.")


if __name__ == "__main__":
    raise SystemExit(main())
