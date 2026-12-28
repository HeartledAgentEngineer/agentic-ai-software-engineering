"""Lokale Aktivität auf der zuletzt geladenen Projektbelegung (#297)."""
from __future__ import annotations

from datetime import datetime, timezone
import re
import threading
import time

from .chat_anzeige import Anzeigen
from . import auftrag_chat, chat_erkennung, chat_inspektor, leitwarte_aktivitaet as la, leitwarte_bindung as lb, leitwarte_technik as lt

_PROGRAMME = {"codex": "Codex", "claude": "Claude", "agy": "Antigravity"}
_TEXTE = {**la.TEXTE, "werkzeug": "nutzt ein Werkzeug", "arbeitet": "arbeitet",
          "lesen": "liest Dateien", "review": "prüft", "pausiert": "pausiert", "beendet": "beendet"}


def gebundene_signale(projekte: set[str]) -> list[dict]:
    """Keine Chatsuche. Hermes und Helfer kommen nur aus dem regulären Boardstand."""
    if not projekte:
        return []
    ergebnis = []
    for thema, h, sid in chat_inspektor.gebundene_sitzungen():
        if (h not in _PROGRAMME or lb.projekt(thema) not in projekte
                or chat_inspektor.ist_sensibles_thema(thema)
                or not re.fullmatch(r"[a-zA-Z0-9_-]{4,150}", sid)):
            continue
        stand = chat_inspektor.agent_ausfuehrungs_status(h, sid, thema=thema)
        if not stand.get("aktiv") and stand.get("status") != "rechnet":
            if h == "codex" and stand.get("status") == "bereit" and _zeit(stand.get("zeit")):
                datei = la.protokoll_finden(h, sid)
                ergebnis.append(dict(thema=lb.projekt(thema), harness=_PROGRAMME[h], zeit=stand["zeit"],
                                     art="beendet", ruht=True, cwd=la.arbeitsordner(datei) if datei else ""))
            continue
        datei = la.protokoll_finden(h, sid)
        art = la.letzte_taetigkeit(datei) if datei else None
        zeit = stand.get("zeit", "")
        if datei:
            zeit = datetime.fromtimestamp(datei.stat().st_mtime, timezone.utc).isoformat()
        ergebnis.append(dict(thema=lb.projekt(thema), harness=_PROGRAMME[h], zeit=zeit,
                             sitzung=sid, lauf=stand.get("zeit") if h == "codex" else None,
                             cwd=la.arbeitsordner(datei) if datei else "",
                             **(art or {"art": "arbeitet"})))
    return ergebnis


def _zeit(wert) -> str:
    try:
        dt = datetime.fromisoformat(wert)
        return dt.isoformat() if dt.tzinfo else dt.replace(tzinfo=timezone.utc).isoformat()
    except (ValueError, TypeError):
        return ""


def _technisch(eintraege, projekte, namen):
    for a in la.worktree_zuordnen(eintraege, namen):
        thema = lb.projekt(a.get("thema"))
        if thema not in projekte or not a.get("bestaetigt", True):
            continue
        h = a.get("harness")
        if h not in ("Codex", "Claude", "Claude Code", "Antigravity", "Hermes"):
            continue
        art = a.get("art")
        if art not in _TEXTE:
            art = "arbeitet"
        yield dict(thema=thema, harness=h, ruht=bool(a.get("ruht")), worktree=a["worktree"], art=art, text=_TEXTE[art],
                   zeit=_zeit(a.get("zeit")), wartet_seit=_zeit(a.get("wartet_seit")))


class Signale:
    """Nur board() darf die externe Quelle anstoßen. Ein lokaler Leser für alle Clients."""

    def __init__(self, board_fn, messen=gebundene_signale, *, uhr=time.monotonic, baeume=None,
                 erkannt=lambda: [], technik=lambda: [], kandidaten=lambda: []):
        self._board_fn, self._messen, self._uhr = board_fn, messen, uhr
        self._sperre = threading.Lock()
        self._basis = None
        self._basiszeit = self._gemessen = 0.0
        self._bindung = None
        self._signale = []
        self._fehler = False
        self._abruf = ""
        self._zuletzt = {}
        self._anzeigen = Anzeigen(baeume)
        self._technik = technik       # #529: Programm, Zeit und Art für Projekte, von denen nur der technische Stand gezeigt wird
        self._erkannt = erkannt       # #444: wer in den Arbeitsordnern schreibt, auch ohne Verbindung
        self._kandidaten = kandidaten # #564: interne Sitzungskandidaten für explizite, widerrufbare Zuordnung

    def chat_anzeigen(self, aktion):
        with self._sperre:
            if self._basis is None or not isinstance(aktion, dict):
                return False
            self._bindung = None  # Beim Klick neu messen, auch innerhalb des Sekundentakts.
            return self._stand(aktion)

    def auftrag_chat_setzen(self, aktion: dict) -> dict:
        """#564: Explizite Zuordnung eines Chats zum Arbeitsauftrag setzen oder widerrufen."""
        with self._sperre:
            if self._basis is None or not isinstance(aktion, dict):
                raise auftrag_chat.AuftragChatFehler("Arbeitsstand noch nicht geladen.")
            self._bindung = None
            stand = self._stand()
            ziel = aktion.get("ziel")
            if aktion.get("loesen") is True:
                if not auftrag_chat.loesen(ziel):
                    raise auftrag_chat.AuftragChatFehler("Keine aktive Zuordnung für diesen Arbeitsauftrag.")
                self._bindung = None
                return {"ok": True, "geloest": True}
            try:
                kandidaten = list(self._kandidaten())
            except Exception:
                kandidaten = []
            plaetze = {**stand.get("belegungen", {}), **(stand.get("technik") or {}).get("belegungen", {})}
            eintrag = auftrag_chat.zuordnen(ziel, aktion.get("chat_id"), kandidaten=kandidaten, plaetze=plaetze)
            self._bindung = None
            return {"ok": True, "zugeordnet": eintrag}

    def board(self) -> dict:
        basis = self._board_fn()
        zeit = self._uhr() - (basis.get("stand_alter_s") or 0)
        with self._sperre:
            self._basis, self._basiszeit = basis, zeit
            return self._stand()

    def kurz(self) -> dict | None:
        with self._sperre:
            if self._basis is None:
                return None
            stand = self._stand()
            kurz = {k: stand[k] for k in ("belegungen", "chatstand", "stand_alter_s", "signal_abruf", "signal_fehler")}
            if "technik" in stand:
                kurz["technik"] = {"belegungen": stand["technik"]["belegungen"]}
            return kurz

    def _stand(self, aktion=None) -> dict | bool:
        basis = self._basis
        projekte = {t for t in basis.get("belegungen", {}) if re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", t)
                    and not chat_inspektor.ist_sensibles_thema(t)}
        bindung = {t: (a.get("worktree"), a.get("branch"), a.get("issue"))
                   for t, a in basis.get("belegungen", {}).items() if t in projekte}
        # Laufende Unterhaltungen auch zwischen zwei Issue-Flügen zeigen.
        frei = {w["name"][3:] for w in basis.get("worktrees", [])
                if re.fullmatch(r"wt-[a-z0-9][a-z0-9_-]{0,63}", w.get("name", ""))
                and not w.get("branch") and not chat_inspektor.ist_sensibles_thema(w["name"][3:])}
        themen = lb.signal_themen(projekte) | frei
        if self._bindung != (bindung, themen) or self._uhr() - self._gemessen >= 1:
            try:
                self._signale = self._messen(themen)
                self._fehler = False
            except Exception:
                self._signale = []
                self._fehler = True
            self._bindung, self._gemessen = (bindung, themen), self._uhr()
            self._abruf = datetime.now(timezone.utc).isoformat()
        alter = max(0.0, self._uhr() - self._basiszeit)
        namen = {w["name"] for w in basis.get("worktrees", []) if w.get("name") and w.get("branch") != "main"}
        messung = list(_technisch(self._signale, themen, namen))
        aktiv = [a for a in messung if not a["ruht"] and a["thema"] in lb.signal_themen(projekte)]
        chats = [dict(thema=a["thema"], harness=a["harness"], zeit=a["zeit"], text=a["text"], ruht=a["ruht"])
                 for a in messung if a["thema"] in frei and a["thema"] not in projekte
                 and a["worktree"] in ("", "wt-" + a["thema"]) and a["zeit"] and alter <= 60]
        def standzeit(a):
            return datetime.fromisoformat(a["zeit"])

        chats.sort(key=standzeit, reverse=True)
        # Die langsamere Quelle liefert nur technische Helfer- und Hermes-Signale mit Originalzeit.
        for a in basis.get("aktivitaet", []):
            if a.get("harness") not in (*_PROGRAMME.values(), "Claude Code", "Hermes"):
                continue
            if a.get("worker") or a.get("harness") == "Hermes":
                if lb.projekt(a.get("thema")) in projekte:
                    art = a.get("art") if a.get("art") in _TEXTE else "arbeitet"
                    aktiv.append(dict(thema=a["thema"], harness=a["harness"], art=art, text=_TEXTE[art],
                                      zeit=_zeit(a.get("zeit")), wartet_seit=_zeit(a.get("wartet_seit")),
                                      worker=bool(a.get("worker")), worktree=a.get("worktree", "")))
        fehler = [f for f in basis.get("fehler", []) if not str(f).startswith("aktivitaet:")]
        if self._fehler:
            fehler.append("Lokale Messung unvollständig")
        stand = dict(basis, aktivitaet=aktiv, stand_alter_s=round(alter, 1), signal_abruf=self._abruf,
                     signal_fehler=self._fehler, fehler=fehler)
        stand["belegungen"] = {k: v for k, v in lb.belegungen(stand).items() if k in projekte}
        stand["chatstand"] = chats
        ok = self._anzeigen.anwenden(stand, messung, self._signale, self._uhr(), aktion)
        if aktion is not None:
            return ok
        self._erkannte_eintragen(stand["belegungen"])
        try:
            kandidaten = list(self._kandidaten())
        except Exception:
            kandidaten = []
        gelandet_branches = {p.get("branch", "") for p in basis.get("gelandet") or [] if p.get("branch")}
        gelandet_branches |= {p.get("branch", "") for p in (basis.get("technik") or {}).get("gelandet") or [] if p.get("branch")}
        auftrag_chat.anwenden(stand["belegungen"], kandidaten, gelandet_branches=gelandet_branches, veraltet=alter > 60)
        if basis.get("technik"):
            try:
                chats = self._technik()
            except Exception:  # Ohne Erkennung bleibt der reine Git-Stand.
                chats = []
            technik_plaetze = lt.belegungen(basis["technik"], basis.get("issues") or [], chats, alter > 60)
            auftrag_chat.anwenden(technik_plaetze, kandidaten, gelandet_branches=gelandet_branches, veraltet=alter > 60)
            stand["technik"] = dict(basis["technik"], belegungen=technik_plaetze)
        zuletzt = {}
        for thema, platz in stand["belegungen"].items():
            schluessel = bindung[thema]
            alt = self._zuletzt.get(schluessel)
            if platz["status"] == "aktiv" and _zeit(platz.get("zeit")):
                # #343: technischer Chatname (Thema des Chats) nur, wenn er vom Projekt abweicht - keine Sitzungskennung
                alt = {"harness": platz["harness"], "zeit": platz["zeit"], "ruht": False,
                       **({"quelle": platz["quelle"]} if platz.get("quelle") and platz["quelle"] != thema else {})}
            elif platz["status"] == "unbekannt" and alt and platz["worktree"]:
                ende = [a for a in messung if a["ruht"] and a["zeit"]
                        and (a["worktree"] == platz["worktree"] or (not a["worktree"] and platz["issue"]))
                        and (a["thema"] == thema or (lb._CHAT_PROJEKTE.get(a["thema"]) == thema
                             and a["thema"] not in projekte and platz["issue"]))]
                if (len(ende) == 1 and ende[0]["harness"] == alt["harness"]
                        and standzeit(ende[0]) >= standzeit(alt)):
                    alt = dict({k: ende[0][k] for k in ("harness", "zeit", "ruht")},
                               **({"quelle": ende[0]["thema"]} if ende[0]["thema"] != thema else {}))
            neu = platz.pop("_schrieb", None)
            if neu and (not alt or standzeit(neu) > standzeit(alt)):
                alt = neu
            z_zugeordnet = platz.get("zuletzt") if (platz.get("zugeordnet") or {}).get("ruht") else None
            if z_zugeordnet and (not alt or standzeit(z_zugeordnet) >= standzeit(alt)):
                alt = z_zugeordnet
            if alt and platz["worktree"]:
                zuletzt[schluessel] = platz["zuletzt"] = alt
        self._zuletzt = zuletzt
        return stand

    def _erkannte_eintragen(self, plaetze) -> None:
        """#444: Arbeitet kein verbundener Chat, zeigt der Platz den, der im Ordner schreibt. Nur Anzeige, kein Versand."""
        try:
            liste = self._erkannt()
        except Exception:  # Ohne Erkennung bleibt die bisherige Anzeige.
            return
        for thema, platz in plaetze.items():
            e = chat_erkennung.fuer_ordner(liste, platz.get("worktree", ""))
            if not e:
                continue
            fremd = lb.projekt(e["thema"]) != thema
            quelle = {"quelle": e["thema"]} if e["thema"] and fremd else {}
            # Ohne Verbindung mit diesem Projekt lässt sich der Chat anbieten. Der Verweis enthält keine Sitzungskennung.
            if fremd:
                platz["erkannt"] = {"id": chat_erkennung.kennung(e["harness"], e["sitzung"]), "harness": e["harness"], **quelle}
            if e["aktiv"] and platz["status"] == "unbekannt" and _zeit(e["zeit"]):
                art = e.get("art") if e.get("art") in _TEXTE else "arbeitet"
                platz.update(status="aktiv", nur_anzeige=True, harness=e["harness"], zeit=_zeit(e["zeit"]), art=art,
                             text=_TEXTE[art], wartet_seit=_zeit(e.get("wartet_seit")), **quelle)
            elif _zeit(e["geschrieben"]):
                platz["_schrieb"] = {"harness": e["harness"], "zeit": _zeit(e["geschrieben"]), "ruht": True, **quelle}
