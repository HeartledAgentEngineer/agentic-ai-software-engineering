"""Lokale Auskunft über belegte Orbitflüge, ohne freie Chat- oder Befehlstexte."""
from __future__ import annotations

import re
from datetime import datetime

from . import chat_inspektor, leitwarte_aktivitaet, leitwarte_bindung

MAX_ALTER_S = 60
_PROGRAMME = {"codex": "Codex", "claude": "Claude Code", "claude code": "Claude Code",
              "agy": "Antigravity", "antigravity": "Antigravity", "hermes": "Hermes"}
_AKTION = {**leitwarte_aktivitaet.TEXTE, "lesen": "liest Dateien", "review": "prüft",
           "arbeitet": "arbeitet", "werkzeug": "nutzt ein Werkzeug", "pausiert": "pausiert",
           "beendet": "beendet", "befehl": "arbeitet im Terminal"}
_PROJEKT = r"[a-z0-9][a-z0-9_-]{0,63}"


def statusfrage(text: str) -> str | int | None:
    text = " ".join(text.casefold().split()).rstrip(".!?").strip()
    if text in ("welche chats arbeiten gerade", "welche arbeiten laufen", "wer arbeitet gerade"):
        return "aktiv"
    if text in ("welche chats warten auf mich", "was wartet auf mich", "wer wartet auf mich"):
        return "wartet"
    treffer = re.fullmatch(
        r"(?:status(?: von)?|wie läuft|was macht|wie ist der stand (?:bei|von)) (?:issue |aufgabe )?#?([1-9][0-9]{0,9})", text
    )
    if treffer:
        return int(treffer[1])
    thema = re.fullmatch(rf"wie ist der stand bei ({_PROJEKT})", text)
    return "projekt:" + thema[1] if thema else None


def _zeit(wert) -> str:
    try:
        dt = datetime.fromisoformat(wert)
        if dt.tzinfo is not None:
            return dt.astimezone().strftime("%d.%m. %H:%M:%S")
    except (TypeError, ValueError, OSError, OverflowError):
        pass
    return "Zeit unbekannt"


def _signal(platz: dict) -> str:
    name = _PROGRAMME.get(str(platz.get("harness")).casefold(), "Agent unbekannt")
    art = platz.get("art")
    zeit = _zeit(platz.get("zeit"))
    if art == "wartet":
        seit = _zeit(platz.get("wartet_seit"))
        if seit == "Zeit unbekannt":
            return f"{name} · Wartesignal ({zeit}). Ob eine Eingabe nötig ist, ist unklar."
        return f"{name} wartet seit {seit} auf Eingabe (Signal {zeit}). Bitte die Rückfrage im Chat prüfen."
    aktion = _AKTION.get(art, "Tätigkeit unbekannt")
    return f"{name} · {aktion} ({zeit})."


def _phase(board: dict, platz: dict) -> str:
    nummer = platz.get("pr")
    if not nummer:
        return "Wartet" if platz.get("art") == "wartet" else "Bearbeitung"
    pr = next((p for p in board.get("prs", []) if p.get("nummer") == nummer), {})
    ci = {"gruen": "Prüfungen bestanden", "rot": "Prüfung fehlgeschlagen, Nacharbeit nötig",
          "laeuft": "Prüfungen laufen"}.get(pr.get("ci"), "Prüfstand unbekannt")
    return f"PR #{nummer} · {ci}"


def antwort(board: dict, ziel: str | int) -> str:
    alter = board.get("stand_alter_s") or 0
    if alter > MAX_ALTER_S:
        grund = {"laeuft": "Die Aktualisierung läuft noch.",
                 "fehlgeschlagen": "Die Aktualisierung ist fehlgeschlagen."}.get(
                     board.get("aktualisierung"), "Kein neuer Stand verfügbar.")
        return (f"Der Projektstand ist veraltet. Beim Abruf war er {round(alter)} Sekunden alt. "
                f"{grund} Die aktuelle Chataktivität kann ich noch nicht bestätigen.")
    fehler = {str(f).partition(":")[0] for f in board.get("fehler", [])}
    if fehler & {"aktivitaet", "worktrees"}:
        return "Aktivität oder Arbeitskopien sind nicht erreichbar. Eine Zuordnung ist gerade nicht möglich."
    plaetze = board.get("belegungen")
    if plaetze is None:
        plaetze = leitwarte_bindung.belegungen(board)
    zeilen = []
    unklar = 0
    for thema, platz in sorted(plaetze.items()):
        if not re.fullmatch(_PROJEKT, thema) or chat_inspektor.ist_sensibles_thema(thema):
            continue
        nr = platz.get("issue")
        if ziel not in ("aktiv", "wartet", "projekt:" + thema, nr):
            continue
        titel = thema + (f" #{nr}" if nr else " · Issue unklar")
        status = platz.get("status")
        if status != "aktiv":
            if ziel == "wartet":
                unklar += 1
                continue
            grund = {"mehrdeutig": "Zuordnung mehrdeutig", "veraltet": "Signal veraltet"}.get(
                status, "kein eindeutiges Chatsignal")
            zeilen.append(f"{titel} · {grund}. Bitte Zuordnung prüfen.")
            continue
        rollen = [(platz, "")] + [(w, "Ausführer ") for w in platz.get("worker", [])]
        signale = [rolle + _signal(a) for a, rolle in rollen if ziel != "wartet" or a.get("art") == "wartet"]
        if signale:
            phase = "Prüfstand unbekannt" if "prs" in fehler else _phase(board, platz)
            zeile = f"{titel} · {phase} · " + " ".join(signale)
            if isinstance(ziel, int) and not platz.get("pr") and all(a.get("art") != "wartet" for a, _ in rollen):
                zeile += " Kein Wartegrund oder nächster Schritt belegt."
            zeilen.append(zeile)
    if isinstance(ziel, int) and not zeilen and "issues" not in fehler:
        stand = board.get("issue_stand") or leitwarte_bindung.issue_stand(board)
        karte = stand["karten"].get(str(ziel))
        if karte:
            thema = karte["projekt"]
            if not thema:
                return f"Issue #{ziel} ist offen. Bitte zuerst die Projektzuordnung klären."
            if not chat_inspektor.ist_sensibles_thema(thema):
                grund = karte["grund"] or "Start ist über die Issue-Karte möglich."
                return f"{thema} #{ziel} · offen. Kein bestätigter Flug. {grund}"
    if unklar:
        zeilen.append(f"Bei {unklar} weiteren Zuordnungen ist der Wartezustand unbekannt.")
    if board.get("signal_fehler"):
        zeilen.append("Die lokale Messung ist unvollständig.")
    if fehler & {"issues", "prs"}:
        zeilen.append("GitHub-Daten sind unvollständig. Bitte den Stand erneut prüfen.")
    if zeilen:
        return "\n".join(zeilen)
    if ziel == "wartet":
        return "Bei den zugeordneten Flügen ist keine offene Rückfrage belegt."
    return "Derzeit ist kein passender Flug mit Chat belegt. Der Arbeitsstand ist nicht bestätigt."
