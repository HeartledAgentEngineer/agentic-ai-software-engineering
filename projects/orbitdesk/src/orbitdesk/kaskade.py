"""Einheitliche 4-Harness-Übergabe-Kaskade (`claude`, `codex`, `agy`, `hermes`) nach Plan #106 (R117 FREI).

Steuert automatische Master-Übergaben im Weg `assistent` fail-closed über alle vier Harnesses:
1. Profilunabhängige Datenschutz-Vorrangregel: Sensible Themen (`chat_inspektor.ist_sensibles_thema`)
   auf Nicht-Hermes-Master oder -Besitz werden immer als `sensibel_verstoss` gemeldet und bei aktiver
   Automatik hart nach `hermes` eingezogen (`kontingent_behalten=False`); sie verlassen `hermes` nie.
2. Kontingent-Rotation nur für nicht-sensible Themen mit `profil.master == "kontingent"` (feste Master
   und manueller Hermes-Schutz bleiben unangetastet; `profil.master == "kontingent"` bleibt erhalten).
3. Echte Verfügbarkeitsprüfung aller 4 Harnesses (inkl. realer Antigravity-Language-Server-Messung `#141`,
   frischer 429-Probes und Hermes-Themenbudget).
4. Optionaler Rückweg (`kaskade_rueckweg`) mit Hysterese (`schwelle - 15`) und Cooldown (`15 min`).
5. Dynamische Worker-Auflösung (`worker_aufloesen`) getrennt vom Master-Harness.
"""
from __future__ import annotations

import hashlib
import json
import time
from collections.abc import Collection, Mapping
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

from . import (
    abgabe_nachweis,
    agy_senden,
    anzeige,
    assistent,
    assistent_vorgaenge as av,
    automatik,
    besitz,
    chat_inspektor,
    chat_zuordnung,
    kosten_budget,
    matrix_konfiguration,
    modi,
    paare,
    protokoll,
    signale,
    uebergabe,
    vorgaenge,
    zustand,
)

FREI = "frei"
LIMIT = "limit"
UNBEKANNT = "unbekannt"

HYSTERESE_PUNKTE = 15
RUECKWEG_COOLDOWN = timedelta(minutes=15)

STANDARD_WORKER_MODELLE: dict[str, str | None] = {
    "claude": "claude-sonnet-5.5",
    "codex": "gpt-6-luna",
    "agy": None,
    "hermes": modi.HERMES_MODELL,
}


@dataclass(frozen=True)
class HarnessStand:
    harness: str
    zustand: str               # FREI | LIMIT | UNBEKANNT
    grund: str = ""
    max_prozent: float | None = None
    reset: datetime | None = None
    gruppe: str = ""           # nur `agy` (#547): Kontingent, mit dem es weiterginge ("gemini" | "claude")
    neuer_chat: bool = False   # nur `agy`: Der verbundene Chat ist voll, frei ist nur ein neuer mit der anderen Gruppe


# #547: getrennt gezählte Kontingente von Antigravity
AGY_FENSTER = {"gemini": ("Gemini 5h", "Gemini Woche"), "claude": ("GPT/Claude 5h", "GPT/Claude Woche")}


def _voll(stand: HarnessStand | None) -> bool:
    """Kann der verbundene Chat dieses Programms gerade nicht weiterarbeiten?"""
    return stand is not None and (stand.zustand == LIMIT or stand.neuer_chat)


@dataclass(frozen=True)
class SensibelBefund:
    thema: str
    profil_master: str
    besitzer: str
    status: str                # "sensibel_verstoss"
    hinweis: str


@dataclass(frozen=True)
class KaskadeKandidat:
    thema: str
    von: str
    ziel: str
    aktion: str                # "sensibel_einzug" | "limit_wechsel" | "rueckweg"
    automatik_id: str
    grund: str
    ziel_chat: dict[str, str] | None = None
    kontingent_behalten: bool = True
    blocker: str | None = None
    vorbesitzer_limit: bool = False    # 2a: Besitzer war beim Ermitteln im Limit (Ausnahme „toter Vorbesitzer“ prüfbar)
    agy_gruppe: str = ""               # nur Ziel `agy`: Kontingent, aus dem der Zielchat laufen muss (#547)


@dataclass(frozen=True)
class WorkerEntscheidung:
    thema: str
    worker: str
    modell: str | None
    grund: str
    sensibel: bool = False


def _alle_themen(
    profile: Mapping[str, modi.Profil],
    paare_liste: list[paare.Paar],
) -> list[str]:
    namen = set(profile.keys()) | {p.thema for p in paare_liste}
    return sorted(namen)


def _thema_besitzer(thema: str, repo: Path | None) -> tuple[str, str, Path | None]:
    """Liefert `(besitzer, rohtext, master_pfad)` für ein Thema (auch ohne Codex-Paar)."""
    try:
        _, master_pfad = modi._paar_pruefen(thema, repo, erforderlich=False, ohne_paar=True)
        if master_pfad is None:
            return besitz.CLAUDE, "", None
        text = modi._besitz_text_lesen(master_pfad)
        return besitz.besitzer(text), text, master_pfad
    except modi.ModusFehler:
        return "unbekannt", "", None


def sensible_befunde(
    profile: Mapping[str, modi.Profil] | None = None,
    *,
    repo: Path | None = None,
    paare_liste: list[paare.Paar] | None = None,
) -> list[SensibelBefund]:
    """Profilunabhängige Prüfung aller sensiblen Themen auf Nicht-Hermes-Master oder -Besitz (R116/R117)."""
    prof_map = modi.lesen() if profile is None else profile
    plist = paare.lesen() if paare_liste is None else paare_liste
    befunde: list[SensibelBefund] = []
    for thema in _alle_themen(prof_map, plist):
        if not chat_inspektor.ist_sensibles_thema(thema):
            continue
        p = modi.als_profil(prof_map.get(thema, modi.Profil()))
        owner, _text, _pfad = _thema_besitzer(thema, repo)
        if p.master != "hermes" or owner != besitz.HERMES:
            befunde.append(
                SensibelBefund(
                    thema=thema,
                    profil_master=p.master,
                    besitzer=owner,
                    status="sensibel_verstoss",
                    hinweis=(
                        f"Sensibles Thema {thema!r} steht auf Profil={p.master}/Besitz={owner} "
                        "statt hermes (Datenschutz-Vorrangregel)"
                    ),
                )
            )
    return befunde


def ziel_chat_fuer(
    thema: str,
    ziel: str,
    *,
    paare_liste: list[paare.Paar] | None = None,
    zuordnung: Mapping[str, str] | None = None,
) -> dict[str, str] | None:
    """Löst den gebundenen Zielchat `{"werkzeug": ziel, "kennung": id}` eindeutig und fail-closed auf."""
    if ziel not in modi.ZIEL_ROLLEN:
        return None
    if ziel == "codex":
        plist = paare.lesen() if paare_liste is None else paare_liste
        passend = [p for p in plist if p.thema == thema]
        if passend:
            aktive = [p for p in passend if p.aktiv and p.codex_thread]
            if len(aktive) == 1:
                return {"werkzeug": "codex", "kennung": aktive[0].codex_thread}
            return None
    zmap = chat_zuordnung.zuordnung_lesen() if zuordnung is None else zuordnung
    treffer = [
        schluessel.partition(":")[2]
        for schluessel, zugeordnet in sorted(zmap.items())
        if zugeordnet == thema and schluessel.startswith(f"{ziel}:") and schluessel.partition(":")[2]
    ]
    if len(treffer) == 1:
        return {"werkzeug": ziel, "kennung": treffer[0]}
    return None


def vorhandene_ziele(
    thema: str,
    *,
    paare_liste: list[paare.Paar] | None = None,
    zuordnung: Mapping[str, str] | None = None,
) -> dict[str, dict[str, str]]:
    """Alle eindeutig gebundenen Zielchats für `thema` je Harness."""
    plist = paare.lesen() if paare_liste is None else paare_liste
    zmap = chat_zuordnung.zuordnung_lesen() if zuordnung is None else zuordnung
    ergebnis: dict[str, dict[str, str]] = {}
    for rolle in modi.ZIEL_ROLLEN:
        chat = ziel_chat_fuer(thema, rolle, paare_liste=plist, zuordnung=zmap)
        if chat is not None:
            ergebnis[rolle] = chat
    return ergebnis


AGY_NAME = {"gemini": "Gemini", "claude": "Claude"}


def _agy_gruppe(k: signale.Kontingent, gruppe: str, schwelle: int) -> HarnessStand:
    """Stand eines der beiden Antigravity-Kontingente. #373: 5h und Woche müssen gemessen sein, sonst springt niemand blind um."""
    f5, fw = (k.fenster_nach_name(name) for name in AGY_FENSTER[gruppe])
    if any(f is None or f.prozent is None or f.zurueckgesetzt for f in (f5, fw)):
        return HarnessStand("agy", UNBEKANNT, "Antigravity-Quoten unvollständig oder zurückgesetzt", gruppe=gruppe)
    max_p = max(float(f5.prozent), float(fw.prozent))
    for fenster in (fw, f5):
        if fenster.prozent >= schwelle:
            return HarnessStand("agy", LIMIT, f"Antigravity {fenster.name} >= {schwelle} %", max_p, fenster.reset, gruppe)
    return HarnessStand("agy", FREI, "frei", max_p, fw.reset or f5.reset, gruppe)


def harness_verfuegbarkeit(
    harness: str,
    *,
    jetzt: datetime | None = None,
    schwelle: int | None = None,
    thema: str | None = None,
    claude: signale.Kontingent | None = None,
    codex: signale.Kontingent | None = None,
    gemini: signale.Kontingent | None = None,
    agy_konfiguriert: bool | None = None,
    agy_probe_429: bool | None = None,
    hermes_chat_vorhanden: bool | None = None,
    hermes_budget_stopp: bool | None = None,
    ordner: Path | None = None,
    zuordnung: Mapping[str, str] | None = None,
    agy_gruppen: bool = False,
) -> HarnessStand:
    """Prüft die Verfügbarkeit eines einzelnen Harnesses fail-closed (`FREI` | `LIMIT` | `UNBEKANNT`).

    Bei `agy` zählt das Kontingent des verbundenen Chats. Nur wer einen neuen Chat anlegen kann (die Kaskade), setzt
    `agy_gruppen`: Dann gilt Antigravity auch als frei, wenn nur das andere Kontingent frei ist.
    """
    jetzt = jetzt or datetime.now(timezone.utc)
    schwelle = anzeige.schwelle() if schwelle is None else schwelle

    if harness == "claude":
        k = signale.claude_lesen(jetzt=jetzt) if claude is None else claude
        if k.fehler or not automatik._messung_frisch(k.stand, jetzt):
            return HarnessStand("claude", UNBEKANNT, k.fehler or "Claude-Messung veraltet/fehlt")
        f5 = automatik._gueltiges_fenster(k.fenster_nach_name("5h"), jetzt)
        fw = automatik._gueltiges_fenster(k.fenster_nach_name("Woche"), jetzt)
        if f5 is None or fw is None:
            return HarnessStand("claude", UNBEKANNT, "Claude-Fenster unvollständig oder zurückgesetzt")
        max_p = max(float(f5.prozent), float(fw.prozent))
        if f5.prozent >= schwelle:
            return HarnessStand("claude", LIMIT, f"Claude 5h >= {schwelle} %", max_p, f5.reset)
        if fw.prozent >= schwelle:
            return HarnessStand("claude", LIMIT, f"Claude Woche >= {schwelle} %", max_p, fw.reset)
        return HarnessStand("claude", FREI, "frei", max_p, f5.reset or fw.reset)

    if harness == "codex":
        k = signale.codex_lesen(jetzt=jetzt) if codex is None else codex
        if k.fehler or not automatik._messung_frisch(k.stand, jetzt):
            return HarnessStand("codex", UNBEKANNT, k.fehler or "Codex-Messung veraltet/fehlt")
        f5 = automatik._gueltiges_fenster(k.fenster_nach_name("5h"), jetzt)
        fw = automatik._gueltiges_fenster(k.fenster_nach_name("Woche"), jetzt)
        if f5 is None or fw is None:
            return HarnessStand("codex", UNBEKANNT, "Codex-Fenster unvollständig oder zurückgesetzt")
        max_p = max(float(f5.prozent), float(fw.prozent))
        if f5.prozent >= schwelle:
            return HarnessStand("codex", LIMIT, f"Codex 5h >= {schwelle} %", max_p, f5.reset)
        if fw.prozent >= schwelle:
            return HarnessStand("codex", LIMIT, f"Codex Woche >= {schwelle} %", max_p, fw.reset)
        return HarnessStand("codex", FREI, "frei", max_p, f5.reset or fw.reset)

    if harness == "agy":
        probe_aktiv = (
            signale.antigravity_probe_429_aktiv(ordner=ordner, jetzt=jetzt)
            if agy_probe_429 is None
            else agy_probe_429
        )
        if probe_aktiv:
            return HarnessStand("agy", LIMIT, "Antigravity 429-Probe aktiv", 100.0, None)
        konfig = (
            bool(agy_senden.verbindungsstatus().get("konfiguriert"))
            if agy_konfiguriert is None
            else agy_konfiguriert
        )
        if not konfig:
            return HarnessStand("agy", UNBEKANNT, "Antigravity-Verbindung nicht konfiguriert")
        k = (
            signale.gemini_lesen(ordner=ordner, jetzt=jetzt, auto_refresh=False)
            if gemini is None
            else gemini
        )
        if k.fehler or not automatik._messung_frisch(k.stand, jetzt):
            return HarnessStand("agy", UNBEKANNT, k.fehler or "Antigravity-Messung veraltet/fehlt")
        chat = ziel_chat_fuer(thema, "agy", zuordnung=zuordnung) if thema else None
        gruppe = agy_senden.chat_gruppe(chat["kennung"]) if chat else "gemini"
        stand = _agy_gruppe(k, gruppe, schwelle)
        if not agy_gruppen or stand.zustand != LIMIT:
            return stand
        andere = _agy_gruppe(k, "claude" if gruppe == "gemini" else "gemini", schwelle)
        if andere.zustand != FREI:
            return stand
        return replace(andere, grund=f"{stand.grund}, frei ist {AGY_NAME[andere.gruppe]}", reset=stand.reset, neuer_chat=True)

    if harness == "hermes":
        if hermes_budget_stopp is not None:
            stopp = hermes_budget_stopp
        elif thema:
            try:
                stopp = bool(kosten_budget.budget_status_lesen(thema).stopp_aktiv)
            except Exception:  # noqa: BLE001 - nicht prüfbares Budget blockiert fail-closed
                return HarnessStand("hermes", UNBEKANNT, "Hermes-Themenbudget nicht prüfbar")
        else:
            stopp = False
        if stopp:
            return HarnessStand("hermes", LIMIT, "Hermes-Themenbudget erschöpft", 100.0, None)
        if thema:
            hat_chat = (
                ziel_chat_fuer(thema, "hermes", zuordnung=zuordnung) is not None
                if hermes_chat_vorhanden is None
                else hermes_chat_vorhanden
            )
            if not hat_chat:
                return HarnessStand("hermes", UNBEKANNT, "Kein gebundener Hermes-Zielchat")
        return HarnessStand("hermes", FREI, "frei", 0.0, None)

    return HarnessStand(harness, UNBEKANNT, f"Unbekannter Harness: {harness}")


def alle_verfuegbarkeiten(
    *,
    jetzt: datetime | None = None,
    schwelle: int | None = None,
    thema: str | None = None,
    claude: signale.Kontingent | None = None,
    codex: signale.Kontingent | None = None,
    gemini: signale.Kontingent | None = None,
    agy_konfiguriert: bool | None = None,
    agy_probe_429: bool | None = None,
    hermes_chat_vorhanden: bool | None = None,
    hermes_budget_stopp: bool | None = None,
    ordner: Path | None = None,
    zuordnung: Mapping[str, str] | None = None,
    agy_gruppen: bool = False,
) -> dict[str, HarnessStand]:
    """Prüft alle vier Harnesses einheitlich zu demselben Zeitpunkt."""
    jetzt = jetzt or datetime.now(timezone.utc)
    schwelle = anzeige.schwelle() if schwelle is None else schwelle
    return {
        h: harness_verfuegbarkeit(
            h,
            jetzt=jetzt,
            schwelle=schwelle,
            thema=thema,
            claude=claude,
            codex=codex,
            gemini=gemini,
            agy_konfiguriert=agy_konfiguriert,
            agy_probe_429=agy_probe_429,
            hermes_chat_vorhanden=hermes_chat_vorhanden,
            hermes_budget_stopp=hermes_budget_stopp,
            ordner=ordner,
            zuordnung=zuordnung,
            agy_gruppen=agy_gruppen,
        )
        for h in matrix_konfiguration.STANDARD_KASKADE
    }


def _hermes_gesperrt(thema: str, staende: Mapping[str, HarnessStand]) -> bool:
    """Hermes darf nicht blind als Rückfall dienen: Limit, Budgetstopp oder nicht prüfbares Budget sperren (fail-closed)."""
    stand = staende.get("hermes")
    if stand is not None and stand.zustand == LIMIT:
        return True
    try:
        return bool(kosten_budget.budget_status_lesen(thema).stopp_aktiv)
    except Exception:  # noqa: BLE001 - nicht prüfbares Budget sperrt
        return True


def worker_aufloesen(
    thema: str,
    *,
    profil: modi.Profil | None = None,
    verfuegbarkeiten: Mapping[str, HarnessStand] | None = None,
    aktueller_master: str | None = None,
    schwelle: int | None = None,
    jetzt: datetime | None = None,
    matrix_datei: Path | None = None,
) -> WorkerEntscheidung:
    """Löst den Ausführer (Worker + Modell) getrennt vom Master-Harness auf (Stufe 1, #106/#209)."""
    sensibel = chat_inspektor.ist_sensibles_thema(thema)
    prof = modi.profil(thema) if profil is None else profil
    if sensibel:
        return WorkerEntscheidung(
            thema=thema,
            worker="hermes",
            modell=modi.HERMES_MODELL,
            grund="Sensibles Thema: Ausführung bleibt exklusiv bei Hermes",
            sensibel=True,
        )
    if prof.worker != modi.WORKFLOW:
        modell = prof.modell if prof.modell is not None else STANDARD_WORKER_MODELLE.get(prof.worker)
        return WorkerEntscheidung(
            thema=thema,
            worker=prof.worker,
            modell=modell,
            grund=f"Fest gewählter Ausführer ({prof.worker})",
            sensibel=False,
        )
    staende = (
        alle_verfuegbarkeiten(jetzt=jetzt, schwelle=schwelle, thema=thema)
        if verfuegbarkeiten is None
        else verfuegbarkeiten
    )
    reihenfolge = matrix_konfiguration.kaskade_reihenfolge(thema, datei=matrix_datei)
    hermes_gesperrt = _hermes_gesperrt(thema, staende)   # auch bei Stand FREI: Budgetstopp gewinnt
    if (aktueller_master in staende and staende[aktueller_master].zustand == FREI
            and not (aktueller_master == "hermes" and hermes_gesperrt)):
        return WorkerEntscheidung(
            thema=thema,
            worker=aktueller_master,
            modell=STANDARD_WORKER_MODELLE.get(aktueller_master),
            grund=f"Worker folgt freiem Master ({aktueller_master})",
            sensibel=False,
        )
    for kandidat in reihenfolge:
        stand = staende.get(kandidat)
        if kandidat == "hermes" and hermes_gesperrt:
            continue
        if stand is not None and stand.zustand == FREI:
            return WorkerEntscheidung(
                thema=thema,
                worker=kandidat,
                modell=STANDARD_WORKER_MODELLE.get(kandidat),
                grund=f"Nächster freier Kaskaden-Worker ({kandidat})",
                sensibel=False,
            )
    if hermes_gesperrt:
        return WorkerEntscheidung(
            thema=thema,
            worker="",
            modell=None,
            grund="Kein Abo-Harness frei und Hermes im Limit oder Budgetstopp: kein Worker (fail-closed)",
            sensibel=False,
        )
    return WorkerEntscheidung(
        thema=thema,
        worker="hermes",
        modell=modi.HERMES_MODELL,
        grund="Kein Abo-Harness frei: Fallback auf Hermes",
        sensibel=False,
    )


def _letzter_kaskaden_wechsel(thema: str, vorgangsliste: Collection[av.Vorgang]) -> datetime | None:
    zeiten: list[datetime] = []
    for v in vorgangsliste:
        if v.thema == thema and v.automatik_id and v.phase in ("rolle_gesetzt", "gesendet", "im_postfach", "im_chat", "bestaetigt"):
            dt = signale._iso(v.zeit)   # Abschlusszeit des Schritts, nicht die Anlagezeit `abgabe_seit`
            if dt is not None:
                zeiten.append(dt)
    return max(zeiten) if zeiten else None


def _verwaister_vorbesitz(thema: str, text: str) -> str | None:
    """Vorzustandstext einer verwaisten eigenen Reservierung (`reserviert <id> <Zeit> vorzustand <alter Text>`).

    `None`, wenn es keine auflösbare Übergabe-Reservierung ist: Modus-Zwischenmarke, Reservierung ohne
    `vorzustand`, laufender Vorgang zur Lauf-ID (möglicher Versand) oder nicht lesbare Vorgangsliste.
    """
    if modi.ist_zwischenmarke(text, thema):
        return None
    teile = text.split()
    if len(teile) < 2 or teile[0] != besitz.RESERVIERT or "vorzustand" not in teile:
        return None
    try:
        laufend = any(
            v.lauf_id == teile[1] and v.phase in (*vorgaenge.OFFEN, "bestaetigt")
            for v in vorgaenge.lesen_streng()
        )
    except Exception:  # noqa: BLE001 - nicht prüfbar: nie auflösen
        return None
    if laufend:
        return None
    return " ".join(teile[teile.index("vorzustand") + 1:])


def _reset_token(reset: datetime | None, jetzt: datetime) -> str:
    if reset is not None:
        return str(int(reset.timestamp()))
    # Fallback ohne konkrete Reset-Zeit (z. B. 429-Probe): stundenbezogenes Fenster
    return jetzt.astimezone(timezone.utc).strftime("%Y%m%d%H")


def kaskade_faellige(
    *,
    jetzt: datetime | None = None,
    repo: Path | None = None,
    schwelle: int | None = None,
    an: bool | None = None,
    rueckweg_an: bool | None = None,
    auto_chat_anlegen: bool | None = None,
    profile: Mapping[str, modi.Profil] | None = None,
    paare_liste: list[paare.Paar] | None = None,
    vorgangsliste: list[av.Vorgang] | None = None,
    ausgeloest: Collection[str] | None = None,
    zuordnung: Mapping[str, str] | None = None,
    verfuegbarkeiten_fn: Callable[[str], Mapping[str, HarnessStand]] | None = None,
    matrix_datei: Path | None = None,
) -> list[KaskadeKandidat]:
    """Ermittelt alle fälligen Kaskaden-Übergänge inkl. profilunabhängigem Sicherheits-Einzug für sensible Themen."""
    jetzt = jetzt or datetime.now(timezone.utc)
    schwelle = anzeige.schwelle() if schwelle is None else schwelle
    an = anzeige.automatik_an() if an is None else an
    if not an:
        return []
    rueckweg = anzeige.kaskade_rueckweg_an() if rueckweg_an is None else rueckweg_an
    auto_chat = anzeige.auto_chat_anlegen_lesen() if auto_chat_anlegen is None else auto_chat_anlegen
    prof_map = modi.lesen() if profile is None else profile
    plist = paare.lesen() if paare_liste is None else paare_liste
    vliste = av.lesen_geprueft() if vorgangsliste is None else vorgangsliste
    zmap = chat_zuordnung.zuordnung_lesen() if zuordnung is None else zuordnung
    vergeben = (automatik.ausgeloest_lesen() if ausgeloest is None else set(ausgeloest)) | {
        v.automatik_id for v in vliste if v.automatik_id
    }
    blockiert_themen = {v.thema for v in vliste if v.phase in av.WECHSEL_BLOCKIEREND}
    paare_nach_thema = {p.thema: p for p in plist}

    kandidaten: list[KaskadeKandidat] = []
    for thema in _alle_themen(prof_map, plist):
        if thema in blockiert_themen:
            continue
        paar = paare_nach_thema.get(thema)
        if paar is not None and not paar.aktiv and not chat_inspektor.ist_sensibles_thema(thema):
            continue
        prof = modi.als_profil(prof_map.get(thema, modi.Profil()))
        owner, text, _pfad = _thema_besitzer(thema, repo)
        if owner == besitz.RESERVIERT:
            # Verwaiste Reservierung (kein laufender Vorgang): auf den effektiven Vorbesitzer auflösen.
            vorbesitz = _verwaister_vorbesitz(thema, text)
            if vorbesitz is None:
                continue
            text = vorbesitz
            owner = besitz.besitzer(text)
        if owner not in modi.ZIEL_ROLLEN or modi.ist_zwischenmarke(text, thema):
            continue

        staende = (
            verfuegbarkeiten_fn(thema)
            if verfuegbarkeiten_fn is not None
            else alle_verfuegbarkeiten(jetzt=jetzt, schwelle=schwelle, thema=thema, zuordnung=zmap, agy_gruppen=auto_chat)
        )

        # 1. Datenschutz-Vorrangregel (unabhängig vom Profilfeld!): sensible Themen nach Hermes einziehen
        if chat_inspektor.ist_sensibles_thema(thema):
            if prof.master == "hermes" and owner == besitz.HERMES:
                continue  # bereits sicher bei Hermes — verlässt Hermes niemals automatisch
            auto_id = f"{thema}@sensibel-hermes-{jetzt.astimezone(timezone.utc).strftime('%Y%m%d')}"
            if auto_id in vergeben:
                continue
            hermes_chat = ziel_chat_fuer(thema, "hermes", paare_liste=plist, zuordnung=zmap)
            hermes_stand = staende.get("hermes")
            if hermes_chat is None:
                kandidaten.append(
                    KaskadeKandidat(
                        thema=thema, von=owner, ziel="hermes", aktion="sensibel_einzug",
                        automatik_id=auto_id,
                        grund="Sensibles Thema nicht bei Hermes – gebundener Hermes-Chat fehlt",
                        ziel_chat=None, kontingent_behalten=False,
                        blocker="sensibel_verstoss_kein_hermes_chat",
                    )
                )
                continue
            if hermes_stand is None or hermes_stand.zustand != FREI:
                kandidaten.append(
                    KaskadeKandidat(
                        thema=thema, von=owner, ziel="hermes", aktion="sensibel_einzug",
                        automatik_id=auto_id,
                        grund=f"Sensibles Thema nicht bei Hermes – Hermes blockiert ({hermes_stand.grund if hermes_stand else 'unbekannt'})",
                        ziel_chat=hermes_chat, kontingent_behalten=False,
                        blocker="sensibel_verstoss_hermes_nicht_frei",
                    )
                )
                continue
            kandidaten.append(
                KaskadeKandidat(
                    thema=thema, von=owner, ziel="hermes", aktion="sensibel_einzug",
                    automatik_id=auto_id,
                    grund="Datenschutz-Sicherheits-Einzug: sensibles Thema fest nach Hermes",
                    ziel_chat=hermes_chat, kontingent_behalten=False,
                )
            )
            continue

        # 2. Nicht-sensible Themen: nur `master == "kontingent"` darf automatisch rotieren
        if prof.master != modi.KONTINGENT:
            continue
        # Manueller Hermes-Besitz bleibt geschützt; temporärer Kaskaden-Hermes darf weiter-/zurückrotieren
        if owner == besitz.HERMES and not modi._ist_temporaerer_kaskaden_hermes(thema, text, prof):
            continue

        reihenfolge = matrix_konfiguration.kaskade_reihenfolge(thema, datei=matrix_datei)
        aktuell_stand = staende.get(owner)

        # 2a. Vorwärts-Übergabe bei Limit des aktuellen Besitzers
        if _voll(aktuell_stand):
            token = _reset_token(aktuell_stand.reset, jetzt)
            gewaehlt: tuple[str, dict[str, str] | None] | None = None
            for ziel in reihenfolge:
                zstand = staende.get(ziel)
                if zstand is None or zstand.zustand != FREI or (ziel == owner and not zstand.neuer_chat):
                    continue      # #547: an sich selbst nur bei Antigravity, als neuer Chat mit dem anderen Kontingent
                chat = None if zstand.neuer_chat else ziel_chat_fuer(thema, ziel, paare_liste=plist, zuordnung=zmap)
                if chat is None and not (ziel == "agy" and auto_chat):
                    continue
                gewaehlt = (ziel, chat)
                break
            if gewaehlt is not None:
                ziel, chat = gewaehlt
                gruppe = staende[ziel].gruppe
                auto_id = f"{thema}@{owner}-{ziel}-{gruppe}-{token}" if ziel == owner and gruppe else f"{thema}@{owner}-{ziel}-{token}"
                ziel_text = f"{ziel} ({AGY_NAME[gruppe]})" if ziel == "agy" and gruppe in AGY_NAME else ziel
                if auto_id not in vergeben:
                    kandidaten.append(
                        KaskadeKandidat(
                            thema=thema, von=owner, ziel=ziel, aktion="limit_wechsel", agy_gruppe=gruppe,
                            automatik_id=auto_id,
                            grund=f"{owner} im Limit ({aktuell_stand.grund}) -> {ziel_text}",
                            ziel_chat=chat, kontingent_behalten=True, vorbesitzer_limit=True,
                        )
                    )
            else:
                # Sichtbarer Blocker statt Schweigen: kein freies Ziel mit gebundenem Chat (wird nie ausgeführt)
                auto_id = f"{thema}@{owner}-kein-ziel-{token}"
                if auto_id not in vergeben:
                    kandidaten.append(
                        KaskadeKandidat(
                            thema=thema, von=owner, ziel="", aktion="limit_wechsel",
                            automatik_id=auto_id,
                            grund=f"{owner} im Limit, kein freies Ziel: " + "; ".join(
                                _ziel_grund(ziel, staende.get(ziel), ziel_chat_fuer(thema, ziel, paare_liste=plist,
                                                                                   zuordnung=zmap), auto_chat)
                                for ziel in reihenfolge if ziel != owner
                            ),
                            ziel_chat=None, kontingent_behalten=True,
                            blocker="kein_freies_ziel",
                        )
                    )
            continue

        # 2b. Optionaler Rückweg zu höher priorisiertem Harness (Hysterese + Cooldown)
        if rueckweg and owner in reihenfolge:
            letzter = _letzter_kaskaden_wechsel(thema, vliste)
            if letzter is not None and (jetzt - letzter) < RUECKWEG_COOLDOWN:
                continue
            hysterese_grenze = max(0, schwelle - HYSTERESE_PUNKTE)
            idx = reihenfolge.index(owner)
            rueckweg_gefunden = False
            for ziel in reihenfolge[:idx]:
                zstand = staende.get(ziel)
                if zstand is None or zstand.zustand != FREI:
                    continue
                if zstand.max_prozent is None or zstand.max_prozent > hysterese_grenze:
                    continue
                chat = None if zstand.neuer_chat else ziel_chat_fuer(thema, ziel, paare_liste=plist, zuordnung=zmap)
                if chat is None and not (ziel == "agy" and auto_chat):
                    continue
                token = f"rueck-{_reset_token(zstand.reset, jetzt)}"
                auto_id = f"{thema}@{owner}-{ziel}-{token}"
                if auto_id not in vergeben:
                    kandidaten.append(
                        KaskadeKandidat(
                            thema=thema, von=owner, ziel=ziel, aktion="rueckweg", agy_gruppe=zstand.gruppe,
                            automatik_id=auto_id,
                            grund=f"Rückweg zu {ziel} (<= {hysterese_grenze} %, Cooldown erfüllt)",
                            ziel_chat=chat, kontingent_behalten=True,
                        )
                    )
                rueckweg_gefunden = True
                break
            # #547: Rückweg innerhalb von Antigravity von Claude zurück auf Gemini, sobald Gemini wieder frei ist.
            if (
                not rueckweg_gefunden
                and verfuegbarkeiten_fn is None
                and owner == "agy"
                and auto_chat
                and aktuell_stand is not None
                and aktuell_stand.gruppe == "claude"
            ):
                k_agy = signale.gemini_lesen(jetzt=jetzt, auto_refresh=False)
                if not k_agy.fehler and automatik._messung_frisch(k_agy.stand, jetzt):
                    gem = _agy_gruppe(k_agy, "gemini", schwelle)
                    if gem.zustand == FREI and gem.max_prozent is not None and gem.max_prozent <= hysterese_grenze:
                        token = f"rueck-gemini-{_reset_token(gem.reset, jetzt)}"
                        auto_id = f"{thema}@agy-agy-{token}"
                        if auto_id not in vergeben:
                            kandidaten.append(
                                KaskadeKandidat(
                                    thema=thema, von="agy", ziel="agy", aktion="rueckweg", agy_gruppe="gemini",
                                    automatik_id=auto_id,
                                    grund=f"Rückweg zu agy (Gemini <= {hysterese_grenze} %, Cooldown erfüllt)",
                                    ziel_chat=None, kontingent_behalten=True,
                                )
                            )

    return kandidaten


def _ziel_grund(ziel: str, stand: HarnessStand | None, chat: dict[str, str] | None, auto_chat: bool) -> str:
    """Kurzgrund, warum `ziel` nicht in Frage kommt (für den Blocker `kein_freies_ziel`)."""
    if stand is None:
        return f"{ziel} {UNBEKANNT}"
    if stand.zustand == FREI:
        if chat is None and not (ziel == "agy" and auto_chat):
            return f"{ziel} frei, kein eindeutig gebundener Chat"
        return f"{ziel} frei"
    return f"{ziel} {stand.zustand} ({stand.grund})" if stand.grund else f"{ziel} {stand.zustand}"


@dataclass(frozen=True)
class Aussicht:
    """Was mit einem Thema geschähe, wenn das Kontingent seines jetzigen Harness ausginge (#387)."""

    von: str
    wechselt: bool
    ziel: str = ""
    grund: str = ""            # warum es nicht wechselt


def wechsel_aussicht(
    *,
    repo: Path | None = None,
    jetzt: datetime | None = None,
    verfuegbarkeiten_fn: Callable[[str], Mapping[str, HarnessStand]] | None = None,
) -> dict[str, Aussicht]:
    """Je Thema: wechselte es bei Limit automatisch, wohin, und wenn nein, warum (nur lesend).

    Es entscheidet dieselbe Funktion wie im echten Lauf (`kaskade_faellige`), nur mit der Annahme, der jetzige Besitzer
    sei im Limit und die Automatik an. Vor dem echten Wechsel braucht es zusätzlich einen frischen Übergabepunkt.
    """
    jetzt = jetzt or datetime.now(timezone.utc)
    repo = uebergabe.haupt_wurzel(uebergabe.repo_wurzel()) if repo is None else repo
    prof_map, plist, vliste = modi.lesen(), paare.lesen(), av.lesen_geprueft()
    zmap = chat_zuordnung.zuordnung_lesen()
    themen = _alle_themen(prof_map, plist)
    besitzer = {t: _thema_besitzer(t, repo)[0] for t in themen}
    messen = verfuegbarkeiten_fn or (lambda thema: alle_verfuegbarkeiten(
        jetzt=jetzt, thema=thema, zuordnung=zmap, agy_gruppen=anzeige.auto_chat_anlegen_lesen()))

    def angenommen(thema: str) -> Mapping[str, HarnessStand]:
        von = besitzer[thema]
        if (modi.als_profil(prof_map.get(thema, modi.Profil())).master != modi.KONTINGENT
                and not chat_inspektor.ist_sensibles_thema(thema)):
            return {}                              # wechselt ohnehin nicht, also nicht messen
        return {**messen(thema), von: HarnessStand(von, LIMIT, "Annahme")}

    faellig = {k.thema: k for k in kaskade_faellige(
        jetzt=jetzt, repo=repo, an=True, rueckweg_an=False, profile=prof_map, paare_liste=plist, vorgangsliste=vliste,
        ausgeloest=(), zuordnung=zmap, verfuegbarkeiten_fn=angenommen)}
    laeuft = {v.thema for v in vliste if v.phase in av.WECHSEL_BLOCKIEREND}
    inaktiv = {p.thema for p in plist if not p.aktiv}
    ergebnis: dict[str, Aussicht] = {}
    for thema in themen:
        von, k = besitzer[thema], faellig.get(thema)
        if chat_inspektor.ist_sensibles_thema(thema):      # unabhängig vom Limit: gehört zu Hermes und bleibt dort
            if k is not None and k.blocker is None:
                ergebnis[thema] = Aussicht(von, True, k.ziel)
            elif von == besitz.HERMES:
                ergebnis[thema] = Aussicht(von, False, grund="sensibel, bleibt immer bei Hermes")
            else:
                fehlt = k is not None and k.blocker == "sensibel_verstoss_kein_hermes_chat"
                ergebnis[thema] = Aussicht(von, False, grund="sensibel, gehört zu Hermes, aber " + (
                    "dort ist kein Chat verbunden" if fehlt else "der Umzug ist gerade nicht möglich"))
            continue
        if k is not None and k.blocker is None and k.ziel:
            ergebnis[thema] = Aussicht(von, True, k.ziel)
            continue
        master, gruende = modi.als_profil(prof_map.get(thema, modi.Profil())).master, []
        if thema in laeuft:
            gruende.append("Übergabe läuft schon")
        if master != modi.KONTINGENT:
            gruende.append(f"fester Master {anzeige.ROLLEN_NAMEN.get(master, master)}")
        if thema in inaktiv:
            gruende.append("Auto-Freigabe aus")
        if not set(vorhandene_ziele(thema, paare_liste=plist, zuordnung=zmap)) - {von}:
            gruende.append("kein Chat in einem anderen Programm verbunden")
        elif k is not None and not gruende:
            gruende.append("kein anderes verbundenes Programm frei")
        ergebnis[thema] = Aussicht(von, False, grund=" · ".join(gruende) or "Besitz geschützt oder unklar")
    return ergebnis


def _kaskaden_schutzgrund(kandidat: KaskadeKandidat, besitztext: str) -> str | None:
    """Prüft die aktuelle Wechselregel unter der Themensperre."""
    try:
        profil = modi.profil(kandidat.thema)
        sensibel = chat_inspektor.ist_sensibles_thema(kandidat.thema)
    except (OSError, modi.ModusFehler):
        return "Aktuelle Wechselregel nicht prüfbar"
    if sensibel != (kandidat.aktion == "sensibel_einzug"):
        return "Sensibel-Einstufung geändert"
    if sensibel:
        if kandidat.von == besitz.HERMES and profil.master == besitz.HERMES:
            return "Sensibles Thema liegt bereits fest bei Hermes"
        return None
    if profil.master != modi.KONTINGENT:
        return "Feste Master-Regel schützt das Thema"
    if kandidat.von == besitz.HERMES and not modi._ist_temporaerer_kaskaden_hermes(
        kandidat.thema, besitztext, profil
    ):
        return "Manueller Hermes-Besitz schützt das Thema"
    return None


def _agy_anlage_datei(thema: str) -> Path:
    return signale.daten_ordner() / f"agy_anlage_{hashlib.sha1(thema.encode('utf-8')).hexdigest()[:12]}.json"


def _agy_anlage_lesen(thema: str) -> tuple[str, str | None]:
    """Stand des Anlagevermerks: `("fehlt", None)`, `("laeuft", None)` (Anlage ohne Kennung),
    `("kennung", <Kennung>)` oder `("unklar", None)` (Datei vorhanden, aber unlesbar/ungültig)."""
    try:
        text = _agy_anlage_datei(thema).read_text(encoding="utf-8")
    except FileNotFoundError:
        return "fehlt", None
    except (OSError, ValueError):   # auch UnicodeDecodeError (Unterklasse von ValueError)
        return "unklar", None
    try:
        roh = json.loads(text)
    except ValueError:
        return "unklar", None
    if not isinstance(roh, dict) or roh.get("thema") != thema:
        return "unklar", None
    kennung = roh.get("kennung")
    if isinstance(kennung, str) and kennung:
        return "kennung", kennung
    if kennung is None and roh.get("zustand") == "laeuft":
        return "laeuft", None
    return "unklar", None


def _agy_anlage_schreiben(thema: str, kennung: str | None) -> None:
    """Vermerk atomar schreiben: ohne Kennung = „Anlage läuft“ (vor `chat_anlegen`), mit Kennung nach der Anlage."""
    inhalt = {"thema": thema, "kennung": kennung}
    if kennung is None:
        inhalt["zustand"] = "laeuft"
    signale._atomar_schreiben(_agy_anlage_datei(thema), json.dumps(inhalt))


def _agy_anlage_loeschen(thema: str) -> None:
    """Vermerk löschen; ein Fehler dabei bricht nie den Lauf ab (nur Protokoll)."""
    try:
        _agy_anlage_datei(thema).unlink()
    except FileNotFoundError:
        pass
    except OSError as fehler:
        protokoll.schreiben("", thema, "agy_anlage_vermerk_bleibt", type(fehler).__name__)


def _zurueck_tauschen(thema: str, alt: str, neu: str) -> None:
    """Kein Vorgang entstanden: den bisherigen Antigravity-Chat wieder verbinden, sonst bliebe das Thema bei einem Chat ohne Auftrag."""
    if not alt:
        return
    try:
        chat_zuordnung.ersetzen("agy", neu, alt, thema)
    except Exception as fehler:  # noqa: BLE001
        protokoll.schreiben("", thema, "agy_rueckzuordnung_offen", type(fehler).__name__)


def _pfade(kandidat: KaskadeKandidat, repo: Path) -> tuple[str, Path, Path]:
    """`(laufend_rel, laufende Übergabe, Besitzdatei)` des Themas."""
    laufend_rel = paare.laufend_bilden(kandidat.thema)
    paar = next((p for p in paare.lesen() if p.thema == kandidat.thema), None)
    if paar is not None:
        laufend_rel = paar.laufend
    return laufend_rel, repo / laufend_rel, besitz.pfad(repo, laufend_rel)


def _altersausnahme_ab(
    kandidat: KaskadeKandidat,
    master_pfad: Path,
    jetzt: datetime,
    frisch: Callable[[str], HarnessStand | None],
) -> datetime | None:
    """Besitzbeginn für die Ausnahme „toter Vorbesitzer“, sonst `None` (normale 2-h-Grenze).

    Nur bei `vorbesitzer_limit` und nur, wenn die **frische** Prüfung den Besitzer weiter im Limit sieht und die
    Besitzzeile noch dem Besitzer des Kandidaten gehört. Nicht lesbare Zeit oder Prüfung ergibt `None`.
    """
    if not kandidat.vorbesitzer_limit:
        return None
    try:
        stand = frisch(kandidat.von)
    except Exception:  # noqa: BLE001 - nicht prüfbar: normale Altersgrenze
        return None
    if not _voll(stand):
        return None
    text = besitz.lesen(master_pfad)
    if besitz.besitzer(text) == besitz.RESERVIERT:
        text = _verwaister_vorbesitz(kandidat.thema, text) or ""
    if not text or besitz.besitzer(text) != kandidat.von:
        return None
    return besitz.besitzzeit(text)


def _kandidat_ausfuehren(
    kandidat: KaskadeKandidat,
    *,
    repo: Path,
    jetzt: datetime,
    warte: Callable[[float], None],
    head_lesen: Callable[[], str],
    git,
    frist: float,
    chat_anlegen: Callable[[str, str], str | None],
    fortsetzer,
    uhr: Callable[[], datetime] | None = None,
    frisch: Callable[[str], HarnessStand | None] | None = None,
) -> automatik.Stand:
    from . import zusammenhang      # erst hier: das Modul liest Board-Daten, und die hängen über die Entscheidungen an der Kaskade
    if kandidat.blocker is not None:
        return automatik.Stand(kandidat.thema, kandidat.grund, kandidat.blocker)

    laufend_rel, laufend_datei, master_pfad = _pfade(kandidat, repo)
    frisch = frisch or _frisch_fuer(kandidat.thema, jetzt)
    # Ganz zuerst, vor Vorabprüfung, Chatanlage und Reservierung: darf die Altersgrenze entfallen?
    ab = _altersausnahme_ab(kandidat, master_pfad, jetzt, frisch)

    # Vor jeder möglichen Chat-Neuanlage (`agy`) erst prüfen, ob überhaupt ein gültiger Übergabepunkt vorliegt.
    vorab_bereit, vorab_status = automatik.uebergabepunkt(
        laufend_datei, head_lesen(), jetzt, thema=kandidat.thema, repo=repo, git=git, ohne_altersgrenze_ab=ab,
    )
    if not vorab_bereit:
        phase = "sensibel_verstoss_wartet_auf_abgabe" if kandidat.aktion == "sensibel_einzug" else None
        if kandidat.aktion == "limit_wechsel":      # #279: Das alte Programm kann keine Notiz mehr schreiben
            with zustand.thema_sperre(kandidat.thema, frist=frist) as frei:
                grund = zusammenhang.notiz_sichern(
                    kandidat.thema, kandidat.von, kandidat.ziel, repo, jetzt, head_lesen=head_lesen,
                    im_limit=lambda: _voll(frisch(kandidat.von))) if frei else "Sperre belegt"
            if not grund:      # die Kopfzeile muss älter sein als der Vergleichszeitpunkt, deshalb erst im nächsten Takt
                return automatik.Stand(kandidat.thema, "Notiz vorbereitet, Übergabe im nächsten Takt", "notiz_vorbereitet")
            zusammenhang.grund_merken(kandidat.thema, grund, jetzt)
        return automatik.Stand(kandidat.thema, vorab_status, phase)

    ziel_chat = kandidat.ziel_chat
    abgeloest = ""      # #547: bisheriger Antigravity-Chat, wenn ein neuer mit dem anderen Kontingent übernimmt

    angelegt: av.Vorgang | None = None
    with zustand.thema_sperre(kandidat.thema, frist=frist) as frei:
        if not frei:
            return automatik.Stand(kandidat.thema, "übersprungen – Sperre belegt")

        # Neuanlage eines Antigravity-Chats nur unter der Themensperre und nach frischer Zuordnungsprüfung:
        # parallele Läufe legen so keinen doppelten Chat an (R137 Punkt 5).
        if kandidat.ziel == "agy":
            frisch = ziel_chat_fuer(kandidat.thema, "agy")
            if frisch is not None and ziel_chat is None and kandidat.agy_gruppe not in ("", agy_senden.chat_gruppe(frisch["kennung"])):
                abgeloest, frisch = frisch["kennung"], None
            if frisch is not None:
                ziel_chat = frisch
                _agy_anlage_loeschen(kandidat.thema)   # bestehende Zuordnung gewinnt vor jedem Vermerk
            elif ziel_chat is None:
                zustand_anlage, ausstehend = _agy_anlage_lesen(kandidat.thema)
                if ausstehend and kandidat.agy_gruppe not in ("", agy_senden.chat_gruppe(ausstehend)):
                    zustand_anlage, ausstehend = "fehlt", None      # angelegt für das andere Kontingent, das jetzt voll ist
                if zustand_anlage == "kennung" and ausstehend:
                    # Angelegt, aber noch nicht bestätigt: nur erneut bestätigen, nie einen zweiten Chat anlegen.
                    try:
                        if not abgeloest:
                            chat_zuordnung.bestaetigen("agy", ausstehend, kandidat.thema)
                    except Exception as fehler:  # noqa: BLE001
                        return automatik.Stand(
                            kandidat.thema,
                            f"Antigravity-Chat {ausstehend} angelegt, Zuordnung weiter nicht bestätigbar "
                            f"({type(fehler).__name__}) – keine Neuanlage",
                            "fehler",
                        )
                    if not abgeloest:
                        _agy_anlage_loeschen(kandidat.thema)
                    neue_id = ausstehend
                elif zustand_anlage != "fehlt":
                    # Vermerk ohne Kennung (Absturz während der Anlage) oder unlesbar: ob ein Chat entstand, ist
                    # unklar – nie neu anlegen.
                    return automatik.Stand(
                        kandidat.thema,
                        "Antigravity-Chat-Anlage unklar – bitte Zielchat in OrbitDesk zuordnen",
                        "fehler",
                    )
                else:
                    # Vermerk **vor** der Anlage: scheitert er, wird nichts angelegt. Die Themensperre hält während
                    # der Anlage; begrenzt wird sie durch das Zeitlimit des Antigravity-Aufrufs (`agy_senden`).
                    try:
                        _agy_anlage_schreiben(kandidat.thema, None)
                    except OSError as fehler:
                        return automatik.Stand(
                            kandidat.thema,
                            f"Antigravity-Anlage nicht vermerkbar ({type(fehler).__name__}) – kein Chat angelegt",
                            "fehler",
                        )
                    modell = {"modell": agy_senden.MODELL_JE_GRUPPE["claude"]} if kandidat.agy_gruppe == "claude" else {}
                    neue_id = chat_anlegen(kandidat.thema, laufend_rel, **modell)
                    if not neue_id:
                        # Keine Kennung (z. B. Zeitlimit nach der Anlage): ob ein Chat entstand, ist unklar. Der Vermerk
                        # „Anlage läuft“ bleibt stehen, der nächste Lauf legt nicht neu an (Auflösung per Zuordnung).
                        return automatik.Stand(
                            kandidat.thema,
                            "Antigravity-Chat-Anlage unklar – bitte Zielchat in OrbitDesk zuordnen",
                            "fehler",
                        )
                    try:
                        if modell:
                            agy_senden.chat_gruppe_merken(neue_id, "claude")
                        _agy_anlage_schreiben(kandidat.thema, neue_id)
                    except (OSError, zustand.SperrFehler) as fehler:
                        return automatik.Stand(
                            kandidat.thema,
                            f"Antigravity-Chat {neue_id} angelegt, Vermerk nicht möglich ({type(fehler).__name__}) "
                            "– Anlage unklar, bitte Zielchat in OrbitDesk zuordnen",
                            "fehler",
                        )
                    if not abgeloest:
                        try:
                            chat_zuordnung.bestaetigen("agy", neue_id, kandidat.thema)
                        except Exception as fehler:  # noqa: BLE001
                            return automatik.Stand(
                                kandidat.thema, f"Antigravity-Zuordnung fehlgeschlagen ({type(fehler).__name__})", "fehler"
                            )
                        _agy_anlage_loeschen(kandidat.thema)
                ziel_chat = {"werkzeug": "agy", "kennung": neue_id}
        if ziel_chat is None:
            return automatik.Stand(kandidat.thema, f"Kein gebundener Zielchat für {kandidat.ziel}", "kein_ziel_chat")

        bereit, status = automatik.uebergabepunkt(
            laufend_datei, head_lesen(), jetzt, thema=kandidat.thema, repo=repo, git=git, ohne_altersgrenze_ab=ab,
        )
        if not bereit:
            phase = "sensibel_verstoss_wartet_auf_abgabe" if kandidat.aktion == "sensibel_einzug" else None
            return automatik.Stand(kandidat.thema, status, phase)

        if kandidat.aktion == "limit_wechsel":
            # #279: Seit dem Schreiben der Notiz kann der alte Chat weitergemacht haben
            if grund := zusammenhang.noch_ruhig(kandidat.thema, kandidat.von, repo, laufend_datei, jetzt):
                zusammenhang.grund_merken(kandidat.thema, grund, jetzt)
                return automatik.Stand(kandidat.thema, automatik.STATUS_UEBERGABEPUNKT)
        # Schalter, Ziel oder Einstufung können sich seitdem geändert haben: dann geht kein Chattext mit
        if not zusammenhang.vor_zustellung(kandidat.thema, kandidat.ziel, repo):
            return automatik.Stand(kandidat.thema, "Notiz wird gerade geändert, nächster Versuch im nächsten Takt")

        text = automatik._reservierung_aufloesen(master_pfad, jetzt, thema=kandidat.thema)
        if besitz.besitzer(text) == besitz.RESERVIERT:
            return automatik.Stand(kandidat.thema, automatik.STATUS_RESERVIERT)
        if besitz.besitzer(text) != kandidat.von:
            return automatik.Stand(kandidat.thema, f"Besitz geändert ({besitz.besitzer(text)})")
        if ab is not None and besitz.besitzzeit(text) != ab:
            # R1/2: Unter der Sperre muss noch dieselbe Besitzphase gelten, nicht nur derselbe Rollenname
            return automatik.Stand(kandidat.thema, "Besitz geändert (neue Besitzphase)")

        schutzgrund = _kaskaden_schutzgrund(kandidat, text)
        if schutzgrund:
            return automatik.Stand(kandidat.thema, schutzgrund, "wechselregel_geaendert")

        lauf_id = automatik._neue_lauf_id()
        reservierung = besitz.zeile(besitz.RESERVIERT, lauf_id, jetzt.isoformat(), "vorzustand", text)
        besitz.schreiben(master_pfad, reservierung)

        warte(automatik.WARTE_SEKUNDEN)

        bereit, status = automatik.uebergabepunkt(
            laufend_datei, head_lesen(), jetzt, vor=jetzt, thema=kandidat.thema, repo=repo, git=git,
            ohne_altersgrenze_ab=ab,
        )
        grund = zusammenhang.noch_ruhig(kandidat.thema, kandidat.von, repo, laufend_datei, jetzt) \
            if bereit and kandidat.aktion == "limit_wechsel" else ""
        if grund:
            zusammenhang.grund_merken(kandidat.thema, grund, jetzt)
            bereit, status = False, automatik.STATUS_UEBERGABEPUNKT
        if not bereit:
            besitz.vergleiche_und_schreibe(master_pfad, reservierung, text)
            phase = "sensibel_verstoss_wartet_auf_abgabe" if kandidat.aktion == "sensibel_einzug" else None
            return automatik.Stand(kandidat.thema, status, phase)

        if besitz.lesen(master_pfad) != reservierung:
            return automatik.Stand(kandidat.thema, "Reservierung ersetzt – kein Versand")

        try:
            nachweis = abgabe_nachweis.pruefen(
                kandidat.thema, None, repo, jetzt, git=git, vorab=True, vor=jetzt,
                head=head_lesen(), ohne_paar=True, ohne_altersgrenze_ab=ab,
            )
        except abgabe_nachweis.NachweisFehler:
            besitz.vergleiche_und_schreibe(master_pfad, reservierung, text)
            phase = "sensibel_verstoss_wartet_auf_abgabe" if kandidat.aktion == "sensibel_einzug" else None
            return automatik.Stand(kandidat.thema, automatik.STATUS_VERALTET, phase)

        schutzgrund = _kaskaden_schutzgrund(kandidat, text)
        if schutzgrund:
            besitz.vergleiche_und_schreibe(master_pfad, reservierung, text)
            return automatik.Stand(kandidat.thema, schutzgrund, "wechselregel_geaendert")

        if not besitz.vergleiche_und_schreibe(master_pfad, reservierung, text):
            return automatik.Stand(kandidat.thema, "Reservierung ersetzt – kein Versand")

        # #547: Erst jetzt tauschen. Bricht vorher etwas ab, bleibt der alte Chat verbunden, und der Vermerk verhindert einen zweiten neuen.
        if abgeloest:
            try:
                chat_zuordnung.ersetzen("agy", abgeloest, ziel_chat["kennung"], kandidat.thema)
            except Exception as fehler:  # noqa: BLE001
                return automatik.Stand(kandidat.thema, f"Antigravity-Zuordnung fehlgeschlagen ({type(fehler).__name__})", "fehler")
        try:
            angelegt = av.automatik_anlegen(
                kandidat.thema, kandidat.automatik_id, ziel_chat, text, nachweis.als_dict(), jetzt
            )
        except (OSError, ValueError, zustand.SperrFehler, assistent.AssistentFehler):
            _zurueck_tauschen(kandidat.thema, abgeloest, ziel_chat["kennung"])
            return automatik.Stand(kandidat.thema, "Vermerk nicht möglich – kein Wechsel", "fehler")
        if angelegt is not None and abgeloest:
            _agy_anlage_loeschen(kandidat.thema)
        if angelegt is None:
            _zurueck_tauschen(kandidat.thema, abgeloest, ziel_chat["kennung"])
            return automatik.Stand(kandidat.thema, "Vorgang oder Kennung existiert bereits – kein zweiter Versand")

    # Außerhalb der Themensperre fortsetzen (Transporte nie unter Sperre!)
    protokoll.schreiben(angelegt.id, angelegt.thema, "kaskade_ausgeloest", f"{kandidat.aktion}:{kandidat.von}->{kandidat.ziel}")
    if nachweis.ausnahme_alter:
        alter = jetzt - signale._iso(nachweis.kopfzeit)
        protokoll.schreiben(angelegt.id, angelegt.thema, "uebergabepunkt_alt",
                            f"{kandidat.von} im Limit, Kopfzeile {int(alter.total_seconds() // 60)} min alt")
    return automatik._assistent_ausloesen(angelegt, repo, fortsetzer, jetzt, git, uhr)


def _frisch_fuer(thema: str, jetzt: datetime,
                 fn: Callable[[str], Mapping[str, HarnessStand]] | None = None, *,
                 schwelle: int | None = None,
                 uhr: Callable[[], datetime] | None = None) -> Callable[[str], HarnessStand | None]:
    """Frische Einzelprüfung eines Harnesses (eingespeiste `verfuegbarkeiten_fn` für Tests, sonst Messung).

    Gemessen wird zur **aktuellen** Uhrzeit (`uhr`, sonst `jetzt`) und mit derselben Schwelle wie der Lauf (R1/3).
    """
    if fn is not None:
        return lambda harness: fn(thema).get(harness)
    return lambda harness: harness_verfuegbarkeit(harness, jetzt=uhr() if uhr is not None else jetzt,
                                                  schwelle=schwelle, thema=thema)


def _trocken_stand(k: KaskadeKandidat, repo: Path, jetzt: datetime, head_lesen: Callable[[], str], git,
                   frisch: Callable[[str], HarnessStand | None]) -> automatik.Stand:
    """Trockenlauf: dieselbe Vorabprüfung wie der Echtlauf, aber ohne jede Wirkung (nur lesend)."""
    if k.blocker:
        return automatik.Stand(k.thema, k.grund, k.blocker)
    _rel, laufend_datei, master_pfad = _pfade(k, repo)
    ab = _altersausnahme_ab(k, master_pfad, jetzt, frisch)
    bereit, status = automatik.uebergabepunkt(
        laufend_datei, head_lesen(), jetzt, thema=k.thema, repo=repo, git=git, ohne_altersgrenze_ab=ab,
    )
    if not bereit:
        return automatik.Stand(k.thema, status, "sensibel_verstoss_wartet_auf_abgabe" if k.aktion == "sensibel_einzug" else None)
    alt = ""
    if ab is not None:
        kopf = automatik.kopfzeile_lesen(laufend_datei)
        if kopf is not None and jetzt - kopf[1] > automatik.FRIST_KOPFZEILE:
            alt = ", Kopfzeile alt – Ausnahme toter Vorbesitzer"
    return automatik.Stand(k.thema, f"Vorprüfung ok ({k.aktion}: {k.von} -> {k.ziel}){alt}", k.automatik_id)


def lauf(
    jetzt: datetime | None = None,
    *,
    repo: Path | None = None,
    trocken: bool = False,
    schwelle: int | None = None,
    an: bool | None = None,
    rueckweg_an: bool | None = None,
    auto_chat_anlegen: bool | None = None,
    warte: Callable[[float], None] | None = None,
    head: str | Callable[[], str] | None = None,
    git=None,
    frist: float = zustand.FRIST_SEKUNDEN,
    profile: Mapping[str, modi.Profil] | None = None,
    paare_liste: list[paare.Paar] | None = None,
    vorgangsliste: list[av.Vorgang] | None = None,
    ausgeloest: Collection[str] | None = None,
    zuordnung: Mapping[str, str] | None = None,
    verfuegbarkeiten_fn: Callable[[str], Mapping[str, HarnessStand]] | None = None,
    matrix_datei: Path | None = None,
    chat_anlegen: Callable[[str, str], str | None] | None = None,
    fortsetzer=None,
) -> list[automatik.Stand]:
    """Führt einen vollständigen 4-Harness-Kaskadenlauf aus (oder gibt trocken alle Kandidaten/Blocker zurück)."""
    uhr = assistent._uhr_fuer(jetzt) if jetzt is None else None   # eingespeistes `jetzt` bleibt fest (Tests)
    jetzt = jetzt or datetime.now(timezone.utc)
    an = anzeige.automatik_an() if an is None else an
    if not an:
        return [automatik.Stand("", automatik.STATUS_AUS)]
    if repo is None:
        try:
            repo = uebergabe.haupt_wurzel(uebergabe.repo_wurzel())
        except uebergabe.UebergabeFehler:
            return [automatik.Stand("", "Repo nicht bestimmbar – kein Kaskadenlauf", "fehler")]

    kandidaten = kaskade_faellige(
        jetzt=jetzt,
        repo=repo,
        schwelle=schwelle,
        an=an,
        rueckweg_an=rueckweg_an,
        auto_chat_anlegen=auto_chat_anlegen,
        profile=profile,
        paare_liste=paare_liste,
        vorgangsliste=vorgangsliste,
        ausgeloest=ausgeloest,
        zuordnung=zuordnung,
        verfuegbarkeiten_fn=verfuegbarkeiten_fn,
        matrix_datei=matrix_datei,
    )
    if not kandidaten:
        return []
    head_lesen = automatik._head_lesen(repo, git, head)
    if trocken:
        return [_trocken_stand(k, repo, jetzt, head_lesen, git, _frisch_fuer(k.thema, jetzt, verfuegbarkeiten_fn,
                                                                               schwelle=schwelle, uhr=uhr))
                for k in kandidaten]

    warte_fn = warte or time.sleep
    anlegen_fn = chat_anlegen or agy_senden.neues_gespraech
    fortsetzen_fn = fortsetzer or assistent.fortsetzen
    return [
        _kandidat_ausfuehren(
            k,
            repo=repo,
            jetzt=jetzt,
            warte=warte_fn,
            head_lesen=head_lesen,
            git=git,
            frist=frist,
            chat_anlegen=anlegen_fn,
            fortsetzer=fortsetzen_fn,
            uhr=uhr,
            frisch=_frisch_fuer(k.thema, jetzt, verfuegbarkeiten_fn, schwelle=schwelle, uhr=uhr),
        )
        for k in kandidaten
    ]
