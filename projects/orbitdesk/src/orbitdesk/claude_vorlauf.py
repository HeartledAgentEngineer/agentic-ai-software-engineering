"""Lokale, einmalige Vorbereitung eines Claude-Fortsetzungspunkts."""
from __future__ import annotations

import hashlib
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

from . import (auftraege, automatik, besitz, chat_register, chat_zuordnung, modi, paare,
               signale, uebergabe, zustand)

VORLAUF = 5
DATEI_FELDER = {"id", "thema", "sitzung", "reset", "status"}
ID_MUSTER = re.compile(r"prep-[0-9a-f]{24}")


def signalpfad(sitzung: str) -> Path:
    """Stabiler, sitzungsgebundener FileChanged-Pfad im normalen Auftragsordner."""
    return auftraege.ordner(sitzung) / "wake.json"


def _id(thema: str, reset: datetime, sitzung: str) -> str:
    material = "\0".join((thema, reset.astimezone(timezone.utc).isoformat(), sitzung))
    return "prep-" + hashlib.sha256(material.encode("utf-8")).hexdigest()[:24]


def _statuspfad(sitzung: str, auftrag_id: str) -> Path:
    return auftraege.ordner(sitzung) / f"{auftrag_id}.state.json"


def _status_schreiben(pfad: Path, roh: dict[str, str]) -> None:
    signale._atomar_schreiben(pfad, json.dumps(roh, ensure_ascii=False, sort_keys=True))


def _quelle_pruefen(thema: str, mapping: dict[str, str], registrierung: chat_register.Ergebnis) -> str | None:
    sitzungen = [key.split(":", 1)[1] for key, value in mapping.items()
                 if key.startswith("claude:") and value == thema]
    if len(sitzungen) != 1:
        return None
    sitzung = sitzungen[0]
    treffer = [c for c in registrierung.chats if c.werkzeug == "claude" and c.kennung == sitzung
               and c.quelle == "claude-cli"]
    return sitzung if len(treffer) == 1 else None


def _bereit(repo: Path, paar: paare.Paar, jetzt: datetime) -> bool:
    head = automatik.kopf_hash(repo)
    if not head:
        raise ValueError("HEAD nicht prüfbar")
    return automatik.uebergabepunkt(repo / paar.laufend, head, jetzt, thema=paar.thema, repo=repo)[0]


def _claude_besitz_bestaetigt(repo: Path, paar: paare.Paar) -> bool:
    text = besitz.lesen(besitz.pfad(repo, paar.laufend))
    teile = text.split()
    return len(teile) >= 2 and teile[0] == besitz.CLAUDE and signale._iso(teile[1]) is not None


def _sitzung_ruht(sitzung: str) -> bool:
    from . import status
    stand = status.lesen("claude", sitzung)
    return stand is not None and stand[0] == status.RUHT


def _kandidat(thema: str, paar: paare.Paar, sitzung: str, fenster: str,
              messung: automatik.Messung, schwelle: int, jetzt: datetime,
              repo: Path) -> tuple[str, datetime] | None:
    if modi.profil(thema).master != modi.KONTINGENT:
        return None
    if not _claude_besitz_bestaetigt(repo, paar):
        return None
    passende = automatik.vorlauf_fenster(messung, schwelle, jetzt, VORLAUF)
    if fenster not in passende or _bereit(repo, paar, jetzt):
        return None
    f = messung.claude.fenster_nach_name(fenster)
    return (fenster, f.reset) if f is not None and f.reset is not None else None


def vorbereiten(jetzt: datetime | None = None, *, repo: Path | None = None,
                paar_liste: list[paare.Paar] | None = None,
                messung: automatik.Messung | None = None, schwelle: int | None = None,
                an: bool | None = None, mapping: dict[str, str] | None = None,
                registrierung: chat_register.Ergebnis | None = None) -> list[str]:
    """Legt je Fenster höchstens einen technischen Vorbereitungsauftrag ab; keine Modell-API."""
    jetzt = jetzt or datetime.now(timezone.utc)
    if an is None:
        from . import anzeige
        an = anzeige.automatik_an()
    if not an:
        return []
    if repo is None:
        repo = uebergabe.repo_wurzel()
    if schwelle is None:
        from . import anzeige
        schwelle = anzeige.schwelle()
    messung = messung or automatik.Messung(signale.claude_lesen(jetzt=jetzt), signale.codex_lesen(jetzt=jetzt))
    paare_aktiv = paare.aktive() if paar_liste is None else paar_liste
    mapping = chat_zuordnung.zuordnung_lesen() if mapping is None else mapping
    if registrierung is None:
        registrierung = chat_register.lesen(jetzt=jetzt)
    ergebnis: list[str] = []
    for paar in paare_aktiv:
        if not paar.aktiv:
            continue
        fenster_namen = automatik.vorlauf_fenster(messung, schwelle, jetzt, VORLAUF)[:1]
        if not fenster_namen:
            continue
        try:
            with zustand.thema_sperre(paar.thema) as erworben:
                if not erworben:
                    continue
                aktuell = next((p for p in paare.aktive() if p.thema == paar.thema and p == paar), None)
                if aktuell is None:
                    continue
                sitzung = _quelle_pruefen(paar.thema, chat_zuordnung.zuordnung_lesen(), registrierung)
                if sitzung is None:
                    continue
                for name in fenster_namen:
                    kandidat = _kandidat(paar.thema, paar, sitzung, name, messung, schwelle, jetzt, repo)
                    if kandidat is None:
                        continue
                    _, reset = kandidat
                    auftrag_id = _id(paar.thema, reset, sitzung)
                    zielordner = auftraege.ordner(sitzung)
                    zielordner.mkdir(parents=True, exist_ok=True)
                    statusdatei = _statuspfad(sitzung, auftrag_id)
                    bestehender_status = None
                    if statusdatei.exists():
                        try:
                            bestehender_status = json.loads(statusdatei.read_text(encoding="utf-8"))
                        except (OSError, ValueError):
                            continue
                        erwartet = {"id": auftrag_id, "thema": paar.thema, "sitzung": sitzung,
                                    "reset": reset.isoformat(), "status": "abgelegt"}
                        if bestehender_status != erwartet or not _auftrag_offen(sitzung, auftrag_id, paar.thema, repo):
                            continue
                    datei_rel = f".hermes/plans/claude-vorlauf-{auftrag_id}.md"
                    datei = repo / datei_rel
                    datei.parent.mkdir(parents=True, exist_ok=True)
                    auftragstext = ("# Technischer Fortsetzungspunkt\n\n"
                                    f"Bearbeite ausschließlich `{paar.laufend}`. An der nächsten sicheren "
                                    "Arbeitsgrenze den technischen Stand, offene Schritte und Prüfergebnisse "
                                    "dort knapp festhalten. Vor der Kopfzeile den aktuellen HEAD mit Git "
                                    "prüfen; nur wenn dieser Stand vollständig geprüft ist, die erste Zeile "
                                    "exakt als `Übergabebereit: ja · <UTC-ISO-Zeit> · <7–12 Hexzeichen des HEAD>` "
                                    "setzen. Bei offenen Änderungen/Tests keine Bereitschaft behaupten. "
                                    "Laufende Arbeit nicht unterbrechen.\n")
                    if datei.exists():
                        if datei.read_text(encoding="utf-8") != auftragstext:
                            continue
                    else:
                        try:
                            fd = os.open(datei, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o666)
                        except FileExistsError:
                            continue
                        with os.fdopen(fd, "w", encoding="utf-8") as f:
                            f.write(auftragstext)
                    auftraege.einlegen(sitzung, paar.thema, datei_rel, repo, auftrag_id=auftrag_id)
                    status = {"id": auftrag_id, "thema": paar.thema, "sitzung": sitzung,
                              "reset": reset.isoformat(), "status": "abgelegt"}
                    if bestehender_status is None:
                        _status_schreiben(statusdatei, status)
                    signal = signalpfad(sitzung)
                    signalinhalt = {"id": auftrag_id, "thema": paar.thema, "sitzung": sitzung,
                                    "reset": reset.isoformat(), "status": "abgelegt"}
                    if not _sitzung_ruht(sitzung):
                        # Aktive und unbekannte Chats erhalten den Auftrag bei ihrem normalen Hook-Ereignis.
                        continue
                    signal_geaendert = False
                    if signal.exists():
                        try:
                            vorhanden = json.loads(signal.read_text(encoding="utf-8"))
                        except (OSError, ValueError):
                            continue
                        sentinel = {"version": 1, "sitzung": sitzung, "registered": True}
                        if vorhanden == sentinel:
                            _status_schreiben(signal, signalinhalt)
                            signal_geaendert = True
                        elif vorhanden != signalinhalt:
                            continue
                    else:
                        _status_schreiben(signal, signalinhalt)
                        signal_geaendert = True
                    if signal_geaendert:
                        ergebnis.append(auftrag_id)
        except (OSError, ValueError, paare.PaarFehler, modi.ModusFehler, zustand.SperrFehler):
            continue
    return ergebnis


def weckanspruch(eingabe: bytes, *, registrierung: chat_register.Ergebnis | None = None,
                 jetzt: datetime | None = None, repo: Path | None = None,
                 mapping: dict[str, str] | None = None) -> str | None:
    """Validiert und beansprucht einmalig ein FileChanged-Signal; kein Modellturn wird hier gestartet."""
    try:
        roh = json.loads(eingabe.decode("utf-8"))
        if not isinstance(roh, dict) or roh.get("hook_event_name") != "FileChanged":
            return None
        sitzung, ereignispfad = roh.get("session_id"), roh.get("file_path")
        if not isinstance(sitzung, str) or not isinstance(ereignispfad, str):
            return None
        signal = signalpfad(sitzung)
        if Path(ereignispfad).resolve() != signal.resolve():
            return None
        inhalt = json.loads(signal.read_text(encoding="utf-8"))
        if not isinstance(inhalt, dict) or set(inhalt) != DATEI_FELDER or inhalt.get("sitzung") != sitzung:
            return None
        auftrag_id, thema = inhalt["id"], inhalt["thema"]
        reset_text = inhalt["reset"]
        if (not isinstance(auftrag_id, str) or ID_MUSTER.fullmatch(auftrag_id) is None
                or not isinstance(thema, str) or paare.thema_pruefen(thema) != thema
                or not isinstance(reset_text, str) or inhalt.get("status") != "abgelegt"):
            return None
        reset = signale._iso(reset_text)
        if reset is None or _id(thema, reset, sitzung) != auftrag_id:
            return None
        repo = repo or uebergabe.repo_wurzel()
        markerpfad = signal.parent / "registrierung.json"
        marker = json.loads(markerpfad.read_text(encoding="utf-8"))
        erwarteter_marker = {"sitzung": sitzung, "repo": str(repo.resolve()), "thema": thema,
                             "signal_path": str(signal.resolve())}
        if marker != erwarteter_marker:
            return None
        statuspfad = _statuspfad(sitzung, auftrag_id)
        status = json.loads(statuspfad.read_text(encoding="utf-8"))
        if status != inhalt or status.get("status") != "abgelegt":
            return None
        jetzt = jetzt or datetime.now(timezone.utc)
        with zustand.thema_sperre(thema) as erworben:
            if not erworben:
                return None
            paare_liste = paare.aktive()
            paar = next((p for p in paare_liste if p.thema == thema), None)
            mapping = chat_zuordnung.zuordnung_lesen() if mapping is None else mapping
            registrierung = chat_register.lesen(jetzt=jetzt) if registrierung is None else registrierung
            from . import anzeige
            if not anzeige.automatik_an():
                return None
            if not _sitzung_ruht(sitzung):
                return None
            if (paar is None or _quelle_pruefen(thema, mapping, registrierung) != sitzung
                    or modi.profil(thema).master != modi.KONTINGENT
                    or not _claude_besitz_bestaetigt(repo, paar)):
                return None
            messung = automatik.Messung(signale.claude_lesen(jetzt=jetzt), signale.codex_lesen(jetzt=jetzt))
            if not _fenster_reset(messung, reset_text, jetzt, anzeige.schwelle()):
                return None
            if not _auftrag_offen(sitzung, auftrag_id, thema, repo):
                return None
            if _bereit(repo, paar, jetzt):
                # Bereits gültiger Punkt gehört dem Quellchat; der normale Automatikweg nutzt ihn.
                return None
            claim = signal.parent / f"{auftrag_id}.claim"
            fd = os.open(claim, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o666)
            os.close(fd)
            status["status"] = "weckversuch"
            _status_schreiben(statuspfad, status)
            return auftrag_id
    except (OSError, ValueError, KeyError, TypeError, paare.PaarFehler, modi.ModusFehler, zustand.SperrFehler):
        return None


def _fenster_reset(messung: automatik.Messung, reset: str, jetzt: datetime, schwelle: int) -> bool:
    passende = automatik.vorlauf_fenster(messung, schwelle, jetzt, VORLAUF)
    if not passende:
        return False
    return any(f is not None and f.reset is not None and f.reset.isoformat() == reset
               for name in passende
               for f in [messung.claude.fenster_nach_name(name)])


def _auftrag_offen(sitzung: str, auftrag_id: str, thema: str, repo: Path) -> bool:
    try:
        pfad = auftraege.ordner(sitzung) / f"{auftrag_id}.json"
        roh = json.loads(pfad.read_text(encoding="utf-8"))
        return (isinstance(roh, dict) and roh.get("auftrag") == auftrag_id and roh.get("thema") == thema
                and roh.get("von") == "codex" and auftraege.datei_pruefen(roh.get("datei"), repo) == roh.get("datei"))
    except (OSError, ValueError, auftraege.AuftragFehler):
        return False


def quittieren(sitzung: str, auftrag_id: str) -> bool:
    """Nach erfolgreich geflushter asyncRewake-Ausgabe `weckversuch` atomar quittieren."""
    if not isinstance(auftrag_id, str) or ID_MUSTER.fullmatch(auftrag_id) is None:
        return False
    try:
        pfad = _statuspfad(sitzung, auftrag_id)
        roh = json.loads(pfad.read_text(encoding="utf-8"))
        if (not isinstance(roh, dict) or set(roh) != DATEI_FELDER or roh.get("id") != auftrag_id
                or roh.get("sitzung") != sitzung or roh.get("status") != "weckversuch"):
            return False
        roh["status"] = "zugestellt"
        _status_schreiben(pfad, roh)
        return True
    except (OSError, ValueError, TypeError):
        return False
