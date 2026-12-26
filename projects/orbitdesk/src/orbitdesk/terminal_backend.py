"""Terminal-Backend (#161): echte Kindprozesse aus fester Allowlist, ohne Schluessel-Vererbung.

Bewusste Abweichung von der Spec (WebSocket): Ausgabe wird **gepolt** (GET /api/terminal/<id>?seit=N).
Das haelt den Server ohne neue Abhaengigkeit, bleibt CSP-konform (`connect-src 'self'`) und ist mit
dem vorhandenen Bearer-/Loopback-Schutz testbar. Die Oberflaeche (#162) darf spaeter auf WebSocket
wechseln, ohne dass sich die Prozessverwaltung aendert.

Schutzgrenzen:
- nur die Programme aus `ERLAUBTE_PROGRAMME` (Allowlist, keine freien Befehlszeilen),
- Umgebung wird **neu aufgebaut** statt geerbt: keine API-Schluessel der Elternprozesse,
- hoechstens `MAX_SITZUNGEN` Sitzungen, Puffer je Sitzung `MAX_BYTES`, Leerlauf-Abbau nach `LEERLAUF_S`.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .terminal_windows import Konsole

MAX_SITZUNGEN = 3
MAX_BYTES = 200_000
LEERLAUF_S = 300

ERLAUBTE_PROGRAMME: dict[str, list[str]] = {
    "powershell": ["powershell.exe", "-NoLogo", "-NoProfile", "-NoExit", "-Command", "-"],
    "claude": ["claude"],
    "codex": ["codex"],
    "agy": ["agy"],
    "hermes": ["hermes"],
}

# #232: einen bestehenden Chat im Terminal fortsetzen (nur mit gepruefter Kennung)
RESUME_ARGUMENTE: dict[str, list[str]] = {
    "claude": ["--resume"],
    "codex": ["resume"],
    "hermes": ["--resume"],
    "agy": ["--resume"],
}
_SITZUNGS_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{3,63}$")

# Nur diese Variablen erreichen das Kind; alles andere (Schluessel, Tokens) faellt weg.
_ERLAUBTE_UMGEBUNG = (
    "PATH", "PATHEXT", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "HOME", "USERPROFILE",
    "APPDATA", "LOCALAPPDATA", "COMSPEC", "PYTHONIOENCODING", "LANG", "LC_ALL",
)


class TerminalFehler(Exception):
    """Ungueltiges Programm, zu viele Sitzungen oder unbekannte Sitzung."""


@dataclass
class Sitzung:
    id: str
    programm: str
    prozess: subprocess.Popen | Konsole
    resume: str | None = None
    bild: str | None = None
    fehler: str = ""
    fertig: bool = False
    puffer: list[tuple[int, str]] = field(default_factory=list)
    naechste: int = 1
    bytes: int = 0
    letzte: float = field(default_factory=time.monotonic)
    sperre: threading.Lock = field(default_factory=threading.Lock)


_sitzungen: dict[str, Sitzung] = {}
_verwaltung = threading.Lock()


def umgebung_bauen(quelle: dict[str, str] | None = None) -> dict[str, str]:
    """Baut eine frische Umgebung nur aus `_ERLAUBTE_UMGEBUNG`; keine Schluessel der Eltern."""
    roh = os.environ if quelle is None else quelle
    return {k: roh[k] for k in _ERLAUBTE_UMGEBUNG if k in roh}


def _leser(sitzung: Sitzung, strom) -> None:
    try:
        for zeile in strom:
            with sitzung.sperre:
                sitzung.puffer.append((sitzung.naechste, zeile.rstrip("\r\n")))
                sitzung.naechste += 1
                sitzung.bytes += len(zeile)
                sitzung.letzte = time.monotonic()
                while sitzung.bytes > MAX_BYTES and sitzung.puffer:
                    alt = sitzung.puffer.pop(0)
                    sitzung.bytes -= len(alt[1]) + 1
    except (OSError, ValueError):
        return
    finally:
        with sitzung.sperre:
            sitzung.fertig = True


def _codex_exe() -> str:
    from . import codex_senden
    datei = codex_senden.programm() or shutil.which("codex.exe")
    if not datei or not os.path.isabs(datei) or os.path.basename(datei).lower() != "codex.exe":
        raise TerminalFehler("Native Codex-CLI fehlt.")
    return datei


def _konsole_lesen(sitzung: Sitzung) -> None:
    try:
        for bild in sitzung.prozess.ausgabe():
            with sitzung.sperre:
                if bild != sitzung.bild:
                    sitzung.bild = bild
                    sitzung.naechste += 1
    except Exception:
        with sitzung.sperre:
            sitzung.fehler = "Terminalausgabe unterbrochen."
        sitzung.prozess.terminate()
    finally:
        with sitzung.sperre:
            sitzung.fertig = True


def starte(programm: str, programme: dict[str, list[str]] | None = None,
           umgebung: dict[str, str] | None = None, resume: str | None = None, *, cwd: str | None = None) -> str:
    """Startet ein erlaubtes Programm und liefert die Sitzungs-ID."""
    tabelle = programme or ERLAUBTE_PROGRAMME
    befehl = tabelle.get(programm)
    if not befehl:
        raise TerminalFehler(f"Programm nicht erlaubt (erlaubt: {', '.join(sorted(tabelle))}).")
    befehl = list(befehl)
    if resume:
        argumente = RESUME_ARGUMENTE.get(programm)
        if not argumente or not _SITZUNGS_ID.fullmatch(str(resume)):
            raise TerminalFehler("Fortsetzen ist fuer dieses Programm nicht erlaubt.")
        befehl.extend(argumente + [str(resume)])
    _leerlauf_abbuen()
    konsole = os.name == "nt" and programm == "codex" and programme is None
    with _verwaltung:
        if resume:
            for alt in _sitzungen.values():
                if alt.programm == programm and alt.resume == resume and alt.prozess.poll() is None:
                    alt.letzte = time.monotonic()
                    return alt.id
        if len(_sitzungen) >= MAX_SITZUNGEN:
            raise TerminalFehler(f"Zu viele Sitzungen (max {MAX_SITZUNGEN}).")
        env = umgebung_bauen(umgebung)
        try:
            if konsole:
                from .terminal_windows import Konsole
                befehl[0] = _codex_exe()
                prozess = Konsole(befehl, env, cwd)
            else:
                prozess = subprocess.Popen(
                    befehl, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    text=True, bufsize=1, encoding="utf-8", errors="replace", env=env, cwd=cwd,
                )
        except ImportError as exc:
            raise TerminalFehler("Windows-Terminal fehlt. OrbitDesk-Abhängigkeiten aktualisieren.") from exc
        except TerminalFehler:
            raise
        except Exception as exc:
            raise TerminalFehler(f"Programmstart fehlgeschlagen ({type(exc).__name__}).") from exc
        sitzung = Sitzung(id=uuid.uuid4().hex[:12], programm=programm, prozess=prozess,
                          resume=resume, bild="" if konsole else None)
        _sitzungen[sitzung.id] = sitzung
    if konsole:
        threading.Thread(target=_konsole_lesen, args=(sitzung,), daemon=True).start()
    else:
        threading.Thread(target=_leser, args=(sitzung, prozess.stdout), daemon=True).start()
    return sitzung.id


def _holen(sitzung_id: str) -> Sitzung:
    sitzung = _sitzungen.get(sitzung_id)
    if sitzung is None:
        raise TerminalFehler("Unbekannte Sitzung.")
    return sitzung


def lies(sitzung_id: str, seit: int = 0) -> dict:
    """Liefert neue Zeilen ab Sequenznummer `seit` und den Laufzustand."""
    sitzung = _holen(sitzung_id)
    with sitzung.sperre:
        zeilen = [(n, t) for (n, t) in sitzung.puffer if n > max(0, seit)]
        sitzung.letzte = time.monotonic()
        code = sitzung.prozess.poll()
        return {
            "id": sitzung.id,
            "programm": sitzung.programm,
            "zeilen": [{"nr": n, "text": t} for n, t in zeilen],
            "naechste": sitzung.naechste,
            "laeuft": code is None,
            "exitcode": code,
            "fertig": sitzung.fertig,
            "ausgabe": bool(sitzung.bild) or bool(sitzung.puffer),
            "fehler": sitzung.fehler,
            **({"bild": sitzung.bild} if sitzung.bild is not None and (not seit or sitzung.naechste - 1 > seit) else {}),
        }


_TASTEN = {"ArrowUp": "\x1b[A", "ArrowDown": "\x1b[B", "ArrowRight": "\x1b[C",
           "ArrowLeft": "\x1b[D", "Escape": "\x1b", "Enter": "\r", "Tab": "\t", "Ctrl+C": "\x03"}


def schreibe(sitzung_id: str, text: str, taste: str = "") -> dict:
    sitzung = _holen(sitzung_id)
    if sitzung.prozess.poll() is not None:
        raise TerminalFehler("Sitzung ist beendet.")
    if not isinstance(text, str) or "\x00" in text:
        raise TerminalFehler("Ungueltige Eingabe.")
    if taste and (taste not in _TASTEN or text or sitzung.bild is None):
        raise TerminalFehler("Taste nicht verfügbar.")
    if sitzung.bild is not None:
        if any(ord(c) < 32 or ord(c) == 127 for c in text):
            raise TerminalFehler("Ungültige Terminaleingabe.")
        try:
            sitzung.prozess.senden(_TASTEN[taste] if taste else text + "\r")
        except Exception as exc:
            raise TerminalFehler("Terminaleingabe fehlgeschlagen.") from exc
        return {"ok": True}
    try:
        sitzung.prozess.stdin.write(text + "\n")
        sitzung.prozess.stdin.flush()
    except (OSError, ValueError) as fehler:
        raise TerminalFehler(f"Eingabe nicht moeglich ({type(fehler).__name__}).") from fehler
    return {"ok": True}


def stoppe(sitzung_id: str) -> dict:
    # Die Zuordnung erst nach bestätigtem Ende freigeben.
    with _verwaltung:
        sitzung = _holen(sitzung_id)
        prozess = sitzung.prozess
        if prozess.poll() is None:
            try:
                prozess.terminate()
                prozess.wait(timeout=3)
            except (OSError, subprocess.TimeoutExpired):
                try:
                    prozess.kill()
                    prozess.wait(timeout=1)
                except (OSError, subprocess.TimeoutExpired):
                    if prozess.poll() is None:
                        raise TerminalFehler("Prozessende nicht bestätigt.") from None
        _sitzungen.pop(sitzung.id, None)
    return {"ok": True}


def sitzungen() -> list[dict]:
    return [{"id": s.id, "programm": s.programm, "laeuft": s.prozess.poll() is None} for s in _sitzungen.values()]


def _leerlauf_abbuen() -> None:
    jetzt = time.monotonic()
    for sitzung in list(_sitzungen.values()):
        if sitzung.prozess.poll() is not None and jetzt - sitzung.letzte > 30:
            with _verwaltung:
                _sitzungen.pop(sitzung.id, None)
        elif jetzt - sitzung.letzte > LEERLAUF_S:
            try:
                stoppe(sitzung.id)
            except TerminalFehler:
                pass


def alle_beenden() -> None:
    for sitzung_id in list(_sitzungen):
        try:
            stoppe(sitzung_id)
        except TerminalFehler:
            continue
