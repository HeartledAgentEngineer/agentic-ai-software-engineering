"""Datenmodell und Aktionen für Status und Einstellungen im Hauptfenster – ohne Bildschirm.

`aufnehmen()` liest alle Quellen **nur lesend** (dieselben Bausteine wie `masterwechsel status`: Kontingente,
Themenprofile, Besitz, Wartet-worauf, Sitzungen, Messfehler-Status, Modellkataloge) und liefert eine unveränderliche
Momentaufnahme `Uebersicht`. Die Aktionen (Master, Prüfer, Ausführer, Modell, Arbeitsweise und Auto-Freigabe je Thema,
„Alle nach Kontingent“, „Alle wie vorher“, Hauptschalter Automatik) sind `Aktion`en mit Rückfragetext
und einer Ausführfunktion; das Hauptfenster fragt und führt nur bei „Ja“ aus. `modell_liste` baut die
Modellauswahl je Ausführer streng nach `modi.modell_setzen`.

**Ein Repo-Ort für Lesen und Schreiben:** `aufnehmen()` bestimmt je Aufnahme genau einmal
`repo = uebergabe.haupt_wurzel(uebergabe.repo_wurzel())` (wie der Master-Status), liest damit den Besitz und merkt es in der
Momentaufnahme. Jede Schreibaktion nutzt **genau dieses** `repo` (`modi.master_setzen(..., repo=repo)`,
`alle.auf_kontingent(repo=repo)`, `alle.zurueck(repo=repo)`) – nie ein Aufruf ohne `repo`. Geschrieben wird nur,
wenn `repo/.git` ein **Ordner** ist (echter Hauptarbeitsbaum). Ist das Repo nicht bestimmbar oder ist `.git` eine
Datei (die Auflösung über `commondir` ist gescheitert und hat still die Arbeitskopie geliefert), sind alle
Schreibaktionen gesperrt („Hauptarbeitsbaum nicht gefunden – nur Anzeige“). Die Prüfung läuft bei der Aufnahme und
noch einmal unmittelbar vor dem Schreiben.

Nichts Sensibles in der Anzeige: keine Chat-Titel, keine Codex-Chat-Kennungen, keine Pfade (außer wie im Master-Status).
"""
from __future__ import annotations

import os
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone, tzinfo
from pathlib import Path
from typing import Callable

from . import aktivierung
from . import chat_discovery, kosten_budget, ziele
from . import (alle, anzeige, arbeitsweise, assistent_vorgaenge as wechsel_vorgaenge, codex_aktivitaet, kurz,
               modelle, modi, paare, pruefer_wahl, rollen, rollen_anzeige, signale, symbol, wartet)
from .signale import Fenster, Kontingent

NUR_ANZEIGE = "Hauptarbeitsbaum nicht gefunden – nur Anzeige"
MASTER_WERTE = tuple(wert for _, wert in anzeige.MASTER_AUSWAHL)   # kontingent, claude, codex, hermes
MASTER_TEXTE = dict(anzeige.ROLLEN_NAMEN)
ARBEITSWEISE_WERTE = arbeitsweise.WERTE             # protokoll, vibe
ARBEITSWEISE_TEXTE = arbeitsweise.ANZEIGE           # Protokoll, Vibe, ? (Datei ungültig)
PRUEFER_WERTE = pruefer_wahl.WERTE                  # automatisch, codex, hermes, agy, claude
PRUEFER_TEXTE = pruefer_wahl.ANZEIGE                # Automatisch, Codex, Hermes, Antigravity, Claude, ? (Datei ungültig)
AUSFUEHRER_WERTE = modi.WORKER_WERTE                # workflow, claude, codex, hermes
AUSFUEHRER_TEXTE = {"workflow": "Workflow", "claude": "Claude", "codex": "Codex", "hermes": "Hermes", "agy": "Antigravity"}
AUTO_WERTE = (True, False)
AUTO_TEXTE = {True: "An", False: "Aus"}
STANDARD_MODELL = "Standard"
MODELL_GESPERRT_WORKFLOW = "— (nach Matrix aufgelöst)"
KATALOG_NICHT_GEPRUEFT = "Modellkatalog nicht geprüft"
GRAU = "#9ca3af"          # Balkenfarbe bei unbekanntem Verbrauch
TEXT_MAX = 400            # Meldungen aus Ausnahmen werden begrenzt


class AktionAbgelehnt(Exception):
    """Die Aktion ist in diesem Zustand nicht erlaubt (Text für die Statuszeile); es wurde nichts geändert."""


@dataclass(frozen=True)
class Balken:
    """Ein Kontingent-Fenster als Fortschrittsbalken."""

    abo: str                 # „Claude“ / „Codex“
    fenster: str             # „5h“ / „Woche“
    prozent: int             # 0–100 für den Balken; unbekannt = 0
    text: str                # „62 % verbraucht“, „unbekannt“, „neu, nicht gemessen“
    farbe: str               # „#rrggbb“: Grundfarbe, gelb ab 80 %, rot ab Schwelle (wie das Symbol)
    reset: str               # „Reset in 3 h 20 min (14:30)“ oder leer
    bekannt: bool


@dataclass(frozen=True)
class Abo:
    name: str
    balken: tuple[Balken, ...]
    gemessen: str            # „gemessen 12:03“ / „Messzeit unbekannt“
    fehler: str | None       # Kontingent nicht lesbar (fester Text aus `signale`)
    messfehler: str | None   # „Claude-Messung scheitert seit … (letzter Versuch …): …“ aus `messfehler.json`
    stand: datetime | None = None   # Zeitpunkt der letzten echten Messung


@dataclass(frozen=True)
class ThemaZeile:
    thema: str
    master: str
    besitz: str
    pruefer: str
    ausfuehrer: str
    auto: str
    master_wert: str         # Masterrolle des Profils: kontingent | claude | codex | hermes
    arbeitsweise: str = arbeitsweise.PROTOKOLL   # protokoll | vibe | ? (Datei ungültig)
    worker_wert: str = modi.WORKFLOW             # Ausführer des Profils: workflow | claude | codex | hermes
    pruefer_wert: str = pruefer_wahl.AUTOMATISCH   # Prüferwahl: automatisch | codex | hermes | agy | claude | <provider>:<modell> | ? (Datei ungültig)
    pruefer_warnung: bool = False                # Prüfer aus derselben Familie wie der Master (gelber Hinweis)
    auto_zustand: str = anzeige.AUTO_OHNE_PAAR   # wirksam | wartet | aus | ohne | ? (siehe `anzeige.auto_zustand`)
    paar_aktiv: bool | None = None               # gespeicherte Paarfreigabe; None = kein Codex-Paar
    modell_wert: str | None = None               # gespeichertes Ausführermodell des Profils (None = Standard)
    pk_master: str | None = None                 # Master, den `pruefkreis` liest; None = Besitz unklar
    goal_titel: str = ""
    goal_naechster_schritt: str = ""
    goal_version: int = 0
    kosten_text: str = "$0.00 / $10" 
    aktivitaet: str = "Aktivität unbekannt"
    besitz_bestaetigt: bool = True   # Standard erhält die Kompatibilität vorhandener Fixtures
    wartet_auf: str = ""
    gebundene_chats: tuple[tuple[str, str, str], ...] = ()


@dataclass(frozen=True)
class KatalogAnsicht:
    """Modellkatalog eines Anbieters (`claude` | `codex`) für die Modellliste – gelesen bei der Aufnahme, nie im Tk-Thread."""

    anbieter: str
    geprueft: bool                           # erfolgreich ermittelt und nicht veraltet (wie `modi._katalog_pruefen`)
    modelle: tuple[tuple[str, str], ...] = ()    # (Kennung, Anzeigename)


@dataclass(frozen=True)
class ModellListe:
    """Auswahl der Modellliste für ein Thema: (Anzeige, Wert) mit Wert `None` = Standard des Werkzeugs."""

    eintraege: tuple[tuple[str, str | None], ...]
    aktuell: str                             # Anzeigetext des gespeicherten Modells
    gesperrt: bool
    hinweis: str = ""


@dataclass(frozen=True)
class Uebersicht:
    zeit: str
    lage: str | None
    lage_text: str
    automatik: bool | None   # None = unbekannt (Lesen gescheitert) ⇒ Umschalten gesperrt
    schwelle: int
    abos: tuple[Abo, ...]
    themen: tuple[ThemaZeile, ...]
    wartet: tuple[str, ...]
    sitzungen: tuple[str, ...]
    hinweise: tuple[str, ...]
    repo: Path | None        # der eine Ort für Lesen und Schreiben dieser Aufnahme
    schreiben: bool          # Schreibaktionen erlaubt (`repo/.git` ist ein Ordner)
    schreib_hinweis: str     # leer oder `NUR_ANZEIGE`
    kataloge: tuple[KatalogAnsicht, ...] = ()   # Modellkataloge claude/codex für die Modellliste
    wechsel_themen: tuple[str, ...] = ()
    wechsel_pruefbar: bool = False
    neue_chats: tuple[chat_discovery.ChatVorschlag, ...] = ()
    kaskade_rueckweg: bool | None = None


@dataclass(frozen=True)
class Ergebnis:
    ok: bool
    text: str
    bericht: str = ""        # mehrzeiliger Bericht (Sammelbefehle) für das Textfeld


@dataclass(frozen=True)
class Aktion:
    titel: str
    frage: str                               # Text der Ja/Nein-Rückfrage
    ausfuehren: Callable[[], Ergebnis]       # läuft im Hintergrund; ruft nie die Rückfrage auf


# --- Repo-Ort -------------------------------------------------------------------------------------

def schreibbar(repo: Path | None) -> bool:
    """Nur ein echter Hauptarbeitsbaum (`.git` ist ein Ordner) darf beschrieben werden."""
    if repo is None:
        return False
    try:
        return (repo / ".git").is_dir()
    except OSError:
        return False


# --- Aufnehmen --------------------------------------------------------------------------------------

def _hex(farbe: tuple[int, int, int]) -> str:
    return "#{:02x}{:02x}{:02x}".format(*farbe)


def _balken(abo: str, name: str, f: Fenster | None, grundfarbe: tuple[int, int, int], schwelle: int,
            jetzt: datetime, zone: tzinfo | None, lesbar: bool) -> Balken:
    if not lesbar or f is None or f.prozent is None:
        return Balken(abo, name, 0, "unbekannt", GRAU, "", False)
    if f.zurueckgesetzt:
        return Balken(abo, name, 0, "neu, nicht gemessen", _hex(grundfarbe),
                      f"zurückgesetzt {kurz._uhr(f.reset, jetzt, zone)}" if f.reset else "", True)
    prozent = kurz.verbraucht(f.prozent)
    reset = f"Reset in {kurz.dauer(f.reset - jetzt)} ({kurz._uhr(f.reset, jetzt, zone)})" if f.reset else ""
    return Balken(abo, name, prozent, f"{prozent} % verbraucht", _hex(symbol.farbe(f.prozent, grundfarbe, schwelle)),
                  reset, True)


def _abo(k: Kontingent, grundfarbe: tuple[int, int, int], schwelle: int, messfehler: dict[str, signale.Messfehler],
         jetzt: datetime, zone: tzinfo | None) -> Abo:
    fenster_namen = tuple(f.name for f in k.fenster) if k.fenster else ("5h", "Woche")
    balken = tuple(_balken(k.master, n, k.fenster_nach_name(n), grundfarbe, schwelle, jetzt, zone, not k.fehler)
                   for n in fenster_namen)
    gemessen = f"gemessen {kurz._uhr(k.stand, jetzt, zone)}" if k.stand else "Messzeit unbekannt"
    eintrag = messfehler.get(k.master.lower())
    return Abo(k.master, balken, "" if k.fehler else gemessen, k.fehler,
               kurz.messfehler_zeile(k.master, eintrag, jetzt, zone) if eintrag else None, k.stand)


def aufnehmen(jetzt: datetime | None = None, zone: tzinfo | None = None) -> Uebersicht:
    """Alle Quellen lesen (nichts schreiben, nichts messen). Das Repo wird dabei genau einmal bestimmt."""
    jetzt = jetzt or datetime.now(timezone.utc)
    repo = kurz.repo_bestimmen()
    themen, hinweise = kurz._themen(repo)
    hinweise = kurz._gemerkt_hinweis() + hinweise
    wechsel_pruefbar = False
    wechsel_themen: tuple[str, ...] = ()
    wechsel_aktiv = ()
    try:
        wechsel = wechsel_vorgaenge.lesen_geprueft()
        wechsel_themen = tuple(sorted({v.thema for v in wechsel if v.phase in wechsel_vorgaenge.WECHSEL_BLOCKIEREND}))
        wechsel_aktiv = tuple(v for v in wechsel if v.phase not in wechsel_vorgaenge.ENDGUELTIG
                              or aktivierung.sichtbar(v, jetzt))
        wechsel_pruefbar = True
    except wechsel_vorgaenge.AssistentFehler:
        hinweise.append("Wechselregister nicht prüfbar – Themenvorauswahl gesperrt.")
    kontingente = signale.alle_lesen(jetzt=jetzt)
    schwelle = anzeige.schwelle()
    automatik = anzeige.automatik_an()
    kaskade_rueckweg = anzeige.kaskade_rueckweg_an()
    claude, codex = kontingente[0], kontingente[1]
    lage = rollen.lage(claude, codex, schwelle)
    grund = rollen.lage_grund(claude, codex, schwelle)
    messfehler = signale.messfehler_lesen()
    try:
        gemini = signale.gemini_lesen(jetzt=jetzt, auto_refresh=False)
        alle_k = [*kontingente, gemini]
        farben = (symbol.CLAUDE, symbol.CODEX, symbol.GEMINI)
    except Exception:
        alle_k = kontingente
        farben = (symbol.CLAUDE, symbol.CODEX)
    abos = tuple(_abo(k, farbe, schwelle, messfehler, jetzt, zone)
                 for k, farbe in zip(alle_k, farben))
    sitzungen = kurz._sitzungen()
    wartemeldungen = tuple(wartet.alle_lesen())
    try:
        from . import chat_zuordnung
        chat_mapping = chat_zuordnung.zuordnung_lesen()
    except Exception:  # noqa: BLE001
        chat_mapping = {}
    zeilen = tuple(_thema_zeile(t, automatik, lage, sitzungen, wechsel_aktiv, wartemeldungen, jetzt, zone,
                                chat_mapping=chat_mapping)
                   for t in sorted(themen, key=lambda t: t.name))
    kataloge = tuple(_katalog_ansicht(anbieter, jetzt) for anbieter in modelle.PROVIDER)
    neueste = sorted(sitzungen, key=lambda s: s.zeit, reverse=True)[:kurz.MAX_SITZUNGEN]
    erlaubt = schreibbar(repo)
    return Uebersicht(
        zeit=kurz._uhr(jetzt, jetzt, zone), lage=lage,
        lage_text=f"Lage {lage}" if lage else "Lage ?" + (f" – {grund}" if grund else ""),
        automatik=automatik, schwelle=schwelle, abos=abos, themen=zeilen,
        wartet=tuple(kurz._wartet_zeile(m, jetzt, zone) for m in sorted(wartemeldungen, key=lambda m: m.zeit)),
        sitzungen=tuple(kurz._sitzung_zeile(s, jetzt, zone) for s in neueste),
        hinweise=tuple(hinweise), repo=repo, schreiben=erlaubt, schreib_hinweis="" if erlaubt else NUR_ANZEIGE,
        kataloge=kataloge, wechsel_themen=wechsel_themen, wechsel_pruefbar=wechsel_pruefbar,
        neue_chats=tuple(chat_discovery.neue_themen_vorschlaege(bestehende_themen={t.name for t in themen})),
        kaskade_rueckweg=kaskade_rueckweg)


def _katalog_ansicht(anbieter: str, jetzt: datetime) -> KatalogAnsicht:
    """Katalog nur lesen (nie abfragen); „geprüft“ wie `modi._katalog_pruefen`: ermittelt, ohne Fehler, nicht veraltet."""
    try:
        katalog = modelle.lesen(anbieter, jetzt=jetzt)
    except Exception:  # noqa: BLE001 - ein defekter Cache macht die Liste nur „nicht geprüft“
        return KatalogAnsicht(anbieter, False)
    if not isinstance(katalog, modelle.Katalog) or katalog.fehler is not None or katalog.veraltet:
        return KatalogAnsicht(anbieter, False)
    return KatalogAnsicht(anbieter, True, tuple((m.id, m.name or m.id) for m in katalog.modelle))


_GEBUNDENE_WERKZEUGE: tuple[tuple[str, str], ...] = (
    ("claude", "Claude"),
    ("codex", "Codex"),
    ("agy", "Antigravity"),
    ("hermes", "Hermes"),
)
_ERLAUBTE_ZUSTAENDE = frozenset({"arbeitet", "ruht", "gebunden", "unbekannt"})


def gebundene_chats_anzeige(
    thema: str,
    *,
    mapping: dict[str, str] | None = None,
    sitzungen=(),
    jetzt: datetime | None = None,
    zone: tzinfo | None = None,
) -> tuple[tuple[str, str, str], ...]:
    """Datensichere Anzeige gebundener Chats je Thema: strikt `(werkzeug_anzeige, zustand, zeit_text)`.

    Enthält keinerlei Chat-Kennungen (auch keine Teilstrings), keine Chat-Titel und keine Dateipfade.
    """
    if mapping is None:
        try:
            from . import chat_zuordnung
            mapping = chat_zuordnung.zuordnung_lesen()
        except Exception:  # noqa: BLE001
            return ()
    if not isinstance(mapping, dict):
        return ()
    jetzt = jetzt or datetime.now(timezone.utc)
    gebunden_je_werkzeug: dict[str, list[str]] = {}
    for schluessel, ziel_thema in mapping.items():
        if ziel_thema != thema or not isinstance(schluessel, str) or ":" not in schluessel:
            continue
        werkzeug, kennung = schluessel.split(":", 1)
        if werkzeug in ("claude", "codex", "agy", "hermes") and kennung:
            gebunden_je_werkzeug.setdefault(werkzeug, []).append(kennung)
    # Für Codex ist allein das Paar die Bestätigung (`chat_zuordnung.py`); die Zuordnung führt ihn nicht.
    try:
        for paar in paare.lesen():
            kennung = (paar.codex_thread or "").strip()
            if paar.thema != thema or not kennung or set(kennung) == {"0"}:
                continue
            if kennung not in gebunden_je_werkzeug.setdefault("codex", []):
                gebunden_je_werkzeug["codex"].append(kennung)
    except Exception:  # noqa: BLE001 - ohne Paarregister bleibt allein die Zuordnung maßgeblich
        pass
    ergebnis: list[tuple[str, str, str]] = []
    for werkzeug, anzeige_name in _GEBUNDENE_WERKZEUGE:
        kennungen = gebunden_je_werkzeug.get(werkzeug)
        if not kennungen:
            continue
        passende = [
            s for s in sitzungen
            if getattr(s, "werkzeug", None) == werkzeug
            and getattr(s, "kennung", None) in kennungen
        ]
        if passende:
            neueste = max(passende, key=lambda s: s.zeit)
            roh_zustand = str(getattr(neueste, "zustand", "") or "").strip().lower()
            zustand_text = roh_zustand if roh_zustand in _ERLAUBTE_ZUSTAENDE else "gebunden"
            zeit_text = kurz._uhr(neueste.zeit, jetzt, zone) if getattr(neueste, "zeit", None) else ""
        elif werkzeug == "codex":
            # Codex hat keinen Hook-Status: der registrierte Rollout belegt Arbeit und Ruhe (#231).
            stand = codex_aktivitaet.stand(kennungen[0], jetzt)
            roh_zustand = stand.zustand if stand.zustand in _ERLAUBTE_ZUSTAENDE else "unbekannt"
            zustand_text = roh_zustand
            zeit_text = kurz._uhr(stand.zeit, jetzt, zone) if stand.zeit else ""
        else:
            zustand_text = "gebunden"
            zeit_text = ""
        if werkzeug == "agy":
            try:
                from . import agy_senden
                if agy_senden.chat_gruppe(kennungen[0]) == "claude":
                    anzeige_name = "Antigravity (Claude)"
            except Exception:  # noqa: BLE001
                pass
        ergebnis.append((anzeige_name, zustand_text, zeit_text))
    return tuple(ergebnis)


def _thema_zeile(t: kurz.Thema, automatik: bool, lage: str | None = None, sitzungen=(), wechsel=(), wartemeldungen=(),
                 jetzt: datetime | None = None, zone: tzinfo | None = None,
                 *, chat_mapping: dict[str, str] | None = None) -> ThemaZeile:
    master, besitz_text, pruefer, ausfuehrer, auto = kurz.thema_felder(t, automatik, lage)
    g = None
    try:
        g = ziele.goal_lesen(t.name)
    except Exception:
        pass
    g_titel = g.titel if g else ""
    g_schritt = g.naechster_schritt if g else ""
    g_ver = g.version if g else 0
    
    k_text = "$0.00 / $10"
    try:
        kb = kosten_budget.kosten_uebersicht().get(t.name)
        if kb:
            k_text = f"${kb['kosten_usd']:.2f} / ${kb['budget_usd']:.0f}"
    except Exception:
        pass

    besitz_anzeige = besitz_text.removeprefix("Besitz ") if t.besitz_bestaetigt else "nicht bestätigt"
    warten = next((m for m in wartemeldungen if m.thema == t.name), None)
    aktivitaet = _themen_aktivitaet(t.name, sitzungen, wechsel, jetzt or datetime.now(timezone.utc),
                                    wartemeldung=warten is not None and not wartet.verwaist(warten))
    wartet_auf = kurz._wartet_zeile(warten, jetzt or datetime.now(timezone.utc), zone) if warten else ""
    gebundene = gebundene_chats_anzeige(
        t.name, mapping=chat_mapping if chat_mapping is not None else {},
        sitzungen=sitzungen, jetzt=jetzt or datetime.now(timezone.utc), zone=zone,
    )
    return ThemaZeile(t.name, master, besitz_anzeige, pruefer.removeprefix("Prüfer "),
                      ausfuehrer, auto, t.profil.master, t.arbeitsweise, t.profil.worker, t.pruefer_wahl,
                      rollen_anzeige.gleiche_familie(t.pruefkreis_master, t.pruefer_wahl, t.arbeitsweise),
                      anzeige.auto_zustand(automatik, t.paar_aktiv, t.profil.master)[0], t.paar_aktiv,
                      t.profil.modell, t.pruefkreis_master,
                      goal_titel=g_titel, goal_naechster_schritt=g_schritt, goal_version=g_ver,
                      kosten_text=k_text, aktivitaet=aktivitaet, besitz_bestaetigt=t.besitz_bestaetigt,
                      wartet_auf=wartet_auf, gebundene_chats=gebundene)


_UEBERGABE_PHASEN_KLARTEXT: dict[str, str] = {
    "im_postfach": "Übergabe im Postfach",
    "sende": "Übergabe wird gesendet",
    "gesendet": "Übergabe gesendet (Bestätigung offen)",
    "wartet_auf_weckung": "Nachricht eingereiht · wartet auf Weckung",
    "abgabe_angefragt": "Wartet auf Abgabe",
    "unklar": "Übergabe prüfen",
}
_UEBERGABE_KLARTEXT_WERTE = frozenset((*_UEBERGABE_PHASEN_KLARTEXT.values(), "Weckung unbestätigt"))
_UEBERGABE_FALLBACK_PRAEFIX = "Übergabe offen ("
DATENSCHUTZ_HINWEIS_PRAEFIX = "Hinweis (Datenschutz):"


def _themen_aktivitaet(thema: str, sitzungen, wechsel, jetzt: datetime, *, wartemeldung: bool = False) -> str:
    """Offene Übergabe hat Vorrang, dann gültiges Warten, dann eine höchstens 30 Minuten alte Sitzung."""
    zutreffend = [v for v in wechsel if v.thema == thema]
    offen = [v for v in zutreffend if v.phase not in wechsel_vorgaenge.ENDGUELTIG]
    vorgang = max(offen or zutreffend, key=lambda v: getattr(v, "zeit", ""), default=None)
    if vorgang is not None:
        nachweis = aktivierung.status(vorgang, aktivierung.lesen(vorgang), jetzt, kompakt=True)
        if nachweis:
            return nachweis
        if vorgang.phase == "unklar" and getattr(vorgang, "fehler", None) == "Weckung unbestätigt":
            return "Weckung unbestätigt"
        return _UEBERGABE_PHASEN_KLARTEXT.get(vorgang.phase, f"{_UEBERGABE_FALLBACK_PRAEFIX}{vorgang.phase})")
    if wartemeldung:
        return "Wartet"
    frisch = [s for s in sitzungen if s.thema == thema and timedelta(0) <= jetzt - s.zeit <= kurz.ARBEITET_FRISCH]
    if not frisch:
        return "Aktivität unbekannt"
    sitzung = max(frisch, key=lambda s: s.zeit)
    werkzeug = kurz.WERKZEUG_NAMEN.get(sitzung.werkzeug, sitzung.werkzeug)
    return f"{werkzeug} {sitzung.zustand}"


def modell_liste(zeile: ThemaZeile, kataloge: tuple[KatalogAnsicht, ...]) -> ModellListe:
    """Modellliste des Ausführers – streng nach `modi.modell_setzen` und `modelle.PROVIDER`.

    * Claude/Codex: „Standard“ (= `None`) plus die Modelle des geprüften Katalogs; ist der Katalog veraltet, fehlerhaft
      oder fehlt, nur „Standard“ und das gespeicherte Modell (eine feste Wahl würde `modi` ohnehin ablehnen) mit dem
      Hinweis „Modellkatalog nicht geprüft“.
    * Hermes: gesperrt, zeigt fest `modi.HERMES_MODELL` (kein „Standard“; `worker_setzen` setzt die Kennung selbst).
    * Workflow: gesperrt, kein festes Modell.
    """
    if zeile.worker_wert == modi.WORKFLOW:
        return ModellListe((), MODELL_GESPERRT_WORKFLOW, True)
    if zeile.worker_wert == "hermes":
        return ModellListe(((rollen_anzeige.HERMES_ANZEIGE, modi.HERMES_MODELL),), rollen_anzeige.HERMES_ANZEIGE, True)
    if zeile.worker_wert == "agy":
        eintraege: list[tuple[str, str | None]] = [(STANDARD_MODELL, None)]
        eintraege += [(name, kennung) for kennung, name in modi.AGY_MODELLE]
        if zeile.modell_wert is not None and all(wert != zeile.modell_wert for _, wert in eintraege):
            eintraege.append((zeile.modell_wert, zeile.modell_wert))
        aktuell = next((text for text, wert in eintraege if wert == zeile.modell_wert), STANDARD_MODELL)
        return ModellListe(tuple(eintraege), aktuell, False, "")
    if zeile.worker_wert not in modelle.PROVIDER:
        return ModellListe((), "?", True)
    katalog = next((k for k in kataloge if k.anbieter == zeile.worker_wert), None)
    eintraege: list[tuple[str, str | None]] = [(STANDARD_MODELL, None)]
    geprueft = katalog is not None and katalog.geprueft
    if geprueft:
        eintraege += [(name, kennung) for kennung, name in katalog.modelle]
    if zeile.modell_wert is not None and all(wert != zeile.modell_wert for _, wert in eintraege):
        eintraege.append((zeile.modell_wert, zeile.modell_wert))          # gespeichert, aber (noch) nicht im Katalog
    aktuell = next((text for text, wert in eintraege if wert == zeile.modell_wert), STANDARD_MODELL)
    return ModellListe(tuple(eintraege), aktuell, False, "" if geprueft else KATALOG_NICHT_GEPRUEFT)


def leer(hinweis: str, jetzt: datetime | None = None, zone: tzinfo | None = None) -> Uebersicht:
    """Notfall-Aufnahme, wenn das Lesen scheitert: nichts anzeigen, nichts schreiben lassen."""
    jetzt = jetzt or datetime.now(timezone.utc)
    return Uebersicht(zeit=kurz._uhr(jetzt, jetzt, zone), lage=None, lage_text="Lage ?", automatik=None,
                      schwelle=anzeige.STANDARD_SCHWELLE, abos=(), themen=(), wartet=(), sitzungen=(),
                      hinweise=(hinweis,), repo=None, schreiben=False, schreib_hinweis=NUR_ANZEIGE)


# --- Aktionen -------------------------------------------------------------------------------------------

def _begrenzt(text: object) -> str:
    return " ".join(str(text).split())[:TEXT_MAX]


def _schreiben_pruefen(snap: Uebersicht) -> Path:
    if not snap.schreiben or snap.repo is None:
        raise AktionAbgelehnt(NUR_ANZEIGE)
    return snap.repo


def master_aktion(snap: Uebersicht, thema: str, wert: str) -> Aktion:
    """Masterrolle eines Themas auf `wert` stellen (`modi.master_setzen(thema, wert, repo=<Repo der Aufnahme>)`)."""
    repo = _schreiben_pruefen(snap)
    zeile = next((t for t in snap.themen if t.thema == thema), None)
    if zeile is None:
        raise AktionAbgelehnt(f"Thema {thema!r} ist nicht bekannt")
    if wert not in MASTER_WERTE:
        raise AktionAbgelehnt(f"Unbekannte Masterrolle: {wert!r}")
    if wert == zeile.master_wert:
        raise AktionAbgelehnt(f"{thema}: Master ist schon {MASTER_TEXTE[wert]}")
    frage = (f"Master des Themas „{thema}“ von {MASTER_TEXTE.get(zeile.master_wert, zeile.master_wert)} auf "
             f"{MASTER_TEXTE[wert]} stellen?\n\nGespeichert wird die Masterrolle des Themas; "
             "es wird keine Sitzung gestartet.")

    def lauf() -> Ergebnis:
        if not schreibbar(repo):    # unmittelbar vor dem Schreiben noch einmal
            return Ergebnis(False, NUR_ANZEIGE)
        try:
            modi.master_setzen(thema, wert, repo=repo)
        except Exception as fehler:  # noqa: BLE001 - jeder Fehler wird gemeldet, nichts bricht das Fenster
            return Ergebnis(False, f"{thema}: nicht geändert – {_begrenzt(fehler)}")
        return Ergebnis(True, anzeige.master_meldung(thema, wert))

    return Aktion("Master setzen", frage, lauf)


def arbeitsweise_aktion(snap: Uebersicht, thema: str, wert: str) -> Aktion:
    """Arbeitsweise eines Themas auf `wert` (protokoll | vibe) stellen (`modi.vibe_setzen`, nur von Hand).

    Vibe braucht Ausführer Claude und eine lesbare Arbeitsweise-Datei; beides wird hier vorab abgelehnt (die Prüfung
    in `modi` gilt trotzdem noch einmal unter der Themensperre). Geschrieben wird nur der Datenordner, aber wie alle
    Änderungen nur, wenn die Aufnahme einen echten Hauptarbeitsbaum fand (sonst „nur Anzeige“).
    """
    if not snap.schreiben:
        raise AktionAbgelehnt(NUR_ANZEIGE)
    zeile = next((t for t in snap.themen if t.thema == thema), None)
    if zeile is None:
        raise AktionAbgelehnt(f"Thema {thema!r} ist nicht bekannt")
    if wert not in ARBEITSWEISE_WERTE:
        raise AktionAbgelehnt(f"Unbekannte Arbeitsweise: {wert!r}")
    if zeile.arbeitsweise == arbeitsweise.UNBEKANNT:
        raise AktionAbgelehnt(f"{thema}: Arbeitsweise unbekannt (arbeitsweise.json ungültig) – nichts geändert")
    if wert == zeile.arbeitsweise:
        raise AktionAbgelehnt(f"{thema}: Arbeitsweise ist schon {ARBEITSWEISE_TEXTE[wert]}")
    if wert == arbeitsweise.VIBE and zeile.worker_wert != "claude":
        raise AktionAbgelehnt("Vibe braucht Ausführer Claude – erst `masterwechsel worker-setzen "
                              f"{thema} claude`")
    if wert == arbeitsweise.VIBE:
        frage = (f"Arbeitsweise des Themas „{thema}“ auf Vibe stellen?\n\nDann gilt: {arbeitsweise.VIBE_REGEL}.\n\n"
                 "Es wird keine Sitzung gestartet.")
    else:
        frage = (f"Arbeitsweise des Themas „{thema}“ von Vibe auf Protokoll zurückstellen?\n\n"
                 "Die Vibe-Regel entfällt; es wird keine Sitzung gestartet.")

    def lauf() -> Ergebnis:
        if snap.repo is not None and not schreibbar(snap.repo):    # unmittelbar vor dem Schreiben noch einmal
            return Ergebnis(False, NUR_ANZEIGE)
        try:
            modi.vibe_setzen(thema, wert == arbeitsweise.VIBE)
        except Exception as fehler:  # noqa: BLE001 - jeder Fehler wird gemeldet, nichts bricht das Fenster
            return Ergebnis(False, f"{thema}: nicht geändert – {_begrenzt(fehler)}")
        return Ergebnis(True, f"{thema}: Arbeitsweise {ARBEITSWEISE_TEXTE[wert]} gespeichert – keine Sitzung gestartet.")

    return Aktion("Arbeitsweise setzen", frage, lauf)


def _thema_zeile_finden(snap: Uebersicht, thema: str) -> ThemaZeile:
    zeile = next((t for t in snap.themen if t.thema == thema), None)
    if zeile is None:
        raise AktionAbgelehnt(f"Thema {thema!r} ist nicht bekannt")
    return zeile


def pruefer_aktion(snap: Uebersicht, thema: str, wert: str) -> Aktion:
    """Prüfer eines Themas wählen (`pruefer_wahl.setzen`, nur von Hand): automatisch | codex | hermes | agy | claude | <provider>:<modell>.

    Gilt für `pruefkreis` ohne `--pruefer`/`--sensibel`, auch für die Familie des Masters. Eine ungültige
    `pruefer.json` wird vorab abgelehnt (sie würde ohnehin nie überschrieben).
    """
    if not snap.schreiben:
        raise AktionAbgelehnt(NUR_ANZEIGE)
    zeile = _thema_zeile_finden(snap, thema)
    if not pruefer_wahl.ist_gueltig(wert):
        raise AktionAbgelehnt(f"Unbekannter Prüfer: {wert!r}")
    if zeile.pruefer_wert == pruefer_wahl.UNBEKANNT:
        raise AktionAbgelehnt(f"{thema}: Prüferwahl unbekannt (pruefer.json ungültig) – nichts geändert")
    if wert == zeile.pruefer_wert:
        raise AktionAbgelehnt(f"{thema}: Prüfer ist schon {pruefer_wahl.anzeige_name(wert)}")
    if wert == pruefer_wahl.AUTOMATISCH:
        frage = (f"Prüfer des Themas „{thema}“ auf „Automatisch“ stellen?\n\nDann gilt wieder die Regel von pruefkreis "
                 "(Prüfer aus einer anderen Modellfamilie als der Master).\n\nEs wird keine Sitzung gestartet.")
    else:
        alt_name = pruefer_wahl.anzeige_name(zeile.pruefer_wert)
        neu_name = pruefer_wahl.anzeige_name(wert)
        frage = (f"Prüfer des Themas „{thema}“ von {alt_name} auf {neu_name} stellen?"
                 f"\n\npruefkreis nutzt künftig {neu_name} für dieses Thema – auch wenn er zur Familie des "
                 "Masters gehört. `--sensibel` prüft weiter immer Hermes, ein ausdrückliches `--pruefer` geht vor.")
        if rollen_anzeige.gleiche_familie(zeile.pk_master, wert, zeile.arbeitsweise):
            frage += "\n\nAchtung: gleiche Familie wie der Master – das weicht von AGENTS.md ab (Ihre Wahl)."
        frage += "\n\nEs wird keine Sitzung gestartet."

    def lauf() -> Ergebnis:
        try:
            pruefer_wahl.setzen(thema, wert)
        except Exception as fehler:  # noqa: BLE001 - jeder Fehler wird gemeldet, nichts bricht das Fenster
            return Ergebnis(False, f"{thema}: nicht geändert – {_begrenzt(fehler)}")
        return Ergebnis(True, f"{thema}: Prüfer {pruefer_wahl.anzeige_name(wert)} gespeichert – keine Sitzung gestartet.")

    return Aktion("Prüfer wählen", frage, lauf)


def ausfuehrer_aktion(snap: Uebersicht, thema: str, wert: str) -> Aktion:
    """Ausführer eines Themas setzen (`modi.worker_setzen(thema, wert, repo=<Repo der Aufnahme>)`).

    Ein Wechsel setzt das Modell zurück (Standard des Werkzeugs, bei Hermes die feste Kennung, bei Workflow keins) –
    die Rückfrage nennt das. Verstöße gegen die Vibe-Regel meldet `modi` als Fehler im Ergebnis.
    """
    repo = _schreiben_pruefen(snap)
    zeile = _thema_zeile_finden(snap, thema)
    if wert not in AUSFUEHRER_WERTE:
        raise AktionAbgelehnt(f"Unbekannter Ausführer: {wert!r}")
    if wert == zeile.worker_wert:
        raise AktionAbgelehnt(f"{thema}: Ausführer ist schon {AUSFUEHRER_TEXTE[wert]}")
    bisher = zeile.modell_wert or STANDARD_MODELL
    if wert == "hermes":
        modell_satz = f"Das Modell wird auf die feste Kennung {rollen_anzeige.HERMES_ANZEIGE} gesetzt (bisher: {bisher})."
    elif wert == modi.WORKFLOW:
        modell_satz = "Das Modell wird zurückgesetzt – bei Workflow gibt es kein festes Modell (nach Matrix aufgelöst)."
    else:
        modell_satz = f"Das Modell wird auf „{STANDARD_MODELL}“ des Werkzeugs zurückgesetzt (bisher: {bisher})."
    frage = (f"Ausführer des Themas „{thema}“ von {AUSFUEHRER_TEXTE.get(zeile.worker_wert, zeile.worker_wert)} auf "
             f"{AUSFUEHRER_TEXTE[wert]} stellen?\n\n{modell_satz}\n\nGespeichert wird die Ausführervorgabe für den "
             "nächsten bereinigten Coding-Auftrag; es wird keine Sitzung gestartet.")

    def lauf() -> Ergebnis:
        if not schreibbar(repo):
            return Ergebnis(False, NUR_ANZEIGE)
        try:
            profil = modi.worker_setzen(thema, wert, repo=repo)
        except Exception as fehler:  # noqa: BLE001
            return Ergebnis(False, f"{thema}: nicht geändert – {_begrenzt(fehler)}")
        return Ergebnis(True, anzeige.ausfuehrer_meldung(thema, wert, getattr(profil, "modell", None)))

    return Aktion("Ausführer setzen", frage, lauf)


def modell_aktion(snap: Uebersicht, thema: str, modell: str | None) -> Aktion:
    """Ausführermodell setzen (`modi.modell_setzen(thema, modell, repo=<Repo der Aufnahme>)`); `None` = Standard.

    Nur für Claude/Codex mit einem Wert aus der Modellliste (`modell_liste`); Hermes und Workflow haben kein wählbares Modell.
    """
    repo = _schreiben_pruefen(snap)
    zeile = _thema_zeile_finden(snap, thema)
    if zeile.worker_wert not in (*modelle.PROVIDER, "agy"):
        raise AktionAbgelehnt(f"{thema}: Ausführer {AUSFUEHRER_TEXTE.get(zeile.worker_wert, zeile.worker_wert)} "
                              "hat kein wählbares Modell")
    liste = modell_liste(zeile, snap.kataloge)
    if modell not in [wert for _, wert in liste.eintraege]:
        raise AktionAbgelehnt(f"{thema}: Modell steht nicht im geprüften Katalog – nichts geändert")
    if modell == zeile.modell_wert:
        raise AktionAbgelehnt(f"{thema}: Modell ist schon {liste.aktuell}")
    neu = next(text for text, wert in liste.eintraege if wert == modell)
    frage = (f"Ausführermodell des Themas „{thema}“ von {liste.aktuell} auf {neu} stellen?\n\nGespeichert wird die "
             "Vorgabe für den nächsten bereinigten Coding-Auftrag; es wird keine Sitzung gestartet.")

    def lauf() -> Ergebnis:
        if not schreibbar(repo):
            return Ergebnis(False, NUR_ANZEIGE)
        try:
            profil = modi.modell_setzen(thema, modell, repo=repo)
        except Exception as fehler:  # noqa: BLE001
            return Ergebnis(False, f"{thema}: nicht geändert – {_begrenzt(fehler)}")
        return Ergebnis(True, anzeige.ausfuehrer_meldung(thema, zeile.worker_wert, getattr(profil, "modell", modell)))

    return Aktion("Modell setzen", frage, lauf)


def auto_aktion(snap: Uebersicht, thema: str, an: bool) -> Aktion:
    """Auto-Freigabe des Paares ändern (`paare.aktiv_setzen`) – **nur** die Paarfreigabe.

    Der Hauptschalter Automatik (`automatik_aktion`) bleibt ein eigener Knopf und wird hier nie berührt
    (`anzeige.automatik_setzen` wird nie aufgerufen). Ohne Codex-Paar gibt es nichts zu schalten.
    """
    if not snap.schreiben:
        raise AktionAbgelehnt(NUR_ANZEIGE)
    zeile = _thema_zeile_finden(snap, thema)
    if zeile.paar_aktiv is None:
        raise AktionAbgelehnt(f"{thema}: ohne Codex-Paar – keine Auto-Freigabe möglich")
    if an not in AUTO_WERTE:
        raise AktionAbgelehnt(f"Unbekannte Auto-Freigabe: {an!r}")
    if an == zeile.paar_aktiv:
        raise AktionAbgelehnt(f"{thema}: Auto-Freigabe ist schon {AUTO_TEXTE[an]}")
    if an:
        frage = (f"Auto-Freigabe des Themas „{thema}“ einschalten?\n\nGespeichert wird nur die Freigabe des Paares. Sie "
                 "wirkt erst, wenn der Hauptschalter Automatik an ist und der Master „nach Kontingent“ gilt; der "
                 "Hauptschalter bleibt unverändert.")
    else:
        frage = (f"Auto-Freigabe des Themas „{thema}“ ausschalten?\n\nDie Automatik fasst dieses Thema dann nicht mehr an; "
                 "der Hauptschalter bleibt unverändert.")
    master, schalter = zeile.master_wert, snap.automatik

    def lauf() -> Ergebnis:
        try:
            paare.aktiv_setzen(thema, an)
        except Exception as fehler:  # noqa: BLE001
            return Ergebnis(False, f"{thema}: nicht geändert – {_begrenzt(fehler)}")
        return Ergebnis(True, f"{thema}: Auto-Freigabe {AUTO_TEXTE[an]} gespeichert – "
                              f"{anzeige.auto_zustand(schalter, an, master)[1]}.")

    return Aktion("Auto-Freigabe", frage, lauf)


def _bericht_ergebnis(bericht: alle.Bericht, ueberschrift: str) -> Ergebnis:
    text = ueberschrift + (f" – {bericht.offen} offen" if bericht.offen else "")
    return Ergebnis(bericht.offen == 0, text, "\n".join(bericht.zeilen))


def alle_aktion(snap: Uebersicht, richtung: str) -> Aktion:
    """„Alle nach Kontingent“ (`richtung="kontingent"`) bzw. „Alle wie vorher“ (`"zurueck"`)."""
    repo = _schreiben_pruefen(snap)
    if richtung == "kontingent":
        titel, ueberschrift = "Alle nach Kontingent", "Alle Themen nach Kontingent"
        frage = ("Alle Themen auf „nach Kontingent“ stellen?\n\nFeste Rollen (Claude, Codex) werden vorher "
                 "gemerkt; Hermes-Themen bleiben unberührt.")
        funktion = alle.auf_kontingent
    elif richtung == "zurueck":
        titel, ueberschrift = "Alle wie vorher", "Gemerkte Rollen wiederhergestellt"
        frage = ("Die gemerkten Rollen wiederherstellen?\n\nNur Themen, die noch auf „nach Kontingent“ oder schon "
                 "auf der gemerkten Rolle stehen, werden zurückgestellt.")
        funktion = alle.zurueck
    else:
        raise AktionAbgelehnt(f"Unbekannte Sammelaktion: {richtung!r}")

    def lauf() -> Ergebnis:
        if not schreibbar(repo):
            return Ergebnis(False, NUR_ANZEIGE)
        try:
            bericht = funktion(repo=repo)
        except Exception as fehler:  # noqa: BLE001
            return Ergebnis(False, f"{titel}: nichts geändert – {_begrenzt(fehler)}")
        return _bericht_ergebnis(bericht, ueberschrift)

    return Aktion(titel, frage, lauf)


def automatik_aktion(snap: Uebersicht) -> Aktion:
    """Hauptschalter Automatik umschalten (Datei `einstellungen.json`, kein Repo-Zugriff).

    Ist der Zustand unbekannt (`automatik is None`), wird nichts angeboten: `AktionAbgelehnt`.
    """
    if snap.automatik is None:
        raise AktionAbgelehnt("Automatikzustand unbekannt – erst neu laden.")
    neu = not snap.automatik
    if neu:
        frage = ("Automatik einschalten?\n\nDann dürfen aktive Themen-Paare mit Master „nach Kontingent“ beim "
                 "Limit automatisch übergeben werden.")
    else:
        frage = "Automatik ausschalten?\n\nEs wird dann nichts mehr automatisch übergeben."

    def lauf() -> Ergebnis:
        try:
            anzeige.automatik_setzen(neu)
        except Exception as fehler:  # noqa: BLE001
            return Ergebnis(False, f"Automatik nicht geändert – {_begrenzt(fehler)}")
        return Ergebnis(True, f"Automatik {'an' if neu else 'aus'}.")

    return Aktion("Automatik", frage, lauf)


def kaskade_rueckweg_aktion(snap: Uebersicht) -> Aktion:
    """Optionalen Kaskaden-Rückweg umschalten (Datei `einstellungen.json`, kein Repo-Zugriff).

    Ist der Zustand unbekannt (`kaskade_rueckweg is None`), wird nichts angeboten: `AktionAbgelehnt`.
    """
    if snap.kaskade_rueckweg is None:
        raise AktionAbgelehnt("Kaskaden-Rückweg unbekannt – erst neu laden.")
    neu = not snap.kaskade_rueckweg
    if neu:
        frage = ("Kaskaden-Rückweg einschalten?\n\nDann darf die 4-Harness-Kaskade Themen nach Cooldown "
                 "automatisch auf einen früheren freien Primär-Harness in der Kette zurückgeben.")
    else:
        frage = ("Kaskaden-Rückweg ausschalten?\n\nThemen bleiben dann beim aktuellen Harness, "
                 "bis dessen Kontingent-Schwelle erreicht wird.")

    def lauf() -> Ergebnis:
        try:
            anzeige.kaskade_rueckweg_setzen(neu)
        except Exception as fehler:  # noqa: BLE001
            return Ergebnis(False, f"Kaskaden-Rückweg nicht geändert – {_begrenzt(fehler)}")
        return Ergebnis(True, f"Kaskaden-Rückweg {'an' if neu else 'aus'}.")

    return Aktion("Kaskaden-Rückweg", frage, lauf)


# --- Modul als eigenen Prozess starten ---------------------------------------------------------------------

def modul_befehl(modul: str, *args: str) -> list[str]:
    """Befehl, der `orbitdesk.<modul>` als eigenen Prozess startet: `pythonw.exe` neben `sys.executable`,
    sonst dieses Python."""
    programm = Path(sys.executable)
    ohne_konsole = programm.with_name("pythonw.exe")
    if ohne_konsole.is_file():
        programm = ohne_konsole
    cmd = [str(programm), "-m", f"orbitdesk.{modul}"]
    cmd.extend(args)
    return cmd


def modul_starten(modul: str, *args: str) -> None:
    """Modul als eigenen Prozess starten (ohne Konsole), z. B. den Webserver (`cli web`)."""
    paket = str(Path(__file__).resolve().parent.parent)
    umgebung = dict(os.environ)
    umgebung["PYTHONPATH"] = paket + (os.pathsep + umgebung["PYTHONPATH"] if umgebung.get("PYTHONPATH") else "")
    if getattr(sys, "frozen", False):      # Paket: sonst nutzt der neue Prozess den entpackten Ordner dieses Prozesses mit
        umgebung["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    subprocess.Popen(modul_befehl(modul, *args), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, close_fds=True, env=umgebung,
                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def thema_anlegen(thema: str, master: str = "kontingent", pruefer: str = "automatisch",
                  worker: str = "workflow", vibe: bool = False, repo: Path | None = None) -> None:
    """Ein neues Thema mit Workflow-Vorgaben sauber anlegen."""
    paare.thema_pruefen(thema)
    paare.setzen(thema, thema, paare.laufend_bilden(thema), aktiv=True)
    modi.master_setzen(thema, master, repo=repo)
    modi.worker_setzen(thema, worker, repo=repo)
    modi.vibe_setzen(thema, vibe, repo=repo)
    pruefer_wahl.setzen(thema, pruefer)
