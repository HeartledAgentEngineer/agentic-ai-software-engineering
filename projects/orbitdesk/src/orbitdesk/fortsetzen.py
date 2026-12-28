"""Wartende Shuttles auf Ansage fortsetzen (#428): Vorschau, eine Bestätigung, getrennte Belege.

Die Vorschau liest nur. Vor jedem Start wird alles noch einmal geprüft: Belegung, Rückfragen, Kontingent, Ziel. Ein
Merkzettel je Projekt verhindert Doppelstarts und trägt, was belegt ist: zugestellt, abgeholt, arbeitet wirklich.
Arbeitsordner, Branch und ungesicherte Dateien fasst dieses Modul nie an.
"""
from __future__ import annotations

import difflib
import json
import os
import re
import subprocess
import uuid
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from . import (agy_senden, assistent_vorgaenge as av, chat_inspektor, chat_nachricht, chat_zuordnung, kaskade, leitwarte_bindung, matrix_konfiguration,
               modi, orbi_aufgabe, paare, signale, zusammenhang, zustand)

NAME = {"claude": "Claude", "codex": "Codex", "agy": "Antigravity", "hermes": "Hermes"}
PROGRAMM = {"claude": "claude", "claude code": "claude", "cloud": "claude", "anthropic": "claude", "codex": "codex", "chatgpt": "codex",
            "openai": "codex", "antigravity": "agy", "anti gravity": "agy", "agy": "agy", "gemini": "agy", "hermes": "hermes"}
SPERRFRIST_S = 15 * 60          # so lange gilt ein gesendeter Auftrag als unterwegs
HOECHSTALTER_S = 60
RUHE_MIN = 5                    # wurde eben noch geschrieben, arbeitet dort vermutlich jemand ohne Signal
_NAME_MUSTER = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")

_PROG = r"(?P<prog>[a-zäöüß0-9]+(?: (?:code|gravity))?)"
_TUN = r"(?:fortsetzen|fortführen|weiterführen|weitermachen|weiterarbeiten|weiter|fort)"
_BITTE = r"(?:(?: bitte| mal| jetzt| einfach)*)"
_SACHE = r"(?:wartenden?|treibenden?|offenen|angefangenen)?\s?(?:shuttles?|projekte?n?|chats?|aufgaben?|arbeiten)?"
_ALLE = re.compile(rf"(?:bitte )?(?:(?:setze?|führe?|mache?|lass){_BITTE} )?(?:alle|die wartenden|die treibenden) ?{_SACHE}{_BITTE}"
                   rf"(?: (?:in|mit|bei) {_PROG}| nach kontingent)?{_BITTE} {_TUN}")
_EINS = re.compile(rf"(?:bitte )?(?:(?:setze?|führe?|mache?|lass){_BITTE} )?(?:(?:das|dem) )?(?:projekt |shuttle )?(?P<projekt>.+?){_BITTE}"
                   rf" (?:in|mit|bei) {_PROG}{_BITTE} {_TUN}")
_DANACH = re.compile(rf"(?:bitte )?(?:(?P<alle>alle|die wartenden|die treibenden) ?{_SACHE}|(?:das )?(?:projekt )?(?P<projekt>.+?)){_BITTE}"
                     rf" {_TUN} (?:in|mit|bei) {_PROG}{_BITTE}")
_EINS_OHNE = re.compile(rf"(?:bitte )?(?:(?:setze?|führe?|mache?|lass){_BITTE} )?(?:(?:das|dem) )?(?:projekt |shuttle )?(?:(?:mit|bei) )?(?P<projekt>[\w -]+?){_BITTE} {_TUN}")
_NOCHMAL = re.compile(r"(?:bitte )?(?:die )?(?:fehlgeschlagenen?|gescheiterten?)(?: \w+)? (?:noch ?mal|erneut|noch einmal)(?: \w+)?")
_STAND = re.compile(r"was (?:ist|wurde) (?:aus dem fortsetzen(?: geworden)?|(?:alles )?fortgesetzt)|(?:haben|sind) die (?:chats|shuttles) wirklich (?:weitergearbeitet|weitergeflogen)")


@dataclass(frozen=True)
class Befehl:
    art: str                    # alle | eins | nochmal | stand | rueckfrage
    projekt: str = ""
    programm: str = ""          # leer = nach Kontingent
    text: str = ""


@dataclass(frozen=True)
class Eintrag:
    projekt: str
    nummer: int | None = None
    titel: str = ""
    worktree: str = ""
    branch: str = ""
    chat: str = ""              # letzter bestätigter Chat, nur Programm und Uhrzeit
    wartet_min: int | None = None
    ungesichert: int = 0
    ziel: str = ""
    lage: str = ""              # gemessenes Kontingent des Ziels
    neu: bool = False           # im Ziel gibt es noch keinen Chat
    wechsel: str = ""           # bisher zuständiges Programm, wenn es wechselt
    fest: bool = False          # der fest gewählte Master ändert sich dadurch
    grund: str = ""             # warum es übersprungen wird
    auftrag: str = ""           # fester Text einer Auftragskarte (#594), sonst entsteht er aus Branch und Ziel


def _norm(text: str) -> str:
    text = re.sub(r"[^\w\säöüß#-]", " ", (text or "").casefold())
    return re.sub(r"^(?:hey |hallo |orbi |(?:schau|guck) (?:mal |wieder )*)+", "", " ".join(text.split()))


def _schluessel(name: Any) -> str:
    return re.sub(r"[\W_]", "", str(name or "").casefold())


def befehl(text: str, projekte: list[str]) -> Befehl | None:
    """Erkennt den Wunsch. Undeutliche Namen werden erfragt, nie geraten."""
    norm = _norm(text)
    if _STAND.fullmatch(norm):
        return Befehl("stand")
    if _NOCHMAL.fullmatch(norm):
        return Befehl("nochmal")
    treffer = _ALLE.fullmatch(norm)
    art = "alle"
    if not treffer:
        moeglich = [m for m in (muster.fullmatch(norm) for muster in (_DANACH, _EINS, _EINS_OHNE)) if m]
        bekannt = {_schluessel(p) for p in projekte}      # die Lesart mit einem echten Projektnamen gewinnt
        treffer = next((m for m in moeglich if _schluessel(m["projekt"]) in bekannt), next(iter(moeglich), None))
        art = "alle" if treffer and treffer.groupdict().get("alle") else "eins"
    if not treffer:
        return None
    projekt, roh = "", treffer.groupdict().get("prog") or ""
    if art == "eins":
        gesagt = treffer["projekt"]
        genau = [p for p in projekte if _schluessel(p) == _schluessel(gesagt)]
        if len(genau) != 1:
            nah = difflib.get_close_matches(_schluessel(gesagt), [_schluessel(p) for p in projekte], n=3, cutoff=0.6)
            if not nah:      # kein Projekt gemeint, zum Beispiel „mach das Fenster weiter“
                return None if not roh else Befehl("rueckfrage", text="Welches Projekt meinst du? Ich habe nichts gestartet.")
            namen = [p for p in projekte if _schluessel(p) in nah]
            return Befehl("rueckfrage", text=f"Meinst du {' oder '.join(namen)}? Ich habe nichts gestartet.")
        projekt = genau[0]
    if not roh:
        return Befehl(art, projekt)
    programm = PROGRAMM.get(roh)
    if programm is None:
        return Befehl("rueckfrage", projekt, text="In welchem Programm: Claude, Codex oder Antigravity? Ich habe nichts gestartet.")
    return Befehl(art, projekt, programm)


# --- Merkzettel -------------------------------------------------------------------

def _datei() -> Path:
    return signale.daten_ordner() / "fortsetzen.json"


def _lesen() -> dict[str, dict]:
    try:
        roh = json.loads(_datei().read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    if not isinstance(roh, dict):
        raise ValueError("Merkzettel unlesbar")
    return roh


def _merken(projekt: str, zettel: dict) -> None:
    with zustand.sperre():
        alle = _lesen()
        alle[projekt] = zettel
        signale._atomar_schreiben(_datei(), json.dumps(alle, ensure_ascii=False, indent=1))


def _alter(zeit: Any) -> float | None:
    try:
        wert = datetime.fromisoformat(str(zeit).replace("Z", "+00:00"))
        return (datetime.now(timezone.utc) - (wert if wert.tzinfo else wert.replace(tzinfo=timezone.utc))).total_seconds()
    except ValueError:
        return None


def _jetzt() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# --- Vorschau ---------------------------------------------------------------------

def board_sperre(board: dict[str, Any]) -> str:
    """Ohne frischen, vollständigen Stand startet nichts."""
    fehler = {str(f).partition(":")[0] for f in board.get("fehler") or []}
    if (board.get("stand_alter_s") or 0) > HOECHSTALTER_S or board.get("signal_fehler") or fehler & {"issues", "prs", "worktrees", "aktivitaet"}:
        return "Der Stand ist unvollständig oder veraltet. Bitte erst auf „Stand“ klicken und es noch einmal sagen."
    return ""


def _offene_frage(projekt: str) -> bool:
    from . import entscheidungen
    return bool(entscheidungen.offene_lesen(projekt))


def _uebersprungen(a: dict[str, Any], board: dict[str, Any], zettel: dict[str, dict]) -> str:
    projekt, pr, signal = a["projekt"], a["pr"], a["signal"]
    platz = (board.get("belegungen") or {}).get(projekt) or {}
    if signal.get("art") == "wartet" or _offene_frage(projekt):
        return "wartet auf eine Antwort von dir"
    if signal:
        return f"{NAME.get(chat_inspektor._HARNESS_KANONISCH.get(str(signal.get('harness')).lower(), ''), 'ein Programm')} arbeitet schon daran"
    if platz.get("status") in ("mehrdeutig", "veraltet") or platz.get("worker"):
        return "die Belegung ist nicht eindeutig"
    if any(w.get("gesperrt") for w in board.get("worktrees") or [] if w.get("branch") == a["branch"]):
        return "der Arbeitsordner ist gesperrt"
    if any(p.get("branch") == a["branch"] for p in board.get("gelandet") or []):
        return "schon gemergt, es fehlt nur das Aufräumen"
    if pr and (pr.get("ci") == "laeuft" or (pr.get("landung") or {}).get("frei")):
        return "wartet nur auf Prüfung oder Merge"
    auftrag = zettel.get(projekt) or {}
    alter = _alter(auftrag.get("zeit"))
    if auftrag.get("branch") == a["branch"] and auftrag.get("status") != "fehler" and alter is not None and alter < SPERRFRIST_S:
        return "ist schon fortgesetzt und meldet sich noch"
    folge = (board.get("folgestarts") or {}).get(projekt)
    if folge and not (folge.get("auto") and folge.get("phase") == "offen"):
        return "ein Folgeauftrag ist schon unterwegs"
    return ""


def _besitzer(projekt: str) -> str:
    """Zuständiges Programm, leer ohne Projektprofil. Alles andere (reserviert, unlesbar) bleibt ein fremdes Wort."""
    wer, _text, pfad = kaskade._thema_besitzer(projekt, None)
    return wer if pfad is not None or wer not in NAME else ""


def _ziel(e: Eintrag, programm: str) -> Eintrag:
    """Nur mit frischer Messung. Ohne Vorgabe zuerst das zuständige Programm, dann die Reihenfolge des Projekts."""
    besitzer = _besitzer(e.projekt)
    if besitzer and besitzer not in NAME and e.projekt in modi.lesen():
        return replace(e, grund="die Zuständigkeit ist nicht eindeutig")
    bekannt = besitzer in NAME
    master = modi.profil(e.projekt).master if bekannt else modi.KONTINGENT
    staende = kaskade.alle_verfuegbarkeiten(thema=e.projekt)
    chat = lambda h: chat_inspektor.gebundene_sitzung(e.projekt, harness=h)  # noqa: E731
    if programm:
        namen = [programm]
    elif master in NAME:
        namen = [master]
    else:      # Hermes kostet Geld und startet hier nur, wenn du ihn nennst
        kette = [h for h in matrix_konfiguration.kaskade_reihenfolge(e.projekt) if h != "hermes"]
        namen = [besitzer] * (besitzer in kette) + [h for h in kette if h != besitzer]
    gruende = []
    for h in namen:
        stand = staende.get(h)
        if stand is None or stand.zustand != kaskade.FREI:
            ohne_chat = h == "hermes" and chat(h) is None
            gruende.append(f"{NAME[h]} " + ("hat keinen Chat dazu" if ohne_chat else "ist im Limit" if stand is not None and
                                            stand.zustand == kaskade.LIMIT else "ist gerade nicht messbar"))
            continue
        neu = chat(h) is None
        if neu and not programm:
            gruende.append(f"{NAME[h]} hat keinen Chat dazu")
            continue
        if neu and (h == "hermes" or len(chat_inspektor.gebundene_sitzungen(e.projekt, harness=h)) > 1):
            return replace(e, grund=f"{NAME[h]} hat " + ("keinen Chat dazu" if h == "hermes" else "mehrere Chats dazu"))
        lage = f"{stand.max_prozent:.0f} % verbraucht" if stand.max_prozent else "frei"
        return replace(e, ziel=h, lage=lage, neu=neu, wechsel=besitzer if bekannt and besitzer != h else "",
                       fest=master in NAME and master != h)
    return replace(e, grund=", ".join(gruende) or "kein Programm verfügbar")


def vorschau(board: dict[str, Any], programm: str = "", projekt: str = "") -> list[Eintrag]:
    """Je Projekt höchstens ein Eintrag, startbar oder mit Grund. Ändert nichts."""
    aufgaben = orbi_aufgabe.laufende(board)
    branches = [w.get("branch") for w in board.get("worktrees") or [] if w.get("branch") not in (None, "", "main", "detached")
                and w.get("projekt") and not chat_inspektor.ist_sensibles_thema(str(w["projekt"]))]
    ordner = {w.get("branch"): w for w in board.get("worktrees") or []}
    zettel, ergebnis, gesehen = _lesen(), [], {}
    for a, branch in zip(aufgaben, branches):
        a["branch"] = branch
        gesehen.setdefault(a["projekt"], []).append(a)
    for name, liste in sorted(gesehen.items()):
        if projekt and name != projekt:
            continue
        a, w = liste[0], ordner.get(liste[0]["branch"]) or {}
        zuletzt = ((board.get("belegungen") or {}).get(name) or {}).get("zuletzt") or {}
        spuren = [x for x in (_alter(zuletzt.get("zeit")), _alter(w.get("geaendert"))) if x is not None]
        alter = min(spuren, default=None)
        e = Eintrag(name, a["nummer"], str(a["issue"].get("titel") or ""), str(w.get("name") or ""), a["branch"],
                    str(zuletzt.get("harness") or ""), None if alter is None else max(0, round(alter / 60)), int(a["ungesichert"] or 0))
        grund = ("es gibt mehrere Arbeitsordner" if len(liste) > 1 else "der Projektname ist nicht eindeutig" if not _NAME_MUSTER.fullmatch(name)
                 else _uebersprungen(a, board, zettel) or ("dort wurde eben noch gearbeitet" if alter is not None and alter < RUHE_MIN * 60 else ""))
        try:
            ergebnis.append(replace(e, grund=grund) if grund else _ziel(e, programm))
        except Exception:  # noqa: BLE001 - ein unlesbares Projekt hält die anderen nicht auf, startet aber auch nicht
            ergebnis.append(replace(e, grund="der Zustand ist nicht prüfbar"))
    return ergebnis


def karte(thema: str, nummer: int, auftrag: str, programm: str = "") -> Eintrag:
    """Neue Aufgabe in einem freien Arbeitsordner (#594). Ohne Vorgabe das zuständige Programm, sonst das erste freie,
    notfalls mit neuem Chat. Ändert nichts."""
    e = Eintrag(thema, nummer, auftrag=auftrag)
    if chat_inspektor.ist_sensibles_thema(thema):
        return replace(e, grund="das Projekt ist sensibel")
    if not _NAME_MUSTER.fullmatch(thema):
        return replace(e, grund="der Projektname ist nicht eindeutig")
    if _offene_frage(thema):
        return replace(e, grund="eine Rückfrage wartet noch auf deine Antwort")
    gewaehlt = _ziel(e, programm)
    if programm or not gewaehlt.grund or modi.profil(thema).master in NAME:
        return gewaehlt
    for h in (h for h in matrix_konfiguration.kaskade_reihenfolge(thema) if h != "hermes"):
        neu = _ziel(e, h)
        if not neu.grund:
            return neu
    return gewaehlt


def karte_text(e: Eintrag) -> str:
    """Ansage vor dem „ja“: Programm, neuer Chat und Wechsel der Zuständigkeit."""
    if e.grund:
        return f"#{e.nummer} in {e.projekt} kann gerade nicht starten: {e.grund}. Ich habe nichts gestartet."
    teile = [f"#{e.nummer} in {e.projekt} mit {NAME[e.ziel]} starten ({e.lage})"]
    if e.neu:
        teile.append(f"dafür lege ich einen neuen {NAME[e.ziel]}-Chat an")
    if e.wechsel:
        teile.append(f"übernimmt von {NAME[e.wechsel]}" + (", der feste Master wechselt mit" if e.fest else ""))
    return ", ".join(teile) + ". Soll ich?"


def karte_starten(thema: str, nummer: int, auftrag: str, programm: str = "") -> tuple[bool, str]:
    """Nach dem „ja“: Ziel neu prüfen, zuständig machen, Chat wecken. Die Belegung prüft der Aufrufer unmittelbar davor."""
    e = karte(thema, nummer, auftrag, programm)
    if e.grund:
        return False, karte_text(e)
    status, text = _einen_starten(e)
    return status == "gesendet", f"#{nummer} in {thema}, {NAME[e.ziel]}: {text}."


def _seit(minuten: int | None) -> str:
    if minuten is None:
        return "Wartezeit unbekannt"
    return f"wartet seit {minuten} Min." if minuten < 90 else f"wartet seit {round(minuten / 60)} Std." if minuten < 2880 else f"wartet seit {round(minuten / 1440)} Tagen"


def zeile(e: Eintrag) -> str:
    kopf = e.projekt + (f" #{e.nummer}" if e.nummer else "")
    if e.grund:
        return f"{kopf}: übersprungen, {e.grund}."
    teile = [_seit(e.wartet_min), f"zuletzt {e.chat}" if e.chat else "kein früherer Chat belegt", f"weiter in {NAME[e.ziel]} ({e.lage})"]
    if e.neu:
        teile.append(f"dafür lege ich einen neuen {NAME[e.ziel]}-Chat an")
    if e.wechsel:
        teile.append(f"übernimmt von {NAME[e.wechsel]}" + (", der feste Master wechselt mit" if e.fest else ""))
    if e.ungesichert:
        teile.append(f"{e.ungesichert} ungesicherte Dateien bleiben unberührt")
    return f"{kopf}: " + ", ".join(teile) + "."


def vorschau_text(eintraege: list[Eintrag]) -> tuple[str, list[Eintrag]]:
    start = [e for e in eintraege if not e.grund]
    zeilen = [zeile(e) for e in [*start, *[x for x in eintraege if x.grund]]]
    if not eintraege:
        return "Dort liegt gerade keine angefangene Arbeit. Ich habe nichts gestartet.", []
    if not start:
        hilfe = [f"Sag zum Beispiel: „{e.projekt} in Claude fortführen“, dann lege ich dort einen Chat an." for e in eintraege if "keinen Chat" in e.grund][:1]
        return "Gerade kann ich nichts fortsetzen.\n" + "\n".join([*zeilen, *hilfe]), []
    return f"{len(start)} fortsetzen?\n" + "\n".join(zeilen) + "\nSoll ich?", start


# --- Start ------------------------------------------------------------------------

def _auftragstext(e: Eintrag) -> str:
    from . import leitwarte_daten as ld, ziele
    if e.auftrag:
        return e.auftrag
    try:
        ziel = ziele.goal_lesen(e.projekt)
    except Exception:  # noqa: BLE001 - ein unlesbares Ziel steht dann nicht dabei
        ziel = None
    aufgabe = f"Issue #{e.nummer}" + (f" „{e.titel[:120]}“" if e.titel else "") if e.nummer else "die angefangene Arbeit"
    return (f"Der Nutzer lässt {e.projekt} hier fortsetzen: {aufgabe}. Arbeitsordner {e.worktree}, Branch {e.branch}."
            + (f" Ziel: {ziel.zieltext[:300]}" if ziel and ziel.zieltext and zusammenhang.freitext_erlaubt(ziel.zieltext, ld.repo_wurzel()) else "")
            + (f" {e.ungesichert} Dateien sind noch nicht gesichert: ansehen, sichern, nichts verwerfen." if e.ungesichert else "")
            + " Lies zuerst die Zuständigkeit und die Übergabenotiz des Projekts, dann arbeite im selben Ordner und Branch nach AGENTS.md weiter. "
              "Keine zweite Arbeitskopie. Ist etwas unklar, halte an und frage.")


def _fenster(h: str, projekt: str, sitzung: str, ordner: str, nummer: int | None = None) -> None:
    """Neuer, sichtbarer Chat im Arbeitsordner. Fester Text ohne Issue-Titel, ohne Schlüssel in der Umgebung (kein API-Verbrauch)."""
    from . import terminal_backend
    import shutil
    exe = shutil.which("claude") if h == "claude" else terminal_backend._codex_exe()
    if not exe:
        raise OSError("Programm fehlt")
    text = (f"Fuehre das Projekt {projekt} in diesem Arbeitsordner fort. Lies zuerst AGENTS.md, die Zustaendigkeit und die Uebergabenotiz des "
            "Projekts, dann git status. Nichts verwerfen, keine zweite Arbeitskopie.")
    if nummer:
        text = (f"Uebernimm Issue #{nummer} im Projekt {projekt}. Lies zuerst AGENTS.md, die Zustaendigkeit, die Uebergabenotiz und das Issue auf "
                "GitHub. Belege das Issue, starte den Branch mit werkzeuge/auftrag.py und arbeite nur in diesem Arbeitsordner.")
    args = [exe, "--session-id", sitzung, text] if h == "claude" else [exe, "-C", ordner, text]
    subprocess.Popen(args, cwd=ordner, env=terminal_backend.umgebung_bauen(), creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0))


def _ordner(e: Eintrag) -> str:
    from . import leitwarte_bindung as lb, leitwarte_daten as ld
    baeume = ld.worktrees_lesen(ld.repo_wurzel(), lokal=True)
    if e.auftrag:       # neue Aufgabe: der eine freie Arbeitsordner des Projekts
        if lb.arbeitsplatz(e.projekt, baeume):
            raise OSError("Arbeitsordner belegt")
        pfade = [w["pfad"] for w in baeume if w["name"].lower().startswith("wt-") and lb.projekt(w["name"][3:]) == lb.chat_projekt(e.projekt)]
    else:
        pfade = [w["pfad"] for w in baeume if w["name"] == e.worktree and w["branch"] == e.branch]
    if len(pfade) != 1 or not os.path.isdir(pfade[0]):
        raise OSError("Arbeitsordner fehlt")
    return pfade[0]


def _neuer_chat(e: Eintrag, fenster: Callable[..., None] = _fenster) -> tuple[str, str]:
    """Legt den Chat an und verbindet ihn. Codex nennt seine Kennung nicht, ihn erkennt OrbitDesk am Arbeitsordner."""
    if e.ziel == "agy":
        sid = agy_senden.neues_gespraech(e.projekt, paare.laufend_bilden(e.projekt))
        if not sid:
            return "fehler", "Antigravity hat keinen neuen Chat angelegt."
        chat_zuordnung.bestaetigen("agy", sid, e.projekt)
        if e.auftrag:       # der neue Chat kennt bisher nur das Projekt, nicht die Aufgabe
            erg = chat_nachricht.senden("agy", sid, e.projekt, e.auftrag, praefix="Orbi", hintergrund=True, als_user=True)
            if not erg.ok:
                return "unklar", "neuer Antigravity-Chat angelegt, der Auftrag kam aber nicht nachweislich an. Bitte dort nachsehen"
        return "gesendet", "neuer Antigravity-Chat angelegt"
    sid = str(uuid.uuid4())
    fenster(e.ziel, e.projekt, sid, _ordner(e), *([e.nummer] if e.auftrag else []))
    if e.ziel == "claude":
        chat_zuordnung.bestaetigen("claude", sid, e.projekt)
        return "gesendet", "neuer Claude-Chat in einem eigenen Fenster geöffnet"
    return "gesendet", "neuer Codex-Chat in einem eigenen Fenster geöffnet. Sobald er schreibt, klickst du am Shuttle auf „Diesen Chat verbinden“"


def _zustaendig_machen(e: Eintrag) -> None:
    """Unter der Themensperre. „Nach Kontingent“ bleibt „nach Kontingent“, nur der Besitz wechselt."""
    if _besitzer(e.projekt) != e.ziel:
        modi.master_uebergeben_gesperrt(e.projekt, e.ziel, vorgang_id=av.neue_id(), kontingent_behalten=True, ohne_paar=True)


def _notiz(e: Eintrag) -> str:
    """Stand und, wenn erlaubt, die letzten Wünsche in die Notiz des Projekts schreiben, bevor die Zuständigkeit wechselt."""
    from . import leitwarte_daten as ld
    von = _besitzer(e.projekt)
    if von != e.ziel:
        return zusammenhang.von_hand(e.projekt, von, e.ziel, ld.repo_wurzel())
    if not zusammenhang.vor_zustellung(e.projekt, e.ziel, ld.repo_wurzel()):      # ein alter Chatteil gilt nur, solange der Schalter an ist
        raise zusammenhang.Zurueckgehalten("die Notiz ließ sich nicht bereinigen")
    return ""


def _einen_starten(e: Eintrag) -> tuple[str, str]:
    zettel = {"zeit": _jetzt(), "programm": e.ziel, "branch": e.branch, "status": "versand", "nid": "", "neu": e.neu}
    try:
        if e.projekt not in modi.lesen() and not any(p.thema == e.projekt for p in paare.lesen()):      # nimmt die Sperre selbst
            modi.thema_anlegen(e.projekt, modi.KONTINGENT)
        with zustand.thema_sperre(e.projekt) as frei:
            if not frei:
                return "fehler", "gerade belegt, nichts gesendet"
            alt = _lesen().get(e.projekt) or {}
            alter = _alter(alt.get("zeit"))
            if alt.get("branch") == e.branch and alt.get("status") != "fehler" and alter is not None and alter < SPERRFRIST_S:
                return "doppelt", "läuft schon an, kein zweiter Start"
            hinweis = _notiz(e)             # #279: Zusammenhang zuerst; scheitert das, bleibt alles, wie es war
            _merken(e.projekt, zettel)      # vor dem Versand: nach einem Absturz nie blind noch einmal
            _zustaendig_machen(e)
    except zusammenhang.Zurueckgehalten as grund:
        _still_merken(e.projekt, dict(zettel, status="fehler"))
        return "fehler", f"nicht gestartet, {grund}"
    except Exception as fehler:  # noqa: BLE001 - bis hier ist nichts gesendet
        _still_merken(e.projekt, dict(zettel, status="fehler"))
        return "fehler", f"nicht gestartet ({type(fehler).__name__})"
    try:
        if e.neu:
            status, text = _neuer_chat(e)
        else:
            gebunden = chat_inspektor.gebundene_sitzung(e.projekt, harness=e.ziel)
            if gebunden is None:
                status, text = "fehler", "der Chat ist nicht mehr eindeutig"
            else:
                erg = chat_nachricht.senden(*gebunden, e.projekt, _auftragstext(e), praefix="Orbi", hintergrund=True, als_user=e.ziel == "agy")
                zettel["nid"] = getattr(erg, "nachricht_id", "") or ""
                status = "gesendet" if erg.ok else "fehler"
                text = ("zugestellt" if erg.status == "zugestellt" else "eingereiht, noch nicht abgeholt") if erg.ok else "nicht zugestellt"
                zettel["zugestellt"] = erg.ok and erg.status == "zugestellt"
    except (OSError, chat_zuordnung.ZuordnungFehler) as fehler:
        status, text = "fehler", f"nicht gestartet ({type(fehler).__name__})"
    except Exception as fehler:  # noqa: BLE001 - vielleicht doch gesendet: nie automatisch wiederholen
        status, text = "unklar", f"Zustellung unklar ({type(fehler).__name__}), bitte im Chat nachsehen"
    _still_merken(e.projekt, dict(zettel, status=status))
    return status, text + (f". {hinweis}" if hinweis and status == "gesendet" else "")


def _still_merken(projekt: str, zettel: dict) -> None:
    try:
        _merken(projekt, zettel)
    except Exception:  # noqa: BLE001 - der frühere Eintrag „versand“ sperrt weiter
        pass


def starten(auswahl: list[dict[str, Any]], board_fn: Callable[[], dict]) -> tuple[bool, str]:
    """Nach dem einen „Ja“: jedes Ziel einzeln neu prüfen und starten. Ein Fehler hält die anderen nicht auf."""
    zeilen, gut = [], 0
    for gewaehlt in auswahl:
        projekt = str(gewaehlt["projekt"])
        try:
            board = board_fn()
            sperre = board_sperre(board)
            neu = next(iter(vorschau(board, gewaehlt["ziel"], projekt)), None)
        except Exception:  # noqa: BLE001
            zeilen.append(f"{projekt}: Zustand nicht prüfbar, nichts gestartet.")
            continue
        if sperre or neu is None or neu.grund:
            zeilen.append(f"{projekt}: nicht gestartet, " + ("der Stand ist veraltet." if sperre else f"{neu.grund}." if neu else "die Arbeit ist weg."))
            continue
        if any(getattr(neu, k) != gewaehlt[k] for k in ("ziel", "branch", "nummer", "neu", "wechsel", "fest")):
            zeilen.append(f"{projekt}: nicht gestartet, seit der Vorschau hat sich etwas geändert.")
            continue
        status, text = _einen_starten(neu)
        gut += status == "gesendet"
        zeilen.append(f"{projekt}: {NAME[neu.ziel]}, {text}.")
    kopf = f"{gut} von {len(auswahl)} fortgesetzt."
    return gut > 0, "\n".join([kopf, *zeilen, *(["Ob sie wirklich arbeiten, zeigt „Was wurde fortgesetzt?“."] if gut else [])])


# --- Belege -----------------------------------------------------------------------

def belege(board: dict[str, Any]) -> str:
    """Zugestellt, abgeholt und wirklich weitergearbeitet sind drei verschiedene Dinge."""
    zeilen = []
    for projekt, z in sorted(_lesen().items()):
        alter = _alter(z.get("zeit"))
        if alter is None or alter > 24 * 3600 or chat_inspektor.ist_sensibles_thema(projekt):
            continue
        h = z.get("programm", "")
        name, platz = NAME.get(h, "?"), (board.get("belegungen") or {}).get(leitwarte_bindung.chat_projekt(projekt)) or {}
        signal = _alter(platz.get("zeit")) if platz.get("status") == "aktiv" else None
        kanon = chat_inspektor._HARNESS_KANONISCH.get(str(platz.get("harness") or "").lower())
        if signal is not None and signal < alter and kanon == h:
            text = "arbeitet wirklich weiter"
        elif z.get("status") in ("fehler", "unklar", "versand"):
            text = "nicht gestartet" if z["status"] == "fehler" else "Zustellung unklar, bitte im Chat nachsehen"
        else:
            text = "zugestellt" if z.get("zugestellt") or z.get("neu") else "eingereiht, noch nicht abgeholt"
            gebunden = chat_inspektor.gebundene_sitzung(projekt, harness=h) if h == "claude" and z.get("nid") else None
            if gebunden and chat_nachricht.nachricht_stand(gebunden[1], z["nid"]).get("status") in ("abgeholt", "begonnen"):
                text = "abgeholt"
            text += ", Arbeit noch nicht belegt"
        zeilen.append(f"{projekt} ({name}): {text}.")
    return "\n".join(zeilen) or "In den letzten 24 Stunden wurde nichts über Orbi fortgesetzt."


def fehlgeschlagene() -> dict[str, str]:
    return {p: str(z.get("programm") or "") for p, z in _lesen().items()
            if z.get("status") == "fehler" and (_alter(z.get("zeit")) or 1e9) < 24 * 3600}


def als_auswahl(eintraege: list[Eintrag]) -> str:
    """Die geprüfte Auswahl für den wartenden Plan: genau das, was die Vorschau gezeigt hat."""
    return json.dumps([{k: v for k, v in asdict(e).items() if k in ("projekt", "ziel", "branch", "nummer", "neu", "wechsel", "fest")} for e in eintraege])
