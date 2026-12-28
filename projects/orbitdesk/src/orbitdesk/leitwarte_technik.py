"""Technischer Arbeitsstand eines sonst gesperrten Projekts (#529).

Der Personal AI Agent ist ein sensibles Thema: Seine Daten bleiben bei Hermes. Sein Code liegt dagegen öffentlich auf GitHub.
Dieses Modul gibt deshalb nur eine feste Liste technischer Felder frei. Der Auszug steht im Board getrennt unter `technik`.
Die übrigen Listen bleiben gefiltert, damit Versand, Landung, Start und Orbi das Projekt weiter nicht sehen.

Alles zum Code ist frei, auch Commits mit Betreff und Dateien (#539).

Nicht enthalten: Chattitel, Chattexte, Werkzeugnamen, Sitzungskennungen, Pfade und Kosten.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Callable

from . import chat_inspektor, leitwarte_bindung as bindung
from .leitwarte_aktivitaet import TEXTE

NUR_TECHNIK = frozenset({"personal-ai-agent"})      # weitere Projekte nur nach Robins ausdrücklicher Entscheidung

BAUM = ("name", "branch", "projekt", "gesperrt", "ungesichert", "ungepusht", "eigene", "geaendert", "git_zeit", "commits")
PR = ("nummer", "titel", "branch", "entwurf", "aktualisiert", "projekt", "url", "ci", "merge", "freigabe_fehlt", "landung", "pr_commit")
GELANDET = ("nummer", "titel", "branch", "gemergt", "projekt", "url", "aufzuraeumen")

KEIN_START = "Dieses Projekt startest du in seinem eigenen Chat. OrbitDesk zeigt nur den technischen Stand."
IN_ARBEIT = "Ist gerade in Arbeit. Kein zweiter Start."

_TEXTE = {**TEXTE, "werkzeug": "nutzt ein Werkzeug", "arbeitet": "arbeitet"}
_PROGRAMME = frozenset({"Claude", "Codex", "Antigravity", "Hermes"})


def erlaubt(projekt: Any) -> bool:
    """Nur solange das Projekt gesperrt ist. Freigegeben steht es ganz normal im Board und nicht doppelt (#596)."""
    name = bindung.projekt(projekt)
    return name in NUR_TECHNIK and chat_inspektor.ist_sensibles_thema(name)


def auszug(eintrag: dict[str, Any], felder: tuple[str, ...]) -> dict[str, Any]:
    """Nur die genannten Felder. Was neu dazukommt, bleibt draußen, bis es hier steht."""
    return {f: eintrag[f] for f in felder if f in eintrag}


def _ordner_projekt(name: Any) -> str:
    return bindung.projekt(str(name or "").lower().removeprefix("wt-"))


def eigene(eintraege: list[dict[str, Any]], sensibel: Callable[[str], bool]) -> list[dict[str, Any]]:
    """Einträge des Projekts. Trägt der Ordner den Namen eines anderen gesperrten Themas, bleibt der Eintrag verborgen."""
    return [e for e in eintraege if erlaubt(e.get("projekt"))
            and (not str(e.get("name") or "").lower().startswith("wt-") or erlaubt(_ordner_projekt(e["name"]))
                 or not sensibel(str(e["name"]).lower()[3:]))]


def _zeit(wert: Any) -> str:
    try:
        return datetime.fromisoformat(str(wert)).isoformat()
    except ValueError:
        return ""


def belegungen(technik: dict[str, Any], issues: list[dict[str, Any]], chats: list[dict[str, Any]],
               veraltet: bool = False) -> dict[str, dict[str, Any]]:
    """Wer arbeitet woran: Programm, Zeit und Art der Tätigkeit. Jeder Text stammt aus der festen Liste oben."""
    from .chat_erkennung import fuer_ordner
    plaetze = bindung.belegungen({"worktrees": technik.get("worktrees") or [], "prs": technik.get("prs") or [],
                                  "issues": issues, "stand_alter_s": 61 if veraltet else 0})
    for platz in plaetze.values():
        platz["nur_technik"] = True
        chat = fuer_ordner(chats, platz.get("worktree", "")) if platz["status"] == "unbekannt" else None
        if not chat or chat.get("harness") not in _PROGRAMME:
            continue
        if chat.get("aktiv") and _zeit(chat.get("zeit")):
            art = chat.get("art") if chat.get("art") in _TEXTE else "arbeitet"
            platz.update(status="aktiv", nur_anzeige=True, harness=chat["harness"], zeit=_zeit(chat["zeit"]), art=art,
                         text=_TEXTE[art], wartet_seit=_zeit(chat.get("wartet_seit")))
        elif _zeit(chat.get("geschrieben")):
            platz["zuletzt"] = {"harness": chat["harness"], "zeit": _zeit(chat["geschrieben"]), "ruht": True}
    return plaetze


def karten_sperren(stand: dict[str, Any], technik: dict[str, Any]) -> dict[str, Any]:
    """Die Aufgaben des Projekts bleiben gesperrt, aber mit dem wahren Grund statt „Arbeitskopie fehlt“."""
    belegt = {bindung.projekt(w.get("projekt")) for w in technik.get("worktrees") or []
              if w.get("branch") not in (None, "", "main", "detached")}
    karten = {nr: dict(k, grund=IN_ARBEIT if k["projekt"] in belegt else KEIN_START, startklar=False, hinweis="")
              if erlaubt(k.get("projekt")) else k for nr, k in (stand.get("karten") or {}).items()}
    return dict(stand, karten=karten)
