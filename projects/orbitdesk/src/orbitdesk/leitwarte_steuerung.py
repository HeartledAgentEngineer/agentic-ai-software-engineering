"""Steuerung im Glaspult (#111): dieselben Schaltaktionen wie Tk-Übersicht, Tray und CLI – nur im Web.

Es gibt hier keine eigene Schaltlogik. Jede Aktion kommt aus `uebersicht_modell.*_aktion` (bzw. für die
Wechsel-Schwelle aus `anzeige.schwelle_setzen`) und läuft zweistufig wie im Tk-Fenster:

1. Anfrage ohne `bestaetigt` → die Rückfrage (`Aktion.frage`) kommt zurück, nichts wird geschrieben.
2. Dieselbe Anfrage mit `bestaetigt: true` → der Zustand wird frisch aufgenommen, die Aktion erneut gebaut
   (alle Prüfungen laufen noch einmal) und erst dann ausgeführt.

Themenbezogene Änderungen sind gesperrt, solange das Wechselregister nicht prüfbar ist oder für das Thema eine
Übergabe läuft – dieselbe Sperre wie beim Übernehmen von Entwürfen im Tk-Fenster.
"""
from __future__ import annotations

import sys
import threading
from dataclasses import asdict
from typing import Any, Callable

from . import anzeige, assistent, assistent_vorgaenge, chat_inspektor, codex_ziel, kaskade, leiste_auftrag, modelle, modi, orbi_anstoss, paare
from . import leitwarte_verwaltung as verwaltung, matrix_konfiguration, projekt_folge, rueckgabe, tablet_dienst, tablet_zugang, wechsel
from . import weiter_wenn_frei, zustand
from .leitwarte_bindung import chat_projekt, projekt
from . import uebersicht_modell as um

ARTEN = ("automatik", "rueckweg", "chat_zusammenhang", "weiter_frei", "schwelle", "alle", "master", "ausfuehrer", "pruefer", "auto", "arbeitsweise",
         "weg", "modell", "fortsetzen", "thema_anlegen",
         "standard_master", "anmelden", "modelle", "beenden", "weiter", "anstoss", "zielstart", "zielweiter", "landen", "programme",
         *tablet_dienst.ARTEN, *verwaltung.ARTEN)
THEMEN_ARTEN = ("weiter_frei", "master", "ausfuehrer", "pruefer", "auto", "arbeitsweise", "modell", "weiter", "anstoss", "zielstart", "zielweiter", "landen", "programme",
                *verwaltung.THEMEN_ARTEN)
ALLE_WERTE = ("kontingent", "zurueck")
OHNE_FRAGE = ("anmelden", "modelle", *verwaltung.OHNE_FRAGE)       # ändert nichts an der Arbeit: ein Klick genügt


class SteuerFehler(Exception):
    """Die Aktion ist nicht erlaubt oder unbekannt; der Text geht unverändert an die Oberfläche."""


def _wahl(werte, texte) -> list[dict[str, str]]:
    return [{"wert": str(w), "text": str(texte.get(w, w))} for w in werte]


def offene_vorgaenge() -> list[dict[str, str]]:
    """Nicht abgeschlossene Wechselvorgänge (ID, Thema, Phase) ohne sensible Themen; unlesbar = leer."""
    try:
        vorgaenge = assistent_vorgaenge.lesen()
    except Exception:  # noqa: BLE001 - unlesbares/korruptes Register darf stand() nicht abbrechen
        return []
    return [{"id": v.id, "thema": v.thema, "phase": v.phase} for v in vorgaenge
            if v.phase not in assistent_vorgaenge.ENDGUELTIG and not chat_inspektor.ist_sensibles_thema(v.thema)]


def _modelle(t: um.ThemaZeile, snap: um.Uebersicht) -> dict[str, Any]:
    """Wählbare Ausführermodelle eines Themas (nur Claude/Codex/Antigravity), sonst leer."""
    if t.worker_wert not in (*modelle.PROVIDER, "agy"):
        return {"modelle": [], "modell_wert": None, "modell_text": ""}
    try:
        liste = um.modell_liste(t, snap.kataloge)
    except Exception:  # noqa: BLE001 - ein kaputter Katalog darf die Steuerung nicht leeren
        return {"modelle": [], "modell_wert": None, "modell_text": ""}
    return {"modelle": [{"text": text, "wert": wert} for text, wert in liste.eintraege],
            "modell_wert": t.modell_wert, "modell_text": liste.aktuell}


def warnungen(snap: um.Uebersicht) -> list[str]:
    """Was sonst unbemerkt bliebe (#402). Datenschutz-Hinweise nur als Anzahl, ohne Projektnamen."""
    offen = sum(1 for h in snap.hinweise if h.startswith(um.DATENSCHUTZ_HINWEIS_PRAEFIX))
    texte = [h.removeprefix("Hinweis: ") for h in snap.hinweise if h.startswith("Hinweis: ")]
    if offen:
        texte.insert(0, "Datenschutz: " + ("1 sensibles Projekt steht" if offen == 1 else f"{offen} sensible Projekte stehen")
                     + " nicht auf Hermes. Bitte unten beim Projekt ändern.")
    return texte


def stand(aufnehmen: Callable[[], um.Uebersicht] = um.aufnehmen,
          vorgaenge_fn: Callable[[], list[dict[str, str]]] = offene_vorgaenge,
          aussicht_fn: Callable[[], dict[str, kaskade.Aussicht]] = kaskade.wechsel_aussicht) -> dict[str, Any]:
    """Schaltzustand für das Glaspult (nur lesen)."""
    snap = aufnehmen()
    try:
        weiter, landen, ohne_anstoss, ohne_ziel = projekt_folge.weiter(), projekt_folge.landen(), orbi_anstoss.aus(), codex_ziel.aus()
    except projekt_folge.sqlite3.Error:
        weiter = landen = ohne_anstoss = ohne_ziel = None        # nicht lesbar: die Oberfläche zeigt den Schalter dann nicht
    try:
        aussicht = {t: asdict(a) for t, a in aussicht_fn().items()}
    except Exception:  # noqa: BLE001 - nicht prüfbar: die Oberfläche sagt das, statt etwas zu versprechen
        aussicht = {}
    return {
        "automatik_weg": anzeige.automatik_weg(),
        "wege": _wahl(anzeige.AUTOMATIK_WEGE, anzeige.WEG_NAMEN),
        "vorgaenge": vorgaenge_fn(),
        "orbi": verwaltung.orbi_stand(),
        "automatik": snap.automatik,
        "kaskade_rueckweg": snap.kaskade_rueckweg,
        "chat_zusammenhang": anzeige.chat_zusammenhang_an(),
        "schwelle": snap.schwelle,
        "tablet": tablet_dienst.stand(),
        "standard_master": zustand.lesen().master,
        "standard_wahl": _wahl(zustand.MASTER, anzeige.MASTER_NAMEN),
        "schwellen": list(anzeige.SCHWELLEN),
        "lage": snap.lage,
        "lage_text": snap.lage_text,
        "schreiben": snap.schreiben,
        "schreib_hinweis": snap.schreib_hinweis,
        "warnungen": warnungen(snap),
        "wechsel_pruefbar": snap.wechsel_pruefbar,
        "wechsel_themen": list(snap.wechsel_themen),
        "wahl": {
            "master": _wahl(um.MASTER_WERTE, um.MASTER_TEXTE),
            "ausfuehrer": _wahl(um.AUSFUEHRER_WERTE, um.AUSFUEHRER_TEXTE),
            "pruefer": _wahl(um.PRUEFER_WERTE, um.PRUEFER_TEXTE),
            "arbeitsweise": _wahl(um.ARBEITSWEISE_WERTE, um.ARBEITSWEISE_TEXTE),
        },
        "themen": [{
            "thema": t.thema, "master": t.master, "master_wert": t.master_wert,
            "ausfuehrer": t.ausfuehrer, "worker_wert": t.worker_wert,
            "pruefer": t.pruefer, "pruefer_wert": t.pruefer_wert, "pruefer_warnung": t.pruefer_warnung,
            "auto": t.auto, "auto_zustand": t.auto_zustand, "paar_aktiv": t.paar_aktiv,
            "aussicht": aussicht.get(t.thema),
            "arbeitsweise": t.arbeitsweise, "wartet_auf": t.wartet_auf, "aktivitaet": t.aktivitaet,
            "weiter": None if weiter is None or chat_inspektor.ist_sensibles_thema(t.thema) else chat_projekt(t.thema) in weiter,
            # Nur wo die nächste Aufgabe von allein startet, soll der Chat auch ohne Nutzer weiterarbeiten.
            "anstoss": None if not weiter or ohne_anstoss is None or chat_projekt(t.thema) not in weiter else chat_projekt(t.thema) not in ohne_anstoss,
            "zielweiter": None if not weiter or ohne_ziel is None or chat_projekt(t.thema) not in weiter else chat_projekt(t.thema) not in ohne_ziel,
            "landen": None if landen is None or chat_inspektor.ist_sensibles_thema(t.thema) else chat_projekt(t.thema) in landen,
            "programme": list(matrix_konfiguration.kaskade_reihenfolge(t.thema)),
            **_modelle(t, snap),
        } for t in snap.themen],
    }


def _schalter_aktion(snap: um.Uebersicht, art: str, wert: Any) -> um.Aktion:
    if not isinstance(wert, bool):
        raise SteuerFehler(f"{art}: Wert an/aus (true/false) erforderlich.")
    if art == "automatik":
        if snap.automatik == wert:
            raise SteuerFehler(f"Automatik ist schon {'an' if wert else 'aus'}.")
        return um.automatik_aktion(snap)
    if snap.kaskade_rueckweg == wert:
        raise SteuerFehler(f"Kaskaden-Rückweg ist schon {'an' if wert else 'aus'}.")
    return um.kaskade_rueckweg_aktion(snap)


def _schwelle_aktion(snap: um.Uebersicht, wert: Any) -> um.Aktion:
    if isinstance(wert, bool) or not isinstance(wert, int) or wert not in anzeige.SCHWELLEN:
        raise SteuerFehler(f"Wechsel-Schwelle muss einer von {', '.join(map(str, anzeige.SCHWELLEN))} sein.")
    if wert == snap.schwelle:
        raise SteuerFehler(f"Wechsel-Schwelle ist schon {wert} %.")
    frage = (f"Wechsel-Schwelle von {snap.schwelle} % auf {wert} % stellen?\n\nAb diesem Verbrauch gilt ein Abo als "
             "im Limit; die Automatik übergibt dann (wenn sie an ist).")

    def lauf() -> um.Ergebnis:
        try:
            anzeige.schwelle_setzen(wert)
        except Exception as fehler:  # noqa: BLE001 - jeder Fehler wird gemeldet
            return um.Ergebnis(False, f"Schwelle nicht geändert – {str(fehler)[:400]}")
        return um.Ergebnis(True, f"Wechsel-Schwelle {wert} %.")

    return um.Aktion("Wechsel-Schwelle", frage, lauf)


def _weg_aktion(wert: Any) -> um.Aktion:
    if wert not in anzeige.AUTOMATIK_WEGE:
        raise SteuerFehler(f"Automatik-Weg muss einer von {', '.join(anzeige.AUTOMATIK_WEGE)} sein.")
    alt = anzeige.automatik_weg()
    if wert == alt:
        raise SteuerFehler(f"Automatik-Weg ist schon „{anzeige.WEG_NAMEN[wert]}“.")
    frage = (f"Weg der Limit-Automatik von „{anzeige.WEG_NAMEN.get(alt, alt)}“ auf „{anzeige.WEG_NAMEN[wert]}“ stellen?\n\n"
             "Gilt für die nächste automatische Übergabe; laufende Vorgänge bleiben unverändert.")

    def lauf() -> um.Ergebnis:
        try:
            anzeige.automatik_weg_setzen(wert)
        except Exception as fehler:  # noqa: BLE001
            return um.Ergebnis(False, f"Weg nicht geändert – {str(fehler)[:400]}")
        return um.Ergebnis(True, f"Automatik-Weg: {anzeige.WEG_NAMEN[wert]}.")

    return um.Aktion("Automatik-Weg", frage, lauf)


def _fortsetzen_aktion(wert: Any) -> um.Aktion:
    offen = {v["id"]: v for v in offene_vorgaenge()}
    if wert is None:
        ids = list(offen)
        if not ids:
            raise SteuerFehler("Kein offener Wechselvorgang.")
    elif isinstance(wert, str) and wert in offen:
        ids = [wert]
    else:
        raise SteuerFehler("Unbekannter oder abgeschlossener Wechselvorgang.")
    namen = ", ".join(f"{offen[i]['thema']} ({offen[i]['phase']})" for i in ids)
    frage = (f"Wechselvorgang weiterführen: {namen}?\n\nDer Assistent setzt jeden Vorgang an seiner Phase fort "
             "(wie „masterwechsel fortsetzen“); bereits erledigte Schritte werden nicht wiederholt.")

    def lauf() -> um.Ergebnis:
        zeilen, ok = [], True
        for ident in ids:
            try:
                v = assistent.fortsetzen(ident)
                zeilen.append(f"{v.thema}: {v.phase}")
            except (assistent_vorgaenge.AssistentFehler, OSError) as fehler:
                ok = False
                zeilen.append(f"{offen[ident]['thema']}: nicht fortgesetzt – {str(fehler)[:200]}")
        return um.Ergebnis(ok, "; ".join(zeilen))

    return um.Aktion("Übergabe fortsetzen", frage, lauf)


def _thema_anlegen_aktion(snap: um.Uebersicht, wert: Any) -> um.Aktion:
    if not isinstance(wert, dict):
        raise SteuerFehler("Thema anlegen: {thema, master} erforderlich.")
    thema, master = wert.get("thema"), wert.get("master", "claude")
    if not isinstance(thema, str) or paare.THEMA_MUSTER.fullmatch(thema) is None:
        raise SteuerFehler("Themenname: Kleinbuchstaben, Ziffern und Bindestrich, höchstens 80 Zeichen.")
    if master not in modi.MASTER_WERTE:
        raise SteuerFehler(f"Masterrolle muss einer von {', '.join(modi.MASTER_WERTE)} sein.")
    if any(t.thema == thema for t in snap.themen):
        raise SteuerFehler(f"{thema}: Thema gibt es schon.")
    frage = (f"Thema „{thema}“ mit Master {anzeige.ROLLEN_NAMEN[master]} anlegen?\n\nAngelegt werden Profil und "
             "Besitzdatei (ohne Codex-Paar); es wird keine Sitzung gestartet.")

    def lauf() -> um.Ergebnis:
        try:
            modi.thema_anlegen(thema, master)
        except (modi.ModusFehler, OSError) as fehler:
            return um.Ergebnis(False, f"Thema nicht angelegt – {str(fehler)[:400]}")
        return um.Ergebnis(True, f"{thema}: angelegt – Master {anzeige.ROLLEN_NAMEN[master]}.")

    return um.Aktion("Thema anlegen", frage, lauf)


def _standard_master_aktion(wert: Any) -> um.Aktion:
    if wert not in zustand.MASTER:
        raise SteuerFehler(f"Standard-Programm muss eines von {', '.join(zustand.MASTER)} sein.")
    name = anzeige.MASTER_NAMEN.get(wert, wert)
    if zustand.lesen().master == wert:
        raise SteuerFehler(f"{name} ist schon das Standard-Programm.")
    frage = f"{name} als Standard für alle Projekte ohne eigene Wahl setzen?"
    if wert == "codex":
        frage += "\n\nProjekte mit eingeschaltetem Wechsel und verbundenem Codex-Chat bekommen dann eine Übergabe-Nachricht."

    def lauf() -> um.Ergebnis:
        ergebnis = wechsel.wechseln(wert)
        if ergebnis.art == "gewechselt" and wert == "codex":
            threading.Thread(target=_rueckgabe, daemon=True).start()
        if ergebnis.art == "fehler":
            return um.Ergebnis(False, anzeige.wechsel_hinweis(ergebnis))
        return um.Ergebnis(True, f"{name} ist jetzt der Standard.")

    return um.Aktion("Standard-Programm", frage, lauf)


def _weiter_aktion(thema: str, wert: Any) -> um.Aktion:
    """#200: Nach einem Merge die nächste wartende Aufgabe an den verbundenen Chat geben. Vorgabe ist aus."""
    if not isinstance(wert, bool):
        raise SteuerFehler("Nächste Aufgabe starten: Wert an/aus (true/false) erforderlich.")
    if chat_inspektor.ist_sensibles_thema(thema):
        raise SteuerFehler("Dieses Projekt startet nie von allein.")
    if wert:
        frage = (f"{thema}: nach jeder fertigen Aufgabe die nächste von allein starten?\n\nSobald ein Pull Request gemergt ist, bekommt "
                 "der verbundene Chat die oberste wartende Aufgabe. Das verbraucht Kontingent, auch wenn du nicht am PC bist. "
                 "Ist das Programm im Limit oder arbeiten schon genug Projekte, wartet OrbitDesk.")
    else:
        frage = f"{thema}: nach einer fertigen Aufgabe anhalten?\n\nWas gerade läuft, läuft weiter."

    def lauf() -> um.Ergebnis:
        try:
            projekt_folge.weiter_setzen(thema, wert)
        except (OSError, ValueError, projekt_folge.sqlite3.Error):
            return um.Ergebnis(False, f"{thema}: nicht gespeichert.")
        return um.Ergebnis(True, f"{thema}: " + ("Die nächste Aufgabe startet ab jetzt nach jedem Merge." if wert else
                                                 "Nach der laufenden Aufgabe ist Schluss."))

    return um.Aktion("Nächste Aufgabe starten", frage, lauf)


def _anstoss_aktion(thema: str, wert: Any) -> um.Aktion:
    if not isinstance(wert, bool):
        raise SteuerFehler("Orbi antwortet: Wert an/aus (true/false) erforderlich.")
    if chat_inspektor.ist_sensibles_thema(thema):
        raise SteuerFehler("In diesem Projekt antwortet Orbi nie für dich.")
    if wert:
        frage = (f"{thema}: Soll Orbi antworten, wenn der Chat stehen bleibt?\n\nSteht der Chat eine Minute still, obwohl noch Arbeit offen ist, "
                 "beantwortet Orbi seine Frage an deiner Stelle oder stößt ihn an. Das verbraucht Kontingent. Bei Löschen, Geld, "
                 "Zugangsdaten, Veröffentlichen, persönlichen Daten, SPS und Regeln fragt er dich.")
    else:
        frage = f"{thema}: Orbi nicht mehr antworten lassen?\n\nBleibt der Chat mit einer Frage stehen, wartet er dann auf dich."

    def lauf() -> um.Ergebnis:
        try:
            orbi_anstoss.schalten(thema, wert)
        except (OSError, ValueError, projekt_folge.sqlite3.Error):
            return um.Ergebnis(False, f"{thema}: nicht gespeichert.")
        return um.Ergebnis(True, f"{thema}: " + ("Orbi hält den Chat ab jetzt in Gang." if wert else "Orbi antwortet hier nicht mehr für dich."))

    return um.Aktion("Orbi antwortet für dich", frage, lauf)


def _zusammenhang_aktion(wert: Any) -> um.Aktion:
    """#279: Darf bei einer Übergabe Text aus dem alten Chat mitgehen? Vorgabe ist nein."""
    if not isinstance(wert, bool):
        raise SteuerFehler("Chat mitgeben: Wert an/aus (true/false) erforderlich.")
    frage = ("Bei einer Übergabe die letzten drei Wünsche und die letzte Antwort mitgeben?\n\nSie gehen damit an den Anbieter des "
             "übernehmenden Programms. Findet der Filter etwas Persönliches, einen Schlüssel oder einen Pfad, geht gar nichts aus dem Chat "
             "mit. Hermes und sensible Projekte sind immer ausgenommen.") if wert else (
             "Künftig keinen Text aus dem alten Chat mitgeben?\n\nAufgabe, Plan und Stand der Dateien gehen weiter mit.")

    def lauf() -> um.Ergebnis:
        try:
            anzeige.chat_zusammenhang_setzen(wert)
        except OSError:
            return um.Ergebnis(False, "Nicht gespeichert.")
        return um.Ergebnis(True, "Bei einer Übergabe gehen " + ("auch die letzten Wünsche aus dem Chat mit." if wert else "nur noch Aufgabe, Plan und Stand mit."))

    return um.Aktion("Chat bei Übergabe mitgeben", frage, lauf)


def _tablet_aktion(art: str, wert: Any) -> um.Aktion:
    """#488: Zugang für ein Gerät im eigenen Tailscale-Netz. Nur vom PC aus erreichbar."""
    if art == "tablet_schluessel":
        return um.Aktion("Neuer Tablet-Schlüssel", "Einen neuen Schlüssel anlegen?\n\nDer bisherige gilt dann sofort nicht mehr; das Tablet fragt "
                         "nach dem neuen.", lambda: um.Ergebnis(True, "Diesen Schlüssel am Tablet eingeben, er wird nur jetzt angezeigt: "
                                                                + tablet_zugang.schluessel_anlegen()))
    if not isinstance(wert, str):
        raise SteuerFehler("Tablet: Text erforderlich.")
    if art == "tablet" and wert not in tablet_dienst.UMFANG:
        raise SteuerFehler("Tablet: aus, ansehen oder bedienen.")
    if art == "tablet_geraet":
        try:
            wert = tablet_zugang.geraet_pruefen(wert)
        except ValueError as fehler:
            raise SteuerFehler(str(fehler)) from None
    elif wert != "aus" and not tablet_dienst.lesen()["geraet"]:
        raise SteuerFehler("Trag zuerst die Tailscale-Adresse des Tablets ein.")
    frage = {"aus": "Tablet-Zugang ausschalten?\n\nDas Tablet ist sofort gesperrt.",
             "ansehen": "Das Tablet darf OrbitDesk ansehen, aber nichts ändern?\n\nDer Zugang startet mit OrbitDesk.",
             "bedienen": "Das Tablet darf OrbitDesk ansehen und bedienen?\n\nWer Tablet und Schlüssel hat, kann damit Orbi und die Chats steuern. "
                         "Der Zugang startet mit OrbitDesk."}.get(wert, f"Nur noch das Gerät {wert} zulassen?")

    def lauf() -> um.Ergebnis:
        try:
            tablet_dienst.setzen(**({"geraet": wert} if art == "tablet_geraet" else {"umfang": wert}))
        except (OSError, ValueError):
            return um.Ergebnis(False, "Nicht gespeichert.")
        return um.Ergebnis(True, "Gerät gespeichert." if art == "tablet_geraet" else f"Tablet-Zugang: {tablet_dienst.UMFANG[wert]}.")

    return um.Aktion("Tablet-Zugang", frage, lauf)


def _weiter_frei_aktion(repo: Any, thema: str, wert: Any) -> um.Aktion:
    """#279: Auf das eigene Programm warten und den Chat danach einmal wecken."""
    if not isinstance(wert, bool):
        raise SteuerFehler("Weiter, sobald frei: Wert an/aus (true/false) erforderlich.")
    if chat_inspektor.ist_sensibles_thema(thema):
        raise SteuerFehler("Für dieses Projekt weckt OrbitDesk nie einen Chat.")
    frage = (f"{thema}: weitermachen, sobald das Programm wieder frei ist?\n\nOrbitDesk misst nach und weckt den verbundenen Chat dann "
             "genau einmal. Übernimmt vorher ein anderes Programm, entfällt das Warten.") if wert else f"{thema}: nicht mehr warten?"

    def lauf() -> um.Ergebnis:
        try:
            if not wert:
                weiter_wenn_frei.entfernen(thema)
                return um.Ergebnis(True, f"{thema}: wartet nicht mehr.")
            name = weiter_wenn_frei.merken(repo, thema)
        except weiter_wenn_frei.fs.Warten as grund:
            return um.Ergebnis(False, f"{thema}: {grund}.")
        except (OSError, projekt_folge.sqlite3.Error):
            return um.Ergebnis(False, f"{thema}: nicht gespeichert.")
        return um.Ergebnis(True, f"{thema}: Der Chat wird geweckt, sobald {name} frei ist.")

    return um.Aktion("Weiter, sobald frei", frage, lauf)


def _ziel_aktion(repo: Any, thema: str) -> um.Aktion:
    """#593: Ein Codex-Ziel fortsetzen, das am Limit stehen geblieben ist."""
    if chat_inspektor.ist_sensibles_thema(thema):
        raise SteuerFehler("Für dieses Projekt weckt OrbitDesk nie einen Chat.")
    frage = (f"{thema}: Codex-Ziel fortsetzen?\n\nCodex arbeitet dann von selbst weiter, bis das Ziel erreicht ist, und verbraucht "
             "Kontingent. Der Text des Ziels bleibt gleich.")

    def lauf() -> um.Ergebnis:
        try:
            return um.Ergebnis(True, f"{thema}: {codex_ziel.fortsetzen(repo, thema, vom_nutzer=True)}.")
        except codex_ziel.fs.Warten as grund:
            return um.Ergebnis(False, f"{thema}: {grund}.")
        except (OSError, codex_ziel.codex_messen.MessFehler, projekt_folge.sqlite3.Error):
            return um.Ergebnis(False, f"{thema}: Codex hat nicht geantwortet.")

    return um.Aktion("Ziel fortsetzen", frage, lauf)


def _zielweiter_aktion(thema: str, wert: Any) -> um.Aktion:
    if not isinstance(wert, bool):
        raise SteuerFehler("Codex-Ziel fortsetzen: Wert an/aus (true/false) erforderlich.")
    if chat_inspektor.ist_sensibles_thema(thema):
        raise SteuerFehler("Für dieses Projekt weckt OrbitDesk nie einen Chat.")
    frage = (f"{thema}: Codex-Ziel nach einem Limit selbst fortsetzen?\n\nIst Codex wieder frei und führt es das Projekt noch, macht es von "
             "allein am Ziel weiter. Das verbraucht Kontingent.") if wert else f"{thema}: Codex-Ziel nach einem Limit nicht mehr selbst fortsetzen?"

    def lauf() -> um.Ergebnis:
        try:
            codex_ziel.schalten(thema, wert)
        except (OSError, ValueError, projekt_folge.sqlite3.Error):
            return um.Ergebnis(False, f"{thema}: nicht gespeichert.")
        return um.Ergebnis(True, f"{thema}: " + ("Das Ziel läuft nach dem Limit von allein weiter." if wert else "Das Ziel wartet nach dem Limit auf dich."))

    return um.Aktion("Codex-Ziel nach dem Limit", frage, lauf)


def _landen_aktion(thema: str, wert: Any) -> um.Aktion:
    """#432: Den verbundenen Chat für offene Pull Requests wecken. Zusammenführen macht der Chat. Vorgabe ist aus."""
    if not isinstance(wert, bool):
        raise SteuerFehler("Pull Requests zu Ende bringen: Wert an/aus (true/false) erforderlich.")
    if chat_inspektor.ist_sensibles_thema(thema):
        raise SteuerFehler("Für dieses Projekt weckt OrbitDesk nie einen Chat.")
    if wert:
        frage = (f"{thema}: Pull Requests von allein zu Ende bringen?\n\nWird die Prüfung grün oder rot oder fehlt main, weckt OrbitDesk "
                 "den verbundenen Chat. Er repariert, holt main nach und darf selbst zusammenführen. Das verbraucht Kontingent, auch wenn "
                 "du nicht am PC bist. Schon offene Pull Requests zählen mit. Für automatische Updates entsteht je eine öffentliche "
                 "Aufgabe auf GitHub.")
    else:
        frage = f"{thema}: Chat nicht mehr für Pull Requests wecken?\n\nWas schon verschickt ist, bleibt verschickt."

    def lauf() -> um.Ergebnis:
        try:
            projekt_folge.landen_setzen(thema, wert)
        except (OSError, ValueError, projekt_folge.sqlite3.Error):
            return um.Ergebnis(False, f"{thema}: nicht gespeichert.")
        return um.Ergebnis(True, f"{thema}: " + ("OrbitDesk weckt den Chat ab jetzt für offene Pull Requests." if wert else
                                                 "OrbitDesk weckt den Chat nicht mehr für Pull Requests."))

    return um.Aktion("Pull Requests zu Ende bringen", frage, lauf)


def _programme_aktion(thema: str, wert: Any) -> um.Aktion:
    """#200: Wer springt in welcher Reihenfolge ein, wenn ein Programm im Limit ist."""
    if (not isinstance(wert, list) or not wert or not all(isinstance(h, str) and h in matrix_konfiguration.PROGRAMM_NAMEN for h in wert)
            or len(set(wert)) != len(wert)):
        raise SteuerFehler("Reihenfolge der Programme ist ungültig.")
    if chat_inspektor.ist_sensibles_thema(thema):
        raise SteuerFehler("Dieses Projekt bleibt immer bei Hermes.")
    text = " → ".join(matrix_konfiguration.PROGRAMM_NAMEN[h] for h in wert)

    def lauf() -> um.Ergebnis:
        ok = matrix_konfiguration.themen_einstellungen_schreiben(
            thema, {"rotation": " ➔ ".join(matrix_konfiguration.PROGRAMM_NAMEN[h] for h in wert)})
        return um.Ergebnis(ok, f"{thema}: Reihenfolge {text} gespeichert." if ok else f"{thema}: nicht gespeichert.")

    return um.Aktion("Reihenfolge der Programme", f"{thema}: Bei Limit in dieser Reihenfolge einspringen?\n\n{text}", lauf)


def _rueckgabe() -> None:
    try:
        rueckgabe.rueckgabe()
    except Exception as fehler:  # noqa: BLE001 - läuft im Hintergrund; nur die Fehlerklasse
        print(f"Rückgabe fehlgeschlagen ({type(fehler).__name__})", file=sys.stderr)


def _symbol_aktion(art: str) -> um.Aktion:
    titel, frage, gut = {
        "anmelden": ("Anmelden bei Claude", "", "Anmeldung geöffnet. Schließe sie im Browser ab."),
        "modelle": ("Modelle abgleichen", "", "Abgleich gestartet. Neue Modelle stehen gleich in der Auswahl."),
        "beenden": ("OrbitDesk beenden", "OrbitDesk beenden?\n\nDas Symbol, die Messungen und der automatische Wechsel stoppen. "
                    "Laufende Chats arbeiten weiter. Starten kannst du OrbitDesk wieder über die Verknüpfung.",
                    "OrbitDesk ist beendet. Du kannst das Fenster schließen."),
    }[art]

    def lauf() -> um.Ergebnis:
        ok = leiste_auftrag.senden(art)
        return um.Ergebnis(ok, gut if ok else leiste_auftrag.KEIN_SYMBOL)

    return um.Aktion(titel, frage, lauf)


def _aktion(snap: um.Uebersicht, art: Any, thema: Any, wert: Any) -> um.Aktion:
    if art not in ARTEN:
        raise SteuerFehler(f"Unbekannte Aktion: {art!r}")
    if art in THEMEN_ARTEN:
        if not isinstance(thema, str) or not thema:
            raise SteuerFehler("Feld 'thema' erforderlich.")
        if not snap.wechsel_pruefbar:
            raise SteuerFehler("Wechselregister nicht prüfbar – Änderungen an Themen gesperrt.")
        if thema in snap.wechsel_themen:
            raise SteuerFehler(f"{thema}: Übergabe läuft – erst abschließen, dann ändern.")
    try:
        if art in ("automatik", "rueckweg"):
            return _schalter_aktion(snap, art, wert)
        if art == "schwelle":
            return _schwelle_aktion(snap, wert)
        if art in verwaltung.ARTEN:
            return verwaltung.aktion(snap, art, thema, wert)
        if art == "weg":
            return _weg_aktion(wert)
        if art == "fortsetzen":
            return _fortsetzen_aktion(wert)
        if art == "standard_master":
            return _standard_master_aktion(wert)
        if art in ("anmelden", "modelle", "beenden"):
            return _symbol_aktion(art)
        if art == "thema_anlegen":
            return _thema_anlegen_aktion(snap, wert)
        if art == "weiter":
            return _weiter_aktion(thema, wert)
        if art in tablet_dienst.ARTEN:
            return _tablet_aktion(art, wert)
        if art == "chat_zusammenhang":
            return _zusammenhang_aktion(wert)
        if art == "weiter_frei":
            return _weiter_frei_aktion(snap.repo, thema, wert)
        if art == "anstoss":
            return _anstoss_aktion(thema, wert)
        if art == "zielstart":
            return _ziel_aktion(snap.repo, thema)
        if art == "zielweiter":
            return _zielweiter_aktion(thema, wert)
        if art == "landen":
            return _landen_aktion(thema, wert)
        if art == "programme":
            return _programme_aktion(thema, wert)
        if art == "modell":
            if wert is not None and not isinstance(wert, str):
                raise SteuerFehler("Modell: Text oder null (Standard) erforderlich.")
            return um.modell_aktion(snap, thema, wert)
        if art == "alle":
            if wert not in ALLE_WERTE:
                raise SteuerFehler("Sammelaktion: 'kontingent' oder 'zurueck'.")
            return um.alle_aktion(snap, wert)
        if art == "auto":
            if not isinstance(wert, bool):
                raise SteuerFehler("Auto-Freigabe: Wert an/aus (true/false) erforderlich.")
            return um.auto_aktion(snap, thema, wert)
        if not isinstance(wert, str):
            raise SteuerFehler(f"{art}: Feld 'wert' (Text) erforderlich.")
        baue = {"master": um.master_aktion, "ausfuehrer": um.ausfuehrer_aktion,
                "pruefer": um.pruefer_aktion, "arbeitsweise": um.arbeitsweise_aktion}[art]
        return baue(snap, thema, wert)
    except um.AktionAbgelehnt as fehler:
        raise SteuerFehler(str(fehler)) from fehler


def ausfuehren(anfrage: dict[str, Any], aufnehmen: Callable[[], um.Uebersicht] = um.aufnehmen) -> dict[str, Any]:
    """Zweistufig: ohne `bestaetigt` nur die Rückfrage, mit `bestaetigt: true` die Ausführung."""
    if not isinstance(anfrage, dict):
        raise SteuerFehler("Anfrage muss ein JSON-Objekt sein.")
    art = anfrage.get("art")
    aktion = _aktion(aufnehmen(), art, anfrage.get("thema"), anfrage.get("wert"))
    if anfrage.get("bestaetigt") is not True and art not in OHNE_FRAGE:
        return {"art": art, "titel": aktion.titel, "frage": aktion.frage, "wartet": True}
    ergebnis = aktion.ausfuehren()
    return {"art": art, "titel": aktion.titel, "ok": bool(ergebnis.ok), "text": ergebnis.text,
            "bericht": ergebnis.bericht, "wartet": False}
