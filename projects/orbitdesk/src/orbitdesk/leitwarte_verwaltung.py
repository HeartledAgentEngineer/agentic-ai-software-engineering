"""Übergabe von Hand, Projektziele, neue Chats, Projekt löschen und Orbi-Einstellungen im Hauptfenster (#402).

Bis v0.10.81 gab es das nur in den alten Tk-Fenstern. Hier steht keine eigene Schaltlogik: Alles ruft die vorhandenen
Module auf und läuft wie jede andere Einstellung zweistufig über `leitwarte_steuerung` (erst Rückfrage, dann „Ja“).
`daten()` enthält Chattitel und Zieltexte und wird deshalb nur an den PC selbst ausgeliefert. Sensible Projekte fehlen darin.
"""
from __future__ import annotations

import hashlib
import threading
from typing import Any

from . import anzeige, assistent, chat_discovery, chat_inspektor, fenster_modell, leitwarte_verlauf, master_folgt, modi, paare, ziele
from . import uebersicht_modell as um

THEMEN_ARTEN = ("uebergeben", "projekt_loeschen")
ORBI_ARTEN = ("stimme", "hinweise", "sensibel", "master_folgt")
ARTEN = (*THEMEN_ARTEN, "abbrechen", "ziel", "ziel_loeschen", "chat_uebernehmen", "chat_verbinden", "master_folgt_zurueck", *ORBI_ARTEN)
OHNE_FRAGE = ("stimme", "hinweise")
TEILE = ("uebergabe", "ziel", "chats", "verlauf")
HINWEIS_TEXTE = {"stumm": "aus", "banner": "anzeigen", "voice": "anzeigen und vorlesen"}
ZIEL_TEXT_MAX, ZIEL_LISTE_MAX = 4000, 40


def _kennung(*teile: str) -> str:
    """Kurzer Verweis auf einen Chat; die echte Sitzungskennung verlässt den Server nicht."""
    return hashlib.sha256("|".join(teile).encode("utf-8")).hexdigest()[:16]


def _sensibel(text: str | None) -> bool:
    return chat_inspektor.ist_sensibles_thema(text) or chat_inspektor._ist_sensibler_kontext(text)


# --- Lesen --------------------------------------------------------------------------------------------------------

def orbi_stand() -> dict[str, Any]:
    return {
        "stimme": anzeige.stimme_lesen(),
        "stimmen": [{"wert": w, "text": t} for w, t in anzeige.STIMMEN_ANZEIGE.items()],
        "hinweise": anzeige.proaktiv_modus_lesen(),
        "hinweis_wahl": [{"wert": w, "text": HINWEIS_TEXTE[w]} for w in anzeige.PROAKTIV_MODI],
        "sensibel": anzeige.sensibel_modus_lesen(),
        "master_folgt": anzeige.master_folgt_lesen(),
    }


def _uebergabe(moment: fenster_modell.Momentaufnahme) -> dict[str, Any]:
    chats = [{"id": _kennung(c.chat.werkzeug, c.chat.kennung), "programm": c.chat.werkzeug,
              "text": fenster_modell.chat_text(c, c.vorschlag, moment.zeit), "vorschlag": c.vorschlag}
             for c in sorted(moment.chats, key=lambda c: c.chat.zuletzt, reverse=True)
             if not _sensibel(c.chat.titel) and not _sensibel(c.vorschlag)]
    return {
        "projekte": [{"thema": t.thema, "von": t.master_rolle, "name": t.master} for t in moment.themen
                     if not chat_inspektor.ist_sensibles_thema(t.thema)],
        "ziele": [{"wert": z, "text": anzeige.ROLLEN_NAMEN.get(z, z)} for z in modi.ZIEL_ROLLEN],
        "chats": chats,
        "vorgaenge": [{"id": v.id, "thema": v.thema, "richtung": v.richtung, "phase": v.phase, "hinweis": v.hinweis,
                       "offen": v.offen, "abbrechbar": v.kann_abbrechen, "text": v.kopiertext}
                      for v in moment.vorgaenge if not chat_inspektor.ist_sensibles_thema(v.thema)],
        "hinweise": list(moment.hinweise),
    }


def _ziel(thema: str) -> dict[str, Any]:
    if chat_inspektor.ist_sensibles_thema(thema):
        raise um.AktionAbgelehnt("Ziele sensibler Projekte zeigt das Hauptfenster nicht.")
    try:
        paare.thema_pruefen(thema)
        g = ziele.goal_lesen(thema)
    except (paare.PaarFehler, ziele.ZielFehler, OSError, ValueError) as fehler:
        raise um.AktionAbgelehnt("Ziel nicht lesbar.") from fehler
    if g is None:
        return {"thema": thema, "revision": None, "titel": f"Projektziel {thema}", "ziel": "", "abnahme": [],
                "entscheidungen": [], "schritt": ""}
    return {"thema": thema, "revision": g.revision, "titel": g.titel, "ziel": g.zieltext, "abnahme": list(g.abnahmekriterien),
            "entscheidungen": list(g.entscheidungen), "schritt": g.naechster_schritt}


def _neue_chats() -> list[dict[str, str]]:
    vorhanden = {p.thema for p in paare.lesen()} | set(modi.lesen())
    return [{"id": _kennung(c.quelle, c.sitzung_id), "thema": c.thema, "titel": c.titel, "quelle": c.quelle}
            for c in chat_discovery.neue_themen_vorschlaege(bestehende_themen=vorhanden)
            if not _sensibel(c.titel) and not _sensibel(c.thema)]


def daten(teil: str, thema: str = "") -> dict[str, Any]:
    """Inhalt einer Verwaltungsseite; `um.AktionAbgelehnt` mit lesbarem Text, wenn es sie nicht gibt."""
    if teil == "uebergabe":
        return _uebergabe(fenster_modell.aufnehmen())
    if teil == "ziel":
        return _ziel(thema)
    if teil == "chats":
        return {"chats": _neue_chats()}
    if teil == "verlauf":      # #421
        return leitwarte_verlauf.daten()
    raise um.AktionAbgelehnt("Diese Seite gibt es nicht.")


# --- Ändern -------------------------------------------------------------------------------------------------------

def _eintrag(moment: fenster_modell.Momentaufnahme, kennung: Any, leer_text: str) -> fenster_modell.ChatEintrag | None:
    """`None` = nichts gewählt, `""` = ausdrücklich ohne Chat, sonst der passende Chat aus der frischen Liste."""
    if kennung is None:
        return None
    if kennung == "":
        return fenster_modell.ChatEintrag(leer_text)
    for c in moment.chats:
        if _kennung(c.chat.werkzeug, c.chat.kennung) == kennung and not _sensibel(c.chat.titel) and not _sensibel(c.vorschlag):
            return fenster_modell.ChatEintrag(fenster_modell.chat_text(c, None, moment.zeit), c.chat.werkzeug, c.chat.kennung, c.vorschlag)
    raise um.AktionAbgelehnt("Diesen Chat gibt es nicht mehr. Bitte die Seite neu öffnen.")


def _uebergeben(thema: str, wert: Any) -> um.Aktion:
    if not isinstance(wert, dict) or wert.get("art", "frist") not in ("frist", "warten"):
        raise um.AktionAbgelehnt("Übergabe: Ziel und Chats erforderlich.")
    if chat_inspektor.ist_sensibles_thema(thema):
        raise um.AktionAbgelehnt("Dieses Projekt bleibt immer bei Hermes.")
    art, moment = wert.get("art", "frist"), fenster_modell.aufnehmen()
    von_master = next((t.master_rolle for t in moment.themen if t.thema == thema), None)
    auswahl = fenster_modell.Auswahl(thema, wert.get("ziel"), von_master,
                                     _eintrag(moment, wert.get("von"), fenster_modell.ALT_CHAT_LEER),
                                     _eintrag(moment, wert.get("nach"), fenster_modell.NEU_CHAT_LEER))
    fehler = fenster_modell.auswahl_pruefen(auswahl)
    if fehler is not None:
        raise um.AktionAbgelehnt(fehler)
    if art == "warten" and (auswahl.von.leer or auswahl.nach.leer):
        raise um.AktionAbgelehnt("Zum Abwarten braucht es den alten und den neuen Chat.")
    wann = ("Der alte Chat darf seine Aufgabe erst zu Ende bringen." if art == "warten" else
            "Der alte Chat bekommt kurz Zeit für die Abgabe, danach übernimmt der neue.")

    def lauf() -> um.Ergebnis:
        e = fenster_modell.uebergabe_ausfuehren(auswahl, abgabe_modus=art)
        return um.Ergebnis(e.ok, e.text)

    return um.Aktion("Übergabe von Hand", f"{fenster_modell.zusammenfassung(auswahl)}\n\n{wann}\n\nJetzt übergeben?", lauf)


def _abbrechen(wert: Any) -> um.Aktion:
    vorgang = next((v for v in fenster_modell.aufnehmen().vorgaenge if v.id == wert
                    and not chat_inspektor.ist_sensibles_thema(v.thema)), None)
    if vorgang is None or not vorgang.kann_abbrechen:
        raise um.AktionAbgelehnt("Diese Übergabe lässt sich nicht mehr abbrechen.")

    def lauf() -> um.Ergebnis:
        e = fenster_modell.abbrechen(vorgang.id)
        return um.Ergebnis(e.ok, e.text)

    return um.Aktion("Übergabe abbrechen", f"{vorgang.thema}: Übergabe {vorgang.richtung} abbrechen?\n\nDie Zuständigkeit "
                     "bleibt, wie sie ist.", lauf)


def _loeschen(snap: um.Uebersicht, thema: str) -> um.Aktion:
    um._schreiben_pruefen(snap)
    if chat_inspektor.ist_sensibles_thema(thema):
        raise um.AktionAbgelehnt("Sensible Projekte lassen sich nur mit `masterwechsel thema-loeschen` löschen.")
    if not any(t.thema == thema for t in snap.themen):
        raise um.AktionAbgelehnt(f"{thema}: Projekt gibt es nicht.")

    def lauf() -> um.Ergebnis:
        ok, text = assistent.thema_vollstaendig_loeschen(thema)
        return um.Ergebnis(ok, text)

    return um.Aktion("Projekt löschen", f"{thema} aus OrbitDesk löschen?\n\nEntfernt werden Einstellungen, Zuständigkeit, "
                     "Chat-Verbindung und das gespeicherte Projektziel. Das lässt sich nicht rückgängig machen. Code, GitHub-Aufgaben "
                     "und Chats bleiben.", lauf)


def _zeilen(wert: Any, name: str) -> list[str]:
    if not isinstance(wert, list) or len(wert) > ZIEL_LISTE_MAX or not all(isinstance(z, str) and len(z) <= 1000 for z in wert):
        raise um.AktionAbgelehnt(f"{name}: höchstens {ZIEL_LISTE_MAX} Zeilen mit je 1000 Zeichen.")
    return [z.strip() for z in wert if z.strip()]


def _ziel_speichern(thema: Any, wert: Any) -> um.Aktion:
    if not isinstance(thema, str) or not isinstance(wert, dict):
        raise um.AktionAbgelehnt("Projektziel: Projekt und Inhalt erforderlich.")
    stand = _ziel(thema)
    felder = {k: wert.get(k, "") for k in ("titel", "ziel", "schritt")}
    if not all(isinstance(v, str) and len(v) <= ZIEL_TEXT_MAX for v in felder.values()):
        raise um.AktionAbgelehnt(f"Projektziel: Texte bis {ZIEL_TEXT_MAX} Zeichen.")
    if not felder["ziel"].strip():
        raise um.AktionAbgelehnt("Das Ziel ist leer.")
    abnahme, entscheidungen = _zeilen(wert.get("abnahme", []), "Abnahme"), _zeilen(wert.get("entscheidungen", []), "Entscheidungen")
    if wert.get("revision") != stand["revision"]:
        raise um.AktionAbgelehnt("Das Ziel wurde inzwischen geändert. Bitte neu öffnen.")

    def lauf() -> um.Ergebnis:
        vorher = ziele.goal_lesen(thema)
        try:
            g = ziele.goal_anlegen_oder_aktualisieren(
                thema, titel=felder["titel"].strip() or f"Projektziel {thema}", zieltext=felder["ziel"].strip(), abnahmekriterien=abnahme,
                entscheidungen=entscheidungen, naechster_schritt=felder["schritt"].strip(),
                status=vorher.status if vorher else ziele.STATUS_IN_ARBEIT, laufende_arbeit=vorher.laufende_arbeit if vorher else "",
                erwartete_revision=stand["revision"])
        except (ziele.ZielFehler, OSError, ValueError):
            return um.Ergebnis(False, f"{thema}: Ziel nicht gespeichert. Bitte neu öffnen.")
        return um.Ergebnis(True, f"{thema}: Ziel gespeichert (Fassung {g.revision}).")

    return um.Aktion("Projektziel", f"Ziel von {thema} speichern?\n\nDie Chats des Projekts richten sich danach.", lauf)


def _ziel_loeschen(thema: Any) -> um.Aktion:
    if not isinstance(thema, str) or _ziel(thema)["revision"] is None:
        raise um.AktionAbgelehnt("Für dieses Projekt ist kein Ziel gespeichert.")

    def lauf() -> um.Ergebnis:
        ok = ziele.goal_loeschen(thema)
        return um.Ergebnis(ok, f"{thema}: Ziel gelöscht." if ok else f"{thema}: Ziel nicht gelöscht.")

    return um.Aktion("Projektziel löschen", f"Gespeichertes Ziel von {thema} löschen?\n\nDas lässt sich nicht rückgängig machen. "
                     "Das Projekt selbst bleibt.", lauf)


def _chat_uebernehmen(wert: Any) -> um.Aktion:
    chat = next((c for c in _neue_chats() if c["id"] == wert), None)
    if chat is None:
        raise um.AktionAbgelehnt("Diesen Chat gibt es nicht mehr. Bitte die Seite neu öffnen.")

    def lauf() -> um.Ergebnis:
        from . import sprach_agent
        ok, text = sprach_agent.chat_in_orbitdesk_uebernehmen(chat["thema"], chat["titel"], chat["quelle"])
        return um.Ergebnis(ok, text)

    return um.Aktion("Chat übernehmen", f"„{chat['titel']}“ als Projekt „{chat['thema']}“ übernehmen?\n\nIm Chat selbst passiert "
                     "dabei nichts.", lauf)


def _chat_verbinden(thema: Any, wert: Any) -> um.Aktion:
    """#444: Den im Arbeitsordner erkannten Chat mit dem Projekt verbinden; ersetzt den bisherigen desselben Programms."""
    from . import chat_erkennung, chat_zuordnung
    if not isinstance(thema, str) or not thema or _sensibel(thema):
        raise um.AktionAbgelehnt("Für dieses Projekt lässt sich hier kein Chat verbinden.")
    chat = next((c for c in chat_erkennung.schreibende() if chat_erkennung.kennung(c["harness"], c["sitzung"]) == wert), None)
    if chat is None or not isinstance(wert, str):
        raise um.AktionAbgelehnt("Diesen Chat gibt es nicht mehr. Bitte die Ansicht neu öffnen.")
    if chat["thema"] and chat["thema"] != thema:
        raise um.AktionAbgelehnt(f"Der Chat gehört schon zum Projekt {chat['thema']}.")
    werkzeug = {"antigravity": "agy"}.get(chat["harness"].lower(), chat["harness"].lower())
    alte = [sid for _t, h, sid in chat_inspektor.gebundene_sitzungen(thema, harness=werkzeug) if sid != chat["sitzung"]]

    def lauf() -> um.Ergebnis:
        try:
            chat_zuordnung.bestaetigen(werkzeug, chat["sitzung"], thema)
            for sid in alte if werkzeug != "codex" else []:      # bei Codex ersetzt das Paar den alten Chat selbst
                chat_zuordnung.aufheben(werkzeug, sid)
        except (chat_zuordnung.ZuordnungFehler, OSError) as fehler:
            return um.Ergebnis(False, f"{thema}: Chat nicht verbunden ({type(fehler).__name__}).")
        return um.Ergebnis(True, f"{thema}: Der {chat['harness']}-Chat ist verbunden.")

    return um.Aktion("Chat verbinden", f"Den {chat['harness']}-Chat, der im Arbeitsordner von {thema} schreibt, mit dem Projekt verbinden?\n\n"
                     "Danach kannst du ihm von hier schreiben, und er zählt beim automatischen Wechsel."
                     + (f"\n\nEr ersetzt den bisherigen {chat['harness']}-Chat. Der alte Chat selbst bleibt erhalten." if alte else ""), lauf)


def _orbi(art: str, wert: Any) -> um.Aktion:
    if art == "stimme":
        if wert not in anzeige.STIMMEN:
            raise um.AktionAbgelehnt("Diese Stimme gibt es nicht.")
        titel, frage, gut, setzen = "Orbis Stimme", "", f"Orbi spricht jetzt mit {anzeige.STIMMEN_ANZEIGE[wert]}.", anzeige.stimme_setzen
    elif art == "hinweise":
        if wert not in anzeige.PROAKTIV_MODI:
            raise um.AktionAbgelehnt("Diese Auswahl gibt es nicht.")
        titel, frage, gut, setzen = "Hinweise von Orbi", "", f"Hinweise: {HINWEIS_TEXTE[wert]}.", anzeige.proaktiv_modus_setzen
    elif not isinstance(wert, bool):
        raise um.AktionAbgelehnt("Wert an/aus (true/false) erforderlich.")
    elif art == "sensibel":
        titel, setzen = "Orbi nur über Hermes", anzeige.sensibel_modus_setzen
        frage = ("Orbi ab jetzt nur noch über Hermes antworten lassen?" if wert else
                 "Orbi wieder mit allen Programmen antworten lassen?\n\nSensible Projekte bleiben trotzdem bei Hermes.")
        gut = "Orbi antwortet nur noch über Hermes." if wert else "Orbi nutzt wieder alle Programme."
    else:
        titel, setzen = "Zuständigkeit folgt dem Chat", anzeige.master_folgt_setzen
        frage = ("Soll das Programm zuständig werden, in dem du gerade am Projekt arbeitest?" if wert else
                 "Zuständigkeit nicht mehr automatisch dem Chat anpassen?")
        gut = "Die Zuständigkeit folgt jetzt dem Chat." if wert else "Die Zuständigkeit bleibt, wie du sie einstellst."

    def lauf() -> um.Ergebnis:
        try:
            setzen(wert)
        except Exception as fehler:  # noqa: BLE001 - jeder Fehler wird gemeldet
            return um.Ergebnis(False, f"Nicht gespeichert ({type(fehler).__name__}).")
        return um.Ergebnis(True, gut)

    return um.Aktion(titel, frage, lauf)


def _master_folgt_zurueck() -> um.Aktion:
    def lauf() -> um.Ergebnis:
        ergebnis = master_folgt.rueckgaengig()
        return um.Ergebnis(ergebnis == "ok", "Letzter automatischer Wechsel zurückgenommen." if ergebnis == "ok" else f"{ergebnis}.")

    return um.Aktion("Automatischen Wechsel zurücknehmen", "Den letzten Wechsel zurücknehmen, den OrbitDesk wegen eines Chats gemacht hat?", lauf)


def aktion(snap: um.Uebersicht, art: str, thema: Any, wert: Any) -> um.Aktion:
    """Aktion bauen; wirft `um.AktionAbgelehnt` mit lesbarem Text."""
    if art == "uebergeben":
        return _uebergeben(thema, wert)
    if art == "projekt_loeschen":
        return _loeschen(snap, thema)
    if art == "abbrechen":
        return _abbrechen(wert)
    if art == "ziel":
        return _ziel_speichern(thema, wert)
    if art == "ziel_loeschen":
        return _ziel_loeschen(thema)
    if art == "chat_uebernehmen":
        return _chat_uebernehmen(wert)
    if art == "chat_verbinden":
        return _chat_verbinden(thema, wert)
    if art == "master_folgt_zurueck":
        return _master_folgt_zurueck()
    return _orbi(art, wert)


# --- Vorlesen -----------------------------------------------------------------------------------------------------

def vorlesen(stop: threading.Event, anruf_aktiv=lambda: False, *, waechter=None, engine=None, takt_s: float = 30.0) -> None:
    """Eigener Takt im Webprozess: sagt fertige Chats an, wenn „anzeigen und vorlesen“ gewählt ist und kein Anruf läuft."""
    from . import proaktiv_waechter
    waechter = waechter or proaktiv_waechter.ProaktivWaechter()
    while not stop.wait(takt_s):
        try:
            modus = anzeige.proaktiv_modus_lesen()
            if modus != "voice":
                waechter.zuruecksetzen()      # beim Einschalten nichts Altes ansagen
                continue
            ereignisse = waechter.pruefen()
            if engine is None:
                from . import sprach_agent
                engine = sprach_agent.klaus_engine
            if ereignisse and proaktiv_waechter.soll_sprechen(modus, mikro_aktiv=bool(anruf_aktiv()),
                                                              spricht_gerade=engine.ist_am_sprechen()):
                engine.sprechen(" ".join(e.meldung for e in ereignisse), async_play=False)
        except Exception:  # noqa: BLE001 - ein Fehler beim Ansagen beendet den Takt nicht
            continue
