"""Temporäre Anzeige eines ausdrücklich gewählten Projektchats. Keine Steuerrechte."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone


@dataclass(frozen=True)
class Wahl:
    ziel: dict
    quelle: str
    harness: str
    beleg: tuple
    bis: float


def passt(platz, ziel):
    if not isinstance(ziel, dict) or platz.get("status") != "unbekannt":
        return False
    for feld in ("thema", "branch", "worktree"):
        wert = platz.get(feld)
        if not isinstance(wert, str) or not wert or wert != ziel.get(feld):
            return False
    a, b = platz.get("issue"), ziel.get("issue")
    return type(a) is int and type(b) is int and a > 0 and a == b


def _frisch(zeit):
    if not zeit:
        return False
    alter = datetime.now(timezone.utc) - datetime.fromisoformat(zeit)
    return -5 <= alter.total_seconds() <= 300


class Anzeigen:
    """Nur unter der Sperre von Signale aufrufen. Neustart leert alle Zuordnungen."""

    def __init__(self, baeume=None):
        self._baeume = baeume
        self._aktiv = {}
        self._angebote = {}

    def anwenden(self, stand, messung, intern, jetzt, aktion=None):
        plaetze = stand["belegungen"]
        chats = stand["chatstand"]
        if (stand["signal_fehler"] or stand["stand_alter_s"] > 60 or
                any(str(f).startswith(("issues:", "worktrees:")) for f in stand["fehler"])):
            self._aktiv.clear()
            self._angebote.clear()
            return False

        if self._baeume and (self._aktiv or aktion):
            def zweige(liste):
                return sorted((w["name"], w.get("branch", ""), bool(w.get("gesperrt")))
                              for w in liste if w["name"].startswith("wt-"))
            try:
                aktuell = zweige(self._baeume()) == zweige(stand["worktrees"])
            except Exception:
                aktuell = False
            if not aktuell:
                self._aktiv.clear()
                self._angebote.clear()
                return False

        def kandidat(chat):
            thema, h = chat["thema"], chat["harness"]
            if chat["ruht"] or not _frisch(chat["zeit"]) or thema in plaetze:
                return None
            if any(p.get("nur_anzeige") and p["status"] == "aktiv" and p["harness"] == h
                   and p["zeit"] == chat["zeit"] for p in plaetze.values()):
                return None
            treffer = [a for a in intern if a.get("thema") == thema and a.get("harness") == h]
            if len(treffer) != 1 or h not in ("Codex", "Claude", "Claude Code", "Antigravity"):
                return None
            a = treffer[0]
            if not a.get("sitzung") or a.get("worker") or not a.get("bestaetigt", True):
                return None
            return a["sitzung"], a.get("lauf")

        angebote = {}
        for chat in chats:
            beleg = kandidat(chat)
            if beleg:
                key = chat["thema"], chat["harness"]
                alt = self._angebote.get(key)
                zeit = alt[1] if alt and alt[0] == beleg else chat["zeit"]
                angebote[key] = (beleg, zeit)
                chat["angebot_seit"] = zeit
        ok = False
        if isinstance(aktion, dict) and isinstance(aktion.get("ziel"), dict):
            ziel = aktion["ziel"]
            thema = ziel.get("thema")
            if (not isinstance(thema, str) or set(ziel) != {"thema", "issue", "branch", "worktree"}
                    or not passt(plaetze.get(thema, {}), ziel)):
                return False
            if set(aktion) == {"ziel", "loesen"} and aktion["loesen"] is True:
                wahl = self._aktiv.get(thema)
                if wahl and wahl.ziel == ziel:
                    del self._aktiv[thema]
                    ok = True
            elif (set(aktion) == {"ziel", "quelle", "harness", "zeit"}
                  and all(isinstance(aktion[k], str) for k in ("quelle", "harness", "zeit"))):
                key = aktion["quelle"], aktion["harness"]
                neu = angebote.get(key)
                if (neu and self._angebote.get(key) == (neu[0], aktion["zeit"])
                        and thema not in self._aktiv and not any(w.quelle == key[0] for w in self._aktiv.values())):
                    self._aktiv[thema] = Wahl(dict(ziel), *key, neu[0], jetzt + 3600)
                    ok = True
        self._angebote = angebote
        for thema, wahl in list(self._aktiv.items()):
            platz = plaetze.get(thema, {})
            neu = angebote.get((wahl.quelle, wahl.harness))
            if (not passt(platz, wahl.ziel) or not neu or neu[0] != wahl.beleg or jetzt >= wahl.bis
                    or any(p.get("branch") == wahl.ziel["branch"] for p in stand.get("gelandet", []))):
                del self._aktiv[thema]
                if aktion and aktion.get("ziel") == wahl.ziel:
                    ok = False
                continue
            a = next(a for a in messung if a["thema"] == wahl.quelle and a["harness"] == wahl.harness)
            platz.update(status="aktiv", quelle=wahl.quelle, nur_anzeige=True,
                         **{k: a[k] for k in ("harness", "zeit", "art", "text", "wartet_seit")})
            chats[:] = [c for c in chats if (c["thema"], c["harness"]) != (wahl.quelle, wahl.harness)]
        for chat in chats:
            chat["waehlbar"] = ((chat["thema"], chat["harness"]) in angebote
                                and not any(w.quelle == chat["thema"] for w in self._aktiv.values()))
        return ok
