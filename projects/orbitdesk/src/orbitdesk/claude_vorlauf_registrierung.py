"""SessionStart-Registrierung für ein bereits abgelegtes Claude-Vorlaufsignal.

Die Registrierung bindet nur eine exakt bestätigte lokale Claude-CLI-Sitzung an
ihren stabilen `wake.json`-Pfad. Sie erzeugt weder ein Signal noch einen
Fortsetzungspunkt und gilt nicht als Empfangsquittung.
"""
from __future__ import annotations

import json
import os
import uuid
from pathlib import Path

from . import auftraege, chat_zuordnung, modi, paare

MAX_EINGABE = 1_000_000
KONTEXT = (
    "Sichere den technischen Fortsetzungspunkt für Thema {thema} an einer sicheren natürlichen "
    "Arbeitsgrenze. Unterbrich keinen laufenden Arbeitsschritt. Lies und aktualisiere dafür die "
    "laufende Übergabe `{laufend}` mit technischem Stand, offenen Schritten und Prüfergebnissen. "
    "Prüfe vor dem Schreiben Besitz und aktuellen HEAD. Nur diese bestätigte Quellsitzung setzt "
    "nach einem konsistenten Punkt die Kopfzeile `Übergabebereit: ja · <UTC-Zeit> · <HEAD-Kurzform>`. "
    "Danach keine neue Änderung, bevor Besitz und Übergabestatus erneut geprüft sind. Die "
    "SessionStart-Registrierung selbst ist weder Fortsetzungspunkt noch Zustellquittung."
)


def _kanonische_uuid(wert: object) -> str | None:
    if not isinstance(wert, str):
        return None
    try:
        kanonisch = str(uuid.UUID(wert))
    except (ValueError, AttributeError, TypeError):
        return None
    return kanonisch if wert == kanonisch else None


def _repo_pfad(wert: object, repo: Path | None) -> Path | None:
    if not isinstance(wert, str) or not wert:
        return None
    try:
        erhalten = Path(wert).resolve(strict=True)
        erwartet = (repo or auftraege.basis()).resolve(strict=True)
    except (OSError, RuntimeError, ValueError):
        return None
    if not erhalten.is_dir() or not erwartet.is_dir():
        return None
    if os.path.normcase(os.path.normpath(str(erhalten))) != os.path.normcase(os.path.normpath(str(erwartet))):
        return None
    return erwartet


def _create_once(pfad: Path, inhalt: bytes) -> bool:
    """Datei ohne Überschreiben anlegen; ein existierender Inhalt muss bytegenau dem Soll entsprechen."""
    try:
        if pfad.is_symlink():
            return False
        datei = os.open(pfad, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        try:
            return pfad.is_file() and not pfad.is_symlink() and pfad.read_bytes() == inhalt
        except OSError:
            return False
    except OSError:
        return False
    try:
        with os.fdopen(datei, "wb") as ausgabe:
            ausgabe.write(inhalt)
            ausgabe.flush()
            os.fsync(ausgabe.fileno())
        return True
    except OSError:
        try:
            pfad.unlink(missing_ok=True)
        except OSError:
            pass
        return False


def _ensure_sentinel(pfad: Path, inhalt: bytes) -> bool:
    """Leeren Watch-Ort nur bei Fehlen anlegen; ein späteres echtes Signal bleibt unberührt."""
    try:
        if pfad.is_symlink():
            return False
        if pfad.exists():
            return pfad.is_file()
    except OSError:
        return False
    if _create_once(pfad, inhalt):
        return True
    try:
        return pfad.is_file() and not pfad.is_symlink()
    except OSError:
        return False


def registrieren(eingabe: bytes, *, repo: Path | None = None) -> dict[str, object] | None:
    """Gibt Claude-SessionStart-Hook-JSON mit genau einem absoluten Watchpfad aus, sonst `None`.

    Es werden ausschließlich Hook-Metadaten sowie lokale, ausdrücklich bestätigte
    Zuordnungs-, Paar-, Besitzer- und Wake-Daten geprüft. Fehler führen zur Ablehnung.
    """
    try:
        if len(eingabe) > MAX_EINGABE:
            return None
        ereignis = json.loads(eingabe.decode("utf-8"))
        if not isinstance(ereignis, dict) or ereignis.get("hook_event_name") != "SessionStart":
            return None
        sitzung = _kanonische_uuid(ereignis.get("session_id"))
        if sitzung is None or ereignis.get("source") not in ("startup", "resume"):
            return None
        repo_pfad = _repo_pfad(ereignis.get("cwd"), repo)
        if repo_pfad is None:
            return None

        zuordnungen = chat_zuordnung.zuordnung_lesen()
        thema = zuordnungen.get(f"claude:{sitzung}")
        if not isinstance(thema, str):
            return None
        passende_paare = [p for p in paare.lesen() if p.thema == thema]
        if len(passende_paare) != 1 or not passende_paare[0].aktiv:
            return None
        paar = passende_paare[0]
        bestaetigtes_paar, master_datei = modi._paar_pruefen(thema, repo_pfad, laufend=paar.laufend)
        if bestaetigtes_paar != paar or master_datei is None or modi._besitzer_lesen(master_datei) != "claude":
            return None

        ordner = auftraege.ordner(sitzung)
        wurzel_pf = auftraege.wurzel()
        wurzel_pf.mkdir(parents=True, exist_ok=True)
        wurzel = wurzel_pf.resolve(strict=True)
        try:
            ordner.mkdir(parents=True, exist_ok=True)
            ordner_voll = ordner.resolve(strict=True)
        except (OSError, RuntimeError):
            return None
        if not ordner_voll.is_relative_to(wurzel):
            return None
        signalpfad = ordner_voll / "wake.json"
        marker_pfad = ordner_voll / "registrierung.json"
        absolut = signalpfad.resolve(strict=False)
        if not absolut.is_relative_to(wurzel):
            return None
        signal = json.dumps({"version": 1, "sitzung": sitzung, "registered": True},
                            separators=(",", ":")).encode("utf-8")
        marker = json.dumps({"sitzung": sitzung, "repo": str(repo_pfad), "thema": thema,
                             "signal_path": str(absolut)}, separators=(",", ":")).encode("utf-8")
        # Der Watch-Sentinel ist kein Vorbereitungsauftrag oder Receipt. Zuerst Signalpfad sichern,
        # danach die lokale Herkunftsmarke anlegen, die der FileChanged-Claim frisch prüft.
        if not _create_once(marker_pfad, marker) or not _ensure_sentinel(signalpfad, signal):
            return None
        return {"hookSpecificOutput": {
            "hookEventName": "SessionStart",
            "watchPaths": [str(absolut)],
            "additionalContext": KONTEXT.format(thema=thema, laufend=paar.laufend),
        }}
    except Exception:
        return None
