"""Limit-Timer und Auto-Resume-Wächter für pausierte Chats in OrbitDesk."""
from __future__ import annotations

import json
import logging
import re
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from . import agy_senden, codex_senden, signale

logger = logging.getLogger("orbitdesk.limit_waechter")

DATEI_NAME = "wartende_tasks.json"
MINDEST_SPERRFRIST_MINUTEN = 30


def wartende_tasks_datei(daten_dir: Path | None = None) -> Path:
    ordner = daten_dir or signale.daten_ordner()
    return ordner / DATEI_NAME


def wartende_tasks_lesen(daten_dir: Path | None = None) -> list[dict[str, Any]]:
    datei = wartende_tasks_datei(daten_dir)
    if not datei.exists():
        return []
    try:
        daten = json.loads(datei.read_text(encoding="utf-8"))
        if isinstance(daten, list):
            return [d for d in daten if isinstance(d, dict)]
    except Exception as fehler:
        logger.warning("Fehler beim Lesen von %s: %s", datei, fehler)
    return []


def wartende_tasks_schreiben(tasks: list[dict[str, Any]], daten_dir: Path | None = None) -> None:
    datei = wartende_tasks_datei(daten_dir)
    signale._atomar_schreiben(datei, json.dumps(tasks, ensure_ascii=False, indent=2))


def registriere_limit_pause(
    thema: str,
    harness: str,
    session_id: str,
    limit_typ: str,
    daten_dir: Path | None = None,
    jetzt: datetime | None = None,
) -> dict[str, Any]:
    """Registriert einen pausierten Chat atomar in wartende_tasks.json."""
    jetzt_dt = jetzt or datetime.now(timezone.utc)
    jetzt_iso = jetzt_dt.isoformat()
    harness_norm = (harness or "agy").lower().strip()

    reset_zeit_iso: str | None = None

    if harness_norm in ("claude", "codex"):
        try:
            for k in signale.alle_lesen(jetzt=jetzt_dt):
                if k.master.lower() == harness_norm:
                    f = k.fenster_nach_name("5h") or k.fenster_nach_name("Woche")
                    if f and f.reset:
                        reset_zeit_iso = f.reset.isoformat()
                        break
        except Exception as err:
            logger.warning("Reset-Ermittlung fuer %s fehlgeschlagen: %s", harness_norm, err)

    if not reset_zeit_iso:
        # Feste Mindestsperrfrist (30 Minuten) ab Limit-Eintritt, ohne rollierende Verschiebung
        reprobe_ab = jetzt_dt + timedelta(minutes=MINDEST_SPERRFRIST_MINUTEN)
        reset_zeit_iso = reprobe_ab.isoformat()

    eintrag: dict[str, Any] = {
        "thema": thema,
        "harness": harness_norm,
        "session_id": session_id,
        "limit_typ": limit_typ,
        "limit_zeitpunkt": jetzt_iso,
        "reset_zeit": reset_zeit_iso,
        "status": "wartet",
        "erstellt_am": jetzt_iso,
    }

    bisher = wartende_tasks_lesen(daten_dir)
    # Bestehenden Eintrag für selbes Thema und Harness aktualisieren oder anfügen
    aktualisiert = False
    neue_liste = []
    for t in bisher:
        if t.get("thema") == thema and t.get("harness") == harness_norm and t.get("status") == "wartet":
            neue_liste.append(eintrag)
            aktualisiert = True
        else:
            neue_liste.append(t)
    if not aktualisiert:
        neue_liste.append(eintrag)

    wartende_tasks_schreiben(neue_liste, daten_dir)
    return eintrag


def naechster_limit_reset(jetzt: datetime | None = None) -> tuple[str, str, float | None] | None:
    """Ermittelt das zeitlich nächste freiwerdende Kontingent."""
    jetzt_dt = jetzt or datetime.now(timezone.utc)
    naechste: tuple[str, str, float | None] | None = None
    min_sek: float | None = None

    # Claude und Codex prüfen
    try:
        for k in signale.alle_lesen(jetzt=jetzt_dt):
            if k.fehler:
                continue
            for f in k.fenster:
                if f.reset and f.prozent is not None and f.prozent >= 80:
                    diff = (f.reset - jetzt_dt).total_seconds()
                    if diff > 0 and (min_sek is None or diff < min_sek):
                        min_sek = diff
                        dt_lokal = f.reset.astimezone() if f.reset.tzinfo else f.reset
                        uhrzeit_str = dt_lokal.strftime("%H:%M")
                        naechste = (f"{k.master} {f.name}", uhrzeit_str, diff)
    except Exception as err:
        logger.warning("Fehler bei naechster_limit_reset: %s", err)

    # Antigravity-Fenster in denselben Minimum-Vergleich aufnehmen (R130-1): ein früherer Antigravity-Reset
    # schlägt einen späteren Claude-/Codex-Reset, und eine 429-Probe verdeckt keinen bekannten Reset.
    gem_dynamisch: tuple[str, str, float | None] | None = None
    try:
        gm = signale.gemini_lesen(jetzt=jetzt_dt, auto_refresh=False)
        if not gm.fehler:
            for f in gm.fenster:
                if f.zurueckgesetzt or f.prozent is None or round(f.prozent) < 100:
                    continue
                bezeichnung = f"Antigravity {f.name}"
                if f.reset is not None and f.reset > jetzt_dt:
                    diff = (f.reset - jetzt_dt).total_seconds()
                    if min_sek is None or diff < min_sek:
                        min_sek = diff
                        dt_lokal = f.reset.astimezone() if f.reset.tzinfo else f.reset
                        naechste = (bezeichnung, dt_lokal.strftime("%H:%M"), diff)
                elif gem_dynamisch is None:
                    gem_dynamisch = (bezeichnung, "unbekannt (Re-Probe aktiv)", None)
        if naechste is None:
            if signale.antigravity_probe_429_aktiv(jetzt=jetzt_dt):
                return ("Antigravity", "unbekannt (Re-Probe aktiv)", None)
            if gem_dynamisch is not None:
                return gem_dynamisch
    except Exception:
        pass

    return naechste


def reaktiviere_chat(
    harness: str,
    session_id: str,
    prompt: str = "Weiter",
    trockenlauf: bool = False,
) -> bool:
    """Führt den transportkonformen Weck-Aufruf je nach Ziel-Harness aus."""
    h = (harness or "agy").lower().strip()
    if trockenlauf:
        return True

    try:
        if h == "agy":
            res = agy_senden.nachricht_senden(kennung=session_id, text=prompt)
            return res in ("ok", "gesendet")
        elif h == "codex":
            prog = codex_senden.programm() or "codex.exe"
            cmd = [prog, "queue", "--thread", session_id, "--message", prompt]
            subprocess.Popen(cmd, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            return True
        elif h == "claude":
            cmd = ["claude", "--resume", session_id, "-p", prompt]
            subprocess.Popen(cmd, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            return True
        elif h == "hermes":
            cmd = ["hermes", "--resume", session_id, "-p", prompt]
            subprocess.Popen(cmd, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            return True
    except Exception as fehler:
        logger.error("Reaktivierung fuer %s (%s) fehlgeschlagen: %s", h, session_id, fehler)
        return False

    return False


def pruefe_und_wecke_faellige_tasks(
    jetzt: datetime | None = None,
    daten_dir: Path | None = None,
    trockenlauf: bool = False,
) -> list[dict[str, Any]]:
    """Prüft alle wartenden Tasks und weckt sie auf, sobald das Limit vorbei ist."""
    jetzt_dt = jetzt or datetime.now(timezone.utc)
    tasks = wartende_tasks_lesen(daten_dir)
    geweckt: list[dict[str, Any]] = []
    geaendert = False

    for t in tasks:
        if t.get("status") != "wartet":
            continue

        harness = t.get("harness", "agy").lower()
        session_id = t.get("session_id", "")
        reset_zeit_str = t.get("reset_zeit")
        frist_abgelaufen = False

        if reset_zeit_str:
            try:
                reset_dt = datetime.fromisoformat(reset_zeit_str.replace("Z", "+00:00"))
                if jetzt_dt >= reset_dt:
                    frist_abgelaufen = True
            except Exception:
                pass

        faellig = False
        if harness == "agy":
            # Bei Antigravity: Mindestsperrfrist (30 Min) abgelaufen UND bestätigte freie Wochenquote (< 100 %).
            # Fail-closed (R126-2): bei Offline-Fehler, veralteter Messung oder fehlender Wochenquote nie wecken.
            if frist_abgelaufen:
                probe_frei = False
                try:
                    if not signale.antigravity_probe_429_aktiv(jetzt=jetzt_dt):
                        gm = signale.gemini_lesen(jetzt=jetzt_dt, auto_refresh=False)
                        woche = gm.fenster_nach_name("Gemini Woche") if not gm.fehler else None
                        if woche is not None and not woche.zurueckgesetzt and woche.prozent is not None and round(woche.prozent) < 100:
                            probe_frei = True
                except Exception:
                    pass
                faellig = probe_frei
            else:
                faellig = False
        elif harness in ("claude", "codex"):
            # Bei Claude/Codex: Mindest-Reset-Zeitpunkt erreicht ODER frische Messung zeigt freie Quote (< 90%)
            if frist_abgelaufen:
                faellig = True
            else:
                try:
                    for k in signale.alle_lesen(jetzt=jetzt_dt):
                        if k.master.lower() == harness and not k.fehler:
                            f = k.fenster_nach_name("5h")
                            if f and f.prozent is not None and f.prozent < 90.0:
                                faellig = True
                except Exception:
                    pass
        else:
            faellig = frist_abgelaufen

        if faellig:
            ok = reaktiviere_chat(harness=harness, session_id=session_id, prompt="Weiter", trockenlauf=trockenlauf)
            t["status"] = "reaktiviert" if ok else "wecken_fehlgeschlagen"
            t["reaktiviert_am"] = jetzt_dt.isoformat()
            geweckt.append(dict(t))
            geaendert = True

    if geaendert:
        wartende_tasks_schreiben(tasks, daten_dir)

    return geweckt


def naechster_limit_reset_bericht(jetzt: datetime | None = None) -> str:
    """Mundgerechter deutscher Sprachbericht für Klaus TTS / Orbi."""
    jetzt_dt = jetzt or datetime.now(timezone.utc)
    info = naechster_limit_reset(jetzt=jetzt_dt)
    if not info:
        # Keine pauschale Entwarnung („Alle Kontingente sind frei“), solange Antigravity oder eine seiner
        # drei Hauptgruppen (`Gemini 5h`, `Gemini Woche`, `GPT/Claude 5h`) ungemessen/offline/abgelaufen ist (R130/R131).
        try:
            gm = signale.gemini_lesen(jetzt=jetzt_dt, auto_refresh=False)
            hauptgruppen = ("Gemini 5h", "Gemini Woche", "GPT/Claude 5h")
            fehlend = []
            if gm.fehler:
                fehlend.append(gm.fehler)
            else:
                for name in hauptgruppen:
                    f = gm.fenster_nach_name(name)
                    if f is None or f.prozent is None:
                        fehlend.append(f"{name}: unbekannt")
                    elif f.zurueckgesetzt:
                        fehlend.append(f"{name}: neu, nicht gemessen")
            if fehlend:
                return f"Aktuell liegen keine bekannten Limit-Sperren vor; offen/unbekannt: {', '.join(fehlend)}."
        except Exception:
            return "Aktuell liegen keine bekannten Limit-Sperren vor; der Antigravity-Status ist jedoch unbekannt."
        return "Aktuell liegen keine aktiven Limit-Einschränkungen vor. Alle Kontingente sind frei."

    harness, uhrzeit, sek = info
    if sek is None:
        return f"Bei {harness} ist die Restzeit dynamisch. Ein automatischer Re-Probe prüft die Freigabe."

    minuten = max(1, int(sek // 60))
    stunden = minuten // 60
    rest_min = minuten % 60

    if stunden > 0:
        zeit_text = f"{stunden} Stunde{'n' if stunden > 1 else ''} und {rest_min} Minute{'n' if rest_min != 1 else ''}"
    else:
        zeit_text = f"{minuten} Minute{'n' if minuten != 1 else ''}"

    return f"Das Limit von {harness} setzt sich in {zeit_text} um {uhrzeit} Uhr zurück."


def wartende_tasks_bericht(daten_dir: Path | None = None) -> str:
    """Mundgerechter Sprachbericht über wartende Aufgaben."""
    tasks = [t for t in wartende_tasks_lesen(daten_dir) if t.get("status") == "wartet"]
    if not tasks:
        return "Aktuell warten keine Chats auf Limit-Freigaben."

    teile = []
    for t in tasks:
        th = t.get("thema", "unbekannt")
        h = t.get("harness", "Agent")
        teile.append(f"Thema {th} in {h}")

    return f"Aktuell warten {len(tasks)} Chats auf Kontingent-Freigabe: {', '.join(teile)}. Sobald das Limit frei ist, werden sie automatisch wieder angestoßen."
