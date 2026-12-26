"""Master folgt der aktiven Sitzung (Issue #265).

Nur bestätigte Sitzungen aus dem Status-Register zählen: Zustand „arbeitet", Zeit innerhalb von fünf Minuten
(plus Uhrtoleranz), ein einziges Werkzeug. Mehrere verschiedene Werkzeuge gelten als unklar (kein Wechsel).
Sensible Themen sind hart gesperrt. Der Wechsel läuft als **ein** `modi.master_setzen_wenn`-Aufruf unter der
Themensperre; die Prüffunktion liest dort Profil, Sperrliste und offene Wechselvorgänge. Rückgängig nutzt
denselben Weg und ist an den Hash der gespeicherten Profilzeile gebunden.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import anzeige, assistent_vorgaenge as wechsel, modi, protokoll, signale

FRIST_FRISCH = timedelta(minutes=5)
UHRTOLERANZ = timedelta(seconds=5)
ROLLEN = ("claude", "codex", "agy", "hermes")
VORGANG = "master-folgt"
NOTIZ_DATEI = "master_folgt.json"


def notiz_datei() -> Path:
    return signale.daten_ordner() / NOTIZ_DATEI


def kandidat(thema: str, sitzungen, jetzt: datetime):
    """Jüngste eindeutige „arbeitet"-Sitzung des Themas oder `None` (alt, ruhend, unklar)."""
    passend = []
    for sitzung in sitzungen:
        if getattr(sitzung, "thema", None) != thema:
            continue
        if getattr(sitzung, "zustand", "") != "arbeitet":
            continue
        if getattr(sitzung, "werkzeug", None) not in ROLLEN:
            continue
        zeit = getattr(sitzung, "zeit", None)
        if not isinstance(zeit, datetime) or zeit.tzinfo is None:
            continue
        if not -UHRTOLERANZ <= jetzt - zeit <= FRIST_FRISCH:
            continue
        passend.append(sitzung)
    if not passend or len({getattr(s, "werkzeug") for s in passend}) != 1:
        return None
    return max(passend, key=lambda s: s.zeit)


def _offene_wechsel(thema: str) -> bool:
    try:
        return any(v.thema == thema and v.phase not in wechsel.ENDGUELTIG
                   for v in wechsel.lesen_geprueft())
    except Exception:  # noqa: BLE001 - nicht prüfbar heißt: nicht umschalten
        return True


def _themen_roh() -> dict:
    try:
        roh = json.loads(modi.datei().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    themen = roh.get("themen") if isinstance(roh, dict) else None
    return themen if isinstance(themen, dict) else {}


def _profil_sha(thema: str) -> str | None:
    """Hash der tatsächlich gespeicherten Profilzeile (kanonisch serialisiert)."""
    eintrag = _themen_roh().get(thema)
    if not isinstance(eintrag, dict):
        return None
    return hashlib.sha256(json.dumps(eintrag, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def _notizen() -> dict:
    try:
        roh = json.loads(notiz_datei().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return roh if isinstance(roh, dict) else {}


def _notiz_schreiben(thema: str, alt: str, neu: str, sha: str, zeit: str) -> None:
    daten = _notizen()
    daten[thema] = {"alt": alt, "neu": neu, "profil_sha": sha, "zeit": zeit}
    signale._atomar_schreiben(notiz_datei(), json.dumps(daten, ensure_ascii=False, indent=2))


def _notiz_entfernen(thema: str) -> None:
    daten = _notizen()
    if daten.pop(thema, None) is not None:
        signale._atomar_schreiben(notiz_datei(), json.dumps(daten, ensure_ascii=False, indent=2))


def _wechseln(thema: str, sitzung, repo: Path | None):
    """Ein Wechsel als einzelner gesperrter Aufruf; die Prüfung läuft innerhalb der Themensperre."""
    alt_merker: dict[str, str] = {}

    def pruefung(profil: modi.Profil, besitzer: str, zwischenziel: str | None) -> bool:
        if thema in anzeige.sensible_themen_lesen():
            return False
        if profil.master == sitzung.werkzeug:
            return False
        if _offene_wechsel(thema):
            return False
        alt_merker["alt"] = profil.master
        return True

    neu = modi.master_setzen_wenn(thema, sitzung.werkzeug, pruefung, repo=repo)
    if neu is None:
        return None
    sha = _profil_sha(thema)
    alt = alt_merker.get("alt", "")
    if sha is not None:
        _notiz_schreiben(thema, alt, sitzung.werkzeug, sha, datetime.now(timezone.utc).isoformat())
    protokoll.schreiben(VORGANG, thema, "master_folgt",
                        f"{alt} -> {sitzung.werkzeug} ({sitzung.werkzeug}, {sitzung.zeit.isoformat()})")
    return (thema, alt, sitzung.werkzeug)


def anwenden(jetzt: datetime | None = None, sitzungen=None, repo: Path | None = None) -> list[tuple[str, str, str]]:
    """Führt je Thema höchstens einen Wechsel aus; gibt die vollzogenen Wechsel zurück."""
    if not anzeige.master_folgt_lesen():
        return []
    jetzt = jetzt or datetime.now(timezone.utc)
    sitzungen = sitzungen if sitzungen is not None else _sitzungen()
    try:
        profile = modi.lesen()
    except Exception:  # noqa: BLE001 - unlesbare Modusdatei: nichts schalten
        return []
    gesperrt = anzeige.sensible_themen_lesen()
    ergebnis: list[tuple[str, str, str]] = []
    for thema in sorted(profile):
        if thema in gesperrt:
            continue
        sitzung = kandidat(thema, sitzungen, jetzt)
        if sitzung is None or sitzung.werkzeug == profile[thema].master:
            continue
        try:
            gewechselt = _wechseln(thema, sitzung, repo)
        except Exception:  # noqa: BLE001 - eine Panne stoppt die anderen Themen nicht
            continue
        if gewechselt is not None:
            ergebnis.append(gewechselt)
    return ergebnis


def _sitzungen():
    from . import kurz

    return kurz._sitzungen()


def rueckgaengig(thema: str | None = None) -> str:
    """Setzt den letzten Automatikwechsel zurück — nur bei unverändertem Profil und ohne offenen Wechsel."""
    daten = _notizen()
    if thema is None:
        if not daten:
            return "kein Automatikwechsel vermerkt"
        thema = max(daten, key=lambda t: str(daten[t].get("zeit", "")))
    eintrag = daten.get(thema)
    if not isinstance(eintrag, dict):
        return "kein Automatikwechsel vermerkt"
    alt, neu, sha = eintrag.get("alt"), eintrag.get("neu"), eintrag.get("profil_sha")
    if alt not in ROLLEN or neu not in ROLLEN or not isinstance(sha, str):
        return "Notiz unbrauchbar"

    def pruefung(profil: modi.Profil, besitzer: str, zwischenziel: str | None) -> bool:
        return (profil.master == neu and _profil_sha(thema) == sha and not _offene_wechsel(thema))

    try:
        ergebnis = modi.master_setzen_wenn(thema, alt, pruefung)
    except Exception:  # noqa: BLE001 - Rückgängig scheitert still, nichts geschrieben
        return "Rückgängig nicht möglich"
    if ergebnis is None:
        return "Rückgängig nicht möglich, Profil wurde zwischenzeitlich geändert"
    _notiz_entfernen(thema)
    protokoll.schreiben(VORGANG, thema, "master_folgt_rueck", f"{neu} -> {alt}")
    return "ok"
