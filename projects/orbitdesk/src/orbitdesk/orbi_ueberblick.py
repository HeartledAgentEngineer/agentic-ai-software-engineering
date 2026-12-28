"""Orbi überblickt OrbitDesk: Projekte, Landereihe, Gelandetes, Hermes-Kosten, eigener Verlauf (#430).

Alles kommt aus dem vorgehaltenen Board, ohne Sprachmodell. Was dort fehlt, sagt die Antwort auch so. Chattexte stehen nie
darin: Die Quelle „Chat“ nennt nur das Projekt, die Oberfläche lädt den Beitrag erst beim Aufklappen über den Weg zum Mitlesen.
"""
from __future__ import annotations

import re
from datetime import datetime
from typing import Any, NamedTuple

from . import chat_inspektor, klartext, leitwarte_technik as lt, orbi_aufgabe
from .orbi_status import _AKTION, _PROGRAMME

HOECHSTENS = 6
_FUELL = r"(?:\s+(?:denn|eigentlich|gerade|grad|jetzt|da|so|alles|aktuell|momentan))*"
_ALLE = re.compile(
    rf"was (?:machen|tun){_FUELL} (?:alle(?: (?:chats|projekte|agenten|shuttles|programme))?|die (?:chats|projekte|agenten|shuttles|programme)){_FUELL}"
    rf"|was läuft{_FUELL}|was geht{_FUELL}(?: ab)?|(?:gib mir |zeig mir )?(?:mal )?(?:einen |nen |den )?(?:gesamt)?überblick")
_PROJEKT = re.compile(
    rf"(?:was (?:macht|passiert|läuft)|woran arbeitet|wie weit ist|wie läuft|status von){_FUELL}(?: (?:bei|in|mit))?"
    rf"(?: (?:der|dem) chat)?(?: (?:von|vom|bei|zu|für))?(?: (?:das|dem|im|der|die|mein))?(?: projekt)? (?P<name>.+?){_FUELL}")
_NR = r"(?:(?:issue|aufgabe|ticket|nummer) (?:nummer )?#?|#)(?P<{}>\d{{1,6}})"
_ISSUE = re.compile(      # #520: eine Aufgabe nach ihrer Nummer
    rf"worum geht(?: es|s| s){_FUELL}(?: (?:bei|in|mit))?(?: (?:dem|der))? (?:{_NR.format('a')}|(?P<b>\d{{1,6}})){_FUELL}"
    rf"|(?:was (?:ist|steht|macht|passiert)|wie (?:weit ist|steht es|läuft)|erkläre?(?: mir)?){_FUELL}(?: (?:bei|mit|in|um))?(?: (?:dem|der|das|die))? {_NR.format('c')}{_FUELL}")
_NOCH = r"(?:\s+(?:denn|gerade|grad|jetzt|da|so|alles|aktuell|noch))*"
_OFFEN = re.compile(
    rf"(?:was (?:ist|steht|kommt)|welche (?:issues?|aufgaben) (?:sind|gibt es|hat|stehen)){_NOCH}(?: (?:bei|beim|in|im|für))?(?: (?:dem |das )?projekt)?"
    rf" (?P<name>.+?){_NOCH}(?: (?:offen|an|dran|als nächstes))?")
_FRAGEWORT = r"(?:wer|was|welche[rs]?|wie|wann|warum|wieso|weshalb|darf|kann|ist|steht|wartet)\b"
_LANDUNG = re.compile(rf"{_FRAGEWORT}.*\b(?:landereihe|landen|landet|landung|pull requests?|prs?)\b.*")
_GELANDET = re.compile(
    r"was (?:ist|wurde|hat sich)\b.*\b(?:gelandet|gemergt|ausgeliefert|fertig(?: geworden| gestellt)?)"
    r"|was ist (?:heute|gestern|in der nacht|zuletzt)(?: alles)? passiert")
_KOSTEN = re.compile(rf"{_FRAGEWORT}.*\b(?:hermes|api)\b.*\b(?:ge)?kost\w*|{_FRAGEWORT}.*\bkost\w*.*\b(?:hermes|api)\b.*|(?:hermes|api)[ -]kosten")
_VERLAUF = re.compile(
    r"was (?:hatte|habe|hab) ich(?: dich| dir)? (?:vorhin|eben|gerade|zuletzt|vorher)(?: noch)? (?:gesagt|gefragt|gewollt|geschrieben)"
    r"|was war (?:meine letzte frage|das letzte)|wor(?:ü|ue)ber haben wir(?: \w+)? (?:gesprochen|geredet)"
    r"|was hast du(?: mir)? (?:vorhin|eben|gerade|zuletzt|vorher) (?:gesagt|geantwortet)")


class Antwort(NamedTuple):
    text: str
    quellen: list[dict[str, Any]]


def _norm(text: str) -> str:
    text = re.sub(r"[^\w\säöüß#-]", " ", (text or "").casefold())
    return re.sub(r"^(?:hey |hallo )?orbi ", "", " ".join(text.split()))


def _schluessel(name: Any) -> str:
    return re.sub(r"[\W_]", "", str(name or "").casefold())


def projekte(board: dict[str, Any]) -> list[str]:
    """Alle Projekte, die das Board kennt, ohne sensible."""
    namen = {str(w.get("projekt") or "") for w in board.get("worktrees") or []}
    namen |= {str(t.get("thema") or "") for t in board.get("themen") or [] if isinstance(t, dict)}
    namen |= {str(p.get("projekt") or "") for p in board.get("prs") or []}
    namen |= set((board.get("issue_stand") or {}).get("projekte") or {}) | set(board.get("belegungen") or {})
    return sorted(n for n in namen if n and not chat_inspektor.ist_sensibles_thema(n))


def lesbare(board: dict[str, Any]) -> list[str]:
    """Projekte, zu denen Orbi Auskunft gibt (#520): alle bekannten, auch ohne Arbeitsordner. Steuern darf Orbi nur `projekte`."""
    namen = {str(p.get("projekt") or "") for p in board.get("gelandet") or []} | set(_verzeichnis())
    namen = {n for n in namen if n and n != "main" and not chat_inspektor.ist_sensibles_thema(n)}
    technik = {str(e.get("projekt") or "") for liste in ("worktrees", "prs", "gelandet") for e in (board.get("technik") or {}).get(liste) or []}
    technik |= set((board.get("issue_stand") or {}).get("projekte") or {})
    return sorted({*projekte(board), *namen, *(lt.bindung.projekt(n) for n in technik if lt.erlaubt(n))})


def _verzeichnis() -> list[str]:
    """Projektnamen aus der Zuordnungsdatei der Git-Hooks. Fehlt sie, kennt Orbi nur, was im Board steht."""
    from .leitwarte_daten import repo_wurzel
    try:
        zeilen = (repo_wurzel() / ".githooks" / "branch-projekte.txt").read_text(encoding="utf-8").splitlines()
    except (OSError, ValueError):
        return []
    return [z.split()[0].split("|")[0] for z in zeilen if re.match(r"[a-z]", z)]


def mit_technik(board: dict[str, Any]) -> dict[str, Any]:
    """Für Auskünfte ohne Modell: der freigegebene technische Stand des Personal AI Agent, als solcher markiert."""
    t = board.get("technik") or {}
    if not t:
        return board
    neu = {f: [*(board.get(f) or []), *(dict(e, technik=True, projekt=lt.bindung.projekt(e.get("projekt"))) for e in t.get(f) or [])] for f in ("worktrees", "prs", "gelandet")}
    return dict(board, **neu, belegungen={**(board.get("belegungen") or {}), **(t.get("belegungen") or {})})


def frage(text: str, board_projekte: list[str]) -> tuple[str, Any] | None:
    """Welche Übersicht gemeint ist, oder None. Nur ganze Fragen, nie Befehle und nie geratene Projektnamen."""
    text = _norm(text)
    if _ALLE.fullmatch(text):
        return "alle", None
    if treffer := _ISSUE.fullmatch(text):
        return "issue", int(treffer["a"] or treffer["b"] or treffer["c"])
    for art, muster in (("projekt", _PROJEKT), ("offen", _OFFEN)):
        if treffer := muster.fullmatch(text):
            name = _schluessel(treffer["name"])
            name = "personalaiagent" if name in ("personalagent", "personalai") else name      # so nennt er ihn im Gespräch
            ziel = [p for p in board_projekte if _schluessel(p) == name]
            if len(ziel) == 1:
                return art, ziel[0]
    if _KOSTEN.fullmatch(text):
        return "kosten", None
    if _GELANDET.fullmatch(text):
        return "gelandet", None
    if _LANDUNG.fullmatch(text):
        zahl = re.search(r"#?\b(\d{1,6})\b", text)
        return "landung", int(zahl[1]) if zahl else None
    return None


def verlaufsfrage(text: str) -> bool:
    return bool(_VERLAUF.fullmatch(_norm(text)))


def verlauf_antwort(eintraege: list[dict[str, Any]]) -> str:
    """Die letzten Fragen an Orbi. Rückfragen nach dem Verlauf selbst zählen nicht mit."""
    alte = [e for e in eintraege if e.get("aeusserung") and not verlaufsfrage(str(e["aeusserung"]))][-3:]
    if not alte:
        return "Seit dem letzten Start von OrbitDesk haben wir noch nicht gesprochen. Ältere Gespräche speichere ich nicht."
    alte = [{"aeusserung": "etwas zu einem sensiblen Projekt"} if chat_inspektor._ist_sensibler_kontext(str(e["aeusserung"])) else e
            for e in alte]      # #475: der Name bleibt ungenannt
    letzte = alte[-1]
    text = f"Zuletzt hast du gesagt: „{letzte['aeusserung']}“. Meine Antwort war: {letzte.get('antwort') or 'keine'}"
    if len(alte) > 1:
        text += "\nDavor: " + " · ".join(f"„{e['aeusserung']}“" for e in reversed(alte[:-1]))
    return text


def _wann(wert: Any) -> str:
    try:
        zeit = datetime.fromisoformat(str(wert).replace("Z", "+00:00"))
        if zeit.tzinfo is None:
            return ""
        zeit = zeit.astimezone()
        return zeit.strftime("%H:%M Uhr" if zeit.date() == datetime.now().astimezone().date() else "%d.%m. %H:%M Uhr")
    except (TypeError, ValueError, OSError, OverflowError):
        return ""


def _laufende(board: dict[str, Any]) -> list[dict[str, Any]]:
    """Begonnene Aufgaben, auch solche, deren Pull Request keinen Arbeitsordner auf diesem PC hat."""
    ergebnis = orbi_aufgabe.laufende(board)
    hier = {w.get("branch") for w in board.get("worktrees") or []}
    issues = {i.get("nummer"): i for i in board.get("issues") or []}
    for p in board.get("prs") or []:
        nummer, projekt = orbi_aufgabe._nummer(p.get("branch")), str(p.get("projekt") or "")
        if p.get("branch") in hier or not projekt or nummer is None or p.get("merge") == "gelandet" or orbi_aufgabe.verborgen(p):
            continue
        ergebnis.append({"projekt": projekt, "nummer": nummer, "issue": {} if orbi_aufgabe.widerspruch(issues.get(nummer) or {}, projekt) else issues.get(nummer) or {}, "pr": p, "ungesichert": None,
                         "ungepusht": None, "signal": {}, "eigene": None, "commits": [], "fern": True, "technik": p.get("technik")})
    return ergebnis


def _programm(name: Any) -> str:
    return _PROGRAMME.get(str(name or "").casefold(), "Ein Programm")


def _taetigkeit(a: dict[str, Any], board: dict[str, Any]) -> str:
    s = a["signal"]
    if s:
        wann = _wann(s.get("zeit"))
        return f"{_programm(s.get('harness'))} {_AKTION.get(s.get('art'), 'arbeitet')}" + (f", letztes Signal {wann}" if wann else "") + "."
    zuletzt = ((board.get("belegungen") or {}).get(a["projekt"]) or {}).get("zuletzt") or {}
    wann = _wann(zuletzt.get("zeit"))
    return "Gerade ist keine Arbeit belegt" + (f", zuletzt {_programm(zuletzt.get('harness'))} um {wann}" if wann else "") + "."


def _aufgabe(a: dict[str, Any]) -> str:
    titel = orbi_aufgabe._thema(str(a["issue"].get("titel") or ""))
    return (f"#{a['nummer']} " if a["nummer"] else "") + (titel or ("" if a["nummer"] else "Arbeit ohne Issue"))


def _naechster(a: dict[str, Any], board: dict[str, Any], laufend: set[int | None]) -> str:
    landung = (a["pr"] or {}).get("landung") or {}
    if landung.get("schritt"):
        return landung["schritt"]
    offen = [p["text"] for p in (a["issue"].get("kurz") or {}).get("plan") or [] if not p.get("fertig")]
    if offen:
        return offen[0] if len(offen[0]) <= 100 else offen[0][:100].rsplit(" ", 1)[0] + " …"
    danach = orbi_aufgabe.danach(board, a["projekt"], laufend)
    return f"#{danach[0].get('nummer')} {orbi_aufgabe._thema(str(danach[0].get('titel') or ''))}" if danach else ""


def _hakt(a: dict[str, Any]) -> str:
    landung = (a["pr"] or {}).get("landung") or {}
    if a["signal"].get("art") == "wartet":
        return orbi_aufgabe._warten(a)
    return ", ".join(landung.get("stand") or []) if landung and not landung.get("frei") else ""


def _quellen(a: dict[str, Any]) -> list[dict[str, Any]]:
    issue, pr, commits = a["issue"], a["pr"], a.get("commits") or []
    quellen = []
    if issue:
        kurz = issue.get("kurz") or {}
        zeilen = [str(issue.get("titel") or ""), kurz.get("worum") or "Keine Kurzfassung im Issue."]
        zeilen += [("✓ " if p.get("fertig") else "○ ") + p["text"] for p in kurz.get("plan") or []]
        quellen.append({"titel": f"Issue #{a['nummer']}", "zeilen": zeilen, "url": issue.get("url") or ""})
    if not a.get("fern"):
        quellen.append({"titel": f"Commits ({a.get('eigene') if a.get('eigene') is not None else 'unbekannt'})",
                        "zeilen": [f"{_wann(c.get('zeit'))} · {c.get('betreff')}" for c in commits] or ["Noch keine Commits belegt."]})
        dateien = a["ungesichert"]
        quellen.append({"titel": "Geänderte Dateien", "zeilen": [
            "Nicht lesbar." if dateien is None else f"{dateien} geändert und noch nicht gesichert." if dateien else "Alles gesichert.",
            *([f"{a['ungepusht']} Commits nur auf diesem PC."] if a["ungepusht"] else [])]})
    if pr:
        landung = pr.get("landung") or {}
        quellen.append({"titel": f"Pull Request #{pr.get('nummer')}", "url": pr.get("url") or "", "zeilen": [
            "Stand: " + (", ".join(landung.get("stand") or []) or "unbekannt"), "Nächster Schritt: " + (landung.get("schritt") or "unbekannt")]})
    if a["signal"] and not a.get("technik"):      # vom Personal AI Agent bleiben Chattexte zu
        quellen.append({"titel": f"Chat ({_programm(a['signal'].get('harness'))})", "zeilen": [], "chat": a["projekt"]})
    return quellen


def _projekt(board: dict[str, Any], projekt: str) -> Antwort:
    alle = _laufende(board)
    laufend = {a["nummer"] for a in alle}
    saetze, quellen = [], []
    for a in [a for a in alle if a["projekt"] == projekt][:3]:
        teile = [f"{projekt}: {_aufgabe(a)}."]
        worum = (a["issue"].get("kurz") or {}).get("worum")
        if worum:
            teile.append(worum)
        teile.append(_taetigkeit(a, board))
        stand = []
        plan = (a["issue"].get("kurz") or {}).get("plan") or []
        if plan:
            stand.append(f"{sum(bool(p.get('fertig')) for p in plan)} von {len(plan)} Schritten fertig")
        if a.get("eigene"):
            stand.append(f"{a['eigene']} Commit" + ("s" if a["eigene"] != 1 else ""))
        if a["ungesichert"]:
            stand.append(f"{a['ungesichert']} Dateien noch nicht gesichert")
        stand.append(f"Pull Request #{a['pr'].get('nummer')} offen" if a["pr"] else "noch kein Pull Request")
        teile.append("Stand: " + ", ".join(stand) + ".")
        hakt, weiter = _hakt(a), _naechster(a, board, laufend)
        teile.append(f"Es hakt: {hakt}." if hakt else "Ein Hindernis ist nicht belegt.")
        if weiter:
            teile.append(f"Als Nächstes: {weiter.rstrip('.')}.")
        saetze.append(" ".join(teile))
        quellen += _quellen(a)
    if not saetze:
        danach = orbi_aufgabe.danach(board, projekt, laufend)
        saetze.append(f"Bei {projekt} läuft gerade keine Aufgabe." + (
            f" Als Nächstes: #{danach[0].get('nummer')} {orbi_aufgabe._thema(str(danach[0].get('titel') or ''))}." if danach else ""))
        letzte = [p for p in board.get("gelandet") or [] if p.get("projekt") == projekt][:1]
        saetze += [f"Zuletzt gemergt: {p.get('titel')} ({_wann(p.get('gemergt')) or 'Zeit unbekannt'})." for p in letzte]
    return Antwort("\n".join(saetze), quellen)


def _issue_projekt(board: dict[str, Any], nummer: Any) -> str:
    return str((((board.get("issue_stand") or {}).get("karten") or {}).get(str(nummer)) or {}).get("projekt") or "")


def _issue(board: dict[str, Any], nummer: int) -> Antwort:
    issue = next((i for i in board.get("issues") or [] if i.get("nummer") == nummer), None)
    projekt = _issue_projekt(board, nummer)
    if issue is None or any(chat_inspektor.ist_sensibles_thema(p) and not lt.erlaubt(p) for p in [projekt, *orbi_aufgabe.label_projekte(issue)]):
        fertig = [p for p in board.get("gelandet") or [] if orbi_aufgabe._nummer(p.get("branch")) == nummer and not orbi_aufgabe.verborgen(p)]
        return Antwort(f"#{nummer} ist schon gelandet ({_wann(fertig[0].get('gemergt')) or 'Zeit unbekannt'}): {fertig[0].get('titel')}." if fertig
                       else f"#{nummer} finde ich unter den offenen Aufgaben nicht.", [])
    kurz, laufend = issue.get("kurz") or {}, _laufende(board)
    teile = [f"#{nummer}{' in ' + projekt if projekt else ''}: {orbi_aufgabe._thema(str(issue.get('titel') or '')).rstrip('.')}.",
             kurz.get("worum") or "Eine Kurzfassung steht nicht im Issue."]
    if plan := kurz.get("plan") or []:
        teile.append(f"{sum(bool(p.get('fertig')) for p in plan)} von {len(plan)} Schritten sind fertig.")
    arbeit = next((a for a in laufend if a["nummer"] == nummer), None)
    if arbeit:
        teile.append(_taetigkeit(arbeit, board))
        return Antwort(" ".join(teile), _quellen(arbeit))
    reihe = [i.get("nummer") for i in orbi_aufgabe.danach(board, projekt, {a["nummer"] for a in laufend}, alle=True)]
    teile.append("Daran arbeitet noch niemand" + (f", es steht auf Platz {reihe.index(nummer) + 1} von {len(reihe)} in der Warteschlange." if nummer in reihe else "."))
    return Antwort(" ".join(teile), _quellen({"nummer": nummer, "projekt": projekt, "issue": issue, "pr": None, "signal": {}, "fern": True}))


def _offen(board: dict[str, Any], projekt: str) -> Antwort:
    laufend = [a for a in _laufende(board) if a["projekt"] == projekt]
    warten = orbi_aufgabe.danach(board, projekt, {a["nummer"] for a in laufend}, alle=True)
    if not laufend and not warten:
        return Antwort(f"Bei {projekt} ist gerade keine Aufgabe offen.", [])
    zeilen = [f"In Arbeit: {_aufgabe(a).rstrip('.')}." for a in laufend[:3]]
    zeilen += [f"#{i.get('nummer')} {orbi_aufgabe._thema(str(i.get('titel') or '')).rstrip('.')}." for i in warten[:HOECHSTENS]]
    if len(warten) > HOECHSTENS:
        zeilen.append(f"Dazu {len(warten) - HOECHSTENS} weitere.")
    return Antwort(f"Bei {projekt}: {len(laufend)} in Arbeit, {len(warten)} in der Warteschlange.\n" + "\n".join(zeilen), [])


def _alle(board: dict[str, Any]) -> Antwort:
    aufgaben = _laufende(board)
    if not aufgaben:
        return Antwort("Gerade läuft in keinem Projekt eine Aufgabe.", [])
    laufend = {a["nummer"] for a in aufgaben}
    aufgaben.sort(key=lambda a: (not a["signal"], a["projekt"]))
    zeilen = []
    for a in aufgaben[:HOECHSTENS]:
        weiter, hakt = _naechster(a, board, laufend), _hakt(a)
        zeilen.append(f"{a['projekt']}: {_aufgabe(a)}. {_taetigkeit(a, board)}" + (f" Es hakt: {hakt}." if hakt else "")
                      + (f" Als Nächstes: {weiter.rstrip('.')}." if weiter else " Der nächste Schritt ist nicht belegt."))
    if len(aufgaben) > HOECHSTENS:
        zeilen.append(f"Dazu {len(aufgaben) - HOECHSTENS} weitere Aufgaben, frag nach dem Projekt.")
    aktiv = sum(bool(a["signal"]) for a in aufgaben)
    return Antwort(f"{len(aufgaben)} Aufgaben offen, an {aktiv} wird gerade gearbeitet.\n" + "\n".join(zeilen), [])


def _landung(board: dict[str, Any], nummer: int | None) -> Antwort:
    prs = [p for p in board.get("prs") or [] if not orbi_aufgabe.verborgen(p)]
    reihe = {r.get("nummer"): r for r in board.get("landereihe") or []}

    def satz(p: dict[str, Any]) -> str:
        wache = (board.get("landungen") or {}).get(str(p.get("nummer"))) or {}
        return lage(p) + (" " + klartext.satz(wache["text"]) if wache.get("text") else "")

    def lage(p: dict[str, Any]) -> str:
        name = f"{p.get('projekt') or 'ohne Projekt'} #{orbi_aufgabe._nummer(p.get('branch')) or p.get('nummer')}"
        if p.get("nummer") in reihe:
            return f"{name}: Platz {reihe[p['nummer']]['platz']}, {reihe[p['nummer']]['hinweis']}."
        landung = p.get("landung") or {}
        return f"{name}: nicht landebereit, {', '.join(landung.get('stand') or ['Grund unbekannt'])}. Nächster Schritt: {landung.get('schritt') or 'unbekannt'}."
    if nummer is not None:
        gemeint = [p for p in prs if orbi_aufgabe._nummer(p.get("branch")) == nummer] or [p for p in prs if p.get("nummer") == nummer]
        if gemeint:
            return Antwort(satz(gemeint[0]), [])
        fertig = [p for p in board.get("gelandet") or [] if nummer in (p.get("nummer"), orbi_aufgabe._nummer(p.get("branch")))]
        return Antwort(f"#{nummer} ist schon gemergt ({_wann(fertig[0].get('gemergt')) or 'Zeit unbekannt'})." if fertig
                       else f"Zu #{nummer} gibt es gerade keinen offenen Pull Request.", [])
    if not prs:
        return Antwort("Gerade ist kein Pull Request offen.", [])
    prs.sort(key=lambda p: (reihe.get(p.get("nummer")) or {}).get("platz", 999))
    zeilen = [satz(p) for p in prs[:HOECHSTENS]]
    if len(prs) > HOECHSTENS:
        zeilen.append(f"Dazu {len(prs) - HOECHSTENS} weitere.")
    return Antwort(f"{len(prs)} offene Pull Requests, {len([p for p in prs if p.get('nummer') in reihe])} in der Landereihe. "
                   "Zusammenführen macht der Chat des Projekts.\n" + "\n".join(zeilen), [])


def _gelandet(board: dict[str, Any]) -> Antwort:
    liste = sorted(board.get("gelandet") or [], key=lambda p: str(p.get("gemergt") or ""), reverse=True)[:HOECHSTENS]
    if not liste:
        return Antwort("Zu gemergten Pull Requests liegt gerade nichts vor.", [])
    return Antwort("Zuletzt gemergt:\n" + "\n".join(f"{_wann(p.get('gemergt')) or 'Zeit unbekannt'} · {p.get('titel')}" for p in liste), [])


def _kosten(board: dict[str, Any]) -> Antwort:
    h = (board.get("kosten") or {}).get("hermes")
    if not h:
        return Antwort("Das Kostenprotokoll von Hermes ist gerade nicht lesbar.", [])
    betrag = {z: f"{h[z]['usd']:.2f}".replace(".", ",") for z in ("heute", "woche", "monat")}
    ohne = h["monat"].get("ohne_preis")
    return Antwort(f"Hermes hat heute etwa {betrag['heute']} Dollar gekostet, in den letzten 7 Tagen {betrag['woche']} und in diesem Monat "
                   f"{betrag['monat']}. Das ist eine Schätzung aus Verbrauch und Preisliste."
                   + (f" {ohne} Aufrufe haben keinen bekannten Preis." if ohne else ""), [])


def antwort(board: dict[str, Any], art: str, ziel: Any) -> Antwort:
    board = mit_technik(board)
    erg = {"issue": lambda: _issue(board, ziel), "offen": lambda: _offen(board, ziel), "alle": lambda: _alle(board), "projekt": lambda: _projekt(board, ziel), "landung": lambda: _landung(board, ziel),
           "gelandet": lambda: _gelandet(board), "kosten": lambda: _kosten(board)}[art]()
    hinweise = []
    fehler = {str(f).partition(":")[0] for f in board.get("fehler") or []}
    if art != "kosten" and fehler & {"issues", "prs", "gelandet"}:
        hinweise.append("GitHub antwortet gerade nicht vollständig, der Stand kann älter sein.")
    if art in ("alle", "projekt", "issue", "offen") and fehler & {"worktrees", "aktivitaet"}:
        hinweise.append("Arbeitsordner oder Chatsignale sind gerade nicht vollständig lesbar.")
    alter = board.get("stand_alter_s") or 0
    if alter > 120:
        hinweise.append(f"Dieser Stand ist {round(alter / 60)} Minuten alt.")
    return Antwort("\n".join([erg.text, *hinweise]), erg.quellen)
