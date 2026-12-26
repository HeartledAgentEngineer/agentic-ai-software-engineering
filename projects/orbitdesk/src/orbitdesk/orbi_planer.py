"""Orbi-Planer: feste Werkzeugliste, Validierung und Ausführung (der Code entscheidet, nicht das Modell).

Das Sprachmodell darf nur einen *Vorschlag* in Form roher Schritte machen. Dieses Modul prüft ihn gegen eine feste
Werkzeugliste, löst Themen und Rollen NIE per Raten auf (exakter Treffer nach Normalisierung, feste Aliasse),
erzeugt den Vorlesetext selbst und führt Schritte der Reihe nach aus: beim ersten Fehler Abbruch, der Rest wird
ehrlich als „nicht ausgeführt“ genannt.

Rohe Schritte: `{"werkzeug": "<name>", "args": {...}}`. Ergebnisse sind `Ergebnis(ok, text)`; die Texte kommen aus dem
Code (Teil D4 des Plans: „abgeschickt“, „liegt im Postfach“ usw. nur passend zur Vorgangsphase).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Callable

from . import alle, assistent, chat_inspektor, chat_nachricht, kosten_budget, modi, orbi_app, paare, protokoll, pruefer_wahl, sprach_zentrale, ziele

MAX_SCHRITTE = 12
LESEN, AENDERN, LOESCHEN = "lesen", "aendern", "loeschen"

ORDINAL = ("Erstens", "Zweitens", "Drittens", "Viertens", "Fünftens", "Sechstens", "Siebtens", "Achtens",
           "Neuntens", "Zehntens", "Elftens", "Zwölftens")

# Feste Aliasse (Schlüssel normalisiert: klein, Leerzeichen/_ -> -). Gelten nur, wenn das Zielthema existiert.
THEMA_ALIASSE = {
    "masterschalter": "master-schalter",
    "personal-ai-agent": "personal-ai-agent",
    "personalaiagent": "personal-ai-agent",
    "personal-agent": "personal-ai-agent",
    "orbit-desk": "orbitdesk",
    "type-free": "typefree",
    "kostenmanagement": "kosten-management",
    "portfolio-optimierung": "portfolio-optimierung",
}
# Neue Themenamen: gesprochenes „Orbit Desk“ meint den Namen `orbitdesk`.
NEUNAMEN_ALIASSE = {"orbit-desk": "orbitdesk", "type-free": "typefree"}

ROLLEN_ALIASSE = {
    "antigravity": "agy", "anti gravity": "agy", "agy": "agy",
    "claude": "claude", "claude code": "claude",
    "codex": "codex",
    "hermes": "hermes",
}
PRUEFER_WERTE = {
    "automatisch": "automatisch", "auto": "automatisch",
    "codex": "codex", "hermes": "hermes",
    "antigravity": "agy", "anti gravity": "agy", "agy": "agy",
    "claude": "claude", "claude code": "claude",
}
ARBEITSWEISEN = {"vibe": True, "protokoll": False}


@dataclass(frozen=True)
class Ergebnis:
    ok: bool
    text: str


@dataclass(frozen=True)
class Schritt:
    werkzeug: str
    args: dict = field(default_factory=dict)

    def zusammenfassung(self) -> dict[str, Any]:
        """Strukturierte Kurzform für den Verlauf: Werkzeug, Thema, Rolle (keine Kennungen, keine Texte)."""
        a = self.args
        thema = a.get("thema") or a.get("neu") or a.get("alt") or a.get("titel") or ""
        rolle = a.get("rolle") or a.get("ziel") or a.get("wert") or ""
        return {"werkzeug": self.werkzeug, "thema": str(thema), "rolle": str(rolle)}


@dataclass(frozen=True)
class Rueckfrage:
    text: str


@dataclass(frozen=True)
class Plan:
    schritte: tuple[Schritt, ...]
    startnummer: int | None = None
    startprojekt: str = ""  # nur intern bei einem geprüften Kartenstart gesetzt
    fortsetzen: str = ""    # nur intern (#428): die in der Vorschau gezeigte Auswahl, nie vom Modell

    @property
    def nur_lesend(self) -> bool:
        return not self.fortsetzen and all(WERKZEUGE[s.werkzeug].art == LESEN for s in self.schritte)

    @property
    def hat_loeschen(self) -> bool:
        return any(WERKZEUGE[s.werkzeug].art == LOESCHEN for s in self.schritte)

    def vorlesen(self) -> str:
        """Vorlesetext aus den GEPRÜFTEN Schritten (nicht vom Modell)."""
        teile = [WERKZEUGE[s.werkzeug].vorlesen(s.args) for s in self.schritte]
        if len(teile) == 1:
            text = f"Ich würde {teile[0]}. Passt das?"
        else:
            saetze = " ".join(f"{ORDINAL[i]}: {t}." for i, t in enumerate(teile))
            text = f"Ich würde Folgendes tun. {saetze} Passt das?"
        if self.hat_loeschen:
            text = text[:-len("Passt das?")] + "Das löscht Daten. Bitte sag: ja, löschen."
        return text


@dataclass
class Ausfuehrung:
    ergebnisse: list[tuple[Schritt, Ergebnis]] = field(default_factory=list)
    offen: list[Schritt] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.offen and all(e.ok for _, e in self.ergebnisse)

    def text(self) -> str:
        """Wörtliche Ergebnisse (aus dem Code), bei Abbruch der Rest als „nicht ausgeführt“."""
        if not self.ergebnisse:
            return "Es wurde nichts ausgeführt."
        einzeln = len(self.ergebnisse) + len(self.offen) == 1
        teile: list[str] = []
        for i, (_, erg) in enumerate(self.ergebnisse):
            if einzeln:
                teile.append(erg.text if erg.ok else f"Das hat nicht geklappt: {erg.text}")
            elif erg.ok:
                teile.append(f"{ORDINAL[i]}: {erg.text}")
            else:
                teile.append(f"{ORDINAL[i]} ist fehlgeschlagen: {erg.text}")
        if self.offen:
            start = len(self.ergebnisse)
            rest = ", ".join(f"{ORDINAL[start + j].lower()} {WERKZEUGE[s.werkzeug].vorlesen(s.args)}"
                             for j, s in enumerate(self.offen))
            teile.append(f"Nicht ausgeführt wurde: {rest}.")
        return " ".join(t if t.endswith((".", "!", "?")) else t + "." for t in teile)


# ─────────────────────────────────────────────────────────────────────────────
# Normalisierung: Themen und Rollen (nie raten)
# ─────────────────────────────────────────────────────────────────────────────

def _thema_norm(text: str) -> str:
    return re.sub(r"[\s_]+", "-", str(text).strip().lower()).strip("-")


def thema_aufloesen(text: str, themen: list[str] | set[str] | tuple[str, ...],
                    umbenennungen: dict[str, str] | None = None) -> str | None:
    """Exakter Treffer nach Normalisierung (klein, Leerzeichen/`_` -> `-`) plus feste Aliasse, sofern das Zielthema
    existiert. Kein Teilstring. Unbekannt -> `None`. Umbenennungen innerhalb eines Plans werden mitgeführt."""
    if not isinstance(text, str):
        return None
    umbenennungen = umbenennungen or {}
    vorhanden = set(themen)

    def folgen(name: str) -> str:
        for _ in range(len(umbenennungen) + 1):
            if name in umbenennungen:
                name = umbenennungen[name]
            else:
                break
        return name

    norm = folgen(_thema_norm(text))
    if norm in vorhanden:
        return norm
    ziel = THEMA_ALIASSE.get(norm)
    if ziel is not None:
        ziel = folgen(ziel)
        if ziel in vorhanden:
            return ziel
    return None


def rolle_erkennen(text: str, extra: tuple[str, ...] = ()) -> str | None:
    """Werkzeugname -> `agy|claude|codex|hermes` (oder ein erlaubter Zusatzwert); unbekannt -> `None`, nie ein Standard."""
    if not isinstance(text, str):
        return None
    s = re.sub(r"[\s_\-]+", " ", text.strip().lower())
    if s in extra:
        return s
    return ROLLEN_ALIASSE.get(s)


def _anzeige(rolle: str) -> str:
    return modi.ANZEIGE.get(rolle, rolle)


NACHRICHT_MAX = 2000        # #449: so viel, wie das Orbi-Textfeld annimmt


def _nachricht_kurz(text: Any) -> str:
    """Vorschau einer Nachricht; bei gekürztem Text steht dabei, wie lang sie wirklich ist."""
    voll = str(text).strip()
    return f"„{_kurz(voll, 80)}“" + (f" (ganze Nachricht: {len(voll)} Zeichen)" if len(voll) > 80 else "")


def _kurz(text: Any, grenze: int = 60) -> str:
    s = re.sub(r"\s+", " ", str(text)).strip()
    return s if len(s) <= grenze else s[:grenze - 1] + "…"


def bereinigt(fehler: BaseException) -> str:
    """Fehlertext ohne Pfade und überlange Texte (Ausnahmetexte können Pfade enthalten)."""
    text = str(fehler) or type(fehler).__name__
    text = re.sub(r"[A-Za-z]:[\\/][^\s'\"]*", "<Pfad>", text)
    text = re.sub(r"(?<![\w.])/(?:[\w.\-]+/)+[\w.\-]*", "<Pfad>", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text if len(text) <= 200 else text[:199] + "…"


# ─────────────────────────────────────────────────────────────────────────────
# Chat-Partner und Rückmeldung je Vorgangsphase (Teil D)
# ─────────────────────────────────────────────────────────────────────────────

def partner_chat(thema: str, ziel: str) -> "assistent.ChatRef | str":
    """Der EINE bestätigte Chat des Zielwerkzeugs zum Thema als `ChatRef`, sonst ein ehrlicher Grund (Text).

    Es zählen nur Treffer mit Grund `bestätigt` oder `Paar`; Vorschläge aus `Ordner`/`Stichwort` zählen nicht.
    """
    from . import chat_zuordnung
    try:
        zeilen = chat_zuordnung.uebersicht()
    except Exception as fehler:  # noqa: BLE001 - Lesefehler nie mit Pfad weitergeben
        return f"das Chat-Register nicht lesbar ist ({type(fehler).__name__})"
    treffer = [chat for chat, vorschlag, grund in zeilen
               if chat.werkzeug == ziel and vorschlag == thema
               and grund in (chat_zuordnung.GRUND_BESTAETIGT, chat_zuordnung.GRUND_PAAR)]
    if not treffer:
        return f"kein bestätigter Chat von {_anzeige(ziel)} zum Thema {thema} bekannt ist"
    if len(treffer) > 1:
        return f"mehrere bestätigte Chats von {_anzeige(ziel)} zum Thema {thema} vorliegen"
    try:
        return assistent.ChatRef(treffer[0].werkzeug, treffer[0].kennung)
    except assistent.AssistentFehler:
        return "die Chat-Kennung nicht zulässig ist"


def phase_text(thema: str, ziel: str, phase: str, fehler: str | None, anstossen: bool, grund: str) -> Ergebnis:
    """Ehrliche Rückmeldung je Phase des Vorgangs. „abgeschickt“/„angestoßen“ nur, wo die Phase es hergibt."""
    name = _anzeige(ziel)
    if phase == "gesendet":
        return Ergebnis(True, f"Thema {thema} an {name} übergeben: Nachricht abgeschickt, Empfang noch nicht bestätigt.")
    if phase == "im_postfach":
        return Ergebnis(True, f"Thema {thema} an {name} übergeben: die Nachricht liegt im Postfach und wartet auf Abholung.")
    if phase == "rolle_gesetzt":
        warum = grund if anstossen else "du das Anstoßen nicht verlangt hast"
        return Ergebnis(True, f"Thema {thema}: Rolle auf {name} gesetzt, Chat nicht angestoßen, weil {warum}.")
    if phase in ("fehler", "unklar"):
        zusatz = f" ({_kurz(fehler, 120)})" if fehler else ""
        was = "Zustellung nicht gestartet" if phase == "fehler" else "Zustellung unklar, nicht erneut gesendet"
        return Ergebnis(False, f"Thema {thema}: Rolle auf {name} gesetzt, aber {was}{zusatz}.")
    if phase == "verworfen":
        return Ergebnis(False, f"Thema {thema}: Der Vorgang wurde verworfen, nichts ist übergeben.")
    return Ergebnis(True, f"Thema {thema}: Der Vorgang für {name} steht auf Phase {phase}.")


# ─────────────────────────────────────────────────────────────────────────────
# Ausführung der Werkzeuge (jedes ruft dieselbe Funktion wie der bisherige Regex-Zweig)
# ─────────────────────────────────────────────────────────────────────────────

def _lesen_status(a: dict) -> Ergebnis:
    return Ergebnis(True, sprach_zentrale.was_laeuft_wo())


def _lesen_kontingente(a: dict) -> Ergebnis:
    from . import sprach_agent
    return Ergebnis(True, sprach_agent.kontingente_bericht())


def _lesen_budgets(a: dict) -> Ergebnis:
    return Ergebnis(True, kosten_budget.kosten_uebersicht())


def _lesen_thema_ansage(a: dict) -> Ergebnis:
    return Ergebnis(True, sprach_zentrale.thema_ansage(a["thema"]))


def _lesen_wartende(a: dict) -> Ergebnis:
    return Ergebnis(True, sprach_zentrale.wartende_limit_tasks_bericht())


def _lesen_limit_reset(a: dict) -> Ergebnis:
    return Ergebnis(True, sprach_zentrale.limit_reset_bericht())


def _lesen_offene_chats(a: dict) -> Ergebnis:
    return Ergebnis(True, sprach_zentrale.offene_chats_fragen_bericht())


def _lesen_chat_detail(a: dict) -> Ergebnis:
    return Ergebnis(True, sprach_zentrale.chat_detail_bericht(a["thema"], harness=a.get("harness")))


def _aender_chat_anweisen(a: dict) -> Ergebnis:
    thema = a["thema"]
    nachricht = a["nachricht"]
    harness = a.get("harness")
    if chat_inspektor.ist_sensibles_thema(thema):
        return Ergebnis(False, f"Thema {thema} ist sensibel – Rückdelegation bleibt exklusiv bei Hermes.")
    gebunden = chat_inspektor.gebundene_sitzung(thema, harness=harness)
    if gebunden is None:
        mehrere = chat_inspektor.gebundene_sitzungen(thema, harness=harness)
        if len(mehrere) > 1:
            harnesses = ", ".join(h for _t, h, _s in mehrere)
            return Ergebnis(False, f"Für {thema} sind mehrere Chats gebunden ({harnesses}). Bitte nenne den Harness.")
        return Ergebnis(False, f"Für {thema} ist keine eindeutige Chat-Sitzung gebunden.")
    h_kan, sid = gebunden
    erg = chat_nachricht.senden(h_kan, sid, thema, nachricht)
    return Ergebnis(erg.ok, erg.meldung)


def _lesen_delegieren_vorschau(a: dict) -> Ergebnis:
    from . import superagent
    wahl = superagent.ziel_waehlen(a["thema"])
    if wahl.harness is None:
        return Ergebnis(True, f"Für {a['thema']} würde ich gerade nicht delegieren: {wahl.grund}.")
    return Ergebnis(True, f"Ein Auftrag zu {a['thema']} ginge jetzt an {wahl.grund}.")


def _aender_auftrag_delegieren(a: dict) -> Ergebnis:
    """W5 (#420): Auftrag an den Harness mit Kapazität (Wahl erst bei der Ausführung, nach „ja“)."""
    from . import superagent
    thema = a["thema"]
    wahl = superagent.ziel_waehlen(thema)
    if wahl.harness is None or wahl.sitzung is None:
        return Ergebnis(False, f"Nicht delegiert: {wahl.grund}.")
    erg = chat_nachricht.senden(wahl.harness, wahl.sitzung, thema, a["nachricht"])
    return Ergebnis(erg.ok, f"Delegiert an {wahl.grund}. {erg.meldung}")


def _aender_umbenennen(a: dict) -> Ergebnis:
    ok, msg = assistent.thema_umbenennen(a["alt"], a["neu"])
    if ok:
        return Ergebnis(True, f"Thema {a['alt']} in {a['neu']} umbenannt.")
    return Ergebnis(False, f"Umbenennen von {a['alt']} nicht möglich: {_kurz(msg, 160)}")


def _aender_master(a: dict) -> Ergebnis:
    modi.master_setzen(a["thema"], a["rolle"])
    name = "Kontingent" if a["rolle"] == "kontingent" else _anzeige(a["rolle"])
    return Ergebnis(True, f"Master für {a['thema']} auf {name} gesetzt.")


def _aender_worker(a: dict) -> Ergebnis:
    modi.worker_setzen(a["thema"], a["rolle"])
    name = "Workflow" if a["rolle"] == "workflow" else _anzeige(a["rolle"])
    return Ergebnis(True, f"Ausführer für {a['thema']} auf {name} gesetzt.")


def _aender_pruefer(a: dict) -> Ergebnis:
    pruefer_wahl.setzen(a["thema"], a["wert"])
    return Ergebnis(True, f"Prüfer für {a['thema']} auf {a['wert']} gesetzt.")


def _aender_arbeitsweise(a: dict) -> Ergebnis:
    an = ARBEITSWEISEN[a["wert"]]
    modi.vibe_setzen(a["thema"], an=an)
    return Ergebnis(True, f"Arbeitsweise für {a['thema']} auf {'Vibe' if an else 'Protokoll'} gesetzt.")


def _aktueller_master(thema: str) -> str:
    """Aktueller Master (Rolle) eines Themas; bei `kontingent` aus der Besitzmarke. Nicht ermittelbar -> Ausnahme."""
    master = modi.profil(thema).master
    if master != modi.KONTINGENT:
        return master
    from . import besitz
    owner = besitz.besitzer(assistent._markentext(thema, None))   # noqa: SLF001 - dieselbe Quelle wie der Assistent
    if owner not in modi.ZIEL_ROLLEN:
        raise ValueError("Der aktuelle Master ist nicht ermittelbar")
    return owner


def _aender_uebergeben(a: dict) -> Ergebnis:
    thema, ziel = a["thema"], a["ziel"]
    von = a.get("von")
    if von:
        # `von` ist eine reine Vorbedingung gegen den aktuellen Master; nie ein `von_chat`.
        aktuell = _aktueller_master(thema)
        if aktuell != von:
            return Ergebnis(False, f"Thema {thema}: Der aktuelle Master ist {_anzeige(aktuell)}, nicht {_anzeige(von)}. "
                                   "Ich habe nichts geändert.")
    anstossen = bool(a.get("anstossen"))
    ref = None
    grund = ""
    if anstossen:
        gefunden = partner_chat(thema, ziel)
        if isinstance(gefunden, str):
            grund = gefunden
        else:
            ref = gefunden
    # von_chat bleibt Absicht None: der Abgabe-Auftrag läuft mit Frist und braucht einen Takt, den die Sprachsitzung nicht hat.
    vorgang = assistent.uebergeben(thema, ziel, nach_chat=ref, von_chat=None)
    return phase_text(thema, ziel, vorgang.phase, getattr(vorgang, "fehler", None), anstossen, grund)


def _aender_thema_anlegen(a: dict) -> Ergebnis:
    from . import sprach_agent
    text = sprach_agent.neues_thema_anlegen_und_delegieren(a["titel"], a.get("auftrag") or f"Aufgabe für {a['titel']}")
    return Ergebnis(text.startswith("Ich habe das neue Thema"), text)   # sonst: Rückfrage (alle Harnesse an der Schwelle)


def _vorlesen_aufgabe(a: dict) -> str:
    text = f": „{a['text']}“" if a.get("text") else ""
    return f"zu {a['thema']} die Aufgabe „{a['titel']}“ anlegen{text}. Das steht dann öffentlich auf GitHub"


def _aender_aufgabe_anlegen(a: dict) -> Ergebnis:
    from . import issue_anlegen
    try:
        nummer, titel = issue_anlegen.anlegen(a["thema"], a["titel"], a.get("text", ""))
    except issue_anlegen.Abgelehnt as fehler:
        return Ergebnis(False, str(fehler))
    version = re.search(r" v(\d+\.\d+\.\d+):", titel)
    return Ergebnis(True, f"Aufgabe {nummer} zu {a['thema']} ist angelegt" + (f", geplant für Version {version[1]}" if version else "")
                    + ". Sie steht gleich am Ende der Warteschlange.")


def _aender_goal_schritt(a: dict) -> Ergebnis:
    thema, schritt_text = a["thema"], a["text"]
    ziel = ziele.goal_lesen(thema)   # Goal ist unveränderlich: bestehende Felder bleiben, nur der nächste Schritt wechselt
    ziele.goal_anlegen_oder_aktualisieren(
        thema=thema,
        titel=ziel.titel if ziel else f"Goal für {thema}",
        zieltext=ziel.zieltext if ziel else f"Ziel für {thema}",
        naechster_schritt=schritt_text)
    return Ergebnis(True, f"Nächster Schritt für {thema} gespeichert: {schritt_text}.")


def _aender_ziel_setzen(a: dict) -> Ergebnis:
    thema, ziel_text = a["thema"], a["text"]
    bestand = ziele.goal_lesen(thema)   # Goal ist unveränderlich: bestehende Felder (Status, nächster Schritt, Wartegrund) bleiben erhalten
    titel = ziel_text if len(ziel_text) <= 80 else ziel_text[:77] + "…"
    ziele.goal_anlegen_oder_aktualisieren(
        thema=thema,
        titel=titel,
        zieltext=ziel_text,
        naechster_schritt=bestand.naechster_schritt if bestand else "",
        status=bestand.status if bestand else ziele.STATUS_IN_ARBEIT,
        laufende_arbeit=bestand.laufende_arbeit if bestand else "")
    return Ergebnis(True, f"Ziel für {thema} gespeichert: {titel}.")


def _vorlesen_master_abgleich(a: dict) -> str:
    from . import sprach_zentrale
    wechsel = [f"{e['thema']} von {e['master']} auf {e['wirklich']}"
               for e in sprach_zentrale.master_wirklichkeit()
               if e["wirklich"] and e["master"] != e["wirklich"] and e["master"] != "kontingent"]
    if not wechsel:
        return "die Master prüfen (aktuell ist nichts anzugleichen)"
    return "die Master angleichen (" + "; ".join(wechsel) + ")"


def _aender_master_abgleichen(a: dict) -> Ergebnis:
    from . import modi, sprach_zentrale
    zeilen: list[str] = []
    for e in sprach_zentrale.master_wirklichkeit():
        if not e["wirklich"] or e["master"] == e["wirklich"] or e["master"] == "kontingent":
            continue
        try:
            modi.master_setzen(e["thema"], e["wirklich"])
            zeilen.append(f"{e['thema']} → {e['wirklich']}")
        except Exception as fehler:   # bewusst breit: ein Thema darf den Abgleich nicht verhindern
            zeilen.append(f"{e['thema']}: nicht möglich ({bereinigt(fehler)})")
    if not zeilen:
        return Ergebnis(True, "Nichts abzugleichen: alle Master passen zu den registrierten Chats.")
    return Ergebnis(True, "Master angeglichen: " + "; ".join(zeilen) + ".")


def _aender_sync(a: dict) -> Ergebnis:
    bericht = alle.staende_synchronisieren()
    return Ergebnis(True, " ".join(bericht.zeilen) or "Die Stände sind abgeglichen.")


def _aender_chat_uebernehmen(a: dict) -> Ergebnis:
    from . import chat_discovery, sprach_agent
    thema = a["thema"]
    bestehend = {p.thema for p in paare.lesen()}
    passend = next((v for v in chat_discovery.neue_themen_vorschlaege(bestehend) if v.thema == thema), None)
    if passend:   # Titel und Quelle füllt der Code lokal wie der Alt-Zweig
        ok, msg = sprach_agent.chat_in_orbitdesk_uebernehmen(passend.thema, passend.titel, passend.quelle)
    else:
        ok, msg = sprach_agent.chat_in_orbitdesk_uebernehmen(thema, f"Neues Thema {thema}", "Sprachbefehl")
    return Ergebnis(ok, msg)


def _loesch_thema(a: dict) -> Ergebnis:
    ok, msg = assistent.thema_vollstaendig_loeschen(a["thema"])
    return Ergebnis(ok, f"Thema {a['thema']} wurde gelöscht." if ok else f"Löschen nicht möglich: {_kurz(msg, 160)}")


def _loesch_goal(a: dict) -> Ergebnis:
    ok = ziele.goal_loeschen(a["thema"])
    return Ergebnis(bool(ok), f"Goal für {a['thema']} wurde gelöscht." if ok else f"Kein Goal für {a['thema']} vorhanden.")


def _app(funktion: Callable[[dict], tuple[bool, str]]) -> Callable[[dict], Ergebnis]:
    """#475: Bedienung von OrbitDesk; ein abgelehnter Schritt wird zum lesbaren Grund."""
    def lauf(a: dict) -> Ergebnis:
        try:
            return Ergebnis(*funktion(a))
        except orbi_app.Abgelehnt as fehler:
            return Ergebnis(False, str(fehler))
    return lauf


@dataclass(frozen=True)
class Werkzeug:
    name: str
    art: str
    erlaubt: dict[str, bool]                     # Argumentname -> Pflicht?
    vorlesen: Callable[[dict], str]
    ausfuehren: Callable[[dict], Ergebnis]


def _w(name: str, art: str, erlaubt: dict[str, bool], vorlesen: Callable[[dict], str],
       ausfuehren: Callable[[dict], Ergebnis]) -> tuple[str, Werkzeug]:
    return name, Werkzeug(name, art, erlaubt, vorlesen, ausfuehren)


def _vorlesen_uebergeben(a: dict) -> str:
    text = f"das Thema {a['thema']} an {_anzeige(a['ziel'])} übergeben"
    if a.get("von"):
        text += f", nur wenn der aktuelle Master {_anzeige(a['von'])} ist"
    text += ", den dortigen Chat anstoßen" if a.get("anstossen") else ", ohne den Chat anzustoßen"
    return text + " (der alte Chat wird nicht benachrichtigt)"


WERKZEUGE: dict[str, Werkzeug] = dict([
    _w("status", LESEN, {}, lambda a: "den Gesamtstand vorlesen", _lesen_status),
    _w("kontingente", LESEN, {}, lambda a: "die Kontingente vorlesen", _lesen_kontingente),
    _w("budgets", LESEN, {}, lambda a: "die Budgets vorlesen", _lesen_budgets),
    _w("thema_ansage", LESEN, {"thema": True}, lambda a: f"den Stand von {a['thema']} vorlesen", _lesen_thema_ansage),
    _w("wartende_tasks", LESEN, {}, lambda a: "die wartenden Aufgaben vorlesen", _lesen_wartende),
    _w("limit_reset", LESEN, {}, lambda a: "die Zeit bis zum Limit-Reset vorlesen", _lesen_limit_reset),
    _w("offene_chats_fragen", LESEN, {}, lambda a: "offene Chat-Rückfragen prüfen", _lesen_offene_chats),
    _w("chat_detail_lesen", LESEN, {"thema": True, "harness": False},
       lambda a: f"den aktuellen Chat-Stand von {a['thema']} vorlesen", _lesen_chat_detail),
    _w("chat_anweisen", AENDERN, {"thema": True, "nachricht": True, "harness": False},
       lambda a: f"dem Chat zu {a['thema']} antworten: {_nachricht_kurz(a['nachricht'])}", _aender_chat_anweisen),
    _w("delegieren_vorschau", LESEN, {"thema": True},
       lambda a: f"prüfen, an welchen Harness ein Auftrag zu {a['thema']} gerade ginge", _lesen_delegieren_vorschau),
    _w("auftrag_delegieren", AENDERN, {"thema": True, "nachricht": True},
       lambda a: (f"den Auftrag zu {a['thema']} an den Harness mit freier Kapazität geben: " +
                  _nachricht_kurz(a['nachricht'])), _aender_auftrag_delegieren),
    _w("thema_umbenennen", AENDERN, {"alt": True, "neu": True},
       lambda a: f"das Thema {a['alt']} in {a['neu']} umbenennen", _aender_umbenennen),
    _w("master_setzen", AENDERN, {"thema": True, "rolle": True},
       lambda a: f"den Master für {a['thema']} auf {'Kontingent' if a['rolle'] == 'kontingent' else _anzeige(a['rolle'])} setzen",
       _aender_master),
    _w("worker_setzen", AENDERN, {"thema": True, "rolle": True},
       lambda a: f"den Ausführer für {a['thema']} auf {'Workflow' if a['rolle'] == 'workflow' else _anzeige(a['rolle'])} setzen",
       _aender_worker),
    _w("pruefer_setzen", AENDERN, {"thema": True, "wert": True},
       lambda a: f"den Prüfer für {a['thema']} auf {a['wert']} setzen", _aender_pruefer),
    _w("arbeitsweise_setzen", AENDERN, {"thema": True, "wert": True},
       lambda a: f"die Arbeitsweise für {a['thema']} auf {'Vibe' if ARBEITSWEISEN[a['wert']] else 'Protokoll'} setzen",
       _aender_arbeitsweise),
    _w("thema_uebergeben", AENDERN, {"thema": True, "ziel": True, "anstossen": False, "von": False},
       _vorlesen_uebergeben, _aender_uebergeben),
    _w("thema_anlegen", AENDERN, {"titel": True, "auftrag": False},
       lambda a: f"ein neues Thema {a['titel']} anlegen und delegieren", _aender_thema_anlegen),
    _w("aufgabe_anlegen", AENDERN, {"thema": True, "titel": True, "text": False}, _vorlesen_aufgabe, _aender_aufgabe_anlegen),
    _w("goal_schritt_setzen", AENDERN, {"thema": True, "text": True},
       lambda a: f"den nächsten Schritt für {a['thema']} auf „{_kurz(a['text'], 80)}“ setzen", _aender_goal_schritt),
    _w("ziel_setzen", AENDERN, {"thema": True, "text": True},
       lambda a: f"das Ziel für {a['thema']} auf „{_kurz(a['text'], 80)}“ setzen", _aender_ziel_setzen),
    _w("master_abgleichen", AENDERN, {}, _vorlesen_master_abgleich, _aender_master_abgleichen),
    _w("staende_synchronisieren", AENDERN, {}, lambda a: "die Stände synchronisieren", _aender_sync),
    _w("chat_uebernehmen", AENDERN, {"werkzeug": False, "thema": True},
       lambda a: f"den neuen Chat als Thema {a['thema']} übernehmen", _aender_chat_uebernehmen),
    _w("ansicht_oeffnen", LESEN, {"ansicht": True, "thema": False, "zeitraum": False}, orbi_app.vorlesen_ansicht, _app(orbi_app.ansicht)),
    _w("schalter_stellen", AENDERN, {"schalter": True, "wert": True, "thema": False}, orbi_app.vorlesen_schalter, _app(orbi_app.schalten)),
    _w("projekt_verschieben", AENDERN, {"projekt": True, "platz": True, "bezug": False}, orbi_app.vorlesen_projekt,
       _app(orbi_app.projekt_schieben)),
    _w("aufgabe_verschieben", AENDERN, {"nummer": True, "platz": True, "bezug": False}, orbi_app.vorlesen_aufgabe,
       _app(orbi_app.aufgabe_schieben)),
    _w("thema_loeschen", LOESCHEN, {"thema": True},
       lambda a: f"das Thema {a['thema']} vollständig löschen", _loesch_thema),
    _w("goal_loeschen", LOESCHEN, {"thema": True},
       lambda a: f"das Goal für {a['thema']} löschen", _loesch_goal),
])

# Argumente, die ein BESTEHENDES Thema bezeichnen (werden mit `thema_aufloesen` geprüft)
_THEMA_ARGUMENTE = {
    "thema_ansage": ("thema",), "chat_detail_lesen": ("thema",), "chat_anweisen": ("thema",),
    "delegieren_vorschau": ("thema",), "auftrag_delegieren": ("thema",),
    "thema_umbenennen": ("alt",), "master_setzen": ("thema",),
    "worker_setzen": ("thema",), "pruefer_setzen": ("thema",), "arbeitsweise_setzen": ("thema",),
    "thema_uebergeben": ("thema",), "goal_schritt_setzen": ("thema",), "ziel_setzen": ("thema",), "thema_loeschen": ("thema",),
    "goal_loeschen": ("thema",),
}


def _neues_thema_norm(text: str) -> str | None:
    """Normalisiert einen NEUEN Themanamen; ungültig -> `None`."""
    norm = _thema_norm(text)
    norm = NEUNAMEN_ALIASSE.get(norm, norm)
    return norm if paare.THEMA_MUSTER.fullmatch(norm) else None


# ─────────────────────────────────────────────────────────────────────────────
# Validierung
# ─────────────────────────────────────────────────────────────────────────────

def validieren(roh: Any, themen: list[str] | set[str] | tuple[str, ...], aeusserung: str,
               vorige_aeusserung: str = "") -> Plan | Rueckfrage:
    """Prüft rohe Schritte gegen die feste Werkzeugliste. Ergebnis: `Plan` oder `Rueckfrage` (dann läuft NICHTS).

    * nur Werkzeuge der Liste, nur erlaubte Argumente, höchstens 12 Schritte;
    * Themen nie raten (`thema_aufloesen`), Rollen über `rolle_erkennen` (unbekannt = Rückfrage, nie ein Standard);
    * Hermes nur, wenn „hermes“ in der aktuellen oder der vorigen Äußerung steht;
    * Umbenennungen werden mitgeführt (Folgeschritte für A oder B laufen auf B).
    """
    if not isinstance(roh, (list, tuple)) or not roh:
        return Rueckfrage("Das habe ich nicht sicher verstanden, ich habe nichts geändert.")
    if len(roh) > MAX_SCHRITTE:
        return Rueckfrage(f"Das sind mehr als {MAX_SCHRITTE} Schritte auf einmal. Bitte teile es auf, ich habe nichts geändert.")

    hermes_genannt = "hermes" in f"{aeusserung} {vorige_aeusserung}".lower()
    aktuell = set(themen)
    umbenennungen: dict[str, str] = {}
    schritte: list[Schritt] = []

    for eintrag in roh:
        if not isinstance(eintrag, dict) or not set(eintrag) <= {"werkzeug", "args"}:
            return Rueckfrage("Das habe ich nicht sicher verstanden, ich habe nichts geändert.")
        name = eintrag.get("werkzeug")
        werkzeug = WERKZEUGE.get(name) if isinstance(name, str) else None
        if werkzeug is None:
            return Rueckfrage(f"Das kann ich nicht: {_kurz(name)}. Ich habe nichts geändert.")
        args = eintrag.get("args", {})
        if not isinstance(args, dict):
            return Rueckfrage("Das habe ich nicht sicher verstanden, ich habe nichts geändert.")
        unbekannt = set(args) - set(werkzeug.erlaubt)
        if unbekannt:
            return Rueckfrage(f"Bei {name} kenne ich das Argument {_kurz(sorted(unbekannt)[0])} nicht. Ich habe nichts geändert.")
        for arg, pflicht in werkzeug.erlaubt.items():
            wert = args.get(arg)
            if pflicht and (wert is None or (isinstance(wert, str) and not wert.strip())):
                return Rueckfrage(_fehlt(name, arg))
        sauber: dict[str, Any] = {}
        for arg, wert in args.items():
            if wert is None or wert == "":
                continue
            if arg == "anstossen":
                if not isinstance(wert, bool):
                    return Rueckfrage("Ob ich den Chat anstoßen soll, habe ich nicht verstanden. Ich habe nichts geändert.")
                sauber[arg] = wert
            elif not isinstance(wert, str):
                return Rueckfrage("Das habe ich nicht sicher verstanden, ich habe nichts geändert.")
            else:
                sauber[arg] = wert.strip()

        # Themen (bestehend)
        if name == "aufgabe_anlegen":        # #392: auch Projekte ohne Chat-Thema; sensible und persönliche Inhalte nie
            from . import issue_anlegen
            projekt = thema_aufloesen(sauber["thema"], aktuell, umbenennungen) or thema_aufloesen(sauber["thema"], issue_anlegen.projekte())
            if projekt is None:
                return Rueckfrage(f"Das Projekt {_kurz(sauber['thema'])} kenne ich nicht. Zu welchem Projekt gehört die Idee?")
            try:
                sauber = issue_anlegen.entwurf(projekt, sauber["titel"], sauber.get("text", ""))
            except issue_anlegen.Abgelehnt as fehler:
                return Rueckfrage(f"{fehler} Ich habe nichts angelegt.")
        for arg in _THEMA_ARGUMENTE.get(name, ()):
            gefunden = thema_aufloesen(sauber[arg], aktuell, umbenennungen)
            if gefunden is None:
                return Rueckfrage(f"Das Thema {_kurz(sauber[arg])} kenne ich nicht. Ich habe nichts geändert.")
            sauber[arg] = gefunden

        if name in orbi_app.NAMEN:
            try:
                sauber = orbi_app.pruefen(name, sauber, lambda t: thema_aufloesen(t, aktuell, umbenennungen))
            except orbi_app.Abgelehnt as fehler:
                return Rueckfrage(f"{fehler} Ich habe nichts geändert.")

        # Rollen
        if name in ("master_setzen", "worker_setzen"):
            extra = ("kontingent",) if name == "master_setzen" else ("workflow",)
            rolle = rolle_erkennen(sauber["rolle"], extra)
            if rolle is None:
                return Rueckfrage(f"Die Rolle {_kurz(sauber['rolle'])} kenne ich nicht. Ich habe nichts geändert.")
            if rolle == "hermes" and not hermes_genannt:
                return Rueckfrage("Hermes setze ich nur, wenn du ihn ausdrücklich nennst. Ich habe nichts geändert.")
            sauber["rolle"] = rolle
        if name == "thema_uebergeben":
            ziel = rolle_erkennen(sauber["ziel"])
            if ziel is None:
                return Rueckfrage(f"Das Ziel {_kurz(sauber['ziel'])} kenne ich nicht. Ich habe nichts geändert.")
            if ziel == "hermes" and not hermes_genannt:
                return Rueckfrage("Hermes setze ich nur, wenn du ihn ausdrücklich nennst. Ich habe nichts geändert.")
            sauber["ziel"] = ziel
            if "von" in sauber:
                von = rolle_erkennen(sauber["von"])
                if von is None:
                    return Rueckfrage(f"Den bisherigen Master {_kurz(sauber['von'])} kenne ich nicht. Ich habe nichts geändert.")
                sauber["von"] = von
            sauber.setdefault("anstossen", False)
        if name == "pruefer_setzen":
            wert = PRUEFER_WERTE.get(sauber["wert"].lower())
            if wert is None:
                return Rueckfrage(f"Den Prüfer {_kurz(sauber['wert'])} kenne ich nicht. Ich habe nichts geändert.")
            sauber["wert"] = wert
        if name == "arbeitsweise_setzen":
            wert = sauber["wert"].lower()
            if wert not in ARBEITSWEISEN:
                return Rueckfrage(f"Die Arbeitsweise {_kurz(sauber['wert'])} kenne ich nicht, erlaubt sind Vibe und Protokoll. "
                                  "Ich habe nichts geändert.")
            sauber["wert"] = wert

        # Neue Themenamen
        if name == "thema_umbenennen":
            neu = _neues_thema_norm(sauber["neu"])
            if neu is None:
                return Rueckfrage(f"{_kurz(sauber['neu'])} ist kein zulässiger Themenname. Ich habe nichts geändert.")
            if neu in aktuell and neu != sauber["alt"]:
                return Rueckfrage(f"Das Thema {neu} gibt es schon. Ich habe nichts geändert.")
            sauber["neu"] = neu
            aktuell.discard(sauber["alt"])
            aktuell.add(neu)
            umbenennungen[sauber["alt"]] = neu
        if name == "thema_anlegen":
            if len(sauber["titel"]) > 80:
                return Rueckfrage("Der Titel ist zu lang. Ich habe nichts geändert.")
        if name == "chat_uebernehmen":
            neu = _neues_thema_norm(sauber["thema"])
            if neu is None:
                return Rueckfrage(f"{_kurz(sauber['thema'])} ist kein zulässiger Themenname. Ich habe nichts geändert.")
            sauber["thema"] = neu
            if "werkzeug" in sauber and rolle_erkennen(sauber["werkzeug"]) is None:
                return Rueckfrage(f"Das Werkzeug {_kurz(sauber['werkzeug'])} kenne ich nicht. Ich habe nichts geändert.")
            aktuell.add(neu)
        if name == "goal_schritt_setzen" and len(sauber["text"]) > 300:
            return Rueckfrage("Der Text für den nächsten Schritt ist zu lang. Ich habe nichts geändert.")
        if name == "ziel_setzen" and len(sauber["text"]) > 300:
            return Rueckfrage("Der Text für das Ziel ist zu lang. Ich habe nichts geändert.")
        if name in ("chat_detail_lesen", "chat_anweisen") and "harness" in sauber:
            ziel_h = rolle_erkennen(sauber["harness"])
            if ziel_h is None:
                return Rueckfrage(f"Den Harness {_kurz(sauber['harness'])} kenne ich nicht. Ich habe nichts geändert.")
            sauber["harness"] = ziel_h
        if name in ("chat_anweisen", "auftrag_delegieren"):
            if len(sauber["nachricht"]) > NACHRICHT_MAX:
                return Rueckfrage(f"Die Nachricht an den Chat hat {len(sauber['nachricht'])} Zeichen, erlaubt sind {NACHRICHT_MAX}. "
                                  "Nenne am besten nur die Issue-Nummer und den Auftrag in einem Satz. Ich habe nichts geändert.")
            if chat_inspektor.ist_sensibles_thema(sauber["thema"]):
                return Rueckfrage(
                    f"Das Thema {sauber['thema']} ist sensibel. Anweisungen bleiben exklusiv bei Hermes; "
                    "ich habe nichts über den Sprachpfad gesendet."
                )

        schritte.append(Schritt(name, sauber))

    return Plan(tuple(schritte))


def _fehlt(werkzeug: str, arg: str) -> str:
    if werkzeug == "aufgabe_anlegen":
        return {"thema": "Zu welchem Projekt gehört die Idee?"}.get(arg, "Worum soll es in der Aufgabe gehen?") + " Ich habe noch nichts angelegt."
    fragen = {
        "thema": "Welches Thema meinst du?",
        "alt": "Welches Thema soll ich umbenennen?",
        "neu": "Wie soll das Thema heißen?",
        "ziel": "An wen soll ich übergeben?",
        "rolle": "Auf welche Rolle soll ich umstellen?",
        "wert": "Auf welchen Wert soll ich umstellen?",
        "titel": "Wie soll das neue Thema heißen?",
        "text": "Welcher Text soll gespeichert werden?",
        "nachricht": "Was soll ich dem Chat ausrichten?",
    }
    return f"{fragen.get(arg, 'Mir fehlt eine Angabe.')} Ich habe nichts geändert."


# ─────────────────────────────────────────────────────────────────────────────
# Ausführung
# ─────────────────────────────────────────────────────────────────────────────

def ausfuehren(plan: Plan, on_schritt: Callable[[Schritt, Ergebnis], None] | None = None) -> Ausfuehrung:
    """Führt die Schritte der Reihe nach aus. Beim ersten Fehler Abbruch; der Rest steht in `offen`.

    Jede Ausnahme wird zu `Ergebnis(False, <bereinigter Text>)`; der Rückruf `on_schritt` darf nie den Lauf stören.
    """
    lauf = Ausfuehrung()
    for index, schritt in enumerate(plan.schritte):
        werkzeug = WERKZEUGE[schritt.werkzeug]
        try:
            ergebnis = werkzeug.ausfuehren(schritt.args)
            if not isinstance(ergebnis, Ergebnis):
                ergebnis = Ergebnis(False, "Das Werkzeug lieferte kein Ergebnis.")
        except Exception as fehler:  # noqa: BLE001 - jede Ausnahme wird zu einem bereinigten Fehlertext
            ergebnis = Ergebnis(False, bereinigt(fehler))
        lauf.ergebnisse.append((schritt, ergebnis))
        try:
            zusammen = schritt.zusammenfassung()
            protokoll.schreiben("", str(zusammen.get("thema", "")), f"orbi_{schritt.werkzeug}",
                                "ok" if ergebnis.ok else ergebnis.text)
        except Exception:  # noqa: BLE001 - das Protokoll darf den Lauf nie stören
            pass
        if on_schritt is not None:
            try:
                on_schritt(schritt, ergebnis)
            except Exception:  # noqa: BLE001
                pass
        if not ergebnis.ok:
            lauf.offen = list(plan.schritte[index + 1:])
            break
    return lauf
