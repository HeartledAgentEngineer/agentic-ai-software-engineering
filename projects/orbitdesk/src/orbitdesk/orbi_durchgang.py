"""Mit Orbi Issues und Pull Requests durchgehen (#439): vorlesen, „passt das so?“, weiter. Geändert wird erst nach „Ja“.

Alles läuft ohne Sprachmodell. Der gelesene Text geht nur an die Anzeige und die Sprachausgabe. Geschrieben wird über
`beschreibung.speichern` (nie über eine fremde Änderung hinweg) und `issue_reihenfolge.verschieben` (nur lokal).
"""
from __future__ import annotations

import re
from typing import Any, Callable

from . import beschreibung, chat_inspektor, issue_reihenfolge, issue_thema, leitwarte_bindung, leitwarte_technik, orbi_aufgabe, orbi_ueberblick as ou

KURZ, LANG = 260, 1500
RUHE_S = 15 * 60                # so lange wartet ein Durchgang auf das nächste Wort
ENTWURF_S = 5 * 60
NAME = {"issue": "Issue", "pr": "Pull Request"}

_ART_PR = re.compile(r"\b(?:pull[ -]?requests?|prs?|landereihe)\b")
_ART_ISSUE = re.compile(r"\b(?:issues?|aufgaben|tickets?)\b")
_DURCH = re.compile(r"\b(?:durch|durchgehen|durchgehst|durchsprechen|nacheinander|der reihe nach)\b")
_BEGINN = re.compile(r"(?:bitte |jetzt |komm |kannst du |können wir |wollen wir |ich (?:will|möchte|würde gern) )*"
                     r"(?:mit mir |mir |mal )*(?:geh|gehe|gehen|lass|lasst|lies|sprich|die|alle|das|pull|prs|issues|aufgaben)\b")
_ZEIG = re.compile(r"(?:bitte )?(?:zeige?|öffne|lies)(?: mir)?(?: mal)?(?: bitte)?(?: (?:das|den|die))?(?: (?P<art>issue|aufgabe|ticket|pull request|pr))?"
                   r" #?(?P<nr>\d{1,6})(?: (?:vor|an))?")
_BEI = re.compile(r"\s*(?:(?:hey |hallo )?orbi,?\s+)?(?:bitte\s+)?(?:schreibe?|ergänze?|notiere?|füge?|hänge?)(?:\s+(?:mal|bitte|noch))*\s+(?:bei|zu|in|an)\s+(?:dem\s+|der\s+)?"
                  r"(?:(?:issue|aufgabe|ticket|nummer)\s+)?#?(?P<nr>\d{1,6})(?:\s+(?:noch|bitte))*(?:\s+(?:dazu|hinzu|an))?\s*[:,]?\s+(?P<neu>.+)", re.I | re.S)
_VON = re.compile(r"\b(?:von|für|bei|aus|in|zu) (?:dem |der |das )?(?:projekt )?(?P<name>[\w-]+(?: [\w-]+)?)")
_WEITER = re.compile(r"(?:(?:ja|gut|okay|ok|genau|prima|bitte|das passt|passt|so|alles klar|weiter|überspringen|(?:das |der |zum )?nächste[nrs]?)(?: |$))+")
_ZURUECK = frozenset({"zurück", "noch mal zurück", "das vorige", "vorheriges", "eins zurück"})
_NOCHMAL = frozenset({"nochmal", "noch mal", "noch einmal", "wiederholen", "bitte wiederholen"})
_GANZ = frozenset({"mehr", "ganz vorlesen", "lies alles", "alles vorlesen", "lies alles vor", "lies den ganzen text", "mehr dazu", "erzähl mehr"})
_ENDE = frozenset({"stopp", "stop", "ende", "genug", "aufhören", "schluss", "fertig", "das reicht", "reicht", "abbrechen", "beenden"})
_TITEL = re.compile(r"\s*(?:bitte )?(?:(?:ändere?|setze?|mache?)\s+(?:den\s+|die\s+)?(?:titel|überschrift)\s+(?:in|auf|zu|um in)|(?:der\s+)?(?:neuer\s+)?titel(?:\s+(?:ist|lautet))?)"
                    r"[:,]?\s+(?P<neu>.+)", re.I | re.S)
_DAZU = re.compile(r"\s*(?:bitte\s+)?(?:ergänze?|füge?\s+(?:noch\s+)?hinzu|schreibe?\s+(?:noch\s+)?dazu|hänge?\s+(?:noch\s+)?an)[:,]?\s+(?P<neu>.+)", re.I | re.S)
_ERSETZE = re.compile(r"\s*(?:bitte\s+)?ersetze?\s+(?P<alt>.+?)\s+durch\s+(?P<neu>.+)", re.I | re.S)
_FOLGE = re.compile(r"(?:bitte )?(?:(?:nimm|mach|zieh|schieb|setz)e? )?(?:das |die |es )?(?:bitte )?"
                    r"(?P<wohin>als erstes|als nächstes|ganz nach (?:vorne?|oben)|nach (?:vorne?|oben|unten|hinten)|ans ende|ganz nach (?:unten|hinten))(?: setzen| schieben| ziehen)?")


def wunsch(text: str, board: dict[str, Any]) -> dict[str, Any] | None:
    """Beginn eines Durchgangs oder ein einzelnes Issue/PR. `fehler` statt eines geratenen Projekts."""
    norm = ou._norm(text)
    dazu = _BEI.fullmatch(text)
    if dazu:
        passend = [p for p in _punkte(board, "issue") if p["nummer"] == int(dazu["nr"])]
        return {"punkte": passend, "dazu": dazu["neu"]} if passend else {"fehler": f"#{dazu['nr']} finde ich unter den offenen Aufgaben nicht."}
    treffer = _ZEIG.fullmatch(norm)
    if treffer:
        nr = int(treffer["nr"])
        art = "pr" if (treffer["art"] or "").startswith("p") else "issue" if treffer["art"] else ""
        passend = [p for p in _punkte(board, art) if p["nummer"] == nr]
        if len(passend) == 1:
            return {"punkte": passend}
        return {"fehler": f"#{nr} finde ich unter den offenen Aufgaben und Pull Requests nicht."}
    pr, issue = _ART_PR.search(norm), _ART_ISSUE.search(norm)
    if not (_DURCH.search(norm) and (pr or issue) and _BEGINN.match(norm)):
        return None
    punkte, wo = _punkte(board, "pr" if pr and not issue else "issue" if issue and not pr else ""), ""
    genannt = _VON.search(norm)
    if genannt:
        gesagt, ziel = genannt["name"], []
        for name in (gesagt, gesagt.split()[0]):
            ziel = ziel or [p for p in ou.projekte(board) if ou._schluessel(p) == ou._schluessel(name)]
        if len(ziel) != 1:
            return {"fehler": "Welches Projekt meinst du? Ich kenne " + ", ".join(ou.projekte(board)[:8]) + "."}
        wo = ziel[0]
        punkte = [p for p in punkte if p["projekt"] == wo]
    return {"punkte": punkte} if punkte else {"fehler": "Dort ist gerade nichts offen" + (f" ({wo})." if wo else ".")}


def _punkte(board: dict[str, Any], art: str) -> list[dict[str, Any]]:
    """Erst die Pull Requests, dann die Issues je Projekt in der eingestellten Reihenfolge. Sensible fehlen."""
    prs = [{"art": "pr", "nummer": p.get("nummer"), "projekt": str(p.get("projekt") or "")} for p in board.get("prs") or []]
    lokal, issues = issue_thema.laden(), []
    folge = {n: i for liste in issue_reihenfolge.lesen(board).values() for i, n in enumerate(liste, 1)}
    for i in board.get("issues") or []:
        if any(chat_inspektor.ist_sensibles_thema(p) and not leitwarte_technik.erlaubt(p) for p in orbi_aufgabe.label_projekte(i)):
            continue
        issues.append({"art": "issue", "nummer": i.get("nummer"), "projekt": str(leitwarte_bindung.zuordnung(i, lokal)[0] or "")})
    issues.sort(key=lambda p: (p["projekt"], folge.get(p["nummer"], 0)))
    alle = [*(prs if art != "issue" else []), *(issues if art != "pr" else [])]
    return [p for p in alle if type(p["nummer"]) is int
            and not (p["projekt"] and chat_inspektor.ist_sensibles_thema(p["projekt"]) and not leitwarte_technik.erlaubt(p["projekt"]))]


def _klartext(text: str, grenze: int) -> str:
    """Vorlesbar: ohne Auszeichnung, Links und Kästchen."""
    text = re.sub(r"```.*?```", " ", text, flags=re.S)
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"https?://\S+", "", text)
    zeilen = [re.sub(r"^\s*(?:[-*+]\s*(?:\[[ xX]\]\s*)?|#+\s*|>\s*|\d+[.)]\s+)", "", z).replace("**", "").replace("`", "").strip()
              for z in text.split("\n")]
    voll = " ".join(z if z[-1] in ".:!?" else z + "." for z in zeilen if z)
    if len(voll) <= grenze:
        return voll
    kurz = voll[:grenze]
    ende = max(kurz.rfind(z) for z in (". ", "! ", "? "))
    return kurz[:ende + 1] if ende > 60 else kurz.rsplit(" ", 1)[0] + " …"


def _zeilenrest(text: str) -> str:
    return text.strip().strip("„“\"'").strip()


class Durchgang:
    """Ein laufender Durchgang. Der Aufrufer hält die Sitzungssperre."""

    def __init__(self, punkte: list[dict[str, Any]], *, lesen: Callable[..., dict], speichern: Callable[..., dict], jetzt: float) -> None:
        self.punkte, self.i, self._lesen, self._speichern = punkte, 0, lesen, speichern
        self.stand: dict[str, Any] | None = None
        self.entwurf: dict[str, Any] | None = None
        self.zeit = jetzt

    @property
    def punkt(self) -> dict[str, Any]:
        return self.punkte[self.i]

    def zeigen(self) -> dict[str, Any]:
        """Was gerade auf den Bildschirm gehört. Ein Entwurf wird mitgezeigt, bevor er gespeichert ist."""
        entwurf = self.entwurf if self.entwurf and "titel" in self.entwurf else None
        return {**self.punkt, "titel": (self.stand or {}).get("titel", ""),
                **({"entwurf": {k: entwurf[k] for k in ("titel", "text")}} if entwurf else {})}

    def vorlesen(self, grenze: int = KURZ) -> str:
        p, n = self.punkt, len(self.punkte)
        self.entwurf = None
        try:
            self.stand = self._lesen(p["art"], p["nummer"])
        except Exception:  # noqa: BLE001 - ein nicht lesbarer Eintrag beendet den Durchgang nicht
            self.stand = None
            return f"{NAME[p['art']]} #{p['nummer']} ließ sich gerade nicht lesen." + (" Sag „weiter“ oder „nochmal“." if n > 1 else "")
        kopf = (f"{self.i + 1} von {n}: " if n > 1 else "") + f"{NAME[p['art']]} #{p['nummer']}: {self.stand['titel'].rstrip('.')}."
        text = self.stand["text"]
        offen, fertig = len(re.findall(r"^\s*[-*+] \[ \]", text, re.M)), len(re.findall(r"^\s*[-*+] \[[xX]\]", text, re.M))
        schritte = f"{fertig} von {offen + fertig} Punkten sind abgehakt." if offen + fertig else ""
        return "\n".join(t for t in (kopf, _klartext(text, grenze) or "Noch keine Beschreibung.", schritte, "Passt das so?") if t)

    def antwort(self, text: str, board: dict[str, Any], ja: bool, nein: bool) -> tuple[str, bool] | None:
        """(Antwort, läuft weiter) oder None, wenn der Satz nichts mit dem Durchgang zu tun hat."""
        norm = ou._norm(text)
        if self.entwurf is not None:
            if ja:
                return self._sichern(board), True
            if nein:
                self.entwurf = None
                return "Verworfen, es bleibt wie es war. Passt der Rest so?", True
        if norm in _ENDE or nein and self.entwurf is None and norm != "nein":
            return "Okay, wir hören hier auf.", False
        if norm == "nein":
            return "Was soll ich ändern? Sag zum Beispiel „ergänze …“, „ersetze … durch …“, „Titel: …“ oder „nach oben“.", True
        if _WEITER.fullmatch(norm) and norm != "so":
            if self.i + 1 >= len(self.punkte):
                return ("Das war der letzte Punkt. Wir sind durch." if len(self.punkte) > 1 else "Gut, dann bleibt es so."), False
            self.i += 1
            return self.vorlesen(), True
        if norm in _ZURUECK:
            self.i = max(0, self.i - 1)
            return self.vorlesen(), True
        if norm in _NOCHMAL or norm in _GANZ:
            return self.vorlesen(LANG if norm in _GANZ else KURZ), True
        geaendert = self._aendern(text, norm, board)
        if geaendert is None:
            self.entwurf = None      # ein anderer Satz: ein späteres „ja“ speichert nichts Altes
            return None
        return geaendert, True

    def _aendern(self, text: str, norm: str, board: dict[str, Any]) -> str | None:
        folge = _FOLGE.fullmatch(norm)
        if folge:
            return self._folge(folge["wohin"], board)
        treffer = {k: m.fullmatch(text) for k, m in (("ersetze", _ERSETZE), ("titel", _TITEL), ("dazu", _DAZU))}
        art = next((k for k, m in treffer.items() if m), None)
        if art is None:
            return None
        if self.stand is None:
            return "Den Text konnte ich nicht lesen, deshalb ändere ich nichts. Sag „nochmal“."
        neu = _zeilenrest(treffer[art]["neu"])
        titel, body = self.stand["titel"], self.stand["text"]
        if self.entwurf and "titel" in self.entwurf:      # mehrere Änderungen vor einem „ja“
            titel, body = self.entwurf["titel"], self.entwurf["text"]
        verworfen = " Der Vorschlag davor ist verworfen." if self.entwurf else ""
        self.entwurf = None      # #520: misslingt die Änderung, speichert ein späteres „ja“ nicht den alten Entwurf
        if not neu:
            return "Ich habe keinen Text verstanden." + verworfen
        if art == "titel":
            titel, was = neu.rstrip("."), f"Neuer Titel: „{neu.rstrip('.')}“."
        elif art == "dazu":
            neu = neu[0].upper() + neu[1:]
            body, was = (body.rstrip() + "\n\n" + neu).strip(), f"Am Ende ergänze ich: „{neu}“."
        else:
            alt, neu = _zeilenrest(treffer[art]["alt"]), neu.rstrip(".")
            stellen = [m.span() for m in re.finditer(re.escape(alt), body, re.I)]
            im_titel = [m.span() for m in re.finditer(re.escape(alt), titel, re.I)]
            if not alt or len(stellen) + len(im_titel) != 1:
                return f"„{alt}“ steht dort " + ("nicht" if not stellen + im_titel else "mehrmals") + ". Sag mir bitte die Stelle genauer." + verworfen
            if stellen:
                a, b = stellen[0]
                body = body[:a] + neu + body[b:]
            else:
                a, b = im_titel[0]
                titel = titel[:a] + neu + titel[b:]
            was = f"Aus „{alt}“ wird „{neu}“."
        self.entwurf = {"titel": titel, "text": body}
        return f"{was} Das ist danach öffentlich auf GitHub lesbar. Soll ich speichern?"

    def _folge(self, wohin: str, board: dict[str, Any]) -> str:
        p = self.punkt
        if p["art"] != "issue":
            return "Die Reihenfolge gibt es nur für Issues. Pull Requests landen nach der Landereihe."
        liste = issue_reihenfolge.lesen(board).get(p["projekt"], [])
        if p["nummer"] not in liste:
            return "Dieses Issue ist schon in Arbeit oder ohne Projekt, es hat keinen Platz in der Reihe."
        i, rest = liste.index(p["nummer"]), [n for n in liste if n != p["nummer"]]
        ganz = wohin.startswith(("als", "ganz", "ans"))
        hoch = wohin.startswith("als") or any(w in wohin for w in ("vorn", "oben"))
        platz = 0 if ganz and hoch else len(rest) if ganz else max(0, i - 1) if hoch else min(len(rest), i + 1)
        if platz == i:
            return "Dort steht es schon."
        self.entwurf = {"vor": rest[platz] if platz < len(rest) else None, "liste": liste}
        return f"#{p['nummer']} kommt in {p['projekt']} von Platz {i + 1} auf Platz {platz + 1}. Soll ich das speichern?"

    def _sichern(self, board: dict[str, Any]) -> str:
        entwurf, p = self.entwurf or {}, self.punkt
        self.entwurf = None
        if "liste" in entwurf:
            if issue_reihenfolge.lesen(board).get(p["projekt"], []) != entwurf["liste"]:
                return "Die Reihenfolge hat sich inzwischen geändert. Ich habe nichts gespeichert."
            try:
                issue_reihenfolge.verschieben(board, p["nummer"], entwurf["vor"])
            except ValueError as fehler:
                return f"Nicht gespeichert: {fehler}"
            return "Die neue Reihenfolge ist gespeichert. Passt der Rest so?"
        try:
            self.stand = self._speichern(p["art"], p["nummer"], titel=entwurf["titel"], text=entwurf["text"], fassung=(self.stand or {})["fassung"])
        except beschreibung.Konflikt:
            return "Auf GitHub steht inzwischen ein anderer Text. Ich habe nichts überschrieben. Sag „nochmal“, dann lese ich den neuen Stand."
        except ValueError as fehler:
            return f"Nicht gespeichert: {fehler}"
        except Exception:  # noqa: BLE001 - nach dem Aufruf ist offen, ob GitHub geschrieben hat
            return "GitHub hat nicht bestätigt. Sag „nochmal“, dann sehen wir, was dort steht."
        return "Auf GitHub gespeichert. Passt der Rest so?"


# --- „Was macht der Chat von …?“ ---------------------------------------------------

_CHAT = re.compile(r"(?:was (?:macht|sagt|schreibt|tut)|woran arbeitet|wie weit ist)(?: denn| gerade| grad| jetzt)* (?:der|mein) chat (?:von|vom|zu|für|bei|in)"
                   r" (?:dem )?(?:projekt )?(?P<name>.+?)(?: gerade| grad| jetzt)*")


def chat_frage(text: str, projekte: list[str]) -> tuple[str, bool] | None:
    """(Projekt, sensibel) oder None. Ein sensibler Name führt nie zu Inhalt."""
    treffer = _CHAT.fullmatch(ou._norm(text))
    if not treffer:
        return None
    name = treffer["name"]
    if chat_inspektor.ist_sensibles_thema(name) or chat_inspektor.ist_sensibles_thema(name.replace(" ", "-")):
        return name, True
    ziel = [p for p in projekte if ou._schluessel(p) == ou._schluessel(name)]
    return (ziel[0], False) if len(ziel) == 1 else None


def chat_kurz(board: dict[str, Any], projekt: str) -> tuple[str, list[dict[str, Any]]]:
    """Stand der Aufgabe und die letzten Sätze des Chats, nur gelesen. Der Agent bekommt davon nichts mit."""
    from . import chat_mitlesen
    ueber = ou.antwort(board, "projekt", projekt)
    stand = chat_mitlesen.stand(projekt)
    if not stand.get("sitzung"):
        return f"{ueber.text}\nChat: {stand.get('grund') or 'keiner gefunden.'}", ueber.quellen
    letzte = next((b["text"] for b in reversed(stand.get("beitraege") or []) if b.get("rolle") == "agent" and b.get("text")), "")
    wer = ou._programm(stand.get("harness"))
    return ueber.text + "\n" + (f"Zuletzt schrieb {wer}: {_klartext(letzte, 320)}" if letzte else f"Der Chat in {wer} hat noch nichts Lesbares geschrieben."), ueber.quellen
