"""OrbitDesk MCP-Server (Model Context Protocol).

Ermöglicht dem Personal AI Agent (Code-Chat, Sprachsteuerung) und externen Agenten
den direkten Zugriff auf den konsistenten OrbitDesk-Projektzustand:
- `orbitdesk_status`: Gesamtstatus (Kontingente, aktive Master, Limits)
- `orbitdesk_goal_lesen`: Versioniertes Projekt-Goal mit Fortschritt und Aufgaben
- `orbitdesk_goal_aktualisieren`: Mutation von Kriterien, Entscheidungen, Aufgaben und nächstem Schritt
- `orbitdesk_chat_wecken`: Gezieltes Anstoßen / Wecken eines Agenten-Chats
- `orbitdesk_kosten_status`: Budget, Tokens und Kosten je Projekt
- `orbitdesk_entscheidung_einreichen`: Strukturierte Entscheidungskarte (Decision Deck) für Robin einreichen (nur nicht-sensible Themen)
- `orbitdesk_entscheidung_status`: Status einer eigenen Entscheidungskarte per einmaligem `abruf_token` prüfen (Antworten bleibt ausschließlich Robin vorbehalten)
- `orbitdesk_ansage_sortieren`: Freie gemischte Sprachansage sortieren und als Vorschlagskarten ins Decision Deck legen (führt nichts aus; Bestätigung erfolgt ausschließlich durch Robin)
- `orbitdesk_board`: Leitwarten-Daten (Themen, Worktrees, offene PRs/Issues, Harness-Wechsel; sensible Projekte nur als Anzahl)
- `orbitdesk_hinweise`: proaktive Hinweise (Limit, wartende Chats, offene PRs; #421)
- `orbitdesk_orbi`: Frage oder Auftrag an Orbi – derselbe Eingang wie Sprache; Pläne laufen erst nach „ja“
- `orbitdesk_orbi_verlauf`: derselbe Orbi-Verlauf wie am PC, Nachricht für Nachricht (#269)

Über HTTP (`POST /api/mcp` im geschützten Webserver, #410) gilt die Allowlist `FERN_ERLAUBT`: Lesen frei,
Aufträge nur über Orbi mit Bestätigung; `orbitdesk_chat_wecken` und `orbitdesk_goal_aktualisieren` bleiben lokal.
"""
from __future__ import annotations

import json
import re
import sys
import threading
from collections import OrderedDict
from contextvars import ContextVar
from concurrent.futures import Future, TimeoutError as FutureTimeout
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

from . import agy_senden, assistent, entscheidungen, kosten_budget, modi, orbi_sortierer, paare, signale, ziele
from .assistent import ChatRef

PROTOKOLL_VERSION = "2024-11-05"

TOOLS = [
    {
        "name": "orbitdesk_status",
        "description": "Liest den aktuellen Leitwarten-Status aller Projekte (aktive Master, Limits, Wartegründe).",
        "inputSchema": {
            "type": "object",
            "properties": {},
        },
    },
    {
        "name": "orbitdesk_goal_lesen",
        "description": "Liest das versionierte Goal und den belegten Fortschritt für ein bestimmtes Thema/Projekt.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "thema": {"type": "string", "description": "Projekt-/Themenname, z. B. 'orbitdesk'"},
            },
            "required": ["thema"],
        },
    },
    {
        "name": "orbitdesk_goal_aktualisieren",
        "description": "Aktualisiert oder ergänzt Goal, Abnahmekriterien, Entscheidungen, Aufgaben oder nächsten Schritt.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "thema": {"type": "string", "description": "Projekt-/Themenname"},
                "titel": {"type": "string", "description": "Titel des Goals"},
                "zieltext": {"type": "string", "description": "Zielbeschreibung"},
                "neue_entscheidung": {"type": "string", "description": "Neue getroffene Entscheidung"},
                "neuer_fortschritt": {"type": "string", "description": "Neu belegter Fortschritt"},
                "naechster_schritt": {"type": "string", "description": "Nächster geplanter Arbeitsschritt"},
                "status": {"type": "string", "enum": ["in_arbeit", "abgenommen", "blockiert", "pausiert"]},
                "wartegrung": {"type": "string", "description": "Aktueller Wartegrund (oder leer)"},
            },
            "required": ["thema"],
        },
    },
    {
        "name": "orbitdesk_chat_wecken",
        "description": "Weckt einen Zielchat (Antigravity oder Codex) direkt auf und übermittelt eine Nachricht.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "werkzeug": {"type": "string", "enum": ["agy", "codex"]},
                "kennung": {"type": "string", "description": "Sitzungs- oder Conversation-ID"},
                "nachricht": {"type": "string", "description": "Übermittlungstext"},
                "titel": {"type": "string", "description": "Optionaler Titel"},
            },
            "required": ["werkzeug", "kennung", "nachricht"],
        },
    },
    {
        "name": "orbitdesk_kosten_status",
        "description": "Liest den aktuellen Kosten- und Token-Verbrauch sowie das Budgetlimit für ein Thema.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "thema": {"type": "string", "description": "Projekt-/Themenname"},
            },
            "required": ["thema"],
        },
    },
    {
        "name": "orbitdesk_entscheidung_einreichen",
        "description": (
            "Reicht eine strukturierte Entscheidungskarte (Was/Warum/Unverändert/Risiko/Vorschlag) "
            "für Robins Decision Deck ein (nur nicht-sensible Themen). Gibt karte_id und ein einmaliges "
            "abruf_token zurück."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "thema": {"type": "string", "description": "Projekt-/Themenname (^[a-z0-9][a-z0-9-]{0,79}$)"},
                "was": {"type": "string", "description": "Was soll passieren (1-2 Sätze, max. 400 Zeichen)"},
                "warum": {"type": "string", "description": "Warum ist das nötig (max. 1200 Zeichen)"},
                "unveraendert": {"type": "string", "description": "Was bleibt unverändert (max. 1200 Zeichen)"},
                "risiko": {"type": "string", "enum": ["Keins", "Gering", "Mittel", "Hoch"]},
                "vorschlag": {"type": "string", "description": "Konkreter Vorschlag des Agenten (max. 1200 Zeichen)"},
                "kategorie": {
                    "type": "string",
                    "enum": ["frage", "vorschlag", "pr_bereit", "uebergabe", "goal_vorschlag"],
                    "description": "Kategorie der Karte (Standard: frage)",
                },
                "kontext_ref": {
                    "type": "string",
                    "description": "Optionaler GitHub-Link (https://github.com/...) oder kurzer PR-/Issue-Bezug",
                },
                "absender_werkzeug": {
                    "type": "string",
                    "enum": ["claude", "codex", "agy", "hermes"],
                    "description": "Optionales Absender-Werkzeug für Best-Effort-Rückmeldung nach Entscheidung",
                },
            },
            "required": ["thema", "was", "warum", "unveraendert", "risiko", "vorschlag"],
        },
    },
    {
        "name": "orbitdesk_entscheidung_status",
        "description": (
            "Prüft per karte_id und einmaligem abruf_token, ob Robin eine Entscheidungskarte bereits "
            "beantwortet hat. Antworten selbst ist über MCP ausdrücklich nicht möglich."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "karte_id": {"type": "string", "description": "Karten-ID aus orbitdesk_entscheidung_einreichen"},
                "abruf_token": {"type": "string", "description": "Einmaliges Abruf-Token aus orbitdesk_entscheidung_einreichen"},
            },
            "required": ["karte_id", "abruf_token"],
        },
    },
    {
        "name": "orbitdesk_ansage_sortieren",
        "description": (
            "Zerlegt eine freie gemischte Sprachansage (max. 4000 Zeichen, nur nicht-sensible Themen) "
            "in strukturierte Vorschläge (Goal oder Chat-Auftrag) und legt sie optional als Karten im "
            "Decision Deck ab. Führt niemals selbst Aktionen aus."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Transkript der Sprachansage (max. 4000 Zeichen)"},
                "als_karten": {
                    "type": "boolean",
                    "description": "Wenn true (Standard), werden die sortierten Vorschläge ins Decision Deck eingereicht.",
                },
            },
            "required": ["text"],
        },
    },
]


def tool_status(_args: dict[str, Any]) -> dict[str, Any]:
    themen_status = []
    for p in paare.lesen():
        ziel = ziele.goal_lesen(p.thema)
        kosten = kosten_budget.budget_status_lesen(p.thema)
        profil = modi.profil(p.thema)
        themen_status.append({
            "thema": p.thema,
            "master": profil.master,
            "worker": profil.worker,
            "modell": profil.modell,
            "goal_titel": ziel.titel if ziel else "",
            "goal_revision": ziel.revision if ziel else 0,
            "status": ziel.status if ziel else "unbekannt",
            "naechster_schritt": ziel.naechster_schritt if ziel else "",
            "wartegrung": ziel.wartegrung if ziel else None,
            "kosten_usd": kosten.verbraucht_usd,
            "budget_limit_usd": kosten.budget_limit_usd,
            "warnung": kosten.warnung_aktiv,
        })
    return {"themen": themen_status}


def tool_goal_lesen(args: dict[str, Any]) -> dict[str, Any]:
    thema = str(args.get("thema") or "").strip()
    ziel = ziele.goal_lesen(thema)
    if ziel is None:
        return {"gefunden": False, "thema": thema, "hinweis": "Kein Goal vorhanden"}
    return {"gefunden": True, "goal": ziel.als_dict(), "markdown": ziele.goal_zu_markdown(ziel)}


def tool_goal_aktualisieren(args: dict[str, Any]) -> dict[str, Any]:
    thema = str(args.get("thema") or "").strip()
    alt = ziele.goal_lesen(thema)
    
    entscheidungen = list(alt.entscheidungen) if alt else []
    if args.get("neue_entscheidung"):
        entscheidungen.append(str(args["neue_entscheidung"]).strip())
        
    fortschritt = list(alt.belegter_fortschritt) if alt else []
    if args.get("neuer_fortschritt"):
        fortschritt.append(str(args["neuer_fortschritt"]).strip())

    neu = ziele.goal_anlegen_oder_aktualisieren(
        thema,
        titel=str(args.get("titel") or (alt.titel if alt else f"Goal {thema}")),
        zieltext=str(args.get("zieltext") or (alt.zieltext if alt else "")),
        entscheidungen=entscheidungen,
        belegter_fortschritt=fortschritt,
        naechster_schritt=str(args.get("naechster_schritt") or (alt.naechster_schritt if alt else "")),
        status=str(args.get("status") or (alt.status if alt else ziele.STATUS_IN_ARBEIT)),
        wartegrung=args.get("wartegrung") if "wartegrung" in args else (alt.wartegrung if alt else None),
    )
    return {"erfolg": True, "goal": neu.als_dict()}


def tool_chat_wecken(args: dict[str, Any]) -> dict[str, Any]:
    werkzeug = str(args.get("werkzeug") or "").strip()
    kennung = str(args.get("kennung") or "").strip()
    nachricht = str(args.get("nachricht") or "").strip()
    titel = str(args.get("titel") or "OrbitDesk Weckruf").strip()

    if werkzeug == "agy":
        code = agy_senden.nachricht_senden(kennung, nachricht, titel=titel)
        return {"werkzeug": "agy", "ergebnis": code, "erfolg": code == "ok"}
    elif werkzeug == "codex":
        from . import codex_senden
        rc = assistent._codex_senden(kennung, nachricht, transport=None)
        return {"werkzeug": "codex", "ergebnis": rc, "erfolg": rc == "ok"}
    return {"werkzeug": werkzeug, "ergebnis": "unbekanntes_werkzeug", "erfolg": False}


def tool_kosten_status(args: dict[str, Any]) -> dict[str, Any]:
    thema = str(args.get("thema") or "").strip()
    status = kosten_budget.budget_status_lesen(thema)
    return {"thema": thema, "status": status.als_dict()}


def tool_entscheidung_einreichen(args: dict[str, Any]) -> dict[str, Any]:
    """Reicht eine Entscheidungskarte strikt fail-closed (`erlaube_sensibel=False`) über MCP ein."""
    if not isinstance(args, dict):
        raise entscheidungen.EntscheidungFehler("Argumente müssen ein JSON-Objekt sein.")
    pflicht: dict[str, str] = {}
    for feld in ("thema", "was", "warum", "unveraendert", "risiko", "vorschlag"):
        wert = args.get(feld)
        if not isinstance(wert, str):
            raise entscheidungen.EntscheidungFehler(f"Pflichtfeld '{feld}' muss ein Text sein.")
        pflicht[feld] = wert
    kategorie = args.get("kategorie")
    kontext_ref = args.get("kontext_ref")
    absender = args.get("absender_werkzeug")
    karte, abruf_token = entscheidungen.einreichen(
        thema=pflicht["thema"],
        was=pflicht["was"],
        warum=pflicht["warum"],
        unveraendert=pflicht["unveraendert"],
        risiko=pflicht["risiko"],
        vorschlag=pflicht["vorschlag"],
        kategorie="frage" if kategorie is None else kategorie,
        kontext_ref="" if kontext_ref is None else kontext_ref,
        absender_werkzeug=absender,
        erlaube_sensibel=False,
    )
    return {
        "erfolg": True,
        "karte_id": karte.karte_id,
        "thema": karte.thema,
        "status": karte.status,
        "abruf_token": abruf_token,
    }


def tool_entscheidung_status(args: dict[str, Any]) -> dict[str, Any]:
    """Liest den Entscheidungsstatus ausschließlich mit gültigem `abruf_token` (nie sensible Themen)."""
    if not isinstance(args, dict):
        return {"gefunden": False}
    karte_id = args.get("karte_id")
    abruf_token = args.get("abruf_token")
    if not isinstance(karte_id, str) or not isinstance(abruf_token, str):
        return {"gefunden": False}
    stand = entscheidungen.status_mit_token(karte_id.strip(), abruf_token)
    if stand is None:
        return {"gefunden": False}
    return stand


def tool_ansage_sortieren(args: dict[str, Any]) -> dict[str, Any]:
    """Sortiert eine nicht-sensible Sprachansage und reicht Vorschläge optional ins Decision Deck ein (führt nichts aus)."""
    if not isinstance(args, dict):
        raise orbi_sortierer.SortierFehler("Argumente müssen ein JSON-Objekt sein.")
    text = args.get("text")
    if not isinstance(text, str):
        raise orbi_sortierer.SortierFehler("Pflichtfeld 'text' muss ein Text sein.")
    als_karten_roh = args.get("als_karten", True)
    if not isinstance(als_karten_roh, bool):
        raise orbi_sortierer.SortierFehler("Feld 'als_karten' muss ein Boolean sein.")
    vorschlaege = list(orbi_sortierer.sortieren(text, erlaube_sensibel=False))
    antwort: dict[str, Any] = {
        "erfolg": True,
        "vorschlaege": [v.als_dict() for v in vorschlaege],
        "karten": [],
        "unklar": [v.als_dict() for v in vorschlaege if v.typ == "unklar"],
    }
    if als_karten_roh:
        abgelegt = orbi_sortierer.als_entscheidungskarten(vorschlaege, erlaube_sensibel=False)
        antwort["karten"] = abgelegt.get("karten", [])
        antwort["unklar"] = abgelegt.get("unklar", [])
    return antwort


BOARD_FELDER = ("themen", "worktrees", "prs", "issues", "wechsel", "gelandet", "sensibel_anzahl", "landereihe", "belegungen", "fehler",
                "issues_zeit", "folgestarts", "landungen", "issue_stand", "stand_alter_s", "technik")
_VORRAT: ContextVar[Callable[[], dict[str, Any]] | None] = ContextVar("board_vorrat", default=None)


def tool_board(_args: dict[str, Any]) -> dict[str, Any]:
    from . import folgestart, klartext, landung, leitwarte_bindung, leitwarte_daten, leitwarte_technik, mobile_server
    if vorrat := _VORRAT.get():      # im Webserver: der vorgehaltene Stand der PC-Seite. Neu lesen dauert länger, als das Handy wartet
        board = vorrat()
        zeit = datetime.now(timezone.utc) - timedelta(seconds=float(board.get("stand_alter_s") or 0))
        return {**{k: board[k] for k in BOARD_FELDER if k in board}, "abgerufen": zeit.isoformat(timespec="seconds")}
    board = leitwarte_daten.board_daten(
        leitwarte_daten.repo_wurzel(),
        themen_fn=lambda: mobile_server.status_zusammenfassung().get("themen", []),
        gelandet=True,      # das Handy-Kanban zeigt damit auch „erledigt“ (#269)
    )
    board = dict(board, abgerufen=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    if auftraege := folgestart.status():
        board = dict(board, folgestarts=klartext.ergaenzen(auftraege))
    if landungen := landung.status():
        board = dict(board, landungen=klartext.ergaenzen(landungen))
    return dict(board, issue_stand=leitwarte_technik.karten_sperren(leitwarte_bindung.issue_stand(board), board.get("technik") or {}))


_ANFRAGEN: OrderedDict[str, tuple[str, Future]] = OrderedDict()
_VERGESSEN: set[str] = set()      # Kennungen ohne gespeicherte Antwort: Sie wirken trotzdem nie ein zweites Mal
_ANFRAGEN_SPERRE = threading.Lock()
ANFRAGEN_MAX, ANFRAGE_WARTEN_S = 64, 3.0


def _einmal(werkzeug: str, args: dict[str, Any], fn: Callable[[], dict[str, Any]]) -> dict[str, Any]:
    """#269: Bricht am Handy die Verbindung ab, schickt es dieselbe `anfrage_id` noch einmal und löst nichts doppelt aus.

    Eine Kennung gilt bis zum Neustart als verbraucht, auch nach einem Fehler: Ein altes „ja“ darf nie einen neueren Plan
    bestätigen. Nach einem Neustart ist auch ein wartender Plan weg, ein „ja“ trifft dann nichts.
    """
    kennung = args.get("anfrage_id")
    if kennung is None:
        return fn()
    if not isinstance(kennung, str) or not re.fullmatch(r"[A-Za-z0-9_-]{8,64}", kennung):
        raise ValueError("anfrage_id: 8 bis 64 Zeichen aus Buchstaben, Ziffern, _ und -.")
    inhalt = json.dumps([werkzeug, {k: v for k, v in args.items() if k != "anfrage_id"}], sort_keys=True, ensure_ascii=False)
    with _ANFRAGEN_SPERRE:
        if kennung in _VERGESSEN:
            raise ValueError("Diese Anfrage wurde schon bearbeitet. Die Antwort steht im Verlauf.")
        alt = _ANFRAGEN.get(kennung)
        if alt is None:
            fertige = [k for k, (_, z) in _ANFRAGEN.items() if z.done()]
            for k in fertige[:max(0, len(_ANFRAGEN) - ANFRAGEN_MAX + 1)]:      # nur beantwortete fallen heraus, nie eine laufende
                del _ANFRAGEN[k]
                _VERGESSEN.add(k)
            if len(_ANFRAGEN) >= ANFRAGEN_MAX:
                raise ValueError("Zu viele laufende Anfragen.")
            zukunft: Future = Future()
            _ANFRAGEN[kennung] = (inhalt, zukunft)
    if alt is not None:
        if alt[0] != inhalt:
            raise ValueError("Diese anfrage_id gehört zu einer anderen Anfrage.")
        try:
            return {**alt[1].result(timeout=ANFRAGE_WARTEN_S), "wiederholt": True}
        except FutureTimeout:
            if alt[1].done():
                raise
            return {"laeuft": True}
    try:
        ergebnis = fn()
    except BaseException as fehler:
        zukunft.set_exception(fehler)
        raise
    zukunft.set_result(ergebnis)
    return ergebnis


def tool_orbi(args: dict[str, Any]) -> dict[str, Any]:
    from . import leitwarte_orbi
    return _einmal("orbitdesk_orbi", args, lambda: leitwarte_orbi.fern_frage(str(args.get("text") or "")))


def tool_orbi_verlauf(args: dict[str, Any]) -> dict[str, Any]:
    from . import leitwarte_orbi
    try:
        return leitwarte_orbi.fern_verlauf(nach=args.get("nach") or "", limit=args.get("limit", leitwarte_orbi.FERN_LIMIT))
    except leitwarte_orbi.FrageFehler:
        raise
    except Exception:  # noqa: BLE001 - die Meldung könnte Gesprächstext enthalten
        raise RuntimeError("Der Orbi-Verlauf ist gerade nicht lesbar.") from None


ANFRAGE_ID = {"type": "string", "description": "Eigene Kennung (8 bis 64 Zeichen). Mit derselben Kennung wiederholt, wirkt die Anfrage nur einmal"}

TOOLS.extend([
    {
        "name": "orbitdesk_board",
        "description": "Leitwarten-Daten: Themen mit Master, Worktrees, offene PRs und Issues, Harness-Wechsel je Thema.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "orbitdesk_orbi",
        "description": ("Frage oder Auftrag an Orbi, den OrbitDesk-Superagenten (derselbe Eingang wie Sprache). "
                        "Aufträge erzeugen erst einen Plan; ausgeführt wird er nur, wenn danach 'ja' kommt."),
        "inputSchema": {
            "type": "object",
            "properties": {"text": {"type": "string", "description": "Frage, Auftrag oder 'ja'/'nein' zum Plan"},
                           "anfrage_id": ANFRAGE_ID},
            "required": ["text"],
        },
    },
    {
        "name": "orbitdesk_orbi_verlauf",
        "description": ("Der gemeinsame Orbi-Verlauf von PC, Anruf und Handy, älteste Nachricht zuerst. Mit 'weiter' aus der "
                        "letzten Antwort als 'nach' kommt nur Neues. 'neu_beginnen' heißt: OrbitDesk wurde neu gestartet, Anzeige "
                        "leeren. 'nur_pc' heißt: Inhalt bleibt am PC. Gilt für den laufenden Webserver (HTTP); über stdio "
                        "ist es ein eigener, leerer Verlauf."),
        "inputSchema": {
            "type": "object",
            "properties": {"nach": {"type": "string", "description": "Marke 'weiter' der letzten Antwort, sonst weglassen"},
                           "limit": {"type": "integer", "description": "Höchstens so viele Wechsel aus Frage und Antwort (1 bis 20)"}},
        },
    },
])

def tool_auftrag_starten(args: dict[str, Any]) -> dict[str, Any]:
    """#105 (W7): wie „🚀 Starten“ in OrbitDesk Web – ausstehender Plan, ausgeführt erst nach `orbitdesk_orbi` „ja“."""
    from . import leitwarte_orbi
    nummer = args.get("issue")
    if isinstance(nummer, str) and nummer.strip().lstrip("#").isdigit():
        nummer = int(nummer.strip().lstrip("#"))
    return _einmal("orbitdesk_auftrag_starten", args,
                   lambda: leitwarte_orbi.starten(nummer, args.get("harness") or "auto", board=tool_board({})))


def tool_hinweise(_args: dict[str, Any]) -> dict[str, Any]:
    from . import orbi_proaktiv
    return orbi_proaktiv.hinweise()


TOOLS.append({
    "name": "orbitdesk_hinweise",
    "description": ("Proaktive Hinweise von Orbi: Harness im Limit oder ohne Messung, wartende Chats, offene PRs. "
                    "Führt nichts aus."),
    "inputSchema": {"type": "object", "properties": {}},
})

# Fernzugriff über HTTP (#410): nur Lesen und Wege mit Bestätigung durch Robin.
TOOLS.append({
    "name": "orbitdesk_auftrag_starten",
    "description": ("Offenes Issue des Boards starten: Orbi bereitet den Auftrag an einen Harness vor "
                    "(harness 'auto' = nach Kapazität, sonst claude, codex, agy oder hermes). Gesendet wird erst, "
                    "wenn danach orbitdesk_orbi mit 'ja' kommt; 'nein' verwirft."),
    "inputSchema": {
        "type": "object",
        "properties": {
            "issue": {"type": "integer", "description": "Issue-Nummer aus orbitdesk_board"},
            "harness": {"type": "string", "enum": ["auto", "claude", "codex", "agy", "hermes"]},
            "anfrage_id": ANFRAGE_ID,
        },
        "required": ["issue"],
    },
})

FERN_ERLAUBT = frozenset({
    "orbitdesk_status", "orbitdesk_goal_lesen", "orbitdesk_kosten_status", "orbitdesk_entscheidung_einreichen",
    "orbitdesk_entscheidung_status", "orbitdesk_ansage_sortieren", "orbitdesk_board", "orbitdesk_orbi",
    "orbitdesk_hinweise", "orbitdesk_auftrag_starten", "orbitdesk_orbi_verlauf",
})

TOOL_ROUTER: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] = {
    "orbitdesk_board": tool_board,
    "orbitdesk_orbi": tool_orbi,
    "orbitdesk_orbi_verlauf": tool_orbi_verlauf,
    "orbitdesk_hinweise": tool_hinweise,
    "orbitdesk_auftrag_starten": tool_auftrag_starten,
    "orbitdesk_status": tool_status,
    "orbitdesk_goal_lesen": tool_goal_lesen,
    "orbitdesk_goal_aktualisieren": tool_goal_aktualisieren,
    "orbitdesk_chat_wecken": tool_chat_wecken,
    "orbitdesk_kosten_status": tool_kosten_status,
    "orbitdesk_entscheidung_einreichen": tool_entscheidung_einreichen,
    "orbitdesk_entscheidung_status": tool_entscheidung_status,
    "orbitdesk_ansage_sortieren": tool_ansage_sortieren,
}


def handle_rpc_anfrage(anfrage: dict[str, Any], *, erlaubt: frozenset[str] | None = None,
                       board_fn: Callable[[], dict[str, Any]] | None = None) -> dict[str, Any]:
    """Verarbeitet eine standardkonforme JSON-RPC Anfrage für MCP.

    `erlaubt`: Allowlist für den Fernzugriff (HTTP); `None` = alle Werkzeuge (lokales stdio).
    `board_fn`: vorgehaltener Stand des Webservers; ohne ihn liest `orbitdesk_board` selbst."""
    _VORRAT.set(board_fn)
    method = anfrage.get("method")
    req_id = anfrage.get("id")

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": PROTOKOLL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "orbitdesk-mcp", "version": "1.0.0"},
            },
        }

    if method == "tools/list":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {"tools": [t for t in TOOLS if erlaubt is None or t["name"] in erlaubt]},
        }

    if method == "tools/call":
        params = anfrage.get("params") or {}
        tool_name = params.get("name")
        arguments = params.get("arguments") or {}

        if tool_name not in TOOL_ROUTER or (erlaubt is not None and tool_name not in erlaubt):
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32601, "message": f"Tool '{tool_name}' nicht gefunden"},
            }

        try:
            handler = TOOL_ROUTER[tool_name]
            ergebnis = handler(arguments)
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(ergebnis, ensure_ascii=False, indent=2)}]
                },
            }
        except Exception as fehler:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32000, "message": str(fehler)},
            }

    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"Methode '{method}' unbekannt"},
    }


def _sende(nachricht: dict[str, Any]) -> None:
    """Eine JSON-RPC-Nachricht als einzelne Zeile auf stdout schreiben (sofort)."""
    sys.stdout.write(json.dumps(nachricht, ensure_ascii=False, separators=(",", ":")) + "\n")
    sys.stdout.flush()


def main() -> None:
    """Zeilenbasierte JSON-RPC-Schleife über stdio für `masterwechsel mcp`.

    Liest eine JSON-RPC-Nachricht je Zeile, antwortet auf Requests (mit `id`) und
    lässt Notifications (ohne `id`, z. B. `notifications/initialized`) unbeantwortet.
    """
    for strom_name in ("stdin", "stdout"):
        strom = getattr(sys, strom_name, None)
        if hasattr(strom, "reconfigure"):
            try:
                strom.reconfigure(encoding="utf-8")
            except (ValueError, OSError):
                pass
    for zeile in sys.stdin:
        zeile = zeile.strip()
        if not zeile:
            continue
        try:
            anfrage = json.loads(zeile)
        except json.JSONDecodeError:
            _sende({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}})
            continue
        if not isinstance(anfrage, dict):
            _sende({"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid Request"}})
            continue
        if "id" not in anfrage:
            continue   # Notification ohne id: keine Antwort
        _sende(handle_rpc_anfrage(anfrage))
