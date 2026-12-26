"""Lokaler Aktivierungsnachweis für automatische Übergaben an Codex."""
from __future__ import annotations

import json
import logging
import re
from collections.abc import Iterable
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timedelta, tzinfo
from hashlib import sha256
from pathlib import Path

from . import ack, assistent_vorgaenge as av, modi, protokoll, signale, vorgaenge, zustand

_LOG = logging.getLogger(__name__)
_NACHHOLEN = timedelta(minutes=60)
_NACHLAUF = timedelta(minutes=30)
_HASH = re.compile(r"[0-9a-f]{64}")


@dataclass(frozen=True)
class Beleg:
    thema: str
    thread: str
    versand: str
    hash: str
    queue: str | None = None
    aktiviert: str | None = None
    ack: str | None = None
    start: str | None = None


def _bindung(vorgang: av.Vorgang) -> tuple[str, str] | None:
    if getattr(vorgang, "ziel", None) != "codex" or not vorgang.automatik_id:
        return None
    chat = vorgang.nach_chat or {}
    thread = chat.get("kennung", "")
    versand = vorgang.zustellung_seit
    if (chat.get("werkzeug") != "codex" or not modi.VORGANG_ID_MUSTER.fullmatch(thread)
            or not modi.VORGANG_ID_MUSTER.fullmatch(vorgang.id)
            or not versand or signale._iso(versand) is None):
        return None
    return thread, versand


def _datei(vorgang: av.Vorgang) -> Path:
    return signale.daten_ordner() / "aktivierung" / f"{vorgang.id}.json"


def lesen(vorgang: av.Vorgang) -> Beleg | None:
    bindung = _bindung(vorgang)
    if bindung is None:
        return None
    try:
        roh = json.loads(_datei(vorgang).read_text(encoding="utf-8"))
        if not isinstance(roh, dict) or set(roh) != set(Beleg.__dataclass_fields__):
            return None
        beleg = Beleg(**roh)
    except (OSError, ValueError, TypeError):
        return None
    if (beleg.thema != vorgang.thema or (beleg.thread, beleg.versand) != bindung
            or not isinstance(beleg.hash, str) or not _HASH.fullmatch(beleg.hash)):
        return None
    versand = signale._iso(beleg.versand)
    for zeit in (beleg.queue, beleg.aktiviert, beleg.ack, beleg.start):
        if zeit is not None:
            wert = signale._iso(zeit)
            if wert is None or wert < versand:
                return None
    if beleg.start is not None and (beleg.ack is None or signale._iso(beleg.start) < signale._iso(beleg.ack)):
        return None
    return beleg


def _speichern(vorgang: av.Vorgang, beleg: Beleg) -> None:
    signale._atomar_schreiben(_datei(vorgang), json.dumps(asdict(beleg)))


def anlegen(vorgang: av.Vorgang, text: str) -> None:
    bindung = _bindung(vorgang)
    if bindung is None:
        return
    try:
        with zustand.thema_sperre(vorgang.thema, blockierend=True, frist=av.THEMENSPERRE_FRIST) as frei:
            if frei and not _datei(vorgang).exists():
                _speichern(vorgang, Beleg(vorgang.thema, *bindung, sha256(text.strip().encode("utf-8")).hexdigest()))
    except (OSError, zustand.SperrFehler) as fehler:
        _LOG.warning("Aktivierungsbeleg konnte nicht angelegt werden (%s)", type(fehler).__name__)


def queue_bestaetigen(vorgang: av.Vorgang, zeit: datetime) -> None:
    if _bindung(vorgang) is None:
        return
    try:
        with zustand.thema_sperre(vorgang.thema, blockierend=True, frist=av.THEMENSPERRE_FRIST) as frei:
            beleg = lesen(vorgang) if frei else None
            if beleg is not None and beleg.queue is None and zeit >= signale._iso(beleg.versand):
                _speichern(vorgang, replace(beleg, queue=zeit.isoformat()))
    except (OSError, zustand.SperrFehler) as fehler:
        _LOG.warning("Queue-Beleg konnte nicht geschrieben werden (%s)", type(fehler).__name__)


@dataclass(frozen=True)
class BelegFund:
    vorgang: av.Vorgang
    gelesen: Beleg
    zeiten: dict[str, str]


def suchen(vorgang: av.Vorgang, ordner: Path | None = None) -> BelegFund | None:
    """Liest das Chatprotokoll, ohne die Themensperre zu halten."""
    try:
        beleg = lesen(vorgang)
        if beleg is None or all((beleg.aktiviert, beleg.ack, beleg.start)):
            return None
        funde = ack.aktivierungszeiten(vorgang.id, beleg.thread, signale._iso(beleg.versand),
                                      beleg.hash, ordner=ordner, start_ab=signale._iso(beleg.ack))
        zeiten = {feld: zeit.isoformat() for feld, zeit in zip(("aktiviert", "ack", "start"), funde)
                  if zeit is not None and getattr(beleg, feld) is None}
        return BelegFund(vorgang, beleg, zeiten) if zeiten else None
    except Exception as fehler:  # noqa: BLE001 - beobachtender Pfad, Quittung bleibt möglich
        _LOG.warning("Aktivierungsbeleg konnte nicht gelesen werden (%s)", type(fehler).__name__)
        return None


def fortschreiben_gesperrt(vorgang: av.Vorgang, fund: BelegFund) -> bool:
    """Speichert nur bei passendem Vorgang und der weiterhin gültigen Belegfassung."""
    try:
        if vorgang != fund.vorgang or lesen(vorgang) != fund.gelesen:
            return False
        _speichern(vorgang, replace(fund.gelesen, **fund.zeiten))
    except Exception as fehler:  # noqa: BLE001 - Anzeige darf weder Versand noch Quittung verhindern
        _LOG.warning("Aktivierungsbeleg konnte nicht fortgeschrieben werden (%s)", type(fehler).__name__)
        return False

    log_namen = {"aktiviert": "aktiviert", "ack": "ack_beleg", "start": "arbeit_begonnen"}
    for feld, zeit in fund.zeiten.items():
        try:
            protokoll.schreiben(vorgang.id, vorgang.thema, log_namen[feld], zeit)
        except Exception as fehler:  # noqa: BLE001 - Belegdatei bleibt maßgeblich
            _LOG.warning("Aktivierungsprotokoll konnte nicht geschrieben werden (%s)", type(fehler).__name__)
    return True


def sichtbar(vorgang: av.Vorgang, jetzt: datetime) -> bool:
    if vorgang.phase != "bestaetigt" or _bindung(vorgang) is None:
        return False
    zeit = signale._iso(vorgang.zeit)
    return zeit is not None and timedelta(0) <= jetzt - zeit <= _NACHLAUF


def _im_takt(vorgang: av.Vorgang, jetzt: datetime) -> bool:
    if vorgang.phase in av.AUTOMATIK_BESTAETIGBAR:
        return True
    zeit = signale._iso(vorgang.zeit)
    return vorgang.phase == "bestaetigt" and zeit is not None and timedelta(0) <= jetzt - zeit <= _NACHHOLEN


def takt(vorgaenge: Iterable[av.Vorgang], jetzt: datetime) -> bool:
    geaendert = False
    for vorgang in vorgaenge:
        if not _im_takt(vorgang, jetzt):
            continue
        fund = suchen(vorgang)
        if fund is None:
            continue
        try:
            with zustand.thema_sperre(vorgang.thema) as frei:
                aktuell = av.finden(vorgang.id) if frei else None
                if aktuell is not None and _im_takt(aktuell, jetzt):
                    geaendert |= fortschreiben_gesperrt(aktuell, fund)
        except (OSError, av.AssistentFehler, zustand.SperrFehler) as fehler:
            _LOG.warning("Aktivierungsnachweis nicht prüfbar (%s)", type(fehler).__name__)
    return geaendert


def status(vorgang: av.Vorgang, beleg: Beleg | None, jetzt: datetime, zone: tzinfo | None = None, *,
           kompakt: bool = False) -> str:
    """Kreis und Klartext: hell und gefüllt erst bei nachgewiesenem Arbeitsbeginn."""
    if vorgang.phase not in (*av.AUTOMATIK_BESTAETIGBAR, "bestaetigt"):
        return ""
    quittiert = "◕ Quittiert · Start offen" if kompakt else "◕ Übernahme bestätigt · Arbeitsbeginn offen"
    if beleg is None:
        return quittiert if sichtbar(vorgang, jetzt) else ""
    if vorgang.phase == "bestaetigt":
        if beleg.ack and beleg.start:
            start = signale._iso(beleg.start).astimezone(zone).strftime("%H:%M")
            return f"● Arbeit begonnen {start}"
        return quittiert
    if beleg.aktiviert:
        return "◑ Im Chat · Quittung offen" if kompakt else "◑ Im Chat aktiviert · Übernahme offen"
    if beleg.queue:
        if getattr(vorgang, "fehler", None) == "Weckung unbestätigt":
            return "○ Weckung unbestätigt" if kompakt else "○ Eingereiht · Weckung unbestätigt"
        if vorgang.phase == vorgaenge.WARTET_AUF_WECKUNG:
            return "○ Wartet auf Weckung" if kompakt else "○ Nachricht eingereiht · wartet auf Weckung"
        if jetzt - signale._iso(beleg.queue) >= timedelta(minutes=ack.BESTAETIGUNG_NACH_MINUTEN):
            return ("○ Codex-Chat prüfen" if kompakt
                    else "○ Aktivierung noch nicht nachgewiesen – Codex-Chat prüfen")
        return "○ In Warteschlange" if kompakt else "○ In Warteschlange · Aktivierung noch nicht nachgewiesen"
    return ""
