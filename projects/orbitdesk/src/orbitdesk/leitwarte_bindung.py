"""#282 · Belegung aus bestätigten, technischen Board-Daten. Keine Chat-Inhalte."""
from __future__ import annotations

import json
import re
from typing import Any


def projekt(name: str) -> str:
    name = str(name or "").strip().lower()
    return "personal-ai-agent" if name in {"personal-ai", "personal_ai_agent"} else name


# Chats, deren Thema anders heißt als das Projekt, an dem sie arbeiten.
_CHAT_PROJEKTE = {"weiterbildung": "examtrainer", "readfree-mobile": "readfree"}


def chat_projekt(thema: str) -> str:
    """Projekt eines Chat-Themas, auch wenn der Chat anders heißt (#594)."""
    name = projekt(thema)
    return _CHAT_PROJEKTE.get(name, name)


def chat_thema(ziel: str, themen: list[str]) -> str:
    """Zuständiges Thema eines Projekts. Gibt es keines, der Projektname: Der Start legt es dann an. Leer = mehrdeutig."""
    passend = [t for t in themen if projekt(t) == ziel] or [t for t in themen if chat_projekt(t) == ziel]
    return passend[0] if len(passend) == 1 else "" if passend else ziel


def zuordnung(issue: dict, lokal: dict[int, str]) -> tuple[str, str]:
    """Nur ausdrückliche Angaben. Widersprüche nie durch Priorisierung verdecken."""
    namen = [projekt(label.split(":", 1)[1]) for label in issue.get("labels") or []
             if isinstance(label, str) and label.lower().startswith("projekt:")]
    mehrfach = len(namen) > 1
    nr = issue.get("nummer")
    if nr in lokal:
        namen.append(projekt(lokal[nr]))
    if not namen:
        return "", "Ohne Projekt"
    if mehrfach or len(set(namen)) != 1 or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", namen[0]):
        return "", "Zuordnung prüfen"
    return namen[0], ""


def etikett(issue: dict) -> str:
    return zuordnung(issue, {})[0]


def arbeitsplatz(thema: str, baeume: list[dict]) -> str:
    """Nur ein stehender wt-<projekt> ist eine Startfreigabe. Fremde Belegung zählt mit."""
    ziel = chat_projekt(thema)
    def gehoert(w):
        name = str(w.get("name") or "").lower()
        return name.startswith("wt-") and projekt(name[3:]) == ziel
    treffer = [w for w in baeume if gehoert(w) or projekt(w.get("projekt")) == ziel]
    if len(treffer) > 1:
        return "Mehrere Arbeitskopien. Zuordnung prüfen."
    if not treffer or not gehoert(treffer[0]):
        return "Feste Arbeitskopie fehlt."
    baum = treffer[0]
    if baum.get("gesperrt") or baum.get("branch") not in ("", "main", "detached"):
        if baum.get("gesperrt"):
            return f"{thema} ist gerade gesperrt. Kein zweiter Start."
        return f"{thema} ist noch in Arbeit: {baum['branch']} liegt im Arbeitsordner. Kein zweiter Start."
    return ""


def _listen_hinweis(fehler: list) -> str:
    """Verständlicher Grund, warum die Issue-Liste nicht frisch ist (#357)."""
    art = next((str(f).partition(":")[2].strip() for f in fehler if str(f).startswith("issues:")), None)
    if art is None:
        return ""
    grund = {"TimeoutExpired": "GitHub antwortet nicht rechtzeitig", "TimeoutError": "GitHub antwortet nicht rechtzeitig",
             "FileNotFoundError": "Das GitHub-Programm gh fehlt"}.get(art, "Die GitHub-Abfrage ist gescheitert")
    return grund + ". Neuer Versuch läuft automatisch."


STARTHINWEIS = ("Diese Liste ist nicht ganz aktuell. Starten geht trotzdem: "
                "Der Agent prüft zuerst, was am Issue noch offen ist.")


def issue_stand(board: dict) -> dict:
    """Karten, Zahlen und Startfreigabe stammen aus demselben lokalen Stand."""
    from . import chat_inspektor, folgestart, issue_thema, projekt_folge

    lokal = issue_thema.laden()
    themen = [t["thema"] for t in board.get("themen") or [] if isinstance(t, dict) and t.get("thema")]
    fehler = board.get("fehler") or []
    # #367: Ein alter Stand ist nur ein Hinweis. Gesperrt bleibt, wenn die Belegung nicht prüfbar ist.
    baum_unklar = any(str(f).startswith("worktrees:") for f in fehler)
    alt = any(str(f).startswith(("issues:", "Reihenfolge")) for f in fehler) or (board.get("stand_alter_s") or 0) > 60
    karten, gruppen, ohne = {}, {}, 0
    voll = projekt_folge.sperren(board)      # #200: Grenze für gleichzeitig arbeitende Projekte
    for i in board.get("issues") or []:
        ziel, grund = zuordnung(i, lokal)
        thema = chat_thema(ziel, themen) if ziel else ""
        if ziel:
            gruppen[ziel] = gruppen.get(ziel, 0) + 1
            if folgestart.sperrt((board.get("folgestarts") or {}).get(ziel)):
                grund = "Folgeauftrag vorgemerkt. Kein zweiter Start."
            elif baum_unklar:
                grund = ("Weiter offen. Ob der Arbeitsplatz frei ist, lässt sich gerade nicht prüfen. "
                         "Neuer Versuch läuft automatisch.")
            elif chat_inspektor.ist_sensibles_thema(ziel) or chat_inspektor.ist_sensibles_thema(thema):
                grund = "Sensibles Projekt. Start nur direkt im zuständigen Chat."
            elif not thema:
                grund = "Kein eindeutiges Chat-Thema."
            else:
                grund = arbeitsplatz(ziel, board.get("worktrees") or []) or voll(ziel)
        else:
            ohne += 1
        karten[str(i.get("nummer"))] = dict(projekt=ziel, thema=thema, grund=grund, startklar=not grund,
                                              hinweis=STARTHINWEIS if alt and not grund else "")
    return dict(gesamt=sum(gruppen.values()) + ohne, ohne=ohne, projekte=gruppen, karten=karten,
                verfuegbar=not any(str(f).startswith("issues:") for f in fehler),
                stand_zeit=board.get("issues_zeit") or "", hinweis=_listen_hinweis(fehler))


def signal_themen(projekte):
    return projekte | {t for t, ziel in _CHAT_PROJEKTE.items() if ziel in projekte and t not in projekte}


def belegungen(board: dict) -> dict[str, dict[str, Any]]:
    """Ein Arbeitszweig reserviert das Projekt. Nur eine eindeutige Sitzung liefert Farbe."""
    from . import issue_thema
    lokal = issue_thema.laden()
    zweige = [w for w in board.get("worktrees") or [] if w.get("branch") not in
              (None, "", "main", "detached") and w.get("projekt")]
    aktiv = board.get("aktivitaet") or []
    prs = board.get("prs") or []
    result = {}
    for thema in sorted({projekt(w["projekt"]) for w in zweige}):
        baeume = [w for w in zweige if projekt(w["projekt"]) == thema]
        w = baeume[0] if len(baeume) == 1 else {}
        name, branch = w.get("name", ""), w.get("branch", "")
        suffix = re.search(r"-(\d+)$", branch)
        issue = next((i for i in board.get("issues") or []
                      if suffix and i.get("nummer") == int(suffix[1]) and zuordnung(i, lokal)[0] == thema), None)
        treffer = [p for p in prs if branch and p.get("branch") == branch
                   and projekt(p.get("projekt")) == thema]
        kandidaten = []
        for a in aktiv:
            quelle = projekt(a.get("thema"))
            if not a.get("bestaetigt", True) or not a.get("harness") or a.get("ruht"):
                continue
            if quelle == thema:
                kandidaten.append(a)
            elif (issue and not a.get("worker") and name == "wt-" + thema
                  and _CHAT_PROJEKTE.get(quelle) == thema
                  and not any(projekt(b["projekt"]) == quelle for b in zweige)
                  and a.get("worktree") in (None, "", name)):
                kandidaten.append(dict(a, nur_anzeige=True))
        veraltet = (board.get("stand_alter_s") or 0) > 60
        helfer = [{k: a.get(k, "") for k in ("harness", "art", "zeit", "text", "wartet_seit")}
                  for a in kandidaten if a.get("worker") and issue and not veraltet
                  and (not a.get("worktree") or a.get("worktree") == name)]
        kandidaten = [a for a in kandidaten if not a.get("worker")]
        exakt = [a for a in kandidaten if name and a.get("worktree") == name]
        # Hauptordner-Chats nur bei genau einem Projektlauf und einer eindeutigen Issue-Bindung.
        passend = exakt or [a for a in kandidaten if not a.get("worktree") and issue]
        konflikt = len(baeume) != 1 or len(passend) > 1 or len(treffer) > 1
        a = passend[0] if len(passend) == 1 and not konflikt and name else {}
        result[thema] = dict(worktree=name, branch=branch, issue=issue["nummer"] if issue else None,
                             pr=treffer[0].get("nummer") if len(treffer) == 1 else None,
                             status="mehrdeutig" if konflikt else "veraltet" if veraltet else "aktiv" if a else "unbekannt",
                             worker=helfer, nur_anzeige=bool(a.get("nur_anzeige")), harness="" if veraltet else a.get("harness", ""), art=a.get("art", ""), zeit=a.get("zeit", ""),
                             text=a.get("text", ""), thema=thema, wartet_seit=a.get("wartet_seit", ""),
                             # #343: technischer Chatname, wenn ein Chat eines anderen Themas angezeigt wird
                             **({"quelle": a.get("thema", "")} if a.get("nur_anzeige") else {}))
    return result


def startsperre(thema: str, nummer: int | None = None) -> str:
    """Direkt vor dem Versand ohne Board-Cache die Zuordnung und Git erneut lesen."""
    from . import folgestart, issue_thema, leitwarte_daten as ld

    try:
        if folgestart.sperrt(folgestart.status().get(chat_projekt(thema))):
            return "Folgeauftrag vorgemerkt. Kein zweiter Start."
        repo = ld.repo_wurzel()
        if grund := arbeitsplatz(thema, ld.worktrees_lesen(repo)):
            return grund
        if not nummer:
            return "Issue-Nummer fehlt. Kein Start."
        roh = json.loads(ld._ausfuehren(["gh", "issue", "view", str(nummer),
                                        "--json", "number,state,labels"], repo))
        issue = dict(nummer=roh["number"], labels=[l["name"] for l in roh["labels"]])
        if (roh["state"] != "OPEN" or issue["nummer"] != nummer
                or zuordnung(issue, issue_thema.laden())[0] != chat_projekt(thema)):
            return "Issue geschlossen oder Projekt geändert. Kein Start."
    except Exception:  # Keine privaten Pfade oder GitHub-Fehler an den Browser geben.
        return "Issue oder Arbeitsbaum nicht prüfbar. Kein Start."
    return ""
