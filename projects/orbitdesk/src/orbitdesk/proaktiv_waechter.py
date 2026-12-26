"""Proaktiver Chat-Wächter („Blauer Punkt“) für Orbi 2.0.

Überwacht eindeutig gebundene `(thema, harness, sitzung_id)`-Sitzungen auf Zustandswechsel
(`rechnet -> bereit` oder `rechnet -> inaktiv`) im Arbeitsspeicher:
- Jede abgeschlossene Arbeitsrunde wird genau einmal gemeldet (kein Polling-Spam).
- Erst ein erneutes `rechnet` schaltet die nächste Meldung scharf.
- Als sensibel markierte Themen (`ist_sensibles_thema`) lesen KEINE Inhalte oder Gedanken;
  gemeldet wird ausschließlich das Status-Metadatum („<Thema> in <Harness> ist fertig und wartet auf dich.“) –
  ohne Inhalte und ohne wiederholten Datenschutz-Hinweis (Wunsch 09.12.).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable

from . import chat_inspektor


StatusFn = Callable[[str, str], dict[str, Any]]
StandFn = Callable[..., dict[str, Any]]


def _fertig_meldung(thema: str, harness: str) -> str:
    """Ruhige Fertig-Meldung für sensible Themen: nur Status-Metadaten, keine Inhalte, kein Datenschutz-Vortrag."""
    name = str(harness or "").strip()
    name = "Claude Code" if name.lower() == "claude" else (name or "einem Chat")
    return f"{thema} in {name} ist fertig und wartet auf dich."


@dataclass(frozen=True)
class ProaktivEreignis:
    """Einmaliges Ereignis, sobald ein gebundener Chat auf Feedback/Entscheidung wartet."""

    thema: str
    harness: str
    sitzung_id: str
    status: str
    sensibel: bool
    hat_rueckfrage: bool
    meldung: str
    zeit: str


def soll_sprechen(modus: str, *, mikro_aktiv: bool = False, spricht_gerade: bool = False) -> bool:
    """True nur im `voice`-Modus, wenn weder das Mikrofon aktiv ist noch Orbi bereits spricht."""
    return modus == "voice" and not mikro_aktiv and not spricht_gerade


class ProaktivWaechter:
    """Erkennt abgeschlossene Arbeitsrunden (`rechnet -> bereit|inaktiv`) ohne Wiederholungs-Spam."""

    def __init__(self) -> None:
        self._letzter_status: dict[tuple[str, str], str] = {}
        self._gemeldet: set[tuple[str, str]] = set()

    def zuruecksetzen(self) -> None:
        self._letzter_status.clear()
        self._gemeldet.clear()

    def pruefen(
        self,
        bindungen: list[tuple[str, str, str]] | None = None,
        *,
        status_fn: StatusFn | None = None,
        stand_fn: StandFn | None = None,
    ) -> list[ProaktivEreignis]:
        """Prüft gebundene Sitzungen und gibt neu ausgelöste Blauer-Punkt-Ereignisse zurück."""
        ziele = bindungen if bindungen is not None else chat_inspektor.gebundene_sitzungen()
        status_lesen = status_fn or chat_inspektor.agent_ausfuehrungs_status
        stand_lesen = stand_fn or chat_inspektor.sitzung_letzter_stand
        jetzt_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")
        ereignisse: list[ProaktivEreignis] = []

        for thema, harness, sitzung_id in ziele:
            schluessel = (harness, sitzung_id)
            sensibel = chat_inspektor.ist_sensibles_thema(thema)
            try:
                if status_fn is None:
                    st = chat_inspektor.agent_ausfuehrungs_status(harness, sitzung_id, thema=thema)
                else:
                    st = status_fn(harness, sitzung_id)
            except Exception:
                continue
            status = str((st or {}).get("status") or "inaktiv")
            vorher = self._letzter_status.get(schluessel)
            self._letzter_status[schluessel] = status

            if status == "rechnet":
                # Neue Rechenrunde startet -> nächste Fertig-Meldung wieder erlauben.
                self._gemeldet.discard(schluessel)
                continue

            if vorher != "rechnet" or status not in ("bereit", "inaktiv"):
                continue
            if schluessel in self._gemeldet:
                continue
            self._gemeldet.add(schluessel)

            if sensibel:
                # Strenge Datenschutzgrenze: für sensible Themen niemals stand_lesen aufrufen.
                meldung = _fertig_meldung(thema, harness)
                ereignisse.append(
                    ProaktivEreignis(
                        thema=thema,
                        harness=harness,
                        sitzung_id=sitzung_id,
                        status=status,
                        sensibel=True,
                        hat_rueckfrage=False,
                        meldung=meldung,
                        zeit=str((st or {}).get("zeit") or jetzt_iso),
                    )
                )
                continue

            try:
                stand = stand_lesen(harness, sitzung_id, thema=thema)
            except Exception:
                stand = {}
            if stand.get("sensibel"):
                meldung = _fertig_meldung(thema, harness)
                hat_rueckfrage = False
                ist_sensibel = True
            else:
                ist_sensibel = False
                hat_rueckfrage = bool(stand.get("hat_rueckfrage"))
                kurz = str(stand.get("kurzfassung") or "").strip()
                h_name = str(stand.get("harness") or harness)
                if hat_rueckfrage:
                    meldung = (
                        f"{thema} in {h_name} hat eine Rückfrage: {kurz}"
                        if kurz
                        else f"{thema} in {h_name} wartet auf deine Entscheidung."
                    )
                else:
                    meldung = (
                        f"{thema} in {h_name} ist bereit: {kurz}"
                        if kurz
                        else f"{thema} in {h_name} hat seine Aufgabe beendet und wartet auf Rückmeldung."
                    )
            ereignisse.append(
                ProaktivEreignis(
                    thema=thema,
                    harness=harness,
                    sitzung_id=sitzung_id,
                    status=status,
                    sensibel=ist_sensibel,
                    hat_rueckfrage=hat_rueckfrage,
                    meldung=meldung,
                    zeit=str((st or {}).get("zeit") or jetzt_iso),
                )
            )

        return ereignisse
