"""Harness-übergreifende Chat- und Gedankenanalyse für Jarvis / OrbitDesk."""
from __future__ import annotations

import json
import re
import sqlite3
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import ack, anzeige, chat_discovery, chat_zuordnung, codex_aktivitaet, modi, paare, pfadsuche, signale, ziele

_THEMA_ALIASSE = {
    "masterschalter": "master-schalter",
    "orbit-desk": "orbitdesk",
    "personal-agent": "personal-ai-agent",
    "personalaiagent": "personal-ai-agent",
    "type-free": "typefree",
}
_HARNESS_KANONISCH = {
    "antigravity": "agy",
    "agy": "agy",
    "gemini": "agy",
    "hermes": "hermes",
    "openrouter": "hermes",
    "deepseek": "hermes",
    "codex": "codex",
    "chatgpt": "codex",
    "openai": "codex",
    "claude": "claude",
    "claude code": "claude",
    "claudecode": "claude",
}
_HARNESS_ANZEIGE = {
    "agy": "Antigravity",
    "hermes": "Hermes",
    "codex": "Codex",
    "claude": "Claude",
}
_NULL_THREAD = "00000000-0000-0000-0000-000000000000"
_RUECKFRAGE_MUSTER = re.compile(
    r"(\?\s*$|soll ich|möchtest du|willst du|welch(?:e|es|en|er)|passts|passt das|bitte (?:entscheide|bestätige|gib))",
    re.IGNORECASE,
)


def _normalisiere_thema(thema: str | None) -> str:
    roh = (thema or "").strip().lower().replace("_", "-").replace(" ", "-")
    roh = re.sub(r"-+", "-", roh).strip("-")
    return _THEMA_ALIASSE.get(roh, roh)


def ist_sensibles_thema(thema: str | None) -> bool:
    """Prüft, ob ein Thema als sensibel eingestuft ist (inkl. `personal-ai-agent` und Aliasse)."""
    norm = _normalisiere_thema(thema)
    if not norm:
        return False
    sensible = {_normalisiere_thema(t) for t in anzeige.sensible_themen_lesen()}
    sensible.update(_normalisiere_thema(t) for t in anzeige.SENSIBLE_STANDARD_THEMEN)
    return norm in sensible


def _ist_sensibler_kontext(text: str | None) -> bool:
    """Prüft neben exaktem Themennamen auch freie Titel auf sensible Themenreferenzen."""
    if not text:
        return False
    if ist_sensibles_thema(text):
        return True
    try:
        from . import sprach_agent
        return sprach_agent._thema_sensibel_im_text(text) is not None
    except Exception:
        return False


def _sensible_status_meldung(thema: str) -> str:
    return f"Thema {thema} ist sensibel – Status: wartet auf Rückmeldung; Inhalte bleiben bei Hermes."


def _sensibler_stand(thema: str, harness: str = "", session_id: str = "") -> dict[str, Any]:
    meldung = _sensible_status_meldung(thema)
    return {
        "gefunden": True,
        "sensibel": True,
        "thema": thema,
        "harness": harness or "Hermes",
        "quelle": harness or "Hermes",
        "session_id": session_id,
        "titel": thema,
        "content": "",
        "reasoning": "",
        "thinking": "",
        "hat_rueckfrage": False,
        "kurzfassung": meldung,
        "status_text": meldung,
    }


def _thema_fuer_sitzung(
    harness: str,
    sitzung_id: str,
    *,
    zuordnung: dict[str, str] | None = None,
    paarliste: list[paare.Paar] | None = None,
) -> str | None:
    h_kan = _HARNESS_KANONISCH.get((harness or "").strip().lower())
    if h_kan == "codex":
        for p in (paarliste if paarliste is not None else paare.lesen()):
            if p.codex_thread and (p.codex_thread == sitzung_id or
                                  (sitzung_id.startswith("rollout-") and sitzung_id.endswith("-" + p.codex_thread))):
                return p.thema
    zmap = zuordnung if zuordnung is not None else chat_zuordnung.zuordnung_lesen()
    if h_kan:
        direkt = zmap.get(f"{h_kan}:{sitzung_id}")
        if direkt:
            return direkt
    return None


def _hat_offene_rueckfrage(text: str) -> bool:
    sauber = _text_saeubern(text or "")
    if not sauber:
        return False
    tail = sauber[-260:]
    return _RUECKFRAGE_MUSTER.search(tail) is not None


def _kurzfassung(text: str, max_zeichen: int = 200) -> str:
    sauber = _text_saeubern(text or "")
    if not sauber:
        return ""
    saetze = [s.strip() for s in re.split(r"(?<=[.!?])\s+", sauber) if s.strip()]
    basis = " ".join(saetze[:2]) if saetze else sauber
    if len(basis) > max_zeichen:
        basis = basis[: max_zeichen - 3].rstrip() + "..."
    return basis


def aktive_chats_aller_harnesse(limit: int = 5) -> list[chat_discovery.ChatVorschlag]:
    """Findet die neuesten Chats aus allen 4 Harnessen und sortiert sie strikt chronologisch."""
    alle_chats: list[chat_discovery.ChatVorschlag] = []
    
    try:
        alle_chats.extend(chat_discovery.antigravity_chats_finden())
    except Exception:
        pass
    try:
        alle_chats.extend(chat_discovery.hermes_chats_finden())
    except Exception:
        pass
    try:
        alle_chats.extend(chat_discovery.claude_chats_finden())
    except Exception:
        pass
    try:
        alle_chats.extend(chat_discovery.codex_chats_finden())
    except Exception:
        pass

    # Normalisiere Zeitstempel ('2026-11-07 21:58:00' -> '2026-11-07T21:58:00') für verlässliche Sortierung
    alle_chats.sort(key=lambda c: (c.zeit or "").replace(" ", "T"), reverse=True)
    return alle_chats[:limit]


def aktive_chats_uebersicht(limit: int = 3) -> str:
    """Erzeugt eine kompakte, gesprochene Zusammenfassung der aktuell aktiven Chats für Jarvis."""
    chats = aktive_chats_aller_harnesse(limit=limit)
    if not chats:
        return "Aktuell liegen keine aktiven Chat-Sitzungen in den Harnessen vor."

    teile = []
    for c in chats:
        quelle = c.quelle
        titel = c.titel
        teile.append(f"In {quelle} der Chat „{titel}“.")

    return "Gerade aktiv sind folgende Chats: " + " ".join(teile)


def extrahiere_hermes_stand(session_id: str, db_pfad: Path | None = None) -> dict[str, Any]:
    """Liest den letzten Assistenten-Stand samt Gedankengang (reasoning_content) aus der Hermes state.db."""
    pfad = db_pfad or chat_discovery.hermes_db_pfad()
    if not pfad.exists():
        return {"gefunden": False, "session_id": session_id, "harness": "Hermes"}

    try:
        con = sqlite3.connect(f"file:{pfad}?mode=ro", uri=True)
        try:
            cur = con.cursor()
            cur.execute("""
                SELECT content, reasoning_content, timestamp
                FROM messages
                WHERE session_id = ? AND role = 'assistant'
                ORDER BY id DESC
                LIMIT 1
            """, (session_id,))
            row = cur.fetchone()
            if row:
                content, reasoning, ts = row
                return {
                    "gefunden": True,
                    "session_id": session_id,
                    "harness": "Hermes",
                    "content": content or "",
                    "reasoning": reasoning or "",
                    "timestamp": ts,
                }
        finally:
            con.close()
    except Exception:
        pass

    return {"gefunden": False, "session_id": session_id, "harness": "Hermes"}


def _zeilen_rueckwaerts(datei: Path, block: int = 1 << 18) -> Iterator[str]:
    """Zeilen vom Dateiende her, ohne die Datei ganz zu laden (#357: Sitzungen sind mehrere hundert MB gross).

    Ist die Datei nicht lesbar, endet die Folge ohne Fehler."""
    try:
        with datei.open("rb") as f:
            pos = f.seek(0, 2)
            rest: list[bytes] = []   # Anfang einer noch unvollstaendigen Zeile, spaetere Stuecke zuerst
            while pos > 0:
                laenge = min(block, pos)
                pos -= laenge
                f.seek(pos)
                teile = f.read(laenge).split(b"\n")
                rest.append(teile[-1])
                if len(teile) == 1:
                    continue
                yield b"".join(reversed(rest)).decode("utf-8", errors="ignore")
                for teil in reversed(teile[1:-1]):
                    yield teil.decode("utf-8", errors="ignore")
                rest = [teile[0]]
            if rest:
                yield b"".join(reversed(rest)).decode("utf-8", errors="ignore")
    except OSError:
        return


def extrahiere_antigravity_stand_aus_datei(log_pfad: Path) -> dict[str, Any]:
    """Liest den letzten PLANNER_RESPONSE-Schritt aus einer transcript.jsonl Datei."""
    if not log_pfad.exists():
        return {"gefunden": False, "harness": "Antigravity"}

    try:
        for raw in _zeilen_rueckwaerts(log_pfad):
            try:
                obj = json.loads(raw)
                if obj.get("type") == "PLANNER_RESPONSE":
                    content = obj.get("content", "")
                    thinking = obj.get("thinking", "")
                    if content or thinking:
                        return {
                            "gefunden": True,
                            "harness": "Antigravity",
                            "content": content,
                            "thinking": thinking,
                            "step_index": obj.get("step_index"),
                        }
            except Exception:
                continue
    except Exception:
        pass

    return {"gefunden": False, "harness": "Antigravity"}


def extrahiere_antigravity_stand(session_id: str, ordner: Path | None = None) -> dict[str, Any]:
    """Findet das Antigravity-Transkript zur Session-ID und extrahiert den Stand."""
    basis = ordner or (Path.home() / ".gemini" / "antigravity" / "brain" / session_id)
    log_datei = basis / ".system_generated" / "logs" / "transcript.jsonl"
    res = extrahiere_antigravity_stand_aus_datei(log_datei)
    res["session_id"] = session_id
    return res


def _codex_thread_aufloesen(thread_id: str) -> str:
    m = re.search(r"([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})$", thread_id or "", re.IGNORECASE)
    return m.group(1) if m else thread_id


def _codex_rollout_status(session_id: str, ordner: Path, jetzt: float) -> dict[str, Any] | None:
    """Nur eindeutige technische Ereignisse nutzen. None lässt das alte Dateiformat zu."""
    uuid_muster = r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
    kennung = _codex_thread_aufloesen(session_id)
    if not kennung or not re.fullmatch(uuid_muster, kennung):
        return None
    if session_id != kennung and not session_id.startswith("rollout-"):
        return None
    try:
        dateien = ack.rollout_dateien(kennung, ordner)
    except OSError:
        return None  # Die Ordnerprüfung kann scheitern, das alte Format bleibt nutzbar.
    if session_id.startswith("rollout-"):
        dateien = [datei for datei in dateien if datei.stem == session_id]
    if not dateien:
        return None
    zustand = codex_aktivitaet.UNBEKANNT
    zeit = ""
    if len(dateien) == 1:
        beobachtung = codex_aktivitaet.letzte_beobachtung(
            dateien[0], datetime.fromtimestamp(jetzt, timezone.utc)
        )
        zustand = beobachtung.zustand
        if beobachtung.zeit is not None:
            zeit = beobachtung.zeit.isoformat()
    status, detail = {
        codex_aktivitaet.ARBEITET: ("rechnet", "Aktivität beobachtet"),
        codex_aktivitaet.RUHT: ("bereit", "Ruhezustand beobachtet"),
    }.get(zustand, ("unbekannt", "Beleg unklar oder mehrdeutig"))
    return dict(harness="Codex", session_id=session_id,
                aktiv=zustand == codex_aktivitaet.ARBEITET,
                status=status, detail=detail, zeit=zeit)


def extrahiere_codex_stand(thread_id: str, ordner: Path | None = None) -> dict[str, Any]:
    """Liest den letzten Assistenten-Beitrag aus dem exakt zur `thread_id` gehörenden `rollout-*.jsonl`."""
    ziel_thread = _codex_thread_aufloesen(thread_id)
    dateien = ack.rollout_dateien(ziel_thread, ordner)
    if not dateien and ordner is not None and ordner.is_dir():
        direkt = ordner / f"{thread_id}.jsonl"
        if direkt.is_file():
            dateien = [direkt]
    for datei in reversed(dateien):
        user_content = ""
        assistent_content = ""
        ts = ""
        for raw in _zeilen_rueckwaerts(datei):
            raw = raw.strip()
            if not raw:
                continue
            try:
                obj = json.loads(raw)
            except ValueError:
                continue
            if not isinstance(obj, dict):
                continue
            if not assistent_content:
                antwort = ack._antwort_text(obj)
                if not antwort and obj.get("role") == "assistant":
                    antwort = ack._text(obj.get("content"))
                if antwort:
                    assistent_content = antwort
                    ts = str(obj.get("timestamp") or "")
            if not user_content:
                nutz = obj.get("payload") if isinstance(obj.get("payload"), dict) else {}
                if nutz.get("type") == "message" and nutz.get("role") == "user":
                    user_content = ack._text(nutz.get("content"))
                elif obj.get("role") == "user":
                    user_content = ack._text(obj.get("content"))
            if assistent_content and user_content:
                break
        if assistent_content:
            return {
                "gefunden": True,
                "session_id": thread_id,
                "harness": "Codex",
                "content": assistent_content,
                "user_content": user_content,
                "reasoning": "",
                "thinking": "",
                "timestamp": ts,
            }
    return {"gefunden": False, "session_id": thread_id, "harness": "Codex"}


def _claude_bloecke_auslesen(msg: object) -> tuple[str, str]:
    """Extrahiert `(text_content, thinking_content)` aus einer Claude-Session-Nachricht."""
    inhalt = msg.get("content") if isinstance(msg, dict) else msg
    if isinstance(inhalt, str):
        return inhalt, ""
    if not isinstance(inhalt, list):
        return "", ""
    texte: list[str] = []
    gedanken: list[str] = []
    for block in inhalt:
        if isinstance(block, str):
            texte.append(block)
        elif isinstance(block, dict):
            btyp = block.get("type")
            if btyp == "thinking" and isinstance(block.get("thinking"), str):
                gedanken.append(block["thinking"])
            elif isinstance(block.get("text"), str):
                texte.append(block["text"])
    return "\n".join(texte).strip(), "\n".join(gedanken).strip()


def extrahiere_claude_stand(session_id: str, ordner: Path | None = None) -> dict[str, Any]:
    """Liest den letzten Assistenten-Beitrag aus der zur `session_id` gehörenden Claude-JSONL."""
    if not isinstance(session_id, str) or modi.VORGANG_ID_MUSTER.fullmatch(session_id) is None:
        return {"gefunden": False, "session_id": str(session_id or ""), "harness": "Claude"}
    basis = ordner or (Path.home() / ".claude" / "projects")
    if not basis.is_dir():
        return {"gefunden": False, "session_id": session_id, "harness": "Claude"}
    kandidaten = []
    direkt = basis / f"{session_id}.jsonl"
    if direkt.is_file():
        kandidaten.append(direkt)
    try:
        kandidaten.extend(pfadsuche.finden(basis, f"{session_id}.jsonl"))
    except OSError:
        pass
    seen: set[Path] = set()
    for datei in kandidaten:
        if datei in seen or not datei.is_file():
            continue
        seen.add(datei)
        assistent_content = ""
        assistent_thinking = ""
        user_content = ""
        ts = ""
        for raw in _zeilen_rueckwaerts(datei):
            raw = raw.strip()
            if not raw:
                continue
            try:
                obj = json.loads(raw)
            except ValueError:
                continue
            if not isinstance(obj, dict):
                continue
            msg = obj.get("message") if isinstance(obj.get("message"), dict) else obj
            rolle = msg.get("role") or obj.get("type")
            if not assistent_content and rolle == "assistant":
                txt, thk = _claude_bloecke_auslesen(msg)
                if txt or thk:
                    assistent_content = txt
                    assistent_thinking = thk
                    ts = str(obj.get("timestamp") or "")
            elif not user_content and rolle == "user":
                txt, _ = _claude_bloecke_auslesen(msg)
                if txt:
                    user_content = txt
            if assistent_content and user_content:
                break
        if assistent_content or assistent_thinking:
            return {
                "gefunden": True,
                "session_id": session_id,
                "harness": "Claude",
                "content": assistent_content,
                "user_content": user_content,
                "reasoning": "",
                "thinking": assistent_thinking,
                "timestamp": ts,
            }
    return {"gefunden": False, "session_id": session_id, "harness": "Claude"}


def gebundene_sitzungen(
    thema: str | None = None,
    *,
    harness: str | None = None,
    zuordnung: dict[str, str] | None = None,
    paarliste: list[paare.Paar] | None = None,
) -> list[tuple[str, str, str]]:
    """Liefert alle eindeutig gebundenen `(thema, harness, sitzung_id)`-Einträge (optional gefiltert)."""
    norm = _normalisiere_thema(thema) if thema else ""
    ziel_harness = (
        _HARNESS_KANONISCH.get(harness.strip().lower())
        if isinstance(harness, str) and harness.strip()
        else None
    )
    treffer: list[tuple[str, str, str]] = []

    zmap = zuordnung if zuordnung is not None else chat_zuordnung.zuordnung_lesen()
    for schluessel, zthema in zmap.items():
        t_norm = _normalisiere_thema(zthema)
        if not t_norm or ":" not in schluessel:
            continue
        if norm and t_norm != norm:
            continue
        w, _, sid = schluessel.partition(":")
        w_kan = _HARNESS_KANONISCH.get(w.strip().lower(), w.strip().lower())
        if w_kan == "codex":
            continue   # für Codex gilt allein paare.json (Doku chat_zuordnung.py:6)
        if ziel_harness and w_kan != ziel_harness:
            continue
        eintrag = (t_norm, w_kan, sid)
        if eintrag not in treffer:
            treffer.append(eintrag)

    for p in (paarliste if paarliste is not None else paare.lesen()):
        t_norm = _normalisiere_thema(p.thema)
        if norm and t_norm != norm:
            continue
        if p.codex_thread and p.codex_thread != _NULL_THREAD:
            if ziel_harness and ziel_harness != "codex":
                continue
            eintrag = (t_norm, "codex", p.codex_thread)
            if eintrag not in treffer:
                treffer.append(eintrag)

    return treffer


def gebundene_sitzung(
    thema: str,
    *,
    harness: str | None = None,
    zuordnung: dict[str, str] | None = None,
    paarliste: list[paare.Paar] | None = None,
) -> tuple[str, str] | None:
    """Löst `(harness, sitzung_id)` eindeutig über `zuordnung.json` und `paare.json` auf.

    Liefert `None` bei fehlender oder mehrdeutiger Zuordnung (keine unscharfe Top-20-Suche).
    """
    norm = _normalisiere_thema(thema)
    if not norm:
        return None
    treffer = [
        (h_kan, sid)
        for _t, h_kan, sid in gebundene_sitzungen(
            norm, harness=harness, zuordnung=zuordnung, paarliste=paarliste
        )
    ]
    return treffer[0] if len(treffer) == 1 else None


def sitzung_letzter_stand(
    harness: str,
    sitzung_id: str,
    *,
    thema: str | None = None,
    db_pfad: Path | None = None,
    ordner: Path | None = None,
) -> dict[str, Any]:
    """Einheitlicher sitzungsgebundener Stand für alle 4 Harnesses inkl. zentraler Sensibilitätssperre."""
    h_kan = _HARNESS_KANONISCH.get((harness or "").strip().lower(), (harness or "").strip().lower())
    h_anzeige = _HARNESS_ANZEIGE.get(h_kan, harness or "unbekannt")
    ziel_thema = _normalisiere_thema(thema) if thema else _thema_fuer_sitzung(h_kan, sitzung_id)
    if ziel_thema and ist_sensibles_thema(ziel_thema):
        return _sensibler_stand(ziel_thema, harness=h_anzeige, session_id=sitzung_id)

    if h_kan == "hermes":
        stand = extrahiere_hermes_stand(sitzung_id, db_pfad=db_pfad)
    elif h_kan == "agy":
        stand = extrahiere_antigravity_stand(sitzung_id, ordner=ordner)
    elif h_kan == "codex":
        stand = extrahiere_codex_stand(sitzung_id, ordner=ordner)
    elif h_kan == "claude":
        stand = extrahiere_claude_stand(sitzung_id, ordner=ordner)
    else:
        stand = {"gefunden": False, "session_id": sitzung_id, "harness": h_anzeige}

    inhalt = stand.get("content") or ""
    stand["thema"] = ziel_thema or ""
    stand["sensibel"] = False
    stand["harness"] = stand.get("harness") or h_anzeige
    stand["quelle"] = stand["harness"]
    stand["hat_rueckfrage"] = _hat_offene_rueckfrage(inhalt) if stand.get("gefunden") else False
    stand["kurzfassung"] = _kurzfassung(inhalt) if stand.get("gefunden") else ""
    return stand


def chat_letzte_gedanken_und_stand(thema: str) -> dict[str, Any]:
    """Ermittelt den letzten Stand und die Gedankengänge über eindeutige Sitzungsbindung (mit Sensibilitätssperre)."""
    slug = _normalisiere_thema(thema)
    if ist_sensibles_thema(slug):
        return _sensibler_stand(slug)

    bindungen = gebundene_sitzungen(slug)
    if len(bindungen) != 1:
        return {"gefunden": False, "thema": thema, "mehrdeutig": len(bindungen) > 1}

    _th, h_kan, sid = bindungen[0]
    stand = sitzung_letzter_stand(h_kan, sid, thema=slug)
    if not stand.get("gefunden"):
        return {"gefunden": False, "thema": thema}
    stand["thema"] = thema
    stand.setdefault("titel", slug)
    return stand


def formatiere_vorlese_gedanken(stand: dict[str, Any]) -> str:
    """Wandelt einen Stand in einen Markdown-freien Vorlesetext für Klaus TTS um."""
    if stand.get("sensibel"):
        return str(stand.get("status_text") or _sensible_status_meldung(stand.get("thema", "dieses Thema")))
    if not stand.get("gefunden"):
        thema = stand.get("thema", "dieses Projekt")
        return f"Zu {thema} liegen aktuell keine detaillierten Gedankengänge im Chat vor."

    harness = stand.get("harness") or stand.get("quelle") or "dem Agenten"
    thema = stand.get("thema", "dem Projekt")
    
    gedanke = stand.get("reasoning") or stand.get("thinking") or ""
    inhalt = stand.get("content") or ""

    text_basis = gedanke if gedanke else inhalt
    # Markdown bereinigen
    sauber = re.sub(r"[*#_`>]", "", text_basis)
    sauber = re.sub(r"\s+", " ", sauber).strip()

    # Auf maximal 2 prägnante Sätze begrenzen
    saetze = [s.strip() for s in sauber.split(".") if s.strip()]
    kurzfassung = ". ".join(saetze[:2]) + ("." if saetze else "")
    if len(kurzfassung) > 180:
        kurzfassung = kurzfassung[:177] + "..."

    return f"In {harness} bei {thema} lautet die Kernüberlegung: {kurzfassung}"


def vorlese_text_gedanken(thema: str) -> str:
    """Kombinierter Vorlesetext für ein Thema."""
    stand = chat_letzte_gedanken_und_stand(thema)
    return formatiere_vorlese_gedanken(stand)


def agent_ausfuehrungs_status(
    harness: str,
    session_id: str,
    *,
    basis_ordner: Path | None = None,
    db_pfad: Path | None = None,
    thema: str | None = None,
) -> dict[str, Any]:
    """Ermittelt den echten Live-Ausführungsstatus eines Agenten (Antigravity, Hermes, Codex, Claude).

    Unterscheidet zwischen 'rechnet' (aktiv arbeitend), 'bereit' (wartet auf Eingabe) und 'inaktiv'.
    Bei sensiblen Themen wird niemals `transcript.jsonl` oder Nachrichteninhalt aus SQLite gelesen.
    """
    h_norm = harness.strip().lower()
    h_kan = _HARNESS_KANONISCH.get(h_norm, h_norm)
    ziel_thema = _normalisiere_thema(thema) if thema else _thema_fuer_sitzung(h_kan, session_id)
    sensibel = _ist_sensibler_kontext(ziel_thema) or _ist_sensibler_kontext(thema)
    if not sensibel and h_kan == "agy" and thema is None:
        db_f = db_pfad or chat_discovery.antigravity_db_pfad()
        if db_f.exists():
            try:
                con_t = sqlite3.connect(f"file:{db_f}?mode=ro", uri=True)
                try:
                    cur_t = con_t.cursor()
                    cur_t.execute("SELECT title FROM conversation_summaries WHERE conversation_id = ?", (session_id,))
                    trow = cur_t.fetchone()
                    if trow and trow[0] and _ist_sensibler_kontext(str(trow[0])):
                        sensibel = True
                finally:
                    con_t.close()
            except Exception:
                pass
        if not sensibel:
            try:
                for c in chat_discovery.antigravity_chats_finden(db_pfad):
                    if c.sitzung_id == session_id and (_ist_sensibler_kontext(c.thema) or _ist_sensibler_kontext(c.titel)):
                        sensibel = True
                        break
            except Exception:
                pass
    jetzt = datetime.now(timezone.utc).timestamp()

    # 1. Antigravity
    if h_norm in ("antigravity", "agy", "gemini"):
        basis = basis_ordner or (Path.home() / ".gemini" / "antigravity" / "brain" / session_id)
        log_datei = basis / ".system_generated" / "logs" / "transcript.jsonl"
        if sensibel or not log_datei.exists():
            # Prüfen ob session_id evtl. in conversation_summaries.db auffindbar (ohne Transkriptinhalt)
            db_f = db_pfad or chat_discovery.antigravity_db_pfad()
            if db_f.exists():
                try:
                    con = sqlite3.connect(f"file:{db_f}?mode=ro", uri=True)
                    try:
                        cur = con.cursor()
                        cur.execute(
                            "SELECT status, not_fully_idle, last_modified_time FROM conversation_summaries WHERE conversation_id = ?",
                            (session_id,),
                        )
                        row = cur.fetchone()
                        if row:
                            st_val, idle_val, lmt = row
                            alter = 9999.0
                            if lmt:
                                try:
                                    lmt_clean = str(lmt).replace(" ", "T")
                                    if "+" in lmt_clean:
                                        lmt_clean = lmt_clean.split("+")[0] + "+00:00"
                                    lmt_dt = datetime.fromisoformat(lmt_clean)
                                    alter = (datetime.now(timezone.utc) - lmt_dt).total_seconds()
                                except Exception:
                                    pass
                            if alter <= 300:
                                if st_val == "CASCADE_RUN_STATUS_RUNNING" or int(idle_val or 0) == 1:
                                    return {
                                        "harness": "Antigravity",
                                        "session_id": session_id,
                                        "aktiv": True,
                                        "status": "rechnet",
                                        "detail": "Modell rechnet oder führt Aktionen aus",
                                        "zeit": str(lmt)[:19],
                                    }
                                return {
                                    "harness": "Antigravity",
                                    "session_id": session_id,
                                    "aktiv": False,
                                    "status": "bereit",
                                    "detail": "Bereit für Eingabe",
                                    "zeit": str(lmt)[:19],
                                }
                            return {
                                "harness": "Antigravity",
                                "session_id": session_id,
                                "aktiv": False,
                                "status": "inaktiv",
                                "detail": f"Keine Aktivität seit {int(alter // 60)} Minuten",
                                "zeit": str(lmt)[:19],
                            }
                    finally:
                        con.close()
                except Exception:
                    pass
            if sensibel and log_datei.exists():
                mtime = log_datei.stat().st_mtime
                alter = jetzt - mtime
                zeit_str = datetime.fromtimestamp(mtime, tz=timezone.utc).isoformat()[:19]
                if alter <= 300:
                    return {
                        "harness": "Antigravity",
                        "session_id": session_id,
                        "aktiv": True,
                        "status": "rechnet",
                        "detail": "Sensible Sitzung aktiv (Transkript geschützt)",
                        "zeit": zeit_str,
                    }
                return {
                    "harness": "Antigravity",
                    "session_id": session_id,
                    "aktiv": False,
                    "status": "inaktiv",
                    "detail": f"Keine Aktivität seit {int(alter // 60)} Minuten",
                    "zeit": zeit_str,
                }
            return {
                "harness": "Antigravity",
                "session_id": session_id,
                "aktiv": False,
                "status": "inaktiv",
                "detail": "Transkript nicht gefunden",
                "zeit": "",
            }

        mtime = log_datei.stat().st_mtime
        alter = jetzt - mtime
        zeit_str = datetime.fromtimestamp(mtime, tz=timezone.utc).isoformat()[:19]

        if alter > 300:
            return {
                "harness": "Antigravity",
                "session_id": session_id,
                "aktiv": False,
                "status": "inaktiv",
                "detail": f"Keine Aktivität seit {int(alter // 60)} Minuten",
                "zeit": zeit_str,
            }

        # Transkript rückwärts lesen für den letzten Schritt
        try:
            for raw in _zeilen_rueckwaerts(log_datei):
                raw = raw.strip()
                if not raw:
                    continue
                try:
                    obj = json.loads(raw)
                    styp = obj.get("type")
                    if styp == "USER_INPUT":
                        return {
                            "harness": "Antigravity",
                            "session_id": session_id,
                            "aktiv": True,
                            "status": "rechnet",
                            "detail": "Verarbeitet Nutzereingabe",
                            "zeit": zeit_str,
                        }
                    if styp == "GENERIC":
                        return {
                            "harness": "Antigravity",
                            "session_id": session_id,
                            "aktiv": True,
                            "status": "rechnet",
                            "detail": "Verarbeitet Tool-Rückgabe",
                            "zeit": zeit_str,
                        }
                    if styp == "PLANNER_RESPONSE":
                        tc = obj.get("tool_calls")
                        if tc and isinstance(tc, list) and len(tc) > 0:
                            tname = tc[0].get("name", "Tool") if isinstance(tc[0], dict) else "Tool"
                            return {
                                "harness": "Antigravity",
                                "session_id": session_id,
                                "aktiv": True,
                                "status": "rechnet",
                                "detail": f"Führt {tname} aus",
                                "zeit": zeit_str,
                            }
                        return {
                            "harness": "Antigravity",
                            "session_id": session_id,
                            "aktiv": False,
                            "status": "bereit",
                            "detail": "Antwort abgeschlossen, bereit für Eingabe",
                            "zeit": zeit_str,
                        }
                except Exception:
                    continue
        except Exception:
            pass

        return {
            "harness": "Antigravity",
            "session_id": session_id,
            "aktiv": False,
            "status": "bereit",
            "detail": "Bereit für Eingabe",
            "zeit": zeit_str,
        }

    # 2. Hermes
    if h_norm in ("hermes", "openrouter", "deepseek"):
        pfad = db_pfad or chat_discovery.hermes_db_pfad()
        if not pfad.exists():
            return {
                "harness": "Hermes",
                "session_id": session_id,
                "aktiv": False,
                "status": "inaktiv",
                "detail": "Datenbank nicht gefunden",
                "zeit": "",
            }

        try:
            con = sqlite3.connect(f"file:{pfad}?mode=ro", uri=True)
            try:
                cur = con.cursor()
                cur.execute("SELECT last_activity_at FROM sessions WHERE id = ?", (session_id,))
                row = cur.fetchone()
                lmt = row[0] if row else None
                alter = 9999.0
                zeit_str = ""
                if lmt:
                    try:
                        ts_fl = float(lmt)
                        alter = jetzt - ts_fl
                        zeit_str = datetime.fromtimestamp(ts_fl, tz=timezone.utc).isoformat()[:19]
                    except Exception:
                        pass

                if alter > 300:
                    return {
                        "harness": "Hermes",
                        "session_id": session_id,
                        "aktiv": False,
                        "status": "inaktiv",
                        "detail": f"Keine Aktivität seit {int(alter // 60)} Minuten",
                        "zeit": zeit_str,
                    }

                cur.execute(
                    "SELECT role FROM messages WHERE session_id = ? ORDER BY id DESC LIMIT 1",
                    (session_id,),
                )
                msg_row = cur.fetchone()
                if msg_row:
                    role = msg_row[0]
                    if role in ("user", "tool"):
                        return {
                            "harness": "Hermes",
                            "session_id": session_id,
                            "aktiv": True,
                            "status": "rechnet",
                            "detail": "Rechnet / führt Befehle aus",
                            "zeit": zeit_str,
                        }
                    return {
                        "harness": "Hermes",
                        "session_id": session_id,
                        "aktiv": False,
                        "status": "bereit",
                        "detail": "Bereit für Eingabe",
                        "zeit": zeit_str,
                    }
            finally:
                con.close()
        except Exception:
            pass

        return {
            "harness": "Hermes",
            "session_id": session_id,
            "aktiv": False,
            "status": "inaktiv",
            "detail": "Fehler beim Lesen",
            "zeit": "",
        }

    # 3. Claude Code
    if h_norm in ("claude", "claude code", "claudecode"):
        ordner = basis_ordner or (signale.daten_ordner() / "status")
        datei = ordner / f"claude-{session_id}.json"
        if not datei.exists():
            datei = ordner / f"{session_id}.json"
        if datei.exists():
            mtime = datei.stat().st_mtime
            alter = jetzt - mtime
            zeit_str = datetime.fromtimestamp(mtime, tz=timezone.utc).isoformat()[:19]
            if alter <= 300:
                try:
                    roh = json.loads(datei.read_text(encoding="utf-8"))
                    if isinstance(roh, dict) and roh.get("zustand") == "ruht":
                        return {
                            "harness": "Claude",
                            "session_id": session_id,
                            "aktiv": False,
                            "status": "bereit",
                            "detail": "Bereit für Eingabe",
                            "zeit": zeit_str,
                        }
                except (OSError, ValueError):
                    pass
                return {
                    "harness": "Claude",
                    "session_id": session_id,
                    "aktiv": True,
                    "status": "rechnet",
                    "detail": "Session aktiv modifiziert",
                    "zeit": zeit_str,
                }
            return {
                "harness": "Claude",
                "session_id": session_id,
                "aktiv": False,
                "status": "inaktiv",
                "detail": f"Inaktiv seit {int(alter // 60)} Minuten",
                "zeit": zeit_str,
            }
        return {
            "harness": "Claude",
            "session_id": session_id,
            "aktiv": False,
            "status": "inaktiv",
            "detail": "Kein Status",
            "zeit": "",
        }

    # 4. Codex
    if h_norm in ("codex", "chatgpt", "openai"):
        ordner = basis_ordner or signale.codex_ordner()
        if not sensibel:
            beobachtet = _codex_rollout_status(session_id, ordner, jetzt)
            if beobachtet is not None:
                return beobachtet
        datei = ordner / f"{session_id}.json"
        if datei.exists():
            mtime = datei.stat().st_mtime
            alter = jetzt - mtime
            zeit_str = datetime.fromtimestamp(mtime, tz=timezone.utc).isoformat()[:19]
            if alter <= 300:
                return {
                    "harness": "Codex",
                    "session_id": session_id,
                    "aktiv": True,
                    "status": "rechnet",
                    "detail": "Codex-Session aktiv",
                    "zeit": zeit_str,
                }
            return {
                "harness": "Codex",
                "session_id": session_id,
                "aktiv": False,
                "status": "inaktiv",
                "detail": f"Inaktiv seit {int(alter // 60)} Minuten",
                "zeit": zeit_str,
            }
        return {
            "harness": "Codex",
            "session_id": session_id,
            "aktiv": False,
            "status": "inaktiv",
            "detail": "Keine Session-Datei",
            "zeit": "",
        }

    return {
        "harness": harness,
        "session_id": session_id,
        "aktiv": False,
        "status": "inaktiv",
        "detail": "Unbekannter Harness",
        "zeit": "",
    }


def _zugeordnetes_thema(
    chat: chat_discovery.ChatVorschlag,
    zuordnung: dict[str, str],
    paarliste: list[paare.Paar],
) -> str:
    """Thema einer Sitzung aus Zuordnung/Paaren; sonst `""` (nie eine Sitzungskennung oder ein Titel-Slug).

    `ChatVorschlag.thema` ist bei Claude-Sitzungen nur der bereinigte Statusdateiname (also die UUID) und bei den
    übrigen Harnessen ein Slug des Titels: beides ist kein Thema. Als Thema gilt nur, was `zuordnung.json`
    (Claude/Hermes/Antigravity) bzw. `paare.json` (Codex) bestätigt, ersatzweise ein vorhandenes registriertes Thema.
    """
    try:
        zugeordnet = _thema_fuer_sitzung(chat.quelle, chat.sitzung_id, zuordnung=zuordnung, paarliste=paarliste)
    except Exception:
        zugeordnet = None
    if zugeordnet:
        return zugeordnet
    roh = _normalisiere_thema(chat.thema)
    if roh and any(_normalisiere_thema(p.thema) == roh for p in paarliste):
        return roh
    return ""


def _elternchat(datei: Path) -> str:
    """Nur die Metadatenzeile eines von Codex gestarteten Helfers auswerten."""
    try:
        with datei.open("rb") as quelle:
            zeile = quelle.readline(524289)
        if len(zeile) > 524288:
            return ""
        eintrag = json.loads(zeile)
        if not isinstance(eintrag, dict) or eintrag.get("type") != "session_meta":
            return ""
        kennung = eintrag["payload"]["source"]["subagent"]["thread_spawn"]["parent_thread_id"]
        muster = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
        return kennung if isinstance(kennung, str) and re.fullmatch(muster, kennung) else ""
    except (OSError, ValueError, TypeError, KeyError, RecursionError):
        return ""


def _helfer_thema(sitzung: str, ordner: Path | None, paare_liste: list, zuordnung: dict) -> str:
    kind = _codex_thread_aufloesen(sitzung)
    if not sitzung.startswith("rollout-") or not re.fullmatch(r"[a-f0-9-]{36}", kind):
        return ""
    dateien = ack.rollout_dateien(kind, ordner)
    if len(dateien) != 1 or dateien[0].stem != sitzung:
        return ""
    eltern = _elternchat(dateien[0])
    if not eltern or eltern == kind:
        return ""
    themen = {p.thema for p in paare_liste if p.codex_thread == eltern}
    if ziel := zuordnung.get("codex:" + eltern):
        themen.add(ziel)
    return next(iter(themen)) if len(themen) == 1 else ""


def wer_rechnet_gerade(
    db_datei: Path | None = None,
    codex_ordner: Path | None = None,
    status_ordner: Path | None = None,
    hermes_db: Path | None = None,
) -> list[dict[str, Any]]:
    """Liefert eine Liste aller Agenten/Chats, die aktuell tatsächlich rechnen oder Aktionen ausführen."""
    rechnende: list[dict[str, Any]] = []
    gesehen: set[str] = set()

    # Alle aktiven Chats untersuchen
    chats = aktive_chats_aller_harnesse(limit=25)
    try:
        zmap = chat_zuordnung.zuordnung_lesen()
    except Exception:
        zmap = {}
    try:
        paarliste = paare.lesen()
    except Exception:
        paarliste = []
    for c in chats:
        thema = _zugeordnetes_thema(c, zmap, paarliste)
        direkt = _thema_fuer_sitzung(c.quelle, c.sitzung_id, zuordnung=zmap, paarliste=paarliste)
        st = agent_ausfuehrungs_status(
            c.quelle,
            c.sitzung_id,
            db_pfad=hermes_db if c.quelle == "Hermes" else db_datei,
            basis_ordner=status_ordner if c.quelle == "Claude" else codex_ordner,
            thema=thema or c.thema or c.titel,
        )
        if st.get("aktiv") or st.get("status") == "rechnet":
            key = f"{c.quelle}:{c.sitzung_id}"
            if key not in gesehen:
                gesehen.add(key)
                helfer = ""
                if c.quelle == "Codex" and not direkt:
                    helfer = _helfer_thema(c.sitzung_id, codex_ordner, paarliste, zmap)
                    if helfer:
                        thema = direkt = helfer
                rechnende.append({
                    **({"worker": True} if helfer else {}),
                    "thema": thema,
                    "bestaetigt": bool(thema and thema == direkt),
                    "titel": c.titel,
                    "harness": c.quelle,
                    "session_id": c.sitzung_id,
                    "status": st.get("status", "rechnet"),
                    "detail": st.get("detail", ""),
                    "zeit": st.get("zeit", c.zeit),
                })

    return rechnende


def _text_saeubern(text: str) -> str:
    """Entfernt Tags, Markdown-Formatierungen und Whitespace für saubere TTS-Sätze."""
    if not text:
        return ""
    # XML/HTML-Tags entfernen
    s = re.sub(r"<[^>]+>", " ", text)
    # Markdown-Symbole
    s = re.sub(r"[*#_`~\[\]]", " ", s)
    # Mehrfach-Leerzeichen & Umbrüche normalisieren
    s = re.sub(r"\s+", " ", s).strip()
    return s


def chat_inhalt_zusammenfassung(thema: str) -> str:
    """Erzeugt eine präzise, mundgerechte 1-2-Satz-Zusammenfassung über eindeutige Sitzungsbindung (mit Sensibilitätssperre)."""
    slug = _normalisiere_thema(thema)

    # 0. Sensibilitätssperre VOR jedem Datei- oder Datenbankzugriff
    if ist_sensibles_thema(slug):
        return _sensible_status_meldung(slug)

    # 1. Strikte Sitzungsbindung über zuordnung.json / paare.json (keine Top-20-Suche)
    bindungen = gebundene_sitzungen(slug) if slug else []
    if len(bindungen) > 1:
        harnesses = ", ".join(h for _t, h, _s in bindungen)
        return f"Für {slug} sind mehrere Chats gebunden ({harnesses}). Welchen Harness meinst du?"
    if not bindungen:
        ziel = ziele.goal_lesen(slug) if slug else None
        if ziel:
            return (
                f"Zu {slug} ist keine eindeutige Chat-Sitzung gebunden. Das hinterlegte Ziel lautet: {ziel.titel}. "
                f"Nächster geplanter Schritt: {ziel.naechster_schritt or 'Keiner angegeben'}."
            )
        return f"Zu {slug or 'diesem Thema'} ist keine eindeutige Chat-Sitzung gebunden."

    _th, h_kan, sid = bindungen[0]
    harness = _HARNESS_ANZEIGE.get(h_kan, h_kan.capitalize())
    ziel_chat = chat_discovery.ChatVorschlag(
        thema=slug,
        titel=slug,
        quelle=harness,
        sitzung_id=sid,
        zeit="",
    )

    # Sensibilitätssperre auch für das aufgelöste Zielthema vor jedem Inhaltszugriff
    ziel_thema = _normalisiere_thema(ziel_chat.thema) or slug
    if ist_sensibles_thema(ziel_thema):
        return _sensible_status_meldung(ziel_thema)

    harness = ziel_chat.quelle
    user_wunsch = ""
    assistent_aktion = ""

    # 2. Antigravity auswerten
    if harness == "Antigravity":
        basis = Path.home() / ".gemini" / "antigravity" / "brain" / ziel_chat.sitzung_id
        log_datei = basis / ".system_generated" / "logs" / "transcript.jsonl"
        if log_datei.exists():
            try:
                for raw in _zeilen_rueckwaerts(log_datei):
                    raw = raw.strip()
                    if not raw:
                        continue
                    try:
                        obj = json.loads(raw)
                        if not assistent_aktion and obj.get("type") == "PLANNER_RESPONSE":
                            c = _text_saeubern(obj.get("content", ""))
                            t = _text_saeubern(obj.get("thinking", ""))
                            tc = obj.get("tool_calls")
                            if c:
                                assistent_aktion = c
                            elif tc and isinstance(tc, list) and len(tc) > 0:
                                tn = tc[0].get("name", "Befehle") if isinstance(tc[0], dict) else "Befehle"
                                assistent_aktion = f"führt aktuell {tn} aus"
                            elif t:
                                assistent_aktion = t

                        if not user_wunsch and obj.get("type") == "USER_INPUT":
                            u = _text_saeubern(obj.get("content", ""))
                            if u:
                                user_wunsch = u

                        if user_wunsch and assistent_aktion:
                            break
                    except Exception:
                        continue
            except Exception:
                pass

    # 3. Hermes auswerten
    elif harness == "Hermes":
        pfad = chat_discovery.hermes_db_pfad()
        if pfad.exists():
            try:
                con = sqlite3.connect(f"file:{pfad}?mode=ro", uri=True)
                try:
                    cur = con.cursor()
                    cur.execute(
                        "SELECT role, content FROM messages WHERE session_id = ? ORDER BY id DESC LIMIT 10",
                        (ziel_chat.sitzung_id,),
                    )
                    for role, cont in cur.fetchall():
                        if not assistent_aktion and role == "assistant":
                            assistent_aktion = _text_saeubern(cont or "")
                        if not user_wunsch and role == "user":
                            user_wunsch = _text_saeubern(cont or "")
                        if user_wunsch and assistent_aktion:
                            break
                finally:
                    con.close()
            except Exception:
                pass

    # 4. Codex / Claude über einheitlichen sitzungsgebundenen Stand auswerten
    elif harness in ("Codex", "Claude"):
        stand = sitzung_letzter_stand(harness, ziel_chat.sitzung_id, thema=ziel_thema)
        assistent_aktion = _text_saeubern(stand.get("content", ""))
        user_wunsch = _text_saeubern(stand.get("user_content", ""))

    # Text mundgerecht einkürzen auf 1-2 Sätze
    def _erster_satz(txt: str, max_zeichen: int = 120) -> str:
        if not txt:
            return ""
        saetze = [s.strip() for s in re.split(r"[.!?]\s+", txt) if s.strip()]
        erster = saetze[0] if saetze else txt
        if len(erster) > max_zeichen:
            erster = erster[:max_zeichen - 3].rstrip() + "..."
        return erster

    uw_kurz = _erster_satz(user_wunsch, 110)
    aa_kurz = _erster_satz(assistent_aktion, 120)

    if uw_kurz and aa_kurz:
        return f"In {slug} bat Robin zuletzt um: {uw_kurz}. {harness} meldet dazu: {aa_kurz}."
    if uw_kurz:
        return f"In {slug} bat Robin zuletzt um: {uw_kurz}. {harness} bearbeitet diesen Auftrag aktuell."
    if aa_kurz:
        return f"In {slug} meldete {harness} zuletzt: {aa_kurz}."

    ziel = ziele.goal_lesen(slug)
    if ziel and ziel.titel:
        return f"Im Chat {ziel_chat.titel} für {slug} arbeitet {harness} an {ziel.titel}."

    return f"In {slug} ist der Chat {ziel_chat.titel} mit {harness} aktiv, allerdings liegen noch keine auswertbaren Textinhalte vor."

