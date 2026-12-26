"""Sprachsteuerungs- und Abfrage-Zentrale für OrbitDesk („Telefonagent“ / Voice-Rolls-Mode).

Formatiert den aktuellen Leitwarten-Status in flüssige, prägnante Sprachantworten (TTS-optimiert):
- `was_laeuft_wo()`: Aktuelle Worker, laufende Arbeit und nächste Schritte über alle Projekte.
- `offene_pruefungen_und_blocker()`: Anstehende Prüfungen, offene Abnahmen und Wartegründe.
- `fragen_an_robin()`: Ungeklärte Entscheidungen oder Punkte, die Robins Eingriff erfordern.
- `thema_ansage(thema)`: Kompakte Sprachzusammenfassung für ein einzelnes Projekt.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from . import assistent, kosten_budget, modi, paare, ziele


def _harness_anzeige(name: Any) -> str:
    """Sprechname eines Harness für Anzeige- und Sprachtexte (die Quelle heißt „Claude“, gemeint ist Claude Code)."""
    text = str(name or "").strip()
    return "Claude Code" if text.lower() == "claude" else text


def _rechnend_text(r: dict[str, Any]) -> str:
    """„<Harness> im Thema <Thema>“ bzw. „<Harness> ohne zugeordnetes Thema“ (nie eine Sitzungskennung)."""
    wer = _harness_anzeige(r.get("harness"))
    thema = str(r.get("thema") or "").strip()
    if not thema or _ist_kennung(thema):
        return f"{wer} ohne zugeordnetes Thema"
    return f"{wer} im Thema {thema}"


def was_laeuft_wo() -> str:
    """Sprachausgabe für 'Was geht gerade wo? / Was läuft wo?'."""
    themen = paare.lesen()

    from . import chat_inspektor

    rechnende = {}
    ohne_thema: list[dict[str, Any]] = []
    try:
        for r in chat_inspektor.wer_rechnet_gerade():
            if str(r.get("thema") or "").strip():
                rechnende[r["thema"]] = r
            else:
                ohne_thema.append(r)
    except Exception:
        pass

    # Rechnende Agenten ohne registriertes Thema dürfen nicht verschwiegen werden – sonst sagt die
    # Ansage fälschlich überall „Keine aktive Arbeit gemeldet".
    fremd_satz = ""
    if rechnende or ohne_thema:
        bekannt = {p.thema for p in themen}
        fremd = [r for r in rechnende.values() if r["thema"] not in bekannt] + ohne_thema
        if fremd:
            fremd_satz = " Daneben rechnet gerade: " + "; ".join(_rechnend_text(r) for r in fremd) + "."

    if not themen:
        return "Aktuell sind keine Coding-Projekte in OrbitDesk eingerichtet." + fremd_satz

    saetze = []
    for p in themen:
        profil = modi.profil(p.thema)
        ziel = ziele.goal_lesen(p.thema)
        master = profil.master.upper()
        if master == "AGY":
            master = "Antigravity"
        elif master == "CODEX":
            master = "Codex"
        elif master == "HERMES":
            master = "Hermes"
        elif master == "CLAUDE":
            master = "Claude Code"

        if p.thema in rechnende:
            r_info = rechnende[p.thema]
            live_status = f"Rechnet aktuell aktiv ({r_info.get('detail', 'führt Aktionen aus')})."
            arbeit = f"{live_status} {ziel.laufende_arbeit}" if (ziel and ziel.laufende_arbeit) else live_status
        else:
            arbeit = ziel.laufende_arbeit if (ziel and ziel.laufende_arbeit) else "Keine aktive Arbeit gemeldet."
        naechster = f" Als Nächstes geplant: {ziel.naechster_schritt}." if (ziel and ziel.naechster_schritt) else ""
        warte = f" Achtung: {ziel.wartegrung}." if (ziel and ziel.wartegrung) else ""

        saetze.append(f"Im Projekt {p.thema} führt aktuell {master}. {arbeit}{naechster}{warte}")

    return " ".join(saetze) + fremd_satz


def offene_pruefungen_und_blocker() -> str:
    """Sprachausgabe für 'Welche Prüfungen stehen an? Wo gibt es Blocker?'."""
    themen = paare.lesen()
    pruefungen = []
    blocker = []

    for p in themen:
        ziel = ziele.goal_lesen(p.thema)
        if ziel:
            if ziel.status == ziele.STATUS_BLOCKIERT or ziel.wartegrung:
                grund = ziel.wartegrung or "Allgemeine Blockade"
                blocker.append(f"In {p.thema}: {grund}.")
            if ziel.offene_aufgaben:
                pruefungen.append(f"In {p.thema} stehen {len(ziel.offene_aufgaben)} Aufgaben oder Prüfungen aus.")

    if not blocker and not pruefungen:
        return "Aktuell stehen keine Prüfungen aus und alle Workflows laufen ohne gemeldete Blocker."

    ergebnis = []
    if blocker:
        ergebnis.append("Es gibt folgende Wartegründe oder Blocker: " + " ".join(blocker))
    if pruefungen:
        ergebnis.append("Anstehende Aufgaben: " + " ".join(pruefungen))

    return " ".join(ergebnis)


def fragen_an_robin() -> str:
    """Sprachausgabe für 'Was muss ich entscheiden? Wo gibt es Fragen an mich?'."""
    themen = paare.lesen()
    fragen = []

    for p in themen:
        ziel = ziele.goal_lesen(p.thema)
        kosten = kosten_budget.budget_status_lesen(p.thema)

        if kosten.warnung_aktiv or kosten.stopp_aktiv:
            fragen.append(
                f"Im Projekt {p.thema} wurde die Budgetgrenze von {kosten.budget_limit_usd:.2f} Dollar erreicht. "
                f"Verbraucht sind {kosten.verbraucht_usd:.2f} Dollar. Bitte gib neues Budget frei."
            )

        if ziel and ziel.wartegrung and ("Robin" in ziel.wartegrung or "Entscheidung" in ziel.wartegrung):
            fragen.append(f"Im Projekt {p.thema} wartet das Team auf dich: {ziel.wartegrung}.")

    if not fragen:
        return "Robin, aktuell sind keine Entscheidungen von dir offen. Alles läuft autonom im grünen Bereich."

    return "Robin, hier sind Punkte für dich: " + " ".join(fragen)


def thema_ansage(thema: str) -> str:
    """Kompakte Einzelansage für ein bestimmtes Thema."""
    paare.thema_pruefen(thema)
    profil = modi.profil(thema)
    ziel = ziele.goal_lesen(thema)
    kosten = kosten_budget.budget_status_lesen(thema)

    if ziel is None:
        return (
            f"Im Projekt {thema} führt {profil.master}. Es ist noch kein strukturiertes Goal hinterlegt. "
            f"Kosten bisher: {kosten.verbraucht_usd:.2f} Dollar."
        )

    titel = ziel.titel or thema
    naechster = f" Nächster Schritt: {ziel.naechster_schritt}." if ziel.naechster_schritt else ""
    warte = f" Wartegrund: {ziel.wartegrung}." if ziel.wartegrung else " Status: " + ziel.status + "."
    return (
        f"Projekt {thema}, {titel}. Master ist {profil.master}, Worker ist {profil.worker}. "
        f"{ziel.laufende_arbeit or 'Bereit.'}{naechster}{warte} "
        f"Verbrauchte Kosten: {kosten.verbraucht_usd:.2f} von {kosten.budget_limit_usd:.2f} Dollar."
    )


import json
import re
import subprocess

THEMEN_ORDNER = {
    "personal-ai-agent": "02_Softwareentwicklung_IT/personal_ai_agent",
    "master-schalter": "02_Softwareentwicklung_IT/OrbitDesk",
    "orbitdesk": "02_Softwareentwicklung_IT/OrbitDesk",
    "typefree": "02_Softwareentwicklung_IT/typeFREE",
    "concertify": "02_Softwareentwicklung_IT/concertify",
    "portfolio-optimierung": "02_Softwareentwicklung_IT",
    "kosten-management": "02_Softwareentwicklung_IT/OrbitDesk",
    "weiterbildung": "02_Softwareentwicklung_IT",
}


def letzter_git_stand(thema: str) -> str:
    """Ermittelt den letzten Git-Commit für das Thema/Repository."""
    ordner = THEMEN_ORDNER.get(thema)
    cmd = ["git", "log", "-1", "--format=%s (%cr)"]
    if ordner:
        cmd.extend(["--", ordner])
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=3,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if proc.returncode == 0 and proc.stdout.strip():
            return proc.stdout.strip()
    except Exception:
        pass
    return ""


def normalisiere_themaname(text: str) -> str:
    """Normalisiert gesprochene Themennamen ('personal ai agent' -> 'personal-ai-agent')."""
    s = text.lower().strip()
    # 1. Direkter Abgleich mit registrierten Themen zuerst
    try:
        for p in paare.lesen():
            if p.thema == s or p.thema in s or (len(p.thema) > 3 and p.thema.replace("-", " ") in s):
                return p.thema
    except Exception:
        pass

    if re.search(r"personal\s+(a-?a-?i|ai|agent)", s):
        return "personal-ai-agent"
    if re.search(r"kosten\s*management|kosten", s):
        return "kosten-management"
    if re.search(r"master\s*schalter", s):
        return "master-schalter"
    if re.search(r"orbit\s*desk", s):
        return "orbitdesk"
    if re.search(r"portfolio|optimierung", s):
        return "portfolio-optimierung"
    if re.search(r"type\s*free", s):
        return "typefree"
    if re.search(r"weiterbildung", s):
        return "weiterbildung"
    if re.search(r"concertify", s):
        return "concertify"

    return text.lower().replace(" ", "-")


def aktive_projekte_uebersicht() -> str:
    """Sprachübersicht: Was waren die letzten aktiven Projekte und was wurde dort getan?"""
    themen = paare.lesen()
    if not themen:
        return "Aktuell sind keine Coding-Projekte in OrbitDesk eingerichtet."

    aktive_berichte = []
    for p in themen:
        git_stand = letzter_git_stand(p.thema)
        ziel = ziele.goal_lesen(p.thema)
        titel = ziel.titel if (ziel and ziel.titel) else p.thema
        schritt = f", nächster Schritt: {ziel.naechster_schritt}" if (ziel and ziel.naechster_schritt) else ""
        if git_stand:
            aktive_berichte.append(f"In {titel} war der letzte Stand: „{git_stand}“{schritt}.")
        elif ziel and ziel.naechster_schritt:
            aktive_berichte.append(f"In {titel} ist geplant: {ziel.naechster_schritt}.")

    if not aktive_berichte:
        return "Aktuell liegen keine frischen Git-Aktivitäten vor."

    return "Hier sind die zuletzt bearbeiteten Projekte: " + " ".join(aktive_berichte[:4])


def projekt_aktivitaet_und_stand(thema: str) -> str:
    """Detailabfrage für ein bestimmtes Projekt: Was wurde zuletzt bearbeitet und was ist grad zu tun?"""
    from . import chat_inspektor
    thema_clean = normalisiere_themaname(thema)
    if chat_inspektor.ist_sensibles_thema(thema_clean):
        return chat_inspektor._sensible_status_meldung(thema_clean)
    ziel = ziele.goal_lesen(thema_clean)
    git_stand = letzter_git_stand(thema_clean)
    profil = modi.profil(thema_clean)

    titel = ziel.titel if (ziel and ziel.titel) else thema_clean
    teile = [f"Projekt {titel}."]
    if git_stand:
        teile.append(f"Zuletzt bearbeitet wurde: „{git_stand}“.")
    elif ziel and ziel.laufende_arbeit:
        teile.append(f"Zuletzt bearbeitete Arbeit: {ziel.laufende_arbeit}.")
    else:
        teile.append("Es liegt noch kein spezifischer Commit-Stand im Teilbereich vor.")

    if ziel and ziel.naechster_schritt:
        teile.append(f"Gerade zu tun ist als nächster Schritt: {ziel.naechster_schritt}.")
    elif ziel and ziel.offene_aufgaben:
        aufgaben_text = ", ".join(ziel.offene_aufgaben[:3])
        teile.append(f"Offene Aufgaben sind: {aufgaben_text}.")
    else:
        teile.append("Aktuell sind keine offenen Aufgaben hinterlegt.")

    status_str = ziel.status if ziel else "aktiv"
    master_str = profil.master.upper()
    if master_str == "AGY":
        master_str = "Antigravity"
    teile.append(f"Status ist {status_str}, Master ist {master_str}.")

    return " ".join(teile)


def aktive_chats_bericht() -> str:
    """Sprachübersicht über die aktuell aktiven Chats aller 4 Harnesse (ehrliche Live-Fassung, v0.7.6)."""
    return welche_chats_arbeiten_bericht()


# --- v0.7.6: ehrliche Chat-Antwort und Sperren-Bericht -------------------------------------------------

_HARNESS_REIHENFOLGE = ("Hermes", "Claude", "Codex", "Antigravity")


def _alter_sekunden(zeit: Any, jetzt: datetime | None = None) -> float | None:
    """Sekunden seit `zeit` (datetime oder ISO-Text); None, wenn die Zeit fehlt oder unlesbar ist."""
    t = zeit
    if isinstance(t, str):
        try:
            roh = t.replace(" ", "T")
            if roh.endswith("Z"):
                roh = roh[:-1] + "+00:00"
            t = datetime.fromisoformat(roh)
        except ValueError:
            return None
    if not isinstance(t, datetime):
        return None
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    jetzt = jetzt or datetime.now(timezone.utc)
    return max(0.0, (jetzt - t).total_seconds())


def _alter_worte(sekunden: float | None) -> str:
    """„vor 12 Minuten" / „vor 3 Stunden" / „vor 2 Tagen" – leer, wenn die Zeit fehlt."""
    if sekunden is None:
        return ""
    if sekunden < 120:
        return "gerade eben"
    if sekunden < 5400:
        return f"vor {int(sekunden // 60)} Minuten"
    if sekunden < 129600:
        return f"vor {int(sekunden // 3600)} Stunden"
    tage = int(sekunden // 86400)
    return "vor 1 Tag" if tage == 1 else f"vor {tage} Tagen"


def _seit_worte(sekunden: float) -> str:
    """„seit 12 Minuten" / „seit 3 Stunden" / „seit 5 Tagen" für laufende Zustände."""
    if sekunden < 3600:
        minuten = max(1, int(sekunden // 60))
        return "seit 1 Minute" if minuten == 1 else f"seit {minuten} Minuten"
    if sekunden < 129600:
        stunden = int(sekunden // 3600)
        return "seit 1 Stunde" if stunden == 1 else f"seit {stunden} Stunden"
    tage = int(sekunden // 86400)
    return "seit 1 Tag" if tage == 1 else f"seit {tage} Tagen"


def _ist_kennung(text: str) -> bool:
    """True für Namen ohne Sprechwert (UUIDs, lange Hex-Kennungen, zu kurze Reste)."""
    t = (text or "").strip()
    if len(t) < 3:
        return True
    return re.fullmatch(r"[0-9a-fA-F-]{30,}", t) is not None


_FRISCH_SEKUNDEN = 300   # Fenster, in dem eine nicht rechnende Sitzung noch als „frisch aktiv" gilt


def _sprech_name(chat: Any) -> str:
    """Sprechbarer Name einer Sitzung: Thema bevorzugt, sonst Titel – Kennungen (UUIDs) nie."""
    thema = str(getattr(chat, "thema", "") or "").strip()
    if thema and not _ist_kennung(thema):
        return thema
    titel = str(getattr(chat, "titel", "") or "").strip()
    if titel and not _ist_kennung(titel):
        return titel
    return ""


def _frische_jungste_aktivitaet(jetzt: datetime, chats: list[Any]) -> tuple[str, str] | None:
    """(Sprechbarer Name, Altersworte) der jüngsten Sitzung, wenn sie vor höchstens _FRISCH_SEKUNDEN aktiv war.

    Die Liste liefert `chat_inspektor.aktive_chats_aller_harnesse` (neueste zuerst). So kann ein Bericht
    ehrlich sagen „es war eben noch aktiv", statt pauschal „alles wartet" zu behaupten.
    """
    if not chats:
        return None
    jung = chats[0]
    alter = _alter_sekunden(getattr(jung, "zeit", None), jetzt)
    if alter is None or alter > _FRISCH_SEKUNDEN:
        return None
    name = _sprech_name(jung)
    quelle = _harness_anzeige(getattr(jung, "quelle", ""))
    wer = f"{quelle} „{name}“" if name else quelle
    return wer, _alter_worte(alter)


def welche_chats_arbeiten_bericht() -> str:
    """Sprachbericht: Welche Chats laufen gerade, und wer rechnet wirklich?

    Ehrliche Trennung: „rechnet" stammt ausschließlich aus der Live-Ausführung
    (`chat_inspektor.wer_rechnet_gerade`); die neuesten Chats je Harness werden mit Alter und Anzahl
    genannt, ohne sie pauschal „aktiv" zu nennen. Titel werden nur gesprochen (lokaler Lesebefehl, G9).
    """
    from . import chat_inspektor

    try:
        rechnende = chat_inspektor.wer_rechnet_gerade()
    except Exception:
        rechnende = []
    try:
        chats = chat_inspektor.aktive_chats_aller_harnesse(limit=25)
    except Exception:
        chats = []

    jetzt = datetime.now(timezone.utc)
    if rechnende:
        teile = ["Gerade rechnet: " + "; ".join(_rechnend_text(r) for r in rechnende) + "."]
    else:
        frisch = _frische_jungste_aktivitaet(jetzt, chats)
        if frisch:
            wer, wann = frisch
            teile = [f"Gerade rechnet kein Agent in genau diesem Moment – die jüngste Sitzung ({wer}) war aber {wann} aktiv."]
        else:
            teile = ["Gerade rechnet kein Agent – alle warten auf eine Eingabe."]

    if not chats:
        teile.append("Ich finde gerade keine offenen Chats in den vier Harnessen.")
        return " ".join(teile)
    je_harness: dict[str, list[Any]] = {}
    for c in chats:
        je_harness.setdefault(str(getattr(c, "quelle", "")), []).append(c)

    zeilen = []
    for quelle in _HARNESS_REIHENFOLGE:
        liste = je_harness.get(quelle)
        if not liste:
            continue
        juengste = liste[0]
        name = _sprech_name(juengste)
        kern = f"„{name}“" if name else "eine Sitzung"
        alter = _alter_sekunden(getattr(juengste, "zeit", None), jetzt)
        wann = f", zuletzt aktiv {_alter_worte(alter)}" if alter is not None else ""
        frisch = sum(1 for c in liste[1:]
                     if (s := _alter_sekunden(getattr(c, "zeit", None), jetzt)) is not None and s <= 86400)
        weitere = f" (und {frisch} weitere aus den letzten 24 Stunden)" if frisch else ""
        zeilen.append(f"{_harness_anzeige(quelle)}: {kern}{wann}{weitere}")

    teile.append("Offene Chats je Harness – " + "; ".join(zeilen) + ".")
    fehlend = [q for q in _HARNESS_REIHENFOLGE if q not in je_harness]
    if fehlend:
        teile.append(f"Bei {', '.join(_harness_anzeige(q) for q in fehlend)} ist gerade nichts offen.")
    return " ".join(teile)


def _liegende_sperren(jetzt: datetime) -> list[tuple[str, float]]:
    """Liegen gebliebene Sperrdateien: älter als ein Tag und von keinem Prozess mehr gehalten.

    Frische oder gehaltene Sperren gehören zum laufenden Betrieb und bleiben still.
    """
    from . import zustand
    from .signale import daten_ordner

    liegen: list[tuple[str, float]] = []
    try:
        for pfad in sorted(daten_ordner().glob("*.lock")):
            try:
                alter_s = jetzt.timestamp() - pfad.stat().st_mtime
            except OSError:
                continue
            if alter_s < 86400:          # frisch – gehört zum laufenden Betrieb
                continue
            try:
                if zustand.sperre_gehalten(pfad):
                    continue
            except OSError:
                continue
            liegen.append((pfad.stem, alter_s))
    except OSError:
        pass
    return liegen


def haengende_arbeiten_bericht() -> str:
    """Sprachbericht: Was hängt – wartende Meldungen und liegen gebliebene Sperrdateien mit Alter.

    Eine Sperrdatei bleibt nach dem Prozessende absichtlich liegen; gemeldet wird nur, was älter als
    ein Tag ist und von keinem Prozess mehr gehalten wird (`zustand.sperre_gehalten`). Frische oder
    gehaltene Sperren gehören zum laufenden Betrieb und bleiben still.
    """
    from . import wartet

    jetzt = datetime.now(timezone.utc)
    teile: list[str] = []

    try:
        meldungen = wartet.alle_lesen()
    except Exception:
        meldungen = []
    for m in meldungen:
        sekunden = _alter_sekunden(getattr(m, "zeit", None), jetzt)
        wann = _seit_worte(sekunden) if sekunden is not None else "seit unbekannter Zeit"
        zusatz = ""
        try:
            if wartet.verwaist(m):
                zusatz = " – der zugehörige Prozess ist beendet, das kann aufgeräumt werden"
        except Exception:
            pass
        teile.append(f"{m.thema}: wartet auf {m.text} {wann}{zusatz}.")

    liegen = _liegende_sperren(jetzt)
    for name, alter_s in liegen:
        teile.append(f"Sperrdatei {name} liegt {_seit_worte(alter_s)} herum, ohne dass ein Prozess sie hält.")

    if not teile:
        return "Nichts hängt: keine wartenden Meldungen und keine liegen gebliebenen Sperrdateien."
    return "Das hängt gerade: " + " ".join(teile)


def chat_haengt_bericht(text: str = "") -> str:
    """Sprachbericht: „Welcher Chat hängt bei ChatGPT/Codex?" – Fensterlage plus jüngste Chats.

    Belegt wird nur, was die Daten hergeben: (fast) volle Kontingent-Fenster und die jüngsten
    Chats des Harness samt Alter. Steht der jüngste Chat still, während sein Fenster voll ist,
    wird das als naheliegende Folge benannt – als Einordnung, nicht als Behauptung.
    """
    from . import chat_inspektor, signale

    s = (text or "").lower()
    gesucht: str | None = None
    if "codex" in s or "chatgpt" in s:
        gesucht = "Codex"
    elif "claude" in s:
        gesucht = "Claude"
    elif "hermes" in s:
        gesucht = "Hermes"
    elif any(w in s for w in ("antigravity", "gemini", "argon")):
        gesucht = "Antigravity"

    zuordnung = {"Claude": "Claude", "Codex": "Codex", "Gemini": "Antigravity"}
    try:
        limits = signale.alle_limits_lesen()
    except Exception:
        limits = []

    volle: list[str] = []
    fenster_voll_bei: set[str] = set()
    for lim in limits:
        harness = zuordnung.get(str(getattr(lim, "anbieter", "")))
        if harness is None or (gesucht is not None and harness != gesucht):
            continue
        for f in getattr(lim, "fenster", ()) or ():
            prozent = getattr(f, "prozent", None)
            if prozent is None or prozent < 99.0:
                continue
            volle.append(f"{harness} {getattr(f, 'name', '?')} {round(prozent)} %")
            fenster_voll_bei.add(harness)

    try:
        chats = [c for c in chat_inspektor.aktive_chats_aller_harnesse(limit=25)
                 if gesucht is None or str(getattr(c, "quelle", "")) == gesucht]
    except Exception:
        chats = []

    jetzt = datetime.now(timezone.utc)
    chat_teile: list[str] = []
    for c in chats[:3]:
        thema = str(getattr(c, "thema", "") or "").strip()
        titel = str(getattr(c, "titel", "") or "").strip()
        name = thema if (thema and not _ist_kennung(thema)) else (titel if (titel and not _ist_kennung(titel)) else "")
        kern = f"„{name[:60]}“" if name else "eine Sitzung"
        alter = _alter_sekunden(getattr(c, "zeit", None), jetzt)
        wann = f" (zuletzt aktiv {_alter_worte(alter)})" if alter is not None else ""
        still = alter is not None and alter >= 600
        marke = ""
        if still and str(getattr(c, "quelle", "")) in fenster_voll_bei:
            marke = " – steht still bei vollem Fenster, das passt zu einem ins Limit gelaufenen Chat"
        chat_teile.append(f"{kern}{wann}{marke}")

    saetze: list[str] = []
    if volle:
        saetze.append("Volle Kontingent-Fenster: " + ", ".join(volle) + ".")
    elif gesucht is not None:
        saetze.append(f"Bei {gesucht} ist gerade kein Kontingent-Fenster voll.")
    if chat_teile:
        kopf = f"Jüngste Chats bei {gesucht}" if gesucht else "Jüngste Chats"
        saetze.append(kopf + ": " + "; ".join(chat_teile) + ".")
    elif gesucht is not None:
        saetze.append(f"Ich finde bei {gesucht} gerade keine Sitzungen.")
    if not saetze:
        return "Ich finde dazu gerade nichts – weder ein volles Fenster noch jüngste Chats."
    return " ".join(saetze)


def lage_bericht() -> str:
    """Sprachbericht „Lage": wer rechnet, knappe oder volle Fenster mit Reset, gemeldete Messfehler,
    liegen gebliebene Sperren und wartende Meldungen – eine Momentaufnahme in wenigen Sätzen."""
    from . import chat_inspektor, signale, wartet

    jetzt = datetime.now(timezone.utc)
    teile: list[str] = []

    try:
        rechnende = chat_inspektor.wer_rechnet_gerade()
    except Exception:
        rechnende = []
    if rechnende:
        teile.append("Gerade rechnet: " + "; ".join(_rechnend_text(r) for r in rechnende) + ".")
    else:
        teile.append("Gerade rechnet kein Agent.")

    try:
        limits = signale.alle_limits_lesen()
    except Exception:
        limits = []
    fenster_teile: list[str] = []
    fehler_teile: list[str] = []
    anzeige = {"Claude": "Claude", "Codex": "Codex", "Gemini": "Antigravity", "OpenRouter": "OpenRouter"}
    for lim in limits:
        for f in getattr(lim, "fenster", ()) or ():
            prozent = getattr(f, "prozent", None)
            if prozent is None or prozent < 90.0:
                continue
            name = anzeige.get(str(getattr(lim, "anbieter", "")), lim.titel.split('(')[0].strip())
            marke = f"{name} {f.name} {int(prozent)} %"
            reset = getattr(f, "reset", None)
            if reset is not None:
                marke += f", Reset {reset.astimezone().strftime('%d.%m. %H:%M')}"
            fenster_teile.append(marke)
        fehler = getattr(lim, "fehler", None)
        if fehler:
            fehler_teile.append(f"{lim.titel}: {fehler}")
    if fenster_teile:
        teile.append("Knappe oder volle Fenster: " + "; ".join(fenster_teile) + ".")

    try:
        roh = json.loads((signale.daten_ordner() / "messfehler.json").read_text(encoding="utf-8"))
    except Exception:
        roh = {}
    for harness, eintrag in (roh or {}).items():
        if isinstance(eintrag, dict) and eintrag.get("text"):
            fehler_teile.append(f"{harness}: {eintrag['text']}")
        elif isinstance(eintrag, str) and eintrag:
            fehler_teile.append(f"{harness}: {eintrag}")
    if fehler_teile:
        teile.append("Achtung: " + "; ".join(fehler_teile) + ".")

    liegen = _liegende_sperren(jetzt)
    if liegen:
        aeltester_name, aeltester_alter = max(liegen, key=lambda x: x[1])
        teile.append(f"{len(liegen)} Sperrdatei(en) liegen herum, die älteste ({aeltester_name}) seit {_seit_worte(aeltester_alter)}.")

    try:
        offene = wartet.alle_lesen()
    except Exception:
        offene = []
    if offene:
        teile.append(f"{len(offene)} wartende Meldung(en) für dich.")
    if len(teile) == 1:
        teile.append("Sonst ist alles ruhig: keine vollen Fenster, keine Messfehler, keine liegen gebliebenen Sperren.")
    return "Lage, Robin. " + " ".join(teile)


_PROTOKOLL_TEXTE: dict[str, str] = {
    # Von Orbi per Sprache ausgeführt (orbi_<werkzeug>)
    "orbi_master_setzen": "Master gesetzt",
    "orbi_worker_setzen": "Ausführer gesetzt",
    "orbi_pruefer_setzen": "Prüfer gesetzt",
    "orbi_arbeitsweise_setzen": "Arbeitsweise gesetzt",
    "orbi_ziel_setzen": "Ziel gesetzt",
    "orbi_goal_schritt_setzen": "Nächsten Schritt gesetzt",
    "orbi_goal_loeschen": "Goal gelöscht",
    "orbi_thema_anlegen": "Thema angelegt",
    "orbi_aufgabe_anlegen": "Aufgabe angelegt",
    "orbi_schalter_stellen": "Einstellung geändert",
    "orbi_projekt_verschieben": "Projekt verschoben",
    "orbi_aufgabe_verschieben": "Aufgabe verschoben",
    "orbi_thema_uebergeben": "Thema übergeben (Rolle gesetzt)",
    "orbi_thema_umbenennen": "Thema umbenannt",
    "orbi_thema_loeschen": "Thema gelöscht",
    "orbi_chat_uebernehmen": "Chat übernommen",
    "orbi_staende_synchronisieren": "Stände synchronisiert",
    "orbi_master_abgleichen": "Master abgeglichen",
    # Wechselassistent (Rollen-/Zustellphasen)
    "angelegt": "Wechsel angelegt",
    "abgegeben": "alter Master hat abgegeben",
    "abgabe_uebersprungen": "Abgabe übersprungen",
    "rolle_gesetzt": "Rolle gesetzt",
    "gesendet": "Auftrag zugestellt",
    "im_postfach": "Nachricht im Postfach",
    "im_chat": "Chat hat die Nachricht abgeholt",
    "bestaetigt": "neuer Master hat übernommen",
    "verworfen": "Wechsel verworfen",
    "fehler": "Zustellung fehlgeschlagen",
    "unklar": "Zustellung unklar",
    "agy_chat_angelegt": "Antigravity-Chat angelegt",
    "automatik_ausgeloest": "Automatik ausgelöst",
    "info_gesendet": "Info zugestellt",
    "thema_umbenannt": "Thema umbenannt",
    "fortsetzen_fehlgeschlagen": "Fortsetzen fehlgeschlagen",
    "neu_ergebnis": "Antwort des neuen Masters da",
    "neu_zustellweg": "Nachricht an neuen Master zugestellt",
}


def protokoll_bericht(limit: int = 5) -> str:
    """Sprachbericht „Was hast du zuletzt geändert?": die jüngsten Einträge des Entscheidungsprotokolls,
    in Klartext übersetzt und mit Alter – nur feste Begriffe, keine Chat-Inhalte (G9)."""
    from . import protokoll

    eintraege = protokoll.lesen(limit=200)
    if not eintraege:
        return "Im Entscheidungsprotokoll steht noch nichts – ich habe bisher keine Änderung vermerkt."
    jetzt = datetime.now(timezone.utc)
    teile: list[str] = []
    for e in reversed(eintraege[-max(1, limit):]):
        wann = _alter_worte(_alter_sekunden(e.get("zeit"), jetzt)) or "zuletzt"
        roh = str(e.get("entscheidung", "") or "")
        text = _PROTOKOLL_TEXTE.get(roh) or roh.replace("_", " ").strip() or "Eintrag"
        thema = str(e.get("thema", "") or "").strip()
        zeile = f"{text} bei {thema}" if thema else text
        grund = str(e.get("grund", "") or "").strip()
        if grund and grund != "ok":
            zeile += f" ({grund[:120]})"
        teile.append(f"{wann}: {zeile}")
    return "Aus dem Entscheidungsprotokoll, jüngste zuerst: " + "; ".join(teile) + "."


def themen_bericht() -> str:
    """Sprachbericht „Welche Themen habe ich?": Liste aller Themen mit ihrem Master."""
    eintraege: list[str] = []
    for p in paare.lesen():
        try:
            master = modi.profil(p.thema).master
        except Exception:
            master = "?"
        eintraege.append(f"{p.thema} (Master {master})")
    if not eintraege:
        return "Es sind keine Themen registriert."
    return f"Du hast {len(eintraege)} Themen: " + "; ".join(eintraege) + "."


def wann_frei_bericht(text: str = "") -> str:
    """Sprachbericht „Wann ist <Harness> wieder frei?": Fenster mit Reset-Zeit und Restzeit.

    Ohne Harness im Text werden alle Fenster genannt. Für Hermes wird ehrlich gesagt, dass es kein
    Abo-Fenster gibt. Nichts wird geschätzt: fehlt die Reset-Zeit, wird nur der Verbrauch genannt.
    """
    from . import signale

    s = (text or "").lower()
    gesucht: str | None = None
    if "codex" in s or "chatgpt" in s:
        gesucht = "Codex"
    elif "claude" in s:
        gesucht = "Claude"
    elif any(w in s for w in ("antigravity", "gemini", "argon")):
        gesucht = "Antigravity"
    elif "hermes" in s:
        return "Für Hermes gibt es kein Abo-Fenster; er läuft über die lokalen Modelle und ist praktisch immer verfügbar."

    zuordnung = {"Claude": "Claude", "Codex": "Codex", "Gemini": "Antigravity"}
    try:
        limits = signale.alle_limits_lesen()
    except Exception:
        limits = []
    jetzt = datetime.now(timezone.utc)
    saetze: list[str] = []
    for lim in limits:
        harness = zuordnung.get(str(getattr(lim, "anbieter", "")))
        if harness is None or (gesucht is not None and harness != gesucht):
            continue
        fenster_teile: list[str] = []
        for f in getattr(lim, "fenster", ()) or ():
            prozent = getattr(f, "prozent", None)
            marke = f"{f.name} {int(prozent)} %" if prozent is not None else f"{f.name} unbekannt"
            reset = getattr(f, "reset", None)
            if reset is not None:
                minuten = max(0, int((reset - jetzt).total_seconds() // 60))
                tage, rest_min = divmod(minuten, 1440)
                stunden, mrest = divmod(rest_min, 60)
                if tage:
                    rest = f"noch {tage} Tag{'e' if tage != 1 else ''}"
                    if stunden:
                        rest += f" {stunden} h"
                elif stunden:
                    rest = f"noch {stunden} h {mrest} min"
                else:
                    rest = f"noch {mrest} min"
                marke += f" (Reset {reset.astimezone().strftime('%d.%m. %H:%M')}, {rest})"
            fenster_teile.append(marke)
        if fenster_teile:
            saetze.append(f"{harness}: " + "; ".join(fenster_teile) + ".")
    if not saetze:
        return "Dazu habe ich gerade keine Messwerte."
    kopf = "Fenster und Reset-Zeiten" + (f" bei {gesucht}" if gesucht else " über alle Harnesse")
    return kopf + ": " + " ".join(saetze)


def fehler_bericht() -> str:
    """Sprachbericht „Gibt es Fehler?": gemeldete Messfehler ehrlich vorlesen (z. B. abgelaufener Messzugang)."""
    from . import signale

    try:
        roh = json.loads((signale.daten_ordner() / "messfehler.json").read_text(encoding="utf-8"))
    except Exception:
        roh = {}
    eintraege: list[str] = []
    for harness, eintrag in (roh or {}).items():
        if isinstance(eintrag, dict) and eintrag.get("text"):
            eintraege.append(f"{harness}: {eintrag['text']}")
        elif isinstance(eintrag, str) and eintrag:
            eintraege.append(f"{harness}: {eintrag}")
    if not eintraege:
        return "Keine Messfehler gemeldet – alle Messungen laufen."
    return "Aktuell gemeldete Probleme: " + "; ".join(eintraege) + "."


def neuigkeiten_bericht(anzahl: int = 3) -> str:
    """Sprachbericht „Was ist neu?": die letzten Commits im Arbeitsbaum mit Alter in Worten."""
    grenze = max(1, min(int(anzahl), 5))
    try:
        proc = subprocess.run(
            ["git", "log", f"-{grenze}", "--format=%h|%ct|%s"],
            capture_output=True, text=True, timeout=3,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        zeilen = [z.strip() for z in proc.stdout.splitlines() if z.strip()] if proc.returncode == 0 else []
    except Exception:
        zeilen = []
    jetzt = datetime.now(timezone.utc)
    teile: list[str] = []
    for zeile in zeilen:
        stuecke = zeile.split("|", 2)
        if len(stuecke) != 3:
            continue
        hash_kurz, ct, titel = stuecke
        try:
            alter = jetzt.timestamp() - float(ct)
        except ValueError:
            alter = None
        wann = f" ({_alter_worte(alter)})" if alter is not None else ""
        teile.append(f"{hash_kurz} {titel}{wann}")
    if not teile:
        return "Ich konnte gerade keine letzten Änderungen abfragen."
    return "Die letzten Änderungen: " + "; ".join(teile) + "."


_MASTER_ANZEIGE = {"claude": "Claude", "codex": "Codex", "hermes": "Hermes", "agy": "Antigravity",
                   "kontingent": "folgt dem Kontingent"}
_WERKZEUG_ZU_HARNESS = {"agy": "Antigravity", "claude": "Claude", "codex": "Codex", "hermes": "Hermes"}
_HARNESS_ZU_MASTER = {"Antigravity": "agy", "Claude": "claude", "Codex": "codex", "Hermes": "hermes"}


def master_wirklichkeit() -> list[dict[str, Any]]:
    """Master ↔ registrierte Chats: je Thema der gespeicherte Master und die jüngste registrierte Chat-Aktivität.

    Grundlage sind die Chat-Zuordnung (`chat_zuordnung.zuordnung_lesen`) und die Aktivitätserkennung
    (`chat_inspektor.aktive_chats_aller_harnesse`). Themen ohne registrierten Chat, ohne auffindbare
    Aktivität oder mit Master „kontingent" tragen `wirklich=None` (kein Abgleich).
    """
    from . import chat_inspektor, chat_zuordnung

    try:
        zuordnung = chat_zuordnung.zuordnung_lesen()
    except Exception:
        zuordnung = {}
    try:
        # Registrierte Chats können älter sein als die neuesten 25 – deshalb großzügig lesen
        chats = chat_inspektor.aktive_chats_aller_harnesse(limit=500)
    except Exception:
        chats = []
    aktiv: dict[tuple[str, str], str] = {}
    for c in chats:
        aktiv[(str(getattr(c, "quelle", "")), str(getattr(c, "sitzung_id", "")))] = str(getattr(c, "zeit", "") or "")

    jetzt = datetime.now(timezone.utc)
    ergebnisse: list[dict[str, Any]] = []
    for p in paare.lesen():
        try:
            master = modi.profil(p.thema).master
        except Exception:
            master = "?"
        kennungen = [k for k, th in zuordnung.items() if th == p.thema and ":" in k]
        codex_thread = getattr(p, "codex_thread", None)
        if codex_thread and f"codex:{codex_thread}" not in kennungen:
            kennungen.append(f"codex:{codex_thread}")
        juengste: tuple[float, str] | None = None
        for k in kennungen:
            werkzeug, _, kennung = k.partition(":")
            harness = _WERKZEUG_ZU_HARNESS.get(werkzeug)
            if harness is None:
                continue
            alter = _alter_sekunden(aktiv.get((harness, kennung), ""), jetzt)
            if alter is None:
                continue
            if juengste is None or alter < juengste[0]:
                juengste = (alter, harness)
        ergebnisse.append({
            "thema": p.thema,
            "master": master,
            "wirklich": _HARNESS_ZU_MASTER[juengste[1]] if juengste else None,
            "wirklich_alter": juengste[0] if juengste else None,
            "chats": len(kennungen),
        })
    return ergebnisse


def master_wirklichkeit_bericht() -> str:
    """Sprachbericht: Passt der Master zu den registrierten Chats? Abweichungen mit Beleg nennen."""
    abweichungen: list[str] = []
    ohne_chat = 0
    for e in master_wirklichkeit():
        if e["wirklich"] is None:
            ohne_chat += 1
            continue
        if e["master"] == e["wirklich"] or e["master"] == "kontingent":
            continue
        wann = _alter_worte(e["wirklich_alter"])
        abweichungen.append(
            f"{e['thema']}: Master ist {_MASTER_ANZEIGE.get(e['master'], e['master'])}, "
            f"registrierte Arbeit läuft aber bei {_MASTER_ANZEIGE.get(e['wirklich'], e['wirklich'])} (zuletzt aktiv {wann})"
        )
    if abweichungen:
        teil = "Abweichungen: " + "; ".join(abweichungen) + ". Sag „Gleiche die Master ab“, dann ziehe ich sie nach."
    else:
        teil = "Alle Master passen zu den registrierten Chats."
    if ohne_chat:
        teil += f" {ohne_chat} Thema(en) ohne registrierten Chat habe ich nicht beurteilt."
    return teil


def ziel_arbeitet_bereits(master_wert: str, thema: str) -> str:
    """Hinweissatz, wenn für das Rollenziel des Themas bereits ein registrierter Chat aktiv ist.

    Leer, wenn kein solcher Chat registriert oder auffindbar ist – dann bleibt eine Übergabe sinnvoll.
    """
    from . import chat_inspektor, chat_zuordnung

    werkzeug = {"claude": "claude", "codex": "codex", "agy": "agy", "hermes": "hermes"}.get(str(master_wert))
    if werkzeug is None:
        return ""
    try:
        zuordnung = chat_zuordnung.zuordnung_lesen()
    except Exception:
        return ""
    kennungen = {k.split(":", 1)[1] for k, th in zuordnung.items()
                 if th == thema and ":" in k and k.startswith(werkzeug + ":")}
    if werkzeug == "codex":
        for p in paare.lesen():
            if p.thema == thema and getattr(p, "codex_thread", None):
                kennungen.add(p.codex_thread)
    if not kennungen:
        return ""
    try:
        chats = chat_inspektor.aktive_chats_aller_harnesse(limit=500)
    except Exception:
        chats = []
    harness = _WERKZEUG_ZU_HARNESS[werkzeug]
    jetzt = datetime.now(timezone.utc)
    for c in chats:
        if str(getattr(c, "quelle", "")) != harness or str(getattr(c, "sitzung_id", "")) not in kennungen:
            continue
        alter = _alter_sekunden(getattr(c, "zeit", None), jetzt)
        wann = _alter_worte(alter) if alter is not None else "zuletzt unbekannt"
        return (f"Hinweis: Beim Ziel läuft bereits ein registrierter Chat im Thema {thema} "
                f"(zuletzt aktiv {wann}) – „Nur Rolle wechseln“ genügt in der Regel.")
    return ""


def chat_gedanken_vorlesen(thema: str) -> str:
    """Liest die Kernüberlegungen und Gedanken für ein Thema vor."""
    from . import chat_inspektor
    return chat_inspektor.vorlese_text_gedanken(thema)


def fenster_nach_vorne_holen(app_name: str, monitor: int = 2) -> str:
    """Holt die Desktop-Anwendung nach vorne und verschiebt sie optional auf Monitor 2."""
    from . import desktop_steuerung
    ok = desktop_steuerung.fenster_nach_vorne(app_name, monitor=monitor)
    if ok:
        return f"Ich habe {app_name} auf den rechten Bildschirm in den Vordergrund geholt."
    return f"Das Fenster für {app_name} konnte auf dem Desktop nicht gefunden werden."


def vier_ecken_terminals_starten(themen_text: str) -> str:
    """Startet bis zu 4 Projekt-Terminals kacheliert auf Monitor 2."""
    from . import desktop_steuerung
    themen_geparst = []
    for raw in re.split(r"[,;\s]+", themen_text):
        clean = normalisiere_themaname(raw)
        if clean and clean not in themen_geparst:
            themen_geparst.append(clean)
    if not themen_geparst:
        themen_geparst = ["master-schalter", "personal-ai-agent", "typefree", "concertify"]
    ok = desktop_steuerung.vier_ecken_terminals_starten(themen_geparst[:4])
    if ok:
        themen_str = ", ".join(themen_geparst[:4])
        return f"Ich habe die Terminals für {themen_str} auf dem rechten Bildschirm geöffnet."
    return "Die Terminals konnten nicht gestartet werden."


def limit_reset_bericht() -> str:
    """Mundgerechter Sprachbericht für Orbi zur Restzeit bis zum nächsten Limit-Reset."""
    from . import limit_waechter
    return limit_waechter.naechster_limit_reset_bericht()


def wartende_limit_tasks_bericht() -> str:
    """Mundgerechter Sprachbericht über Aufgaben, die auf Limit-Freigaben warten."""
    from . import limit_waechter
    return limit_waechter.wartende_tasks_bericht()


def thema_umbenennen(alt: str, neu: str) -> str:
    """Benennt ein Thema in allen 16 Bereichen von OrbitDesk um und gibt eine Sprachmeldung zurück."""
    from . import assistent
    alt_clean = normalisiere_themaname(alt)
    neu_clean = neu.strip().lower().replace("_", "-")
    ok, msg = assistent.thema_umbenennen(alt_clean, neu_clean)
    if ok:
        return f"Das Thema {alt_clean} wurde in der OrbitDesk-Tabelle und allen Speichern erfolgreich in {neu_clean} umbenannt."
    return f"Thema konnte nicht umbenannt werden: {msg}"


_ZIEL_ALIASSE = {"antigravity": "agy", "anti-gravity": "agy", "anti gravity": "agy", "agy": "agy",
                 "claude": "claude", "claude code": "claude", "codex": "codex", "hermes": "hermes"}


def thema_uebergeben(ziel_master: str = "", thema: str = "") -> str:
    """Übergibt ein Thema an einen anderen Master – ohne Standardziel und ohne Raten.

    Fehlt das Thema oder das Ziel oder ist das Ziel unbekannt, kommt eine Rückfrage und nichts wird geändert.
    Hermes wird nur bei ausdrücklicher Nennung gesetzt (nie als Ersatzwert).
    """
    thema = (thema or "").strip().lower().replace("_", "-").replace(" ", "-")
    if not thema:
        return "Welches Thema soll ich übergeben? Ich habe nichts geändert."

    roh_ziel = (ziel_master or "").strip().lower().replace("_", " ")
    ziel = _ZIEL_ALIASSE.get(roh_ziel) or _ZIEL_ALIASSE.get(roh_ziel.replace("-", " "))
    if not roh_ziel:
        return f"An wen soll ich das Thema {thema} übergeben? Ich habe nichts geändert."
    if ziel is None:
        return f"Das Ziel {roh_ziel} kenne ich nicht. Sag Claude, Codex, Antigravity oder Hermes. Ich habe nichts geändert."

    try:
        assistent.uebergeben(thema, ziel)
    except assistent.AssistentFehler as fehler:
        return f"Übergabe nicht möglich: {fehler}"
    return f"Ich habe die Rolle für das Thema {thema} auf {ziel} gesetzt. Den Chat habe ich dabei nicht angestoßen."


def wer_arbeitet_gerade_bericht() -> str:
    """Sprachbericht darüber, welche Agenten aktuell tatsächlich rechnen oder Aktionen ausführen."""
    from . import chat_inspektor
    rechnende = chat_inspektor.wer_rechnet_gerade()
    if not rechnende:
        try:
            chats = chat_inspektor.aktive_chats_aller_harnesse(limit=25)
        except Exception:
            chats = []
        frisch = _frische_jungste_aktivitaet(datetime.now(timezone.utc), chats)
        if frisch:
            wer, wann = frisch
            return f"Aktuell rechnet kein Agent aktiv in genau diesem Moment. Die jüngste Sitzung ({wer}) war aber {wann} aktiv."
        return "Aktuell rechnet kein Agent aktiv. Alle Harnesse befinden sich im Leerlauf oder warten auf Eingaben."

    berichte = []
    for r in rechnende:
        det = r.get("detail", "führt Aktionen aus")
        berichte.append(f"{_rechnend_text(r)} ({det})")

    return "Aktuell rechnen folgende Agenten: " + "; ".join(berichte) + "."


def chat_inhalt_bericht(thema: str) -> str:
    """Sprachbericht über den inhaltlichen Arbeitsstand eines Chats für Klaus TTS / Orbi."""
    from . import chat_inspektor
    th_clean = normalisiere_themaname(thema) if thema else ""
    if not th_clean:
        aktive = paare.lesen()
        th_clean = aktive[0].thema if aktive else "master-schalter"
    return chat_inspektor.chat_inhalt_zusammenfassung(th_clean)


def offene_chats_fragen_bericht() -> str:
    """Fasst alle gebundenen Chats zusammen, die fertig sind oder auf eine Entscheidung warten."""
    from . import chat_inspektor
    if not chat_inspektor.gebundene_sitzungen():
        return "Aktuell sind keine gebundenen Chat-Sitzungen registriert."
    wartende = wartende_chats()
    if not wartende:
        return "Kein gebundener Chat wartet aktuell erkennbar auf Feedback."
    return "Folgende gebundene Chats warten auf Rückmeldung: " + " | ".join(wartende[:5]) + "."


def wartende_chats() -> list[str]:
    """Gebundene Chats, die fertig sind oder auf eine Entscheidung warten (sensible nur ohne Inhalt)."""
    from . import chat_inspektor
    bindungen = chat_inspektor.gebundene_sitzungen()
    wartende: list[str] = []
    for thema, harness, sid in bindungen:
        ist_sensibel = chat_inspektor.ist_sensibles_thema(thema)
        try:
            st = chat_inspektor.agent_ausfuehrungs_status(harness, sid, thema=thema)
        except Exception:
            continue
        if st.get("status") not in ("bereit", "inaktiv"):
            continue
        if ist_sensibel:
            wartende.append(f"{thema} ({_harness_anzeige(harness)}): wartet auf dich")
            continue
        stand = chat_inspektor.sitzung_letzter_stand(harness, sid, thema=thema)
        if stand.get("sensibel"):
            wartende.append(str(stand.get("status_text") or f"{thema}: wartet in Hermes"))
        elif stand.get("hat_rueckfrage") and stand.get("kurzfassung"):
            wartende.append(f"{thema} ({stand.get('harness', harness)}): Rückfrage – {stand['kurzfassung']}")
        elif stand.get("kurzfassung"):
            wartende.append(f"{thema} ({stand.get('harness', harness)}): bereit – {stand['kurzfassung']}")
        else:
            wartende.append(f"{thema} ({harness}): wartet auf Eingabe")
    return wartende


def chat_detail_bericht(thema: str, harness: str | None = None) -> str:
    """Liest den letzten Stand eines eindeutig gebundenen Chats (mit Sensibilitätssperre)."""
    from . import chat_inspektor
    slug = chat_inspektor._normalisiere_thema(thema)
    if not slug:
        return "Welchen Chat meinst du genau?"
    if chat_inspektor.ist_sensibles_thema(slug):
        return chat_inspektor._sensible_status_meldung(slug)

    gebunden = chat_inspektor.gebundene_sitzung(slug, harness=harness)
    if gebunden is None:
        mehrere = chat_inspektor.gebundene_sitzungen(slug, harness=harness)
        if len(mehrere) > 1:
            harnesses = ", ".join(h for _t, h, _s in mehrere)
            return f"Für {slug} sind mehrere Chats gebunden ({harnesses}). Welchen Harness meinst du?"
        return f"Für {slug} ist aktuell keine eindeutige Chat-Sitzung gebunden."

    h_kan, sid = gebunden
    stand = chat_inspektor.sitzung_letzter_stand(h_kan, sid, thema=slug)
    if stand.get("sensibel"):
        return str(stand.get("status_text") or chat_inspektor._sensible_status_meldung(slug))
    kurz = str(stand.get("kurzfassung") or "").strip()
    h_name = str(stand.get("harness") or h_kan)
    if kurz:
        prefix = "Rückfrage" if stand.get("hat_rueckfrage") else "Letzter Stand"
        return f"{prefix} von {h_name} bei {slug}: {kurz}"
    return f"Für {slug} in {h_name} liegt noch kein auswertbarer Assistenten-Beitrag vor."
