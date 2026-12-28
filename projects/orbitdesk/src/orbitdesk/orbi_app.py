"""Orbi bedient OrbitDesk (#475): Ansichten öffnen, Schalter stellen, Projekte und Aufgaben verschieben.

Keine eigene Schaltlogik: Schalter laufen über `leitwarte_steuerung` (dieselben Prüfungen wie im Fenster), Reihenfolgen über
`projekt_folge` und `issue_reihenfolge`. Der Planer liest jede Änderung vor und führt sie erst nach „ja“ aus. Ansichten ändern
nichts; sie gehen mit der Antwort an das Gerät, von dem die Frage kam.
"""
from __future__ import annotations

import re
from contextvars import ContextVar
from typing import Any, Callable

from . import anzeige, chat_inspektor, hermes_kosten, issue_reihenfolge, leitwarte_steuerung, matrix_konfiguration, projekt_folge

NAMEN = ("ansicht_oeffnen", "schalter_stellen", "projekt_verschieben", "aufgabe_verschieben")
BOARD: ContextVar[Callable[[], dict] | None] = ContextVar("orbi_board", default=None)      # setzt die Sitzung je Anfrage

ANSICHTEN = {
    "kosten": "die Hermes-Kosten", "in_arbeit": "die laufenden Aufgaben", "landeplatz": "den Landeplatz", "einstellungen": "die Einstellungen",
    "fragen": "die offenen Fragen", "aufraeumen": "was noch aufzuräumen ist", "erledigt": "die erledigten Aufgaben",
    "protokoll": "das Protokoll", "gespraech": "unser Gespräch", "terminal": "das Terminal",
    "texte_aus": "nur die Shuttles, ohne Texte", "texte_an": "die Texte im Orbit", "angekommen_aus": "das Pult ohne die Spalte Angekommen",
    "angekommen_an": "die Spalte Angekommen", "pult_klein": "das Pult klein", "pult_gross": "das Pult groß",
    "zu": "wieder den Orbit", "neu_lesen": "gleich den neuen Stand", "messen": "gleich die neu gemessenen Kontingente", "projekt": "das Projekt",
}
PLAETZE = ("anfang", "ende", "vor", "nach")

# Name -> (Art in `leitwarte_steuerung`, je Projekt?, Vorlesetext an, Vorlesetext aus). Der Text nennt immer die Folge.
SCHALTER: dict[str, tuple[str, bool, str, str]] = {
    "automatik": ("automatik", False, "die Automatik einschalten, dann wechseln Projekte am Limit von allein das Programm", "die Automatik ausschalten"),
    "rueckweg": ("rueckweg", False, "den automatischen Rückweg zum ersten Programm einschalten", "den automatischen Rückweg ausschalten"),
    "chat_mitgeben": ("chat_zusammenhang", False, "bei einer Übergabe die letzten drei Wünsche und die letzte Antwort mitgeben, sie gehen damit an "
                      "den Anbieter des nächsten Programms", "bei einer Übergabe keinen Text aus dem Chat mehr mitgeben"),
    "wechsel": ("auto", True, "bei {p} den automatischen Programmwechsel einschalten", "bei {p} den automatischen Programmwechsel ausschalten"),
    "naechste_aufgabe": ("weiter", True, "bei {p} nach jedem Merge die nächste Aufgabe von allein starten, das verbraucht Kontingent, auch wenn du nicht da "
                         "bist", "bei {p} nach der laufenden Aufgabe anhalten"),
    "orbi_antwortet": ("anstoss", True, "bei {p} selbst antworten, wenn der Chat stehen bleibt, nur bei wichtigen Entscheidungen frage ich dich",
                       "bei {p} nicht mehr für dich antworten"),
    "ziel_nach_limit": ("zielweiter", True, "bei {p} das Codex-Ziel nach einem Limit selbst fortsetzen, das verbraucht Kontingent",
                        "bei {p} das Codex-Ziel nach einem Limit nicht mehr selbst fortsetzen"),
    "pull_requests": ("landen", True, "bei {p} den Chat für offene Pull Requests wecken, er darf dann selbst reparieren und zusammenführen, das verbraucht "
                      "Kontingent, auch wenn du nicht da bist", "bei {p} den Chat nicht mehr für Pull Requests wecken"),
    "weiter_wenn_frei": ("weiter_frei", True, "bei {p} weitermachen, sobald das Programm wieder frei ist", "bei {p} nicht mehr auf das Programm warten"),
    "schwelle": ("schwelle", False, "die Wechsel-Schwelle auf {w} Prozent stellen", ""),
    "standard_programm": ("standard_master", False, "{w} als Standard für alle Projekte ohne eigene Wahl setzen", ""),
    "reihenfolge": ("programme", True, "bei {p} am Limit in dieser Reihenfolge wechseln: {w}", ""),
    "gleichzeitig": ("", False, "höchstens {w} Projekte gleichzeitig arbeiten lassen", ""),
}
MIT_WERT = ("schwelle", "standard_programm", "reihenfolge", "gleichzeitig")

ANWEISUNG = (
    " Für alles, was Robin in OrbitDesk selbst anklicken könnte: ansicht_oeffnen mit ansicht aus " + ", ".join(ANSICHTEN)
    + " (bei kosten optional zeitraum aus " + ", ".join(hermes_kosten.ZEITRAUM_NAMEN) + ", bei projekt das Feld thema); schalter_stellen mit schalter aus "
    + ", ".join(SCHALTER) + " und wert an oder aus, bei schwelle " + "/".join(map(str, anzeige.SCHWELLEN)) + ", bei gleichzeitig 1 bis 5, bei "
    "reihenfolge die Programme mit Komma; projekt_verschieben und aufgabe_verschieben mit platz anfang, ende, vor oder nach, bei vor und nach das "
    "Vergleichsstück in bezug."
)


class Abgelehnt(ValueError):
    """Geht nicht; der Text geht unverändert an Robin."""


def _board() -> dict:
    lesen = BOARD.get()
    if lesen is None:
        raise Abgelehnt("Die Leitwarte ist nicht erreichbar.")
    try:
        return lesen()
    except Exception:  # noqa: BLE001 - der Fehlertext könnte Pfade enthalten
        raise Abgelehnt("Die Leitwarte ist nicht erreichbar.") from None


def _schluessel(name: Any) -> str:
    return re.sub(r"[^a-z0-9äöüß]", "", str(name).lower())


def _projekte(board: dict) -> list[str]:
    from . import orbi_ueberblick
    return orbi_ueberblick.projekte(board)      # ohne sensible


def _projekt(name: Any, board: dict) -> str:
    treffer = [p for p in _projekte(board) if _schluessel(p) == _schluessel(name)]
    if len(treffer) != 1:
        raise Abgelehnt("Dieses Projekt kenne ich nicht oder ich darf es nicht steuern.")
    return treffer[0]


def _nummer(wert: Any) -> int:
    m = re.fullmatch(r"\D{0,12}?([1-9]\d{0,6})", str(wert).strip())
    if not m:
        raise Abgelehnt("Welche Aufgabe? Nenne bitte die Nummer.")
    return int(m[1])


# --- Prüfen (vor dem Vorlesen) ------------------------------------------------------------------------------------

def pruefen(name: str, a: dict[str, str], thema: Callable[[str], str | None]) -> dict[str, str]:
    """Geprüfte, vereinheitlichte Argumente oder `Abgelehnt`. `thema` löst eine Themenkennung auf, ohne zu raten."""
    return {"ansicht_oeffnen": _ansicht_pruefen, "schalter_stellen": _schalter_pruefen,
            "projekt_verschieben": _platz_pruefen, "aufgabe_verschieben": _platz_pruefen}[name](name, dict(a), thema)


def _ansicht_pruefen(_name: str, a: dict, thema: Callable) -> dict:
    if a["ansicht"] not in ANSICHTEN:
        raise Abgelehnt("Diese Ansicht kenne ich nicht.")
    if a["ansicht"] == "projekt":
        a["thema"] = _projekt(a.get("thema", ""), _board())
    else:
        a.pop("thema", None)
    if a["ansicht"] != "kosten":
        a.pop("zeitraum", None)
    elif a.get("zeitraum", "") and a["zeitraum"] not in hermes_kosten.ZEITRAUM_NAMEN:
        raise Abgelehnt("Diesen Zeitraum kenne ich nicht.")
    return a


def _programme(text: str) -> list[str]:
    namen = {"claude": "claude", "codex": "codex", "antigravity": "agy", "anti gravity": "agy", "agy": "agy", "hermes": "hermes"}
    funde = re.findall("|".join(sorted(namen, key=len, reverse=True)), text.lower())
    rest = re.sub("|".join(sorted([*namen, "code", "dann", "danach", "und", "zuerst"], key=len, reverse=True)), "", text.lower())
    if not funde or re.search(r"\w", rest):
        raise Abgelehnt("Diese Programme kenne ich nicht.")
    return [namen[f] for f in funde]


def _wert(schalter: str, text: str) -> Any:
    if schalter in ("schwelle", "gleichzeitig"):
        m = re.fullmatch(r"(\d{1,3})\s*(?:%|prozent|projekte)?", text.strip().lower())
        if not m or (schalter == "gleichzeitig" and int(m[1]) not in projekt_folge.GRENZEN):
            raise Abgelehnt("Den Wert habe ich nicht verstanden." if schalter == "schwelle" else "Erlaubt sind 1 bis 5 Projekte gleichzeitig.")
        return int(m[1])
    if schalter in ("reihenfolge", "standard_programm"):
        liste = _programme(text)
        if schalter == "reihenfolge":
            return liste
        if len(liste) != 1:
            raise Abgelehnt("Nenne bitte genau ein Programm.")
        return liste[0]
    if text.strip().lower() not in ("an", "aus"):
        raise Abgelehnt("Soll ich es an- oder ausschalten?")
    return text.strip().lower() == "an"


def _anfrage(a: dict) -> dict[str, Any]:
    art = SCHALTER[a["schalter"]][0]
    return {"art": art, "wert": _wert(a["schalter"], a["wert"]), **({"thema": a["thema"]} if a.get("thema") else {})}


def _schalter_pruefen(_name: str, a: dict, thema: Callable) -> dict:
    eintrag = SCHALTER.get(a["schalter"])
    if eintrag is None:
        raise Abgelehnt("Diesen Schalter kenne ich nicht.")
    if eintrag[1]:
        if not a.get("thema"):
            raise Abgelehnt("Für welches Projekt?")
        gefunden = thema(a["thema"])
        if gefunden is None or chat_inspektor.ist_sensibles_thema(gefunden):
            raise Abgelehnt("Dieses Projekt kenne ich nicht oder ich darf es nicht steuern.")
        a["thema"] = gefunden
    else:
        a.pop("thema", None)
    wert = _wert(a["schalter"], a["wert"])
    a["wert"] = ("an" if wert else "aus") if isinstance(wert, bool) else ", ".join(wert) if isinstance(wert, list) else str(wert)
    if eintrag[0]:
        try:      # dieselbe Rückfrage wie im Fenster: „ist schon an“ oder „Übergabe läuft“ kommt vor dem Vorlesen
            leitwarte_steuerung.ausfuehren(_anfrage(a))
        except leitwarte_steuerung.SteuerFehler as fehler:
            raise Abgelehnt(str(fehler)) from None
    return a


def _platz_pruefen(name: str, a: dict, _thema: Callable) -> dict:
    board = _board()
    if a["platz"] not in PLAETZE:
        raise Abgelehnt("Wohin? An den Anfang, ans Ende, vor oder hinter etwas anderes?")
    if a["platz"] in ("vor", "nach"):
        if not a.get("bezug"):
            raise Abgelehnt(f"{'Vor' if a['platz'] == 'vor' else 'Hinter'} was genau?")
    else:
        a.pop("bezug", None)
    feld = "projekt" if name == "projekt_verschieben" else "nummer"
    fest = (lambda w: _projekt(w, board)) if feld == "projekt" else (lambda w: str(_nummer(w)))
    a[feld] = fest(a[feld])
    if "bezug" in a:
        a["bezug"] = fest(a["bezug"])
        if a["bezug"] == a[feld]:
            raise Abgelehnt("Das ist zweimal dasselbe.")
    if feld == "nummer":
        _aufgabe_ziel(board, a)
    return a


# --- Vorlesen -----------------------------------------------------------------------------------------------------

def _programm_text(wert: str) -> str:
    return ", dann ".join(matrix_konfiguration.PROGRAMM_NAMEN[p.strip()] for p in wert.split(","))


def vorlesen_ansicht(a: dict) -> str:
    return f"{ANSICHTEN[a['ansicht']]} zeigen"


def vorlesen_schalter(a: dict) -> str:
    _, _, an, aus = SCHALTER[a["schalter"]]
    wert = _programm_text(a["wert"]) if a["schalter"] in ("reihenfolge", "standard_programm") else a["wert"]
    return (aus if a["wert"] == "aus" else an).format(p=a.get("thema", ""), w=wert)


def _platz_text(a: dict, vor: str = "") -> str:
    return {"anfang": "an den Anfang", "ende": "ans Ende", "vor": f"vor {vor}{a.get('bezug', '')}", "nach": f"hinter {vor}{a.get('bezug', '')}"}[a["platz"]]


def vorlesen_projekt(a: dict) -> str:
    return f"das Projekt {a['projekt']} {_platz_text(a)} schieben"


def vorlesen_aufgabe(a: dict) -> str:
    return f"die Aufgabe {a['nummer']} {_platz_text(a, 'Aufgabe ')} schieben"


# --- Ausführen (nach „ja“, mit frischem Stand) ---------------------------------------------------------------------

def ansicht(a: dict) -> tuple[bool, str]:
    text = ANSICHTEN[a["ansicht"]] + (f" {a['thema']}" if a.get("thema") else "")
    if a.get("zeitraum"):
        text += f", Zeitraum {hermes_kosten.ZEITRAUM_NAMEN[a['zeitraum']]}"
    return True, f"Ich zeige dir {text}."


def zeigen(a: dict) -> dict[str, str]:
    """Was die Oberfläche öffnen soll (nur feste Namen, kein freier Text)."""
    if a["ansicht"] == "projekt":
        return {"art": "projekt", "projekt": a["thema"]}
    return {"art": "ansicht", "ansicht": a["ansicht"], **({"zeitraum": a["zeitraum"]} if a.get("zeitraum") else {})}


def schalten(a: dict) -> tuple[bool, str]:
    if a["schalter"] == "gleichzeitig":
        projekt_folge.aendern({"grenze": int(a["wert"])})
        return True, f"Ab jetzt arbeiten höchstens {a['wert']} Projekte gleichzeitig."
    try:
        ergebnis = leitwarte_steuerung.ausfuehren({**_anfrage(a), "bestaetigt": True})
    except leitwarte_steuerung.SteuerFehler as fehler:
        return False, str(fehler)
    return bool(ergebnis.get("ok")), str(ergebnis.get("text") or "Erledigt.")


def _einreihen(liste: list, stueck: Any, platz: str, bezug: Any) -> list:
    rest = [x for x in liste if x != stueck]
    if platz in ("vor", "nach") and bezug not in rest:
        raise Abgelehnt("Das Vergleichsstück steht dort nicht mehr.")
    index = {"anfang": 0, "ende": len(rest)}.get(platz)
    if index is None:
        index = rest.index(bezug) + (platz == "nach")
    return [*rest[:index], stueck, *rest[index:]]


def projekt_schieben(a: dict) -> tuple[bool, str]:
    board = _board()
    folge = list(projekt_folge.lesen(board)["folge"])
    alle = folge + [p for p in _projekte(board) if p not in folge]
    projekt_folge.aendern({"folge": _einreihen(alle, a["projekt"], a["platz"], a.get("bezug"))})
    return True, f"{a['projekt']} steht jetzt {_platz_text(a)}."


def _aufgabe_ziel(board: dict, a: dict) -> int | None:
    """Die Aufgabe, vor der sie danach steht; `None` heißt ans Ende."""
    nummer, bezug = int(a["nummer"]), int(a["bezug"]) if a.get("bezug") else None
    liste = next((werte for name, werte in issue_reihenfolge.lesen(board).items()
                  if nummer in werte and not chat_inspektor.ist_sensibles_thema(name)), None)      # sensible stehen für Orbi nicht in der Reihe
    if liste is None:
        raise Abgelehnt(f"Aufgabe {nummer} wartet gerade nicht in der Reihe.")
    if bezug is not None and bezug not in liste:
        raise Abgelehnt(f"Aufgabe {bezug} steht nicht im selben Projekt in der Reihe.")
    neu = _einreihen(liste, nummer, a["platz"], bezug)
    danach = neu.index(nummer) + 1
    return neu[danach] if danach < len(neu) else None


def aufgabe_schieben(a: dict) -> tuple[bool, str]:
    board = _board()
    try:
        issue_reihenfolge.verschieben(board, int(a["nummer"]), _aufgabe_ziel(board, a))
    except Abgelehnt:
        raise
    except ValueError as fehler:
        return False, str(fehler)
    return True, f"Aufgabe {a['nummer']} steht jetzt {_platz_text(a, 'Aufgabe ')}."


# --- Feste Sätze: ohne Modell, sofort ---------------------------------------------------------------------------------

_FUELL = re.compile(r"\b(?:orbi|hey|hallo|bitte|mal|mir|doch|jetzt|gerne?|wieder|kannst du|könntest du)\b")
_ZEIG = r"(?:zeige?n?|öffne|oeffne|geh(?:e)? (?:zu|in|auf)) (?:die |das |den |unser |unseren )?"
_ZEITRAUM = {"15 minuten": "min15", "letzten 15 minuten": "min15", "30 minuten": "min30", "letzten 30 minuten": "min30", "3 stunden": "std3",
             "letzten 3 stunden": "std3", "1 jahr": "jahr_roll", "letzten 12 monate": "jahr_roll", "letzten stunde": "stunde", "letzte stunde": "stunde", "heute": "heute", "gestern": "gestern", "24 stunden": "h24", "letzten 24 stunden": "h24",
             "48 stunden": "h48", "letzten 48 stunden": "h48", "letzten 7 tage": "woche", "7 tage": "woche", "diese woche": "diese_woche", "dieser woche": "diese_woche",
             "letzte woche": "letzte_woche", "letzten woche": "letzte_woche", "letzter woche": "letzte_woche", "30 tage": "tage30", "letzten 30 tage": "tage30",
             "diesen monat": "monat", "dieser monat": "monat", "diesem monat": "monat", "letzten monat": "letzter_monat", "letzter monat": "letzter_monat",
             "90 tage": "tage90", "letzten 90 tage": "tage90", "dieses jahr": "jahr", "diesem jahr": "jahr", "letztes jahr": "letztes_jahr",
             "letzten jahr": "letztes_jahr", "gesamt": "gesamt", "insgesamt": "gesamt"}
_SAETZE: tuple[tuple[str, str], ...] = (
    (_ZEIG + r"(?:in arbeit|laufenden aufgaben|liste in arbeit|orbit ?listen?)", "in_arbeit"),
    (_ZEIG + r"(?:landeplatz|landereihe)", "landeplatz"),
    (_ZEIG + r"(?:einstellungen|steuerung)", "einstellungen"),
    (_ZEIG + r"(?:offenen )?(?:fragen|entscheidungen)", "fragen"),
    (_ZEIG + r"(?:aufräumen|aufräumliste)|zeige? was (?:noch )?aufzuräumen ist", "aufraeumen"),
    (_ZEIG + r"(?:erledigten? aufgaben|erledigte[ns]?)", "erledigt"),
    (_ZEIG + r"(?:protokoll|flug log|werkzeug log|log)", "protokoll"),
    (_ZEIG + r"(?:gespräch|chat und meldungen)", "gespraech"),
    (_ZEIG + r"terminal", "terminal"),
    (r"(?:blende|mache?) (?:die |alle )?(?:texte|textkästen|textboxen|beschreibungen) (?:aus|weg)|texte (?:aus|weg|ausblenden)", "texte_aus"),
    (r"(?:blende|mache?) (?:die |alle )?(?:texte|textkästen|textboxen|beschreibungen) (?:ein|an)|texte (?:ein|an|einblenden)", "texte_an"),
    (r"(?:blende|mache?) (?:die spalte )?angekommen (?:aus|weg)|angekommen ausblenden", "angekommen_aus"),
    (r"(?:blende|mache?) (?:die spalte )?angekommen (?:ein|an)|angekommen einblenden", "angekommen_an"),
    (r"(?:mache?|klappe?) (?:das |die )?(?:pult|konsole) (?:klein|kleiner|zu)|minimiere (?:das |die )?(?:pult|konsole)", "pult_klein"),
    (r"(?:mache?|klappe?) (?:das |die )?(?:pult|konsole) (?:groß|größer|auf)|vergrößere (?:das |die )?(?:pult|konsole)", "pult_gross"),
    (r"(?:schließe?|mache?) (?:das fenster|die ansicht|alles)(?: zu)?|fenster zu|zurück zum orbit", "zu"),
    (r"aktualisiere?(?: (?:die tafel|die leitwarte|alles|den stand))?|lies alles neu", "neu_lesen"),
    (r"(?:miss|aktualisiere?) (?:die )?(?:kontingente|limits)(?: neu)?", "messen"),
)
_KOSTEN = re.compile(_ZEIG + r"(?:hermes )?(?:api )?(?:kosten|kostenliste)(?: je chat)?(?: (?:für |von |der |den |die |seit )*(?P<z>.+))?")
_PROJEKT = re.compile(_ZEIG + r"projekt (?P<p>[\w ]+)")
_NAMEN = {"automatik": "automatik", "rückweg": "rueckweg", "automatischen rückweg": "rueckweg", "chat mitgeben": "chat_mitgeben", "chat bei übergabe mitgeben": "chat_mitgeben",
          "programmwechsel": "wechsel", "automatischen programmwechsel": "wechsel", "automatischen wechsel": "wechsel", "nächste aufgabe": "naechste_aufgabe",
          "nächste aufgabe starten": "naechste_aufgabe", "pull requests zu ende bringen": "pull_requests", "pull requests landen": "pull_requests",
          "codex ziel fortsetzen": "ziel_nach_limit", "codex ziel": "ziel_nach_limit",
          "orbi antwortet": "orbi_antwortet", "orbis antworten": "orbi_antwortet", "antworten von orbi": "orbi_antwortet",
          "weiter sobald frei": "weiter_wenn_frei", "weitermachen sobald frei": "weiter_wenn_frei"}
_AN_AUS = re.compile(r"(?:schalte?|stelle?|mache?) (?:die |den |das )?(?P<was>" + "|".join(sorted(_NAMEN, key=len, reverse=True))
                     + r")(?: (?:für|bei|von) (?P<p>[\w ]+?))? (?P<w>an|ein|aus|ab)")
_ZAHL = {"ein": "1", "eins": "1", "zwei": "2", "drei": "3", "vier": "4", "fünf": "5"}
_SCHWELLE = re.compile(r"(?:stelle?|setze?) (?:die )?(?:wechsel |limit )?(?:schwelle|wechselschwelle|limitschwelle) auf (?P<w>\d+)(?: prozent)?")
_GLEICH = re.compile(r"(?:lasse?|erlaube) (?:nur |höchstens )?(?P<w>\d|ein|zwei|drei|vier|fünf) projekte? gleichzeitig(?: arbeiten)?")
_STANDARD = re.compile(r"(?:setze?|stelle?|mache?) (?:das )?standard ?programm auf (?P<w>[\w ]+)")
_REIHE = re.compile(r"(?:setze?|stelle?) (?:die )?reihenfolge (?:der programme )?(?:für|bei|von) (?P<p>[\w ]+?) auf (?P<w>[\w ]+)")
_WOHIN = r"(?:(?:ganz )?nach (?P<o>oben|unten)|(?:an den |ans )(?P<e>anfang|ende)|(?P<r>vor|hinter|nach) (?:die |das )?(?:aufgabe |issue |projekt )?(?P<b>[\w ]+))"
_AUFGABE_WEG = re.compile(r"(?:schiebe?|setze?|stelle?|ziehe?) (?:die |das )?(?:aufgabe|issue) (?P<n>\d+) " + _WOHIN)
_PROJEKT_WEG = re.compile(r"(?:schiebe?|setze?|stelle?|ziehe?) (?:das )?projekt (?P<n>[\w ]+?) " + _WOHIN)


def erkennen(text: str) -> dict[str, Any] | None:
    """Roher Schritt für einen festen ganzen Satz, sonst `None`. Halbe Treffer gehen den üblichen Weg."""
    s = re.sub(r"[^\w\s]", " ", str(text).lower())
    s = re.sub(r"\s+", " ", _FUELL.sub(" ", s)).strip()

    def schritt(name: str, **args: str | None) -> dict[str, Any]:
        return {"werkzeug": name, "args": {k: v for k, v in args.items() if v}}
    if m := _KOSTEN.fullmatch(s):
        zeitraum = _ZEITRAUM.get(m["z"] or "")
        return None if m["z"] and not zeitraum else schritt("ansicht_oeffnen", ansicht="kosten", zeitraum=zeitraum)
    if m := _PROJEKT.fullmatch(s):
        return schritt("ansicht_oeffnen", ansicht="projekt", thema=m["p"])
    for muster, name in _SAETZE:
        if re.fullmatch(muster, s):
            return schritt("ansicht_oeffnen", ansicht=name)
    if m := _AN_AUS.fullmatch(s):
        return schritt("schalter_stellen", schalter=_NAMEN[m["was"]], wert="an" if m["w"] in ("an", "ein") else "aus", thema=m["p"])
    for muster, name in ((_SCHWELLE, "schwelle"), (_GLEICH, "gleichzeitig"), (_STANDARD, "standard_programm"), (_REIHE, "reihenfolge")):
        if m := muster.fullmatch(s):
            return schritt("schalter_stellen", schalter=name, wert=_ZAHL.get(m["w"], m["w"]), thema=m.groupdict().get("p"))
    for muster, name, feld in ((_AUFGABE_WEG, "aufgabe_verschieben", "nummer"), (_PROJEKT_WEG, "projekt_verschieben", "projekt")):
        if m := muster.fullmatch(s):
            platz = {"oben": "anfang", "unten": "ende", "hinter": "nach"}.get(m["o"] or m["e"] or m["r"], m["o"] or m["e"] or m["r"])
            return schritt(name, **{feld: m["n"], "platz": platz, "bezug": m["b"]})
    return None
