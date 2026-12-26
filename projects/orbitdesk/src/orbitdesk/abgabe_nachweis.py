"""Lesender Nachweis, dass der alte Master seinen aktuellen Schritt abgegeben hat."""
from __future__ import annotations

import hashlib
import re
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable


class NachweisFehler(Exception):
    """Abgabe ist technisch nicht hinreichend nachgewiesen."""


Git = Callable[[Path, list[str]], str]


@dataclass(frozen=True)
class Nachweis:
    head: str
    kopfzeit: str
    datei_sha256: str
    geprueft_zeit: str
    ausnahme_alter: bool = False
    besitz_zeit: str | None = None

    def als_dict(self) -> dict[str, object]:
        daten: dict[str, object] = asdict(self)
        if not self.ausnahme_alter:        # ohne genutzte Ausnahme bleibt der Beleg wie bisher
            del daten["ausnahme_alter"], daten["besitz_zeit"]
        return daten


def _utc(wert: datetime) -> datetime:
    return wert.replace(tzinfo=timezone.utc) if wert.tzinfo is None else wert.astimezone(timezone.utc)


def pruefen(thema: str, vorgang: object, repo: Path | None, jetzt: datetime, *, git: Git | None = None,
            vorab: bool = False, vor: datetime | None = None, head: str | None = None,
            ohne_paar: bool = False, ohne_altersgrenze_ab: datetime | None = None) -> Nachweis:
    """Prüft Kopfzeit, HEAD und Inhaltsfingerabdruck der registrierten laufenden Übergabe.

    `vorab=True` erlaubt einen **vor dem Limit gesicherten** Punkt (Automatik): dann entfällt der Bezug auf einen
    Abgabeauftrag (`abgabe_seit`); `vor` verlangt zusätzlich eine Kopfzeit **älter** als diese Zeit
    (Reservierungsbeginn). `head` ersetzt das Lesen von Git (frisch gelesener HEAD des Aufrufers).
    `ohne_paar=True` unterstützt auch reine Profilthemen ohne Codex-Paar (Übergabedatei im Hauptbaum).
    `ohne_altersgrenze_ab` (Ausnahme „toter Vorbesitzer“): statt der 2-h-Grenze muss die Kopfzeile jünger als dieser
    Besitzbeginn sein (gilt nur für Kopfzeilen älter als 2 h); der Themenpfad-Arbeitsbaum muss auch beim exakten Treffer sauber sein. Der Nachweis trägt dann
    `ausnahme_alter: true` und `besitz_zeit`.
    """
    from . import automatik, modi, paare, uebergabe

    try:
        paar, master_datei = modi._paar_pruefen(thema, repo, ohne_paar=ohne_paar)
        if paar is not None:
            wurzel = Path(repo).resolve() if repo is not None else uebergabe.repo_wurzel().resolve()
            laufend_rel = paar.laufend
        elif ohne_paar and master_datei is not None:
            wurzel = modi._hauptbaum(repo).resolve()
            laufend_rel = paare.laufend_bilden(thema)
        else:
            raise NachweisFehler("Laufende Übergabe ist nicht registriert")
        laufend = (wurzel / laufend_rel).resolve()
        if not laufend.is_relative_to(wurzel):
            raise NachweisFehler("Laufende Übergabe liegt außerhalb des Repositorys")
        daten = laufend.read_bytes()
        kopf = automatik.kopfzeile_lesen(laufend)
        if laufend.read_bytes() != daten:
            raise NachweisFehler("Laufende Übergabe änderte sich während der Prüfung")
        if head is None:
            head = automatik.kopf_hash(wurzel, git)
    except NachweisFehler:
        raise
    except Exception as fehler:
        raise NachweisFehler("Laufende Übergabe oder Repository ist nicht prüfbar") from fehler
    if kopf is None:
        raise NachweisFehler("Übergabekopf fehlt oder ist ungültig")
    bereit, kopfzeit, kurz = kopf
    zeit = _utc(jetzt)
    kopfzeit = _utc(kopfzeit)
    if bereit != "ja":
        raise NachweisFehler("Übergabekopf bestätigt keine Abgabe")
    alt = zeit - kopfzeit > automatik.FRIST_KOPFZEILE
    if kopfzeit > zeit or (alt and (ohne_altersgrenze_ab is None or kopfzeit <= _utc(ohne_altersgrenze_ab))):
        raise NachweisFehler("Übergabekopf ist zeitlich nicht aktuell")
    if vorab:
        if vor is not None and kopfzeit >= _utc(vor):
            raise NachweisFehler("Übergabekopf stammt nicht aus der Zeit vor der Reservierung")
    else:
        seit_roh = getattr(vorgang, "abgabe_seit", None)
        try:
            seit = datetime.fromisoformat(str(seit_roh).replace("Z", "+00:00"))
        except (TypeError, ValueError) as fehler:
            raise NachweisFehler("Abgabeauftrag hat keine prüfbare Anfragezeit") from fehler
        if kopfzeit < _utc(seit):
            raise NachweisFehler("Übergabekopf wurde vor diesem Abgabeauftrag erstellt")
    if not head or not re.fullmatch(r"[0-9a-fA-F]{40}|[0-9a-fA-F]{64}", head):
        raise NachweisFehler("Übergabekopf gehört nicht zum aktuellen Repository-Stand")
    gepruefter_head = automatik.kopf_commit_passt(kurz, head, thema=thema, repo=wurzel, git=git,
                                                  sauber_pflicht=alt and ohne_altersgrenze_ab is not None)
    if not gepruefter_head or not re.fullmatch(r"[0-9a-fA-F]{40}|[0-9a-fA-F]{64}", gepruefter_head):
        raise NachweisFehler("Übergabekopf gehört nicht zum aktuellen Repository-Stand")
    if ohne_altersgrenze_ab is not None and alt:
        return Nachweis(gepruefter_head, kopfzeit.isoformat(), hashlib.sha256(daten).hexdigest(), zeit.isoformat(),
                        True, _utc(ohne_altersgrenze_ab).isoformat())
    return Nachweis(gepruefter_head, kopfzeit.isoformat(), hashlib.sha256(daten).hexdigest(), zeit.isoformat())


def passt(vorgang: object, neu: Nachweis) -> bool:
    """Vergleicht den gespeicherten Beleg mit dem erneuten lesenden Prüfergebnis."""
    alt = getattr(vorgang, "abgabe_nachweis", None)
    neu_dict = neu.als_dict()
    return (isinstance(alt, dict)
            and all(alt.get(k) == neu_dict[k] for k in ("head", "kopfzeit", "datei_sha256")))
