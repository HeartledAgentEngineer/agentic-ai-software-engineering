"""Befehlszeile `masterwechsel`.

    masterwechsel status              Master-Status: Verbrauch, Lage, Themen, Sitzungen (nur lesend; `kurz` ist ein stiller Alias)
    masterwechsel statuszeile         Statuszeilen-Befehl für Claude Code (liest JSON von stdin)
    masterwechsel claude-kontingent   Claude-Werte von Hand eintragen (Ersatzweg ohne Statuszeile)
    masterwechsel claude-messen       Claude-Kontingent über die OAuth-API messen
    masterwechsel codex-messen        Codex-Kontingent aktiv messen (kein Tokenverbrauch)
    masterwechsel master              aktiven Master, Lage und Besetzung anzeigen
    masterwechsel wechsel claude|codex|hermes [--hinweis TEXT]
                                      Master wechseln und Übergabepaket schreiben
    masterwechsel paare               Paare aus Thema und Codex-Chat anzeigen
    masterwechsel paar-setzen THEMA UUID DATEI
                                      Paar anlegen/überschreiben (DATEI = .hermes/uebergabe/laufend/<thema>.md)
    masterwechsel paar-aktiv THEMA an|aus
                                      Paar für die Automatik ein- oder ausschalten
    masterwechsel automatik-pruefen [--trocken]
                                      Automatik Claude → Codex prüfen (trocken: nur zeigen)
    masterwechsel automatik-weg [alt|assistent]
                                      Weg der Limit-Automatik anzeigen oder setzen (Standard alt)
    masterwechsel kaskade-status [--thema THEMA] [--json]
                                      4-Harness-Kaskadenstatus: Verfügbarkeiten, Datenschutzbefunde und Themen (nur lesend)
    masterwechsel kaskade-pruefen [--trocken]
                                      4-Harness-Kaskade prüfen/ausführen (trocken: nur Kandidaten und Blocker zeigen)
    masterwechsel kaskade-rueckweg [an|aus]
                                      Optionalen Rückweg zu höher priorisierten Harnesses anzeigen oder umschalten
    masterwechsel profil THEMA [--json]
                                      Rollenprofil lesen (Master, Ausführer, Modell) – vor jedem Workerauftrag
    masterwechsel vibe THEMA an|aus   Arbeitsweise Vibe für ein Thema ein-/ausschalten (nur von Hand; braucht Ausführer Claude)
    masterwechsel pruefer-setzen THEMA automatisch|codex|hermes
                                      Prüfer für ein Thema wählen (nur von Hand; automatisch = Regel von pruefkreis)
    masterwechsel thema-loeschen THEMA [--ja]
                                      Thema aus OrbitDesk entfernen (ohne --ja nur anzeigen, was passieren würde)
    masterwechsel thema-anlegen THEMA [--master claude|codex|hermes|agy|kontingent]
                                      Thema ohne Codex-Paar anlegen (Profil + Besitzdatei im Hauptarbeitsbaum; Standard claude)
    masterwechsel master-setzen THEMA MASTER
                                      Masterrolle eines Themas setzen (kontingent|claude|codex|hermes|agy)
    masterwechsel worker-setzen THEMA WORKER
                                      Ausführervorgabe setzen (workflow|claude|codex|hermes|agy)
    masterwechsel modell-setzen THEMA MODELL
                                      Ausführermodell setzen ("standard" = Standard des Werkzeugs)
    masterwechsel modelle [PROVIDER] [--aktualisieren] [--json]
                                      Modellkataloge der Werkzeuge anzeigen oder abgleichen
    masterwechsel quittieren VORGANG neu|abgabe
                                      Übernahme (neu) bzw. Abgabe (abgabe) eines Assistentenvorgangs bestätigen
    masterwechsel uebergeben THEMA ZIEL [--von WERKZEUG:KENNUNG] [--nach WERKZEUG:KENNUNG] [--warten]
                                      Wechselassistent: Thema vom alten an den neuen Master übergeben
    masterwechsel fortsetzen [VORGANG]
                                      Wechselvorgänge weiterführen (Frist, Rolle setzen, zustellen)
    masterwechsel postfach WERKZEUG KENNUNG
                                      Postfach einer Sitzung (claude|hermes|agy) abholen und Status melden
    masterwechsel chats [--liste]     zuletzt benutzte Chats (24 h): ohne --liste nur Zählwerte und Quellenstatus
    masterwechsel fenster             Hauptfenster öffnen (Übergabe von Hand: Zahnrad → „Übergabe von Hand …“)
    masterwechsel claude-auftrag --sitzung KENNUNG --thema THEMA --datei .hermes/….md [--von codex|hermes]
                                      Auftrag an eine Claude-Code-Sitzung ablegen (Zustellung per Hook, auch bei Stop)
    masterwechsel claude-sitzungen    Claude-Sitzungen aus dem Statusregister (Kennung, Zustand, letzte Meldung)
    masterwechsel nachricht THEMA --an claude|codex|hermes|agy (--text … | --datei …) [--json]
                                      Nachricht an den gebundenen Chat als Auftrag annehmen (sofortige Antwort)
    masterwechsel warte THEMA TEXT…   „Wartet worauf“ für den Master-Status melden (eine Zeile, technisch, ≤ 120 Zeichen)
    masterwechsel warte THEMA --fertig
                                      Wartemeldung des Themas entfernen
    masterwechsel alle kontingent     alle Themen (außer Hermes/Antigravity) nach Kontingent; feste Rollen vorher merken
    masterwechsel alle zurueck        gemerkte feste Rollen wiederherstellen (Exit 1 = offen, 2 = Merkdatei ungültig)
    masterwechsel sprache [was-laeuft-wo|pruefungen|fragen|ansage] [THEMA]
                                      Sprachzentrale (TTS-Antworten für Telefonagent)
    masterwechsel entscheidung liste|einreichen|antworten|spaeter …
                                      Entscheidungskarten (Decision Deck) anzeigen, einreichen oder interaktiv beantworten
    masterwechsel web [--host 127.0.0.1] [--port 8765] [--token-anzeigen]
                                      Lokalen geschützten Web-/Mobile-Server starten (nur Loopback oder privates VPN)
    masterwechsel tablet einrichten|start|schluessel|sperren [--geraet 100.x.y.z] [--port 8766] [--steuern]
                                      OrbitDesk auf einem Gerät im Tailscale-Netz ansehen (#481)
    masterwechsel mcp                 OrbitDesk MCP-Server über stdio starten

Fehler werden mit Exit 1 und einer klaren Diagnose gemeldet – ohne rohe Antworten der Werkzeuge.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from . import (__version__, alle, anzeige, arbeitsweise, assistent, assistent_vorgaenge, auftraege, automatik, chat_inspektor, chat_nachricht, chat_register, chat_zuordnung,
               claude_messen, codex_messen, entscheidungen, kaskade, kurz, matrix_konfiguration, modi, modelle, paare, postfach, pruefer_wahl,
               rollen, rueckgabe, signale, status, wartet, wechsel, zustand)


def _statuszeile() -> int:
    """Darf nie scheitern: Claude Code zeigt sonst eine Fehlermeldung in der Statuszeile."""
    try:
        daten = json.load(sys.stdin)
        if isinstance(daten, dict):
            signale.claude_schreiben(daten.get("rate_limits"))
        print(anzeige.tooltip([signale.claude_lesen()]))
    except Exception:  # noqa: BLE001 - bewusst breit, siehe Docstring
        print(anzeige.tooltip([signale.claude_lesen()]))
    return 0


def _zeitpunkt(text: str) -> datetime:
    zeit = datetime.fromisoformat(text.replace("Z", "+00:00"))
    return zeit if zeit.tzinfo else zeit.replace(tzinfo=timezone.utc)


def _prozent(text: str) -> float:
    wert = float(text)
    if not 0 <= wert <= 100:
        raise argparse.ArgumentTypeError("Prozent muss zwischen 0 und 100 liegen")
    return wert


def _claude_kontingent(args: argparse.Namespace) -> int:
    signale.claude_schreiben({
        "five_hour": {"used_percentage": args.fuenf, "resets_at": args.reset_fuenf.timestamp()},
        "seven_day": {"used_percentage": args.woche, "resets_at": args.reset_woche.timestamp()},
    })
    print(anzeige.tooltip([signale.claude_lesen()]))
    return 0


def _claude_messen() -> int:
    try:
        claude_messen.messen()
    except claude_messen.MessFehler as fehler:
        print(f"Claude-Messung fehlgeschlagen: {fehler}", file=sys.stderr)
        return 1
    except Exception:
        print("Claude-Messung fehlgeschlagen.", file=sys.stderr)
        return 1
    print("Claude-Kontingent aktualisiert.")
    return 0


def _codex_messen() -> int:
    try:
        kontingent = codex_messen.messen()
    except Exception:  # noqa: BLE001 - `messen` wirft nie; trotzdem nie Ausnahmetext ausgeben
        print("Codex-Messung fehlgeschlagen.", file=sys.stderr)
        return 1
    if kontingent.fehler:
        print(kontingent.fehler, file=sys.stderr)   # fester Text mit Fehlerklasse
        return 1
    print("Codex-Kontingent aktualisiert.")
    return 0


def _utf8_ausgabe() -> None:
    """Über Pipes (Remote-Sitzungen, Agenten) UTF-8 schreiben, damit Umlaute lesbar ankommen (stdout und stderr)."""
    for strom in (sys.stdout, sys.stderr):
        try:
            umstellen = getattr(strom, "reconfigure", None)
            if umstellen is not None and not strom.isatty():
                umstellen(encoding="utf-8")
        except (AttributeError, ValueError, OSError):
            pass


def _status_cli() -> int:
    """Master-Status: die Übersicht von `kurz.sammeln()` (nur lesend)."""
    print("\n".join(kurz.sammeln()))
    return 0


def _warte_cli(args: argparse.Namespace) -> int:
    try:
        if args.fertig:
            if args.text:
                print("Nicht geändert: --fertig nimmt keinen Text", file=sys.stderr)
                return 1
            weg = wartet.loeschen(args.thema)
            print(f"{args.thema}: Wartemeldung entfernt." if weg else f"{args.thema}: keine Wartemeldung vorhanden.")
            return 0
        meldung = wartet.setzen(args.thema, " ".join(args.text))
    except (wartet.WartetFehler, OSError) as fehler:
        print(f"Nicht geändert: {fehler}", file=sys.stderr)
        return 1
    print(f"{meldung.thema}: wartet auf „{meldung.text}“ – steht im Master-Status.")
    return 0


def _alle_cli(args: argparse.Namespace) -> int:
    try:
        bericht = alle.auf_kontingent() if args.richtung == "kontingent" else alle.zurueck()
    except alle.MerkFehler as fehler:
        print(f"Nicht geändert: {fehler}", file=sys.stderr)
        return 2
    except alle.AlleFehler as fehler:
        print(f"Nicht geändert: {fehler}", file=sys.stderr)
        return 1
    print("\n".join(bericht.zeilen) if bericht.zeilen else "Keine Themen.")
    if bericht.offen:
        print(f"{bericht.offen} Thema/Themen offen – Befehl später erneut ausführen.", file=sys.stderr)
    return 1 if bericht.offen else 0


def _lage(kontingente: list[signale.Kontingent]) -> tuple[str | None, str]:
    claude, codex = kontingente
    schwelle = anzeige.schwelle()
    return rollen.lage(claude, codex, schwelle), rollen.lage_grund(claude, codex, schwelle)


def _master() -> int:
    lage, grund = _lage(signale.alle_lesen())
    print(anzeige.master_menuezeile(zustand.lesen()))
    print("\n".join(anzeige.lage_zeilen(lage, grund)))
    return 0


def _wechsel(args: argparse.Namespace) -> int:
    erg = wechsel.wechseln(args.nach, args.hinweis)
    if erg.art == "fehler":
        print(f"Wechsel fehlgeschlagen: {erg.meldung}", file=sys.stderr)
        return 1
    if erg.art == "gleich":
        print(f"Standard-Master ist schon {anzeige.MASTER_NAMEN[erg.master]} – kein Wechsel, kein Paket.")
        return 0
    print(f"Standard-Master jetzt {anzeige.MASTER_NAMEN[erg.master]}. Geschützte Themen (Hermes/Antigravity) bleiben unverändert.")
    print(f"Übergabepaket: {erg.paket}")
    return 0


def _paare_zeigen() -> int:
    liste = paare.lesen()
    if not liste:
        print("Keine Paare angelegt.")
        return 0
    for p in liste:
        print(f"{p.thema}  {'an' if p.aktiv else 'aus'}  {p.codex_thread}  {p.laufend}")
    return 0


def _modus_cli(args: argparse.Namespace) -> int:
    try:
        if args.modus is None:
            wert = modi.modus(args.thema)
            sicher = modi.geschuetzt(args.thema)
            print(f"{args.thema}: {wert}" + (" · geschützt durch Hermes-Besitz" if sicher and wert != modi.HERMES_CODEX else ""))
            return 0
        modi.setzen(args.thema, args.modus)
    except (modi.ModusFehler, OSError) as fehler:
        print(f"Arbeitsmodus nicht geändert: {fehler}", file=sys.stderr)
        return 1
    if args.modus == modi.HERMES_CODEX:
        print(f"{args.thema}: Hermes führt – Codex nur Ausführer. Keine Sitzung gestartet.")
    else:
        print(f"{args.thema}: Kontingentbetrieb – Übernahme offen.")
    return 0


# --- Rollenprofile, Ausführermodelle und Modellkataloge (v0.4.0) ---------------

STANDARD_SCHLUESSELWORT = "standard"


def _profil_cli(args: argparse.Namespace) -> int:
    """Rollenprofil eines Themas lesen – die verbindliche Abfrage vor jedem neuen Workerauftrag."""
    try:
        wert = modi.profil(args.thema)
        sicher = modi.geschuetzt(args.thema)
    except (modi.ModusFehler, OSError) as fehler:
        print(f"Profil nicht lesbar: {fehler}", file=sys.stderr)
        return 1
    except paare.PaarFehler as fehler:
        print(f"Profil nicht lesbar ({type(fehler).__name__})", file=sys.stderr)
        return 1
    weise = arbeitsweise.anzeige_wert(args.thema)
    if args.json:
        try:
            repo = kurz.repo_bestimmen()
            aktiver_master: str | None = None
            if repo is not None:
                besitzer_wert, _, _ = kaskade._thema_besitzer(args.thema, repo)
                if besitzer_wert in modi.ZIEL_ROLLEN:
                    aktiver_master = besitzer_wert
            reihenfolge = list(matrix_konfiguration.kaskade_reihenfolge(args.thema))
            worker_wahl = kaskade.worker_aufloesen(args.thema, profil=wert, aktueller_master=aktiver_master)
        except (modi.ModusFehler, paare.PaarFehler, OSError, ValueError) as fehler:
            print(f"Profil nicht lesbar ({type(fehler).__name__})", file=sys.stderr)
            return 1
        daten = {"thema": args.thema, "master": wert.master, "worker": wert.worker,
                 "modell": wert.modell, "modell_standard": wert.modell is None,
                 "geschuetzt": sicher, "arbeitsweise": weise,
                 "aktiver_master": aktiver_master,
                 "kaskade_reihenfolge": reihenfolge,
                 "aufgeloester_worker": worker_wahl.worker,
                 "aufgeloester_worker_modell": worker_wahl.modell,
                 "worker_grund": worker_wahl.grund}
        if weise == arbeitsweise.VIBE:
            daten["vibe_regel"] = arbeitsweise.VIBE_REGEL
        print(json.dumps(daten, ensure_ascii=False))
        return 0
    stand = anzeige.Rollenstand(wert.master, wert.worker, wert.modell)
    print("\n".join(anzeige.rollen_zeilen(args.thema, stand, sicher)))
    print("\n".join(arbeitsweise.profil_zeilen(weise)))
    print("\n".join(kurz.pruefer_vorschau(args.thema, wert.master, weise)))
    return 0


def _vibe_cli(args: argparse.Namespace) -> int:
    """Arbeitsweise Vibe je Thema – nur von Hand; Fehler lassen die Datei unverändert."""
    an = args.zustand == "an"
    try:
        geaendert = modi.vibe_setzen(args.thema, an)
    except (modi.ModusFehler, OSError) as fehler:
        print(f"Arbeitsweise nicht geändert: {fehler}", file=sys.stderr)
        return 1
    zusatz = "" if geaendert else " (unverändert)"
    if an:
        print(f"{args.thema}: Arbeitsweise Vibe{zusatz}.")
        print(f"  Vibe-Regel: {arbeitsweise.VIBE_REGEL}")
    else:
        print(f"{args.thema}: Arbeitsweise Protokoll{zusatz} – keine Vibe-Regel.")
    return 0


def _pruefer_setzen_cli(args: argparse.Namespace) -> int:
    """Prüfer je Thema – nur von Hand; Fehler lassen die Datei unverändert."""
    try:
        geaendert = pruefer_wahl.setzen(args.thema, args.pruefer)
    except (pruefer_wahl.PrueferWahlFehler, OSError) as fehler:
        print(f"Prüfer nicht geändert: {fehler}", file=sys.stderr)
        return 1
    zusatz = "" if geaendert else " (unverändert)"
    if args.pruefer == pruefer_wahl.AUTOMATISCH:
        print(f"{args.thema}: Prüfer automatisch{zusatz} – pruefkreis nutzt die Regel (Prüfer ≠ Familie des Masters).")
    else:
        print(f"{args.thema}: Prüfer {pruefer_wahl.anzeige_name(args.pruefer)}{zusatz} – gilt für `pruefkreis` ohne --pruefer, "
              "auch für die Familie des Masters; `--sensibel` (immer Hermes) und `--pruefer` gehen vor.")
    return 0


def _thema_anlegen_cli(args: argparse.Namespace) -> int:
    """Thema ohne Codex-Paar anlegen (oder die halbe Anlage ergänzen); jeder Fehler lässt alles unverändert."""
    if args.master not in modi.MASTER_WERTE:
        print(f"Thema nicht angelegt: unbekannte Masterrolle {args.master!r} "
              f"(erlaubt: {', '.join(modi.MASTER_WERTE)})", file=sys.stderr)
        return 1
    try:
        ergebnis = modi.thema_anlegen(args.thema, args.master)
    except (modi.ModusFehler, OSError) as fehler:
        print(f"Thema nicht angelegt: {fehler}", file=sys.stderr)
        return 1
    wort = "Besitzdatei ergänzt" if ergebnis == "ergänzt" else "angelegt"
    print(f"{args.thema}: {wort} – Master {anzeige.ROLLEN_NAMEN[args.master]}, ohne Codex-Paar; "
          "Profil und Besitzdatei (im Hauptarbeitsbaum) stehen. Keine Sitzung gestartet.")
    return 0


def _thema_loeschen_cli(args: argparse.Namespace) -> int:
    """Thema löschen, auch ein sensibles; ohne `--ja` nur die Ankündigung."""
    if not args.ja:
        print(f"{args.thema}: Entfernt würden Einstellungen, Zuständigkeit, Chat-Verbindung und Projektziel. Das lässt sich "
              "nicht rückgängig machen. Zum Löschen mit --ja wiederholen.")
        return 0
    from . import assistent
    ok, text = assistent.thema_vollstaendig_loeschen(args.thema, auch_sensibel=True)
    print(text, file=sys.stdout if ok else sys.stderr)
    return 0 if ok else 1


def _master_setzen_cli(args: argparse.Namespace) -> int:
    if args.master not in modi.MASTER_WERTE:
        print(f"Master nicht gesetzt: unbekannte Masterrolle {args.master!r} "
              f"(erlaubt: {', '.join(modi.MASTER_WERTE)})", file=sys.stderr)
        return 1
    try:
        modi.master_setzen(args.thema, args.master)
    except (modi.ModusFehler, OSError) as fehler:
        print(f"Master nicht gesetzt: {fehler}", file=sys.stderr)
        return 1
    print(anzeige.master_meldung(args.thema, args.master))
    print("\n".join(kurz.pruefer_vorschau(args.thema, args.master, arbeitsweise.anzeige_wert(args.thema))))
    return 0


def _worker_setzen_cli(args: argparse.Namespace) -> int:
    if args.worker not in modi.WORKER_WERTE:
        print(f"Ausführer nicht gesetzt: unbekannter Provider {args.worker!r} "
              f"(erlaubt: {', '.join(modi.WORKER_WERTE)})", file=sys.stderr)
        return 1
    try:
        profil = modi.worker_setzen(args.thema, args.worker)
    except (modi.ModusFehler, OSError) as fehler:
        print(f"Ausführer nicht gesetzt: {fehler}", file=sys.stderr)
        return 1
    print(anzeige.ausfuehrer_meldung(args.thema, args.worker, profil.modell))
    return 0


def _modell_setzen_cli(args: argparse.Namespace) -> int:
    modell = None if args.modell == STANDARD_SCHLUESSELWORT else args.modell
    try:
        profil = modi.modell_setzen(args.thema, modell)
    except (modi.ModusFehler, OSError) as fehler:
        print(f"Modell nicht gesetzt: {fehler}", file=sys.stderr)
        return 1
    print(anzeige.modell_meldung(args.thema, profil.modell))
    return 0


def _katalogstand(katalog: modelle.Katalog) -> anzeige.Katalogstand:
    return anzeige.Katalogstand(katalog.provider, tuple((m.id, m.name) for m in katalog.modelle),
                                katalog.zeit.isoformat() if katalog.zeit else None,
                                katalog.fehler, katalog.veraltet)


def _katalog_json(katalog: modelle.Katalog) -> dict:
    return {"provider": katalog.provider,
            "modelle": [{"id": m.id, "name": m.name} for m in katalog.modelle],
            "zeit": katalog.zeit.isoformat() if katalog.zeit else None,
            "fehler": katalog.fehler, "veraltet": katalog.veraltet}


def _modelle_cli(args: argparse.Namespace) -> int:
    """Kataloge anzeigen oder frisch abgleichen; im Abgleichfall meldet ein Fehler Exit 1."""
    provider = args.provider
    if provider is not None and provider not in modelle.PROVIDER:
        print(f"Unbekannter Modellprovider: {provider!r} (bekannt: {', '.join(modelle.PROVIDER)})",
              file=sys.stderr)
        return 1
    try:
        if args.aktualisieren:
            if provider is None:
                ergebnis = modelle.alle_aktualisieren()
                kataloge = [ergebnis[name] for name in modelle.PROVIDER]
            else:
                kataloge = [modelle.aktualisieren(provider)]
        else:
            kataloge = [modelle.lesen(name) for name in ((provider,) if provider else modelle.PROVIDER)]
    except (modelle.KatalogFehler, OSError) as fehler:
        print(f"Modelle nicht gelesen: {fehler}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps([_katalog_json(k) for k in kataloge], ensure_ascii=False))
    else:
        print("\n".join("\n".join(anzeige.katalog_ausgabe(_katalogstand(k))) for k in kataloge))
    if args.aktualisieren:
        gescheitert = [k for k in kataloge if k.fehler is not None or k.veraltet]
        for k in gescheitert:
            print(f"Modellkatalog nicht ermittelt: {anzeige.PROVIDER_NAMEN.get(k.provider, k.provider)}"
                  f" – {k.fehler or 'veraltet oder leer'}", file=sys.stderr)
        if gescheitert:
            return 1
    return 0


def _quittieren_cli(args: argparse.Namespace) -> int:
    """Quittung eines Zielchats (`neu`) bzw. des alten Chats (`abgabe`) – nur bei gültiger Marke."""
    try:
        vorgang = assistent_vorgaenge.quittieren(args.vorgang, args.art)
    except assistent_vorgaenge.AssistentFehler as fehler:   # Texte ohne Eingabe-Echo und ohne Pfade
        print(f"Nicht quittiert: {fehler}", file=sys.stderr)
        return 1
    except OSError as fehler:
        print(f"Nicht quittiert: Datei nicht lesbar ({type(fehler).__name__})", file=sys.stderr)
        return 1
    if args.art == "neu":
        print(f"Übernahme von {vorgang.thema} quittiert (Vorgang {vorgang.id}).")
    else:
        print(f"Abgabe von {vorgang.thema} quittiert (Vorgang {vorgang.id}).")
    return 0


def _chat_ref(text: str | None) -> assistent.ChatRef | None:
    """`WERKZEUG:KENNUNG` → Chat-Referenz. Die Fehlermeldungen nennen die Eingabe nie (sie enthält die Kennung)."""
    if text is None:
        return None
    werkzeug, trenner, kennung = text.partition(":")
    if not trenner:
        raise assistent_vorgaenge.AssistentFehler("Chat-Angabe muss WERKZEUG:KENNUNG lauten")
    return assistent.ChatRef(werkzeug, kennung)


def _uebergeben_cli(args: argparse.Namespace) -> int:
    """Wechsel starten. Ausgabe nur Vorgangs-ID und Phase – nie eine Chat-Kennung."""
    try:
        vorgang = assistent.uebergeben(
            args.thema,
            args.ziel,
            von_chat=_chat_ref(args.von),
            nach_chat=_chat_ref(args.nach),
            abgabe_modus="warten" if getattr(args, "warten", False) else "frist",
        )
    except assistent_vorgaenge.AssistentFehler as fehler:   # Texte sind bereinigt (assistent._assistentfehler)
        print(f"Nicht übergeben: {fehler}", file=sys.stderr)
        return 1
    except OSError as fehler:                                # Rohtext kann Pfade enthalten: nur die Klasse
        print(f"Nicht übergeben: Datei nicht lesbar ({type(fehler).__name__})", file=sys.stderr)
        return 1
    print(f"Vorgang {vorgang.id}: {vorgang.phase}")
    return 0


def _postfach_cli(args: argparse.Namespace) -> int:
    """Postfach einer Sitzung (`claude|hermes|agy`) abholen und Sitzung als aktiv melden."""
    try:
        nachrichten = postfach.abholen(args.werkzeug, args.kennung)
    except postfach.PostfachFehler as fehler:
        print(f"Postfach nicht abgeholt: {fehler}", file=sys.stderr)
        return 1
    except OSError as fehler:
        print(f"Postfach nicht abgeholt: Datei nicht lesbar ({type(fehler).__name__})", file=sys.stderr)
        return 1
    try:
        if args.werkzeug == "agy":
            from . import agy_senden
            agy_senden.umgebung_merken()
        status.schreiben(args.werkzeug, args.kennung, status.ARBEITET)
    except Exception:  # noqa: BLE001 - Statusmeldung hält die Abholung nicht auf
        pass
    if not nachrichten:
        print("Postfach leer.")
        return 0
    for n in nachrichten:
        print(n.text)
    return 0


def _fortsetzen_cli(args: argparse.Namespace) -> int:
    """Einen oder alle nicht endgültigen Vorgänge weiterführen; je Vorgang ID, Thema und Phase."""
    if args.vorgang is not None:
        ids = [args.vorgang]
    else:
        try:
            ids = [v.id for v in assistent_vorgaenge.lesen() if v.phase not in assistent_vorgaenge.ENDGUELTIG]
        except OSError as fehler:
            print(f"Vorgänge nicht lesbar ({type(fehler).__name__})", file=sys.stderr)
            return 1
    fehlgeschlagen = False
    for ident in ids:
        # Die ID nur nennen, wenn sie dem Muster entspricht – eine ungeprüfte Eingabe nie wiederholen (R6/1).
        gezeigt = ident if modi.VORGANG_ID_MUSTER.fullmatch(ident) else "ungültige Kennung"
        try:
            vorgang = assistent.fortsetzen(ident)
        except assistent_vorgaenge.AssistentFehler as fehler:
            print(f"Nicht fortgesetzt ({gezeigt}): {fehler}", file=sys.stderr)
            fehlgeschlagen = True
            continue
        except OSError as fehler:
            print(f"Nicht fortgesetzt ({gezeigt}): Datei nicht lesbar ({type(fehler).__name__})", file=sys.stderr)
            fehlgeschlagen = True
            continue
        print(f"{vorgang.id}  {vorgang.thema}  {vorgang.phase}")
    return 1 if fehlgeschlagen else 0


def _fenster_cli() -> int:
    """Hauptfenster öffnen; das frühere Wechselfenster gibt es seit #402 nicht mehr."""
    from . import leitwarte_start
    return leitwarte_start.main()


def _chats_cli(args: argparse.Namespace) -> int:
    """Chatliste (nur Metadaten, nur lesend). Ohne `--liste` nur Zählwerte: keine Titel, Ordner, Kennungen."""
    ergebnis, zeilen = chat_zuordnung.uebersicht_mit_quellen()
    for quelle in chat_register.QUELLEN:
        status = ergebnis.quellen.get(quelle, "fehlt")
        anzahl = sum(1 for chat in ergebnis.chats if chat.quelle == quelle)
        print(f"{quelle}: {status}, {anzahl} {'Chat' if anzahl == 1 else 'Chats'}" if status == "ok"
              else f"{quelle}: {status}")
    zugeordnet = sum(1 for _, thema, _ in zeilen if thema is not None)
    print(f"zugeordnet: {zugeordnet}, ohne Projekt: {len(zeilen) - zugeordnet}")
    if args.liste:
        for chat, thema, grund in zeilen:
            zeit = chat.zuletzt.astimezone().strftime("%Y-%m-%d %H:%M")
            print(f"{chat.werkzeug}  {chat.kennung[:8]}  {zeit}  {thema or '-'} ({grund})  {chat.titel}")
    return 0


def _paar_setzen(args: argparse.Namespace) -> int:
    try:
        paar = paare.setzen(args.thema, args.uuid, args.datei,
                            aktiv=True if args.aktiv is None else args.aktiv)
    except paare.PaarFehler as fehler:
        print(f"Paar nicht gespeichert: {fehler}", file=sys.stderr)
        return 1
    print(f"Paar {paar.thema}: {'an' if paar.aktiv else 'aus'} · {paar.codex_thread} · {paar.laufend}")
    return 0


def _paar_aktiv(args: argparse.Namespace) -> int:
    try:
        paar = paare.aktiv_setzen(args.thema, args.zustand == "an")
    except paare.PaarFehler as fehler:
        print(f"Paar nicht geändert: {fehler}", file=sys.stderr)
        return 1
    print(f"Paar {paar.thema}: {'an' if paar.aktiv else 'aus'}")
    return 0


def _automatik_pruefen(args: argparse.Namespace) -> int:
    try:
        staende = automatik.lauf(trocken=args.trocken)
    except Exception as fehler:  # noqa: BLE001 - die Zeile darf nie abstürzen
        print(f"Automatikprüfung fehlgeschlagen: {fehler}", file=sys.stderr)
        return 1
    for stand in staende:
        print(f"{stand.thema}: {stand.status}" if stand.thema else stand.status)
    return 0


def _automatik_cli(args: argparse.Namespace) -> int:
    anzeige.automatik_setzen(args.zustand == "an")
    print(f"Automatik: {args.zustand}")
    return 0


def _automatik_weg_cli(args: argparse.Namespace) -> int:
    """Weg der Automatik anzeigen oder setzen. Ein ungültiger Wert wird nie wiederholt (ohne `choices`, R7/1)."""
    if args.weg is None:
        print(f"Automatik-Weg: {anzeige.automatik_weg()}")
        return 0
    try:
        anzeige.automatik_weg_setzen(args.weg)
    except ValueError:
        print(f"Automatik-Weg nicht geändert: erlaubt sind {' oder '.join(anzeige.AUTOMATIK_WEGE)}", file=sys.stderr)
        return 1
    except OSError as fehler:
        print(f"Automatik-Weg nicht gespeichert: Datei nicht schreibbar ({type(fehler).__name__})", file=sys.stderr)
        return 1
    print(f"Automatik-Weg: {args.weg}")
    return 0


def _kaskade_status_cli(args: argparse.Namespace) -> int:
    """4-Harness-Kaskadenstatus strikt lesend anzeigen (keine Chat-Kennungen/Titel/Pfade, G9)."""
    thema_filter = args.thema
    if thema_filter is not None:
        try:
            paare.thema_pruefen(thema_filter)
        except paare.PaarFehler:
            print("Kaskadenstatus nicht lesbar: ungültiger Themenname", file=sys.stderr)
            return 1
    try:
        jetzt = datetime.now(timezone.utc)
        repo = kurz.repo_bestimmen()
        profile = modi.lesen()
        paare_liste = paare.lesen()
        zuordnung = chat_zuordnung.zuordnung_lesen()
        staende = kaskade.alle_verfuegbarkeiten(jetzt=jetzt, thema=thema_filter, zuordnung=zuordnung)
        befunde = kaskade.sensible_befunde(profile, repo=repo, paare_liste=paare_liste)
        if thema_filter is not None:
            befunde = [b for b in befunde if b.thema == thema_filter]
            themen_namen = [thema_filter]
        else:
            themen_namen = kaskade._alle_themen(profile, paare_liste)
        themen_daten = []
        for thema in themen_namen:
            prof = modi.als_profil(profile.get(thema, modi.Profil()))
            besitzer = kaskade._thema_besitzer(thema, repo)[0] if repo is not None else "unbekannt"
            reihenfolge = list(matrix_konfiguration.kaskade_reihenfolge(thema))
            ziele_rollen = sorted(kaskade.vorhandene_ziele(thema, paare_liste=paare_liste, zuordnung=zuordnung).keys())
            worker_wahl = kaskade.worker_aufloesen(
                thema,
                profil=prof,
                verfuegbarkeiten=staende,
                aktueller_master=besitzer if besitzer in modi.ZIEL_ROLLEN else None,
            )
            themen_daten.append({
                "thema": thema,
                "profil_master": prof.master,
                "besitzer": besitzer,
                "kaskade_reihenfolge": reihenfolge,
                "gebundene_ziele": ziele_rollen,
                "aufgeloester_worker": worker_wahl.worker,
                "aufgeloester_worker_modell": worker_wahl.modell,
                "worker_grund": worker_wahl.grund,
                "sensibel": worker_wahl.sensibel,
            })
        ergebnis = {
            "automatik_an": anzeige.automatik_an(),
            "automatik_weg": anzeige.automatik_weg(),
            "kaskade_rueckweg": anzeige.kaskade_rueckweg_an(),
            "auto_chat_anlegen": anzeige.auto_chat_anlegen_lesen(),
            "schwelle": anzeige.schwelle(),
            "harnesses": {
                h: {
                    "zustand": s.zustand,
                    "grund": s.grund,
                    "max_prozent": s.max_prozent,
                    "reset": s.reset.isoformat() if s.reset else None,
                }
                for h, s in staende.items()
            },
            "sensible_befunde": [
                {
                    "thema": b.thema,
                    "profil_master": b.profil_master,
                    "besitzer": b.besitzer,
                    "status": b.status,
                    "hinweis": b.hinweis,
                }
                for b in befunde
            ],
            "themen": themen_daten,
        }
    except (modi.ModusFehler, paare.PaarFehler, OSError, ValueError) as fehler:
        print(f"Kaskadenstatus nicht lesbar ({type(fehler).__name__})", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(ergebnis, ensure_ascii=False))
        return 0
    print(
        f"Kaskadenstatus · Automatik {'an' if ergebnis['automatik_an'] else 'aus'} "
        f"(Weg {ergebnis['automatik_weg']}) · Rückweg {'an' if ergebnis['kaskade_rueckweg'] else 'aus'} "
        f"· Schwelle {ergebnis['schwelle']} %"
    )
    print("Harnesses:")
    for h, info in ergebnis["harnesses"].items():
        prozent = f" ({round(info['max_prozent'])} %)" if info["max_prozent"] is not None else ""
        print(f"  {h}: {info['zustand']}{prozent} – {info['grund']}")
    if ergebnis["sensible_befunde"]:
        print("Datenschutz-Befunde:")
        for b in ergebnis["sensible_befunde"]:
            print(f"  ! {b['hinweis']}")
    print("Themen:" if themen_daten else "Themen: keine")
    for t in themen_daten:
        ziele_text = ", ".join(t["gebundene_ziele"]) if t["gebundene_ziele"] else "keine"
        modell_text = f" ({t['aufgeloester_worker_modell']})" if t["aufgeloester_worker_modell"] else ""
        print(
            f"  {t['thema']}: Profil {t['profil_master']} · Besitz {t['besitzer']} · "
            f"Kette {' -> '.join(t['kaskade_reihenfolge'])} · Ziele [{ziele_text}] · "
            f"Worker {t['aufgeloester_worker']}{modell_text}"
        )
    return 0


def _kaskade_pruefen_cli(args: argparse.Namespace) -> int:
    """4-Harness-Kaskade prüfen oder im Trockenlauf alle Kandidaten/Blocker anzeigen."""
    try:
        staende = kaskade.lauf(trocken=args.trocken)
    except Exception as fehler:  # noqa: BLE001 - sichere Diagnose ohne Pfade/Kennungen
        print(f"Kaskadenprüfung fehlgeschlagen ({type(fehler).__name__})", file=sys.stderr)
        return 1
    if not staende:
        print("Keine fällige Kaskaden-Übergabe.")
        return 0
    fehler_aufgetreten = False
    for stand in staende:
        print(f"{stand.thema}: {stand.status}" if stand.thema else stand.status)
        if stand.phase == "fehler":
            fehler_aufgetreten = True
    return 1 if fehler_aufgetreten else 0


def _kaskade_rueckweg_cli(args: argparse.Namespace) -> int:
    """Optionalen Kaskaden-Rückweg anzeigen oder umschalten (ohne `choices`, R7/1)."""
    if args.zustand is None:
        print(f"Kaskaden-Rückweg: {'an' if anzeige.kaskade_rueckweg_an() else 'aus'}")
        return 0
    if args.zustand not in ("an", "aus"):
        print("Kaskaden-Rückweg nicht geändert: erlaubt sind an oder aus", file=sys.stderr)
        return 1
    try:
        anzeige.kaskade_rueckweg_setzen(args.zustand == "an")
    except OSError as fehler:
        print(f"Kaskaden-Rückweg nicht gespeichert: Datei nicht schreibbar ({type(fehler).__name__})", file=sys.stderr)
        return 1
    print(f"Kaskaden-Rückweg: {args.zustand}")
    return 0


def _rueckgabe_cli(args: argparse.Namespace) -> int:
    if not args.ja:
        try:
            staende = rueckgabe.rueckgabe(themen=args.themen or None, hinweis=args.hinweis,
                                          trocken=True, erneut=args.erneut)
        except rueckgabe.RueckgabeFehler as fehler:
            print(f"Rückgabe nicht möglich: {fehler}", file=sys.stderr)
            return 1
        for stand in staende:
            print(f"{stand.thema}: {stand.status}" if stand.thema else stand.status)
        print("Trockenlauf – nichts gesendet (mit --ja wird wirklich übergeben).")
        return 0
    erg = wechsel.wechseln("codex", args.hinweis)
    if erg.art == "fehler":
        print(f"Wechsel fehlgeschlagen: {erg.meldung}", file=sys.stderr)
        return 1
    if erg.art == "gewechselt":
        print(f"Standard-Master jetzt Codex. Geschützte Themen (Hermes/Antigravity) bleiben unverändert. Technisches Übergabepaket: {erg.paket}")
    else:
        print("Standard-Master ist schon Codex – kein Wechsel, kein Paket.")
    try:
        staende = rueckgabe.rueckgabe(themen=args.themen or None, hinweis=args.hinweis,
                                      erneut=args.erneut)
    except rueckgabe.RueckgabeFehler as fehler:
        print(f"Rückgabe nicht möglich: {fehler}", file=sys.stderr)
        return 1
    for stand in staende:
        print(f"{stand.thema}: {stand.status}" if stand.thema else stand.status)
    return 0


def _claude_auftrag_cli(args: argparse.Namespace) -> int:
    try:
        basis = auftraege.basis()
        auftrag_id, _ = auftraege.einlegen(args.sitzung, args.thema, args.datei, basis, von=args.von)
        datei = auftraege.datei_pruefen(args.datei, basis)
    except Exception as fehler:  # noqa: BLE001 - klare Diagnose statt Absturz
        print(f"Auftrag nicht abgelegt: {fehler}", file=sys.stderr)
        return 2
    print(f"Auftrag {auftrag_id} abgelegt · Zustellung beim nächsten Ereignis der Sitzung")
    print(f"Ergebnis: {basis / auftraege.ergebnis_pfad(datei, auftrag_id)}")
    return 0


def _nachricht_cli(args: argparse.Namespace) -> int:
    """Nimmt eine Chat-Zustellung als Auftrag an und meldet sofort ihren Stand."""
    if bool(args.text) == bool(args.datei):
        print("Nicht gesendet: genau eines von --text oder --datei angeben.", file=sys.stderr)
        return 2
    if args.datei:
        try:
            nachricht = Path(args.datei).read_text(encoding="utf-8")
        except OSError as fehler:
            print(f"Datei nicht lesbar: {fehler}", file=sys.stderr)
            return 2
    else:
        nachricht = args.text
    if len(nachricht) > 32_000:
        print("Nicht gesendet: Nachricht überschreitet 32.000 Zeichen.", file=sys.stderr)
        return 2
    try:
        bindung = chat_inspektor.gebundene_sitzung(args.thema, harness=args.an)
    except Exception as fehler:  # noqa: BLE001 - klare Diagnose statt Absturz
        print(f"Bindung nicht prüfbar: {fehler}", file=sys.stderr)
        return 2
    if not bindung:
        print(f"Nicht gesendet: keine eindeutige Sitzung für Thema {args.thema} und {args.an} gebunden.", file=sys.stderr)
        return 1
    harness, sitzung_id = bindung
    ergebnis = chat_nachricht.senden(harness, sitzung_id, args.thema, nachricht, hintergrund=True)
    if args.json:
        print(json.dumps(
            {"ok": ergebnis.ok, "status": ergebnis.status, "harness": ergebnis.harness, "meldung": ergebnis.meldung,
             "auftrag": ergebnis.nachricht_id},
            ensure_ascii=False,
        ))
    else:
        print(f"{ergebnis.status}: {ergebnis.meldung}" + (f" Kennung: {ergebnis.nachricht_id}" if ergebnis.nachricht_id else ""))
    return 0 if ergebnis.ok else 1


def _goal_cli(args: argparse.Namespace) -> int:
    from . import ziele
    g = ziele.goal_lesen(args.thema)
    if g is None:
        if args.json:
            print(json.dumps({"fehler": f"Kein Goal für '{args.thema}' gefunden"}, ensure_ascii=False))
        else:
            print(f"Kein Goal für Thema '{args.thema}' vorhanden.")
        return 1
    if args.json:
        print(json.dumps(g.als_dict(), indent=2, ensure_ascii=False))
    else:
        print(f"Goal für {g.thema} (Rev {g.revision}, Status: {g.status}):")
        print(f"  Titel: {g.titel}")
        if g.zieltext:
            print(f"  Ziel: {g.zieltext}")
        if g.gewuenschte_besetzung or g.tatsaechliche_zustaendigkeit:
            print(f"  Besetzung: {g.gewuenschte_besetzung} | Zuständig: {g.tatsaechliche_zustaendigkeit}")
        if g.abnahmekriterien:
            print("  Abnahmekriterien:")
            for k in g.abnahmekriterien:
                print(f"    - {k}")
        if g.naechster_schritt:
            print(f"  Nächster Schritt: {g.naechster_schritt}")
        if g.wartegrung:
            print(f"  Wartet auf: {g.wartegrung}")
    return 0


def _goal_setzen_cli(args: argparse.Namespace) -> int:
    from . import ziele
    kwargs = {}
    if args.ziel is not None:
        kwargs["zieltext"] = args.ziel
    if args.abnahme is not None:
        kwargs["abnahmekriterien"] = list(args.abnahme)
    if args.entscheidung is not None:
        kwargs["entscheidungen"] = list(args.entscheidung)
    if args.aufgabe is not None:
        kwargs["offene_aufgaben"] = list(args.aufgabe)
    if args.fortschritt is not None:
        kwargs["belegter_fortschritt"] = list(args.fortschritt)
    if args.schritt is not None:
        kwargs["naechster_schritt"] = args.schritt
    if args.rolle is not None:
        kwargs["gewuenschte_besetzung"] = {"rolle": args.rolle}
    if args.zustaendigkeit is not None:
        kwargs["tatsaechliche_zustaendigkeit"] = {"zustaendig": args.zustaendigkeit}
    if args.wartegrund is not None:
        kwargs["wartegrung"] = args.wartegrund
    if args.status is not None:
        # Kurzformen auf die gespeicherten Werte abbilden (Issue #332): Vorher
        # bot die CLI nur 'aktiv'/'fertig' an — der Leser (ERLAUBTE_STATUS)
        # verwarf sie still, das Goal war unsichtbar („Kein Goal vorhanden").
        kurzform = {"aktiv": "in_arbeit", "fertig": "abgenommen"}
        status = kurzform.get(args.status, args.status)
        if status not in ziele.ERLAUBTE_STATUS:
            print("Unbekannter Status '" + str(args.status) + "'. Erlaubt: "
                  + ", ".join(ziele.ERLAUBTE_STATUS)
                  + " (Kurzformen: aktiv, fertig).", file=sys.stderr)
            return 2
        kwargs["status"] = status

    g = ziele.goal_anlegen_oder_aktualisieren(
        args.thema,
        titel=args.titel or args.thema,
        **kwargs,
    )
    print(f"Goal für '{args.thema}' aktualisiert (Rev {g.revision}).")
    return 0


def _kosten_cli(args: argparse.Namespace) -> int:
    from . import kosten_budget
    if args.json:
        if args.thema:
            st = kosten_budget.budget_status_lesen(args.thema)
            print(json.dumps(st.als_dict(), indent=2, ensure_ascii=False))
        else:
            ordner = kosten_budget.kosten_ordner()
            themen_daten = {}
            gesamt = 0.0
            if ordner.is_dir():
                for pfad in sorted(ordner.glob("*.json")):
                    try:
                        st = kosten_budget.budget_status_lesen(pfad.stem)
                        themen_daten[pfad.stem] = st.als_dict()
                        gesamt += st.verbraucht_usd
                    except Exception:
                        continue
            ergebnisse = {
                "gesamt_kosten_usd": round(gesamt, 6),
                "projekte": themen_daten,
            }
            print(json.dumps(ergebnisse, indent=2, ensure_ascii=False))
    else:
        print(kosten_budget.kosten_uebersicht(args.thema))
    return 0


def _sprache_cli(args: argparse.Namespace) -> int:
    from . import sprach_zentrale
    modus = args.modus or "was-laeuft-wo"
    if modus == "was-laeuft-wo":
        print(sprach_zentrale.was_laeuft_wo())
    elif modus == "pruefungen":
        print(sprach_zentrale.offene_pruefungen_und_blocker())
    elif modus == "fragen":
        print(sprach_zentrale.fragen_an_robin())
    elif modus == "ansage":
        if not args.thema:
            print("Fehler: Für 'ansage' muss ein Thema angegeben werden.")
            return 1
        print(sprach_zentrale.thema_ansage(args.thema))
    else:
        print(f"Unbekannter Sprachmodus: {modus}")
        return 1
    return 0


def _mcp_cli() -> int:
    from . import mcp_server
    return mcp_server.main()


def _web_cli(args: argparse.Namespace) -> int:
    """Startet den lokalen geschützten OrbitDesk-Webserver (M4a)."""
    from . import mobile_server

    try:
        server = mobile_server.server_erstellen(host=args.host, port=args.port)
    except (mobile_server.MobileServerFehler, OSError) as fehler:
        print(f"Webserver nicht gestartet: {fehler}", file=sys.stderr)
        return 1
    host, port = server.server_address[:2]
    for name in ("board_vorhalter", "steuerung_vorhalter"):   # #96/#111: vor dem ersten Seitenaufruf laden
        vorhalter = getattr(server, name, None)
        if vorhalter is not None:
            vorhalter.vorwaermen()
    url_host = f"[{host}]" if ":" in str(host) else str(host)
    print(f"OrbitDesk Mobile-Server läuft auf http://{url_host}:{port}/ (Beenden mit Strg+C)")
    if args.token_anzeigen:
        print(f"Bearer-Token (nicht in Logs speichern): {server.token}")
    else:
        print("Hinweis: Token liegt in mobile-token.json (oder mit --token-anzeigen einmalig ausgeben).")
    import threading
    from . import claude_wecken, folge_dienst, hermes_kosten, leitwarte_verlauf, leitwarte_verwaltung, orbi_anstoss, tablet_dienst
    stop = threading.Event()
    if port == mobile_server.STANDARD_PORT:      # Testserver mit eigenem Port öffnen keinen Zugang nach draußen und wecken keine Chats
        threading.Thread(target=claude_wecken.beobachten, args=(stop,), daemon=True, name="Claude wecken").start()
        threading.Thread(target=orbi_anstoss.beobachten, args=(stop,), daemon=True, name="Orbi Anstoß").start()
        threading.Thread(target=tablet_dienst.beobachten, args=(stop,), daemon=True, name="Tablet-Wächter").start()
    threading.Thread(target=folge_dienst.beobachten, args=(stop,), daemon=True, name="Folgestart").start()
    threading.Thread(target=hermes_kosten.preise_pflegen, args=(stop,), daemon=True, name="Hermes-Preise").start()
    threading.Thread(target=leitwarte_verlauf.beobachten, args=(stop,), daemon=True, name="Aufräumverlauf").start()
    threading.Thread(target=leitwarte_verwaltung.vorlesen, args=(stop, lambda: server.anruf.stand().get("aktiv")), daemon=True,
                     name="Hinweise vorlesen").start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nWebserver beendet.")
    finally:
        stop.set()
        server.server_close()
    return 0


def _ist_interaktives_terminal() -> bool:
    """Prüft explizit, ob stdin und stdout an ein interaktives Terminal (TTY) gebunden sind."""
    try:
        return bool(
            sys.stdin is not None
            and sys.stdout is not None
            and sys.stdin.isatty()
            and sys.stdout.isatty()
        )
    except Exception:
        return False


def _interaktiv_bestaetigen(frage: str) -> bool:
    """Erfordert eine ausdrückliche menschliche Bestätigung (`j`/`ja`) über ein echtes TTY."""
    if not _ist_interaktives_terminal():
        print(
            "Abgelehnt: Antworten oder Verschieben per CLI ist nur interaktiv im Terminal (TTY) "
            "mit Bestätigung erlaubt – nicht über Pipes oder Agenten.",
            file=sys.stderr,
        )
        return False
    try:
        eingabe = input(f"{frage} [j/N]: ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        print("\nAbgebrochen.", file=sys.stderr)
        return False
    if eingabe not in ("j", "ja"):
        print("Abgebrochen.", file=sys.stderr)
        return False
    return True


def _entscheidung_cli(args: argparse.Namespace) -> int:
    """Entscheidungskarten (Decision Deck) – Lesen, Einreichen und geschütztes interaktives Beantworten."""
    aktion = args.entscheidung_aktion
    try:
        if aktion == "liste":
            karten = entscheidungen.offene_lesen(thema=args.thema, inkl_sensibel=False)
            if args.json:
                print(json.dumps([k.als_oeffentliches_dict() for k in karten], ensure_ascii=False))
                return 0
            if not karten:
                print("Keine offenen Entscheidungskarten.")
                return 0
            for k in karten:
                print(f"[{k.risiko}] {k.thema} · {k.karte_id} · {k.kategorie}")
                print(f"  Was: {k.was}")
                print(f"  Vorschlag: {k.vorschlag}")
            return 0

        if aktion == "einreichen":
            # Streng fail-closed: CLI-Einreichen darf niemals sensible Themen anlegen (kein --sensibel-Flag).
            karte, abruf_token = entscheidungen.einreichen(
                thema=args.thema,
                was=args.was,
                warum=args.warum,
                unveraendert=args.unveraendert,
                risiko=args.risiko,
                vorschlag=args.vorschlag,
                kategorie=args.kategorie,
                kontext_ref=args.kontext_ref or "",
                absender_werkzeug=args.absender,
                erlaube_sensibel=False,
            )
            if args.json:
                print(
                    json.dumps(
                        {
                            "karte_id": karte.karte_id,
                            "thema": karte.thema,
                            "status": karte.status,
                            "abruf_token": abruf_token,
                        },
                        ensure_ascii=False,
                    )
                )
            else:
                print(f"Entscheidungskarte eingereicht: {karte.karte_id} (Thema: {karte.thema})")
                print(f"Abruf-Token (nur einmalig angezeigt): {abruf_token}")
            return 0

        if aktion == "antworten":
            if not _ist_interaktives_terminal():
                print(
                    "Abgelehnt: Antworten per CLI ist nur interaktiv im Terminal (TTY) "
                    "mit Bestätigung erlaubt – nicht über Pipes oder Agenten.",
                    file=sys.stderr,
                )
                return 1
            vorhanden = entscheidungen.finden(args.karte_id, inkl_sensibel=False)
            if vorhanden is None:
                print("Nicht geändert: Karte nicht gefunden.", file=sys.stderr)
                return 1
            if vorhanden.status != "offen":
                print("Nicht geändert: Karte ist bereits entschieden.", file=sys.stderr)
                return 1
            if args.entscheidung not in entscheidungen.ENTSCHEIDUNGEN:
                print(
                    f"Nicht geändert: Ungültige Entscheidung (erlaubt: {'|'.join(entscheidungen.ENTSCHEIDUNGEN)}).",
                    file=sys.stderr,
                )
                return 1
            if args.entscheidung == "anders" and not (args.feedback or "").strip():
                print("Nicht geändert: Bei 'anders' ist --feedback Pflicht.", file=sys.stderr)
                return 1
            if not _interaktiv_bestaetigen(
                f"Entscheidung '{args.entscheidung}' für {vorhanden.thema} ({vorhanden.karte_id}) wirklich speichern?"
            ):
                return 1
            karte = entscheidungen.antworten(
                args.karte_id,
                args.entscheidung,
                feedback=args.feedback or "",
                inkl_sensibel=False,
            )
            print(f"{karte.thema} ({karte.karte_id}): Entscheidung '{karte.entscheidung}' gespeichert.")
            try:
                zugestellt = entscheidungen.antwort_zustellen(karte)
                if zugestellt is not None:
                    print(f"Rückmeldung an gebundenen Zielchat ({karte.absender_werkzeug}) angestoßen.")
            except Exception:  # noqa: BLE001 - Zustellung ist Best-Effort, Entscheidung bleibt gespeichert
                print("Hinweis: Entscheidung gespeichert, Zustellung an den Zielchat derzeit nicht möglich.")
            return 0

        if aktion == "spaeter":
            if not _ist_interaktives_terminal():
                print(
                    "Abgelehnt: Verschieben per CLI ist nur interaktiv im Terminal (TTY) "
                    "mit Bestätigung erlaubt – nicht über Pipes oder Agenten.",
                    file=sys.stderr,
                )
                return 1
            vorhanden = entscheidungen.finden(args.karte_id, inkl_sensibel=False)
            if vorhanden is None:
                print("Nicht geändert: Karte nicht gefunden.", file=sys.stderr)
                return 1
            if vorhanden.status != "offen":
                print("Nicht geändert: Karte ist bereits entschieden.", file=sys.stderr)
                return 1
            if not _interaktiv_bestaetigen(
                f"Karte {vorhanden.thema} ({vorhanden.karte_id}) nach hinten schieben?"
            ):
                return 1
            karte = entscheidungen.spaeter(args.karte_id, inkl_sensibel=False)
            print(f"{karte.thema} ({karte.karte_id}): nach hinten geschoben (bleibt offen).")
            return 0
    except (entscheidungen.EntscheidungFehler, OSError) as fehler:
        print(f"Entscheidung fehlgeschlagen: {fehler}", file=sys.stderr)
        return 1
    except Exception as fehler:  # noqa: BLE001 - kein unkontrollierter Traceback in der CLI
        print(f"Entscheidung fehlgeschlagen ({type(fehler).__name__}).", file=sys.stderr)
        return 1
    print(f"Unbekannte Entscheidungsaktion: {aktion}", file=sys.stderr)
    return 1


def _claude_sitzungen_cli(_args: argparse.Namespace) -> int:
    zeilen = []
    for pfad in sorted(status.ordner().glob("claude-*.json")) if status.ordner().is_dir() else []:
        kennung = pfad.stem.removeprefix("claude-")
        stand = status.lesen("claude", kennung)
        if stand is not None:
            zeilen.append((stand[1], kennung, stand[0]))
    if not zeilen:
        print("Keine Claude-Sitzung im Statusregister (Hook nicht eingetragen oder noch kein Ereignis).")
        return 0
    for zeit, kennung, zustand_ in sorted(zeilen, reverse=True):
        print(f"{kennung} · {zustand_} · {zeit.astimezone().strftime('%d.%m. %H:%M')}")
    return 0


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="masterwechsel", description="Befehlszeile von OrbitDesk")
    p.add_argument("--version", action="version", version=f"master-schalter {__version__}")
    unter = p.add_subparsers(dest="befehl", required=True)
    unter.add_parser("status", help="Master-Status: Verbrauch, Lage, Themen, Sitzungen (nur lesend)")
    warte = unter.add_parser("warte", help="„Wartet worauf“ eines Themas melden oder entfernen")
    warte.add_argument("thema")
    warte.add_argument("text", nargs="*", help="eine technische Kurzangabe, z. B. Freigabe Vibe-Modus")
    warte.add_argument("--fertig", action="store_true", help="Meldung entfernen")
    sammel = unter.add_parser("alle", help="alle Themen nach Kontingent bzw. zurück auf die gemerkten Rollen")
    sammel.add_argument("richtung", choices=("kontingent", "zurueck"))
    unter.add_parser("statuszeile", help="Statuszeilen-Befehl für Claude Code")
    hand = unter.add_parser("claude-kontingent", help="Claude-Werte von Hand eintragen")
    hand.add_argument("--fuenf", type=_prozent, required=True, help="5-Stunden-Verbrauch in Prozent")
    hand.add_argument("--woche", type=_prozent, required=True, help="Wochen-Verbrauch in Prozent")
    hand.add_argument("--reset-fuenf", type=_zeitpunkt, required=True, help="ISO-Zeitpunkt")
    hand.add_argument("--reset-woche", type=_zeitpunkt, required=True, help="ISO-Zeitpunkt")
    unter.add_parser("claude-messen", help="Claude-Kontingent über die OAuth-API messen")
    unter.add_parser("codex-messen", help="Codex-Kontingent aktiv messen (kein Tokenverbrauch)")
    unter.add_parser("master", help="aktiven Master, Lage und Besetzung anzeigen")
    w = unter.add_parser("wechsel", help="Master wechseln und Übergabepaket schreiben")
    w.add_argument("nach", choices=zustand.MASTER, help="neuer Master")
    w.add_argument("--hinweis", default=None, help="Hinweis an den neuen Master (nur Technik, kein Chat-Rohtext)")
    unter.add_parser("paare", help="Paare aus Thema und Codex-Chat anzeigen")
    psetzen = unter.add_parser("paar-setzen", help="Paar anlegen oder überschreiben")
    psetzen.add_argument("thema", help="Thema (^[a-z0-9][a-z0-9-]{0,79}$)")
    psetzen.add_argument("uuid", help="Kennung (UUID) des Codex-Chats")
    psetzen.add_argument("datei", help="laufende Übergabe, exakt .hermes/uebergabe/laufend/<thema>.md")
    psetzen.add_argument("--aktiv", action=argparse.BooleanOptionalAction, default=None,
                         help="Paar sofort an- oder abschalten (Standard: an)")
    paktiv = unter.add_parser("paar-aktiv", help="Paar für die Automatik ein- oder ausschalten")
    paktiv.add_argument("thema", help="Thema")
    paktiv.add_argument("zustand", choices=("an", "aus"), help="an oder aus")
    modus_parser = unter.add_parser("modus", help="Arbeitsmodus eines Themas anzeigen oder setzen")
    modus_parser.add_argument("thema", help="vorhandenes Thema")
    modus_parser.add_argument("modus", nargs="?", help="kontingent oder hermes-codex")
    profil_parser = unter.add_parser("profil", help="Rollenprofil eines Themas anzeigen (Master, Ausführer, Modell)")
    profil_parser.add_argument("thema", help="vorhandenes Thema")
    profil_parser.add_argument("--json", action="store_true", help="maschinenlesbare Ausgabe")
    loeschen = unter.add_parser("thema-loeschen", help="Thema aus OrbitDesk entfernen (auch sensible)")
    loeschen.add_argument("thema")
    loeschen.add_argument("--ja", action="store_true", help="wirklich löschen")
    anlegen = unter.add_parser("thema-anlegen", help="Thema ohne Codex-Paar anlegen (Profil + Besitzdatei)")
    anlegen.add_argument("thema", help="neues Thema (^[a-z0-9][a-z0-9-]{0,79}$)")
    anlegen.add_argument("--master", default="claude", help="kontingent, claude, codex, hermes oder agy (Standard claude)")
    vibe = unter.add_parser("vibe", help="Arbeitsweise Vibe eines Themas ein- oder ausschalten (nur von Hand)")
    vibe.add_argument("thema", help="vorhandenes Thema")
    vibe.add_argument("zustand", choices=("an", "aus"), help="an oder aus")
    pruefer_parser = unter.add_parser("pruefer-setzen", help="Prüfer eines Themas wählen (nur von Hand)")
    pruefer_parser.add_argument("thema", help="vorhandenes Thema")
    # Ohne `choices`: argparse würde eine ungültige Eingabe wörtlich wiederholen (R7/1); `pruefer_wahl.setzen` nennt die erlaubten Werte.
    pruefer_parser.add_argument("pruefer", metavar="PRUEFER", help=f"{'|'.join(pruefer_wahl.WERTE)} oder <provider>:<modell>")
    master_setzen = unter.add_parser("master-setzen", help="Masterrolle eines Themas setzen")
    master_setzen.add_argument("thema", help="vorhandenes Thema")
    master_setzen.add_argument("master", help="kontingent, claude, codex, hermes oder agy")
    worker_setzen = unter.add_parser("worker-setzen", help="Ausführervorgabe eines Themas setzen")
    worker_setzen.add_argument("thema", help="vorhandenes Thema")
    worker_setzen.add_argument("worker", help="workflow, claude, codex, hermes oder agy")
    modell_setzen = unter.add_parser("modell-setzen", help="Ausführermodell eines Themas setzen")
    modell_setzen.add_argument("thema", help="vorhandenes Thema")
    modell_setzen.add_argument("modell", help="Modellkennung aus dem Katalog oder \"standard\"")
    modelle_parser = unter.add_parser("modelle", help="Modellkataloge der Werkzeuge anzeigen oder abgleichen")
    modelle_parser.add_argument("provider", nargs="?", help="claude oder codex (Standard: beide)")
    modelle_parser.add_argument("--aktualisieren", action="store_true",
                                help="Kataloge frisch abgleichen (Kindprozess der Werkzeuge, keine Inferenz)")
    modelle_parser.add_argument("--json", action="store_true", help="maschinenlesbare Ausgabe")
    quittieren = unter.add_parser("quittieren", help="Übernahme oder Abgabe eines Wechselvorgangs bestätigen")
    quittieren.add_argument("vorgang", help="Vorgangskennung aus der Postfachnachricht")
    quittieren.add_argument("art", metavar="ART", help="neu (Übernahme) oder abgabe")   # ohne choices: kein Echo
    uebergeben = unter.add_parser("uebergeben", help="Wechselassistent: Thema an einen neuen Master übergeben")
    uebergeben.add_argument("thema", help="vorhandenes Thema")
    # Ohne `choices`: argparse würde eine ungültige Eingabe wörtlich wiederholen (R7/1); `assistent.uebergeben`
    # prüft die Zielrolle selbst und nennt nur die erlaubten Werte.
    uebergeben.add_argument("ziel", metavar="ZIEL", help=f"neue Masterrolle ({'|'.join(modi.ZIEL_ROLLEN)})")
    uebergeben.add_argument("--von", default=None, metavar="WERKZEUG:KENNUNG",
                            help="alter Chat (ohne Angabe wird die Abgabe übersprungen)")
    uebergeben.add_argument("--nach", default=None, metavar="WERKZEUG:KENNUNG",
                            help="neuer Chat (ohne Angabe wird nur die Rolle gesetzt)")
    uebergeben.add_argument("--warten", action="store_true",
                            help="geprüfte Abgabe des alten Chats abwarten (kein automatisches Übergehen)")
    fortsetzen = unter.add_parser("fortsetzen", help="Wechselvorgänge weiterführen (idempotent)")
    fortsetzen.add_argument("vorgang", nargs="?", default=None,
                            help="Vorgangskennung (Standard: alle nicht endgültigen Vorgänge)")
    postfach_parser = unter.add_parser("postfach", help="Postfach einer Sitzung abholen und Sitzung als aktiv melden")
    postfach_parser.add_argument("werkzeug", metavar="WERKZEUG", help=f"{'|'.join(postfach.ZIELE)}")
    postfach_parser.add_argument("kennung", metavar="KENNUNG", help="Sitzungskennung")
    chats = unter.add_parser("chats", help="zuletzt benutzte Chats (24 h) und ihre Projekt-Vorschläge")
    chats.add_argument("--liste", action="store_true",
                       help="nur für Robin; zeigt persönliche Titel (Kennungen gekürzt, Vorschlag und Grund)")
    unter.add_parser("fenster", help="Hauptfenster öffnen")
    auftrag = unter.add_parser("claude-auftrag", help="Auftrag an eine Claude-Code-Sitzung ablegen")
    auftrag.add_argument("--sitzung", required=True, help="Sitzungskennung (siehe claude-sitzungen)")
    auftrag.add_argument("--thema", required=True, help="technisches Thema")
    auftrag.add_argument("--datei", required=True, help="Auftragsdatei, repo-relativ unter .hermes/, Endung .md")
    auftrag.add_argument("--von", choices=auftraege.VON, default="codex", help="Absender (Standard codex)")
    nachricht_parser = unter.add_parser("nachricht", help="Nachricht an den gebundenen Chat eines Themas als Auftrag senden")
    nachricht_parser.add_argument("thema", help="technisches Thema")
    nachricht_parser.add_argument("--an", required=True, choices=("claude", "codex", "hermes", "agy"),
                                  help="Zielchat (muss zum Thema gebunden sein)")
    nachricht_parser.add_argument("--text", default=None, help="Nachrichtentext")
    nachricht_parser.add_argument("--datei", default=None, help="Datei mit dem Nachrichtentext (UTF-8)")
    nachricht_parser.add_argument("--json", action="store_true", help="maschinenlesbare Ausgabe")
    unter.add_parser("claude-sitzungen", help="Claude-Sitzungen aus dem Statusregister anzeigen")
    pruefen = unter.add_parser("automatik-pruefen", help="Automatik Claude → Codex prüfen")
    pruefen.add_argument("--trocken", action="store_true", help="nur zeigen, nichts senden")
    auto = unter.add_parser("automatik", help="Automatik Claude → Codex ein- oder ausschalten")
    auto.add_argument("zustand", choices=("an", "aus"), help="an oder aus")
    weg = unter.add_parser("automatik-weg", help="Weg der Limit-Automatik anzeigen oder setzen")
    # Ohne `choices`: argparse würde eine ungültige Eingabe wörtlich wiederholen (R7/1).
    weg.add_argument("weg", nargs="?", default=None, metavar="WEG",
                     help=f"{'|'.join(anzeige.AUTOMATIK_WEGE)} (ohne Angabe: anzeigen)")
    k_status = unter.add_parser("kaskade-status", help="4-Harness-Kaskadenstatus anzeigen (nur lesend)")
    k_status.add_argument("--thema", default=None, help="optionales einzelnes Thema")
    k_status.add_argument("--json", action="store_true", help="maschinenlesbare JSON-Ausgabe")
    k_pruefen = unter.add_parser("kaskade-pruefen", help="4-Harness-Kaskade prüfen oder ausführen")
    k_pruefen.add_argument("--trocken", action="store_true", help="nur Kandidaten und Blocker zeigen, nichts senden")
    k_rueckweg = unter.add_parser("kaskade-rueckweg", help="Optionalen Kaskaden-Rückweg anzeigen oder umschalten")
    k_rueckweg.add_argument("zustand", nargs="?", default=None, metavar="ZUSTAND",
                            help="an|aus (ohne Angabe: anzeigen)")
    rueck = unter.add_parser("rueckgabe", help="Themen an Codex zurückgeben (ohne --ja nur Trockenlauf)")
    rueck.add_argument("themen", nargs="*", help="Themen (Standard: alle aktiven)")
    rueck.add_argument("--ja", action="store_true", help="wirklich wechseln und die Übergaben senden")
    rueck.add_argument("--erneut", action="store_true", help="auch senden, wenn bereits übergeben")
    rueck.add_argument("--hinweis", default=None, help="kurzer Zusatz für die Übergabenachricht")
    goal_parser = unter.add_parser("goal", help="Versioniertes Goal eines Themas lesen")
    goal_parser.add_argument("thema", help="Thema")
    goal_parser.add_argument("--json", action="store_true", help="maschinenlesbare Ausgabe")
    goal_setzen = unter.add_parser("goal-setzen", help="Goal eines Themas anlegen oder aktualisieren")
    goal_setzen.add_argument("thema", help="Thema")
    goal_setzen.add_argument("--titel", default=None, help="Titel des Goals")
    goal_setzen.add_argument("--ziel", default=None, help="Zielbeschreibung")
    goal_setzen.add_argument("--abnahme", nargs="*", default=None, help="Abnahmekriterien")
    goal_setzen.add_argument("--entscheidung", nargs="*", default=None, help="Getroffene Entscheidungen")
    goal_setzen.add_argument("--aufgabe", nargs="*", default=None, help="Offene Aufgaben")
    goal_setzen.add_argument("--fortschritt", nargs="*", default=None, help="Belegter Fortschritt")
    goal_setzen.add_argument("--schritt", default=None, help="Nächster konkreter Schritt")
    goal_setzen.add_argument("--rolle", default=None, help="Gewünschte Rolle")
    goal_setzen.add_argument("--zustaendigkeit", default=None, help="Tatsächliche Zuständigkeit")
    goal_setzen.add_argument("--wartegrund", default=None, help="Wartegrund")
    # Status-Auswahl aus der EINEN Quelle (ziele.ERLAUBTE_STATUS, Issue #332):
    # Zuvor bot die CLI nur 'aktiv'/'fertig' an, die der Leser verwarf — das
    # Goal war danach unsichtbar („Kein Goal vorhanden"). Die alten
    # Schreibweisen bleiben als Kurzformen erlaubt (Abbildung in _goal_setzen_cli).
    from . import ziele as _ziele
    goal_setzen.add_argument("--status",
                             choices=tuple(_ziele.ERLAUBTE_STATUS) + ("aktiv", "fertig"),
                             default=None)
    kosten_parser = unter.add_parser("kosten", help="Modellkosten und Budgetstatus anzeigen")
    kosten_parser.add_argument("thema", nargs="?", default=None, help="optionales Thema")
    kosten_parser.add_argument("--json", action="store_true", help="maschinenlesbare Ausgabe")
    sprache_parser = unter.add_parser("sprache", help="Sprachzentrale (TTS-Antworten für Telefonagent)")
    sprache_parser.add_argument("modus", nargs="?", default="was-laeuft-wo",
                                choices=("was-laeuft-wo", "pruefungen", "fragen", "ansage"))
    sprache_parser.add_argument("thema", nargs="?", default=None, help="Thema (für 'ansage')")
    unter.add_parser("mcp", help="OrbitDesk MCP-Server über stdio starten")
    web_parser = unter.add_parser("web", help="Lokalen geschützten OrbitDesk Mobile-/Web-Server starten")
    web_parser.add_argument("--host", default="127.0.0.1", help="Bind-Adresse (nur Loopback oder privates VPN, nie 0.0.0.0)")
    web_parser.add_argument("--port", type=int, default=8765, help="Port (Standard: 8765)")
    web_parser.add_argument("--token-anzeigen", action="store_true", help="Bearer-Token einmalig im Terminal anzeigen")
    tablet_parser = unter.add_parser("tablet", help="OrbitDesk auf einem Gerät im Tailscale-Netz ansehen")
    tablet_parser.add_argument("aktion", choices=("einrichten", "start", "schluessel", "sperren"))
    tablet_parser.add_argument("--geraet", default=None, help="Tailscale-Adresse des Geräts (für 'einrichten' und 'start')")
    tablet_parser.add_argument("--port", type=int, default=8766, help="Port auf diesem PC (Standard: 8766)")
    tablet_parser.add_argument("--steuern", action="store_true", help="Auch bedienen: Orbi, Chats, Steuerung, Aufgaben (sonst nur ansehen)")
    entsch_parser = unter.add_parser("entscheidung", help="Entscheidungskarten (Decision Deck) verwalten")
    entsch_unter = entsch_parser.add_subparsers(dest="entscheidung_aktion", required=True)
    e_liste = entsch_unter.add_parser("liste", help="Offene Entscheidungskarten anzeigen (ohne sensible Themen)")
    e_liste.add_argument("--thema", default=None, help="optional auf ein Thema filtern")
    e_liste.add_argument("--json", action="store_true", help="maschinenlesbare JSON-Ausgabe (ohne Token-Hash)")
    e_einr = entsch_unter.add_parser("einreichen", help="Neue Entscheidungskarte einreichen (nur nicht-sensible Themen)")
    e_einr.add_argument("--thema", required=True, help="Thema (^[a-z0-9][a-z0-9-]{0,79}$)")
    e_einr.add_argument("--was", required=True, help="Was soll passieren (1-2 Sätze)")
    e_einr.add_argument("--warum", required=True, help="Warum ist das nötig")
    e_einr.add_argument("--unveraendert", required=True, help="Was bleibt unverändert")
    e_einr.add_argument("--risiko", required=True, metavar="RISIKO", help="Keins|Gering|Mittel|Hoch")
    e_einr.add_argument("--vorschlag", required=True, help="Konkreter Vorschlag des Agenten")
    e_einr.add_argument("--kategorie", default="frage", metavar="KATEGORIE",
                        help="frage|vorschlag|pr_bereit|uebergabe|goal_vorschlag")
    e_einr.add_argument("--kontext-ref", default="", help="Optionaler GitHub-Link (https://github.com/...) oder PR-/Issue-Kurzbezug")
    e_einr.add_argument("--absender", default=None, metavar="WERKZEUG", help="Optionales Absender-Werkzeug (claude|codex|agy|hermes)")
    e_einr.add_argument("--json", action="store_true", help="maschinenlesbare JSON-Ausgabe inkl. einmaligem Abruf-Token")
    e_antw = entsch_unter.add_parser("antworten", help="Offene Karte interaktiv (TTY + Bestätigung) beantworten")
    e_antw.add_argument("karte_id", help="Karten-ID")
    e_antw.add_argument("entscheidung", metavar="ENTSCHEIDUNG", help="ja|nein|anders")
    e_antw.add_argument("--feedback", default="", help="Freitext-Rückmeldung (bei 'anders' Pflicht)")
    e_sp = entsch_unter.add_parser("spaeter", help="Offene Karte interaktiv (TTY + Bestätigung) nach hinten schieben")
    e_sp.add_argument("karte_id", help="Karten-ID")
    return p


def main(argv: list[str] | None = None) -> int:
    # Vor dem Parsen, damit auch Hilfe und Argumentfehler über Pipes (Remote-Chat, `/master-status`) lesbar
    # ankommen; nur die Claude-Code-Statuszeile bleibt bewusst unverändert.
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] != ["statuszeile"]:
        _utf8_ausgabe()
    if argv[:1] == ["kurz"]:   # stiller Alias: gleiche Ausgabe wie `status`, in der Hilfe nicht mehr beworben
        argv[0] = "status"
    try:
        args = _parser().parse_args(argv)
    except SystemExit as ende:
        if ende.code not in (0, None):
            return 2
        raise
    if args.befehl == "statuszeile":
        return _statuszeile()
    if args.befehl == "warte":
        return _warte_cli(args)
    if args.befehl == "alle":
        return _alle_cli(args)
    if args.befehl == "claude-kontingent":
        return _claude_kontingent(args)
    if args.befehl == "claude-messen":
        return _claude_messen()
    if args.befehl == "codex-messen":
        return _codex_messen()
    if args.befehl == "master":
        return _master()
    if args.befehl == "wechsel":
        return _wechsel(args)
    if args.befehl == "paare":
        return _paare_zeigen()
    if args.befehl == "paar-setzen":
        return _paar_setzen(args)
    if args.befehl == "paar-aktiv":
        return _paar_aktiv(args)
    if args.befehl == "modus":
        return _modus_cli(args)
    if args.befehl == "profil":
        return _profil_cli(args)
    if args.befehl == "vibe":
        return _vibe_cli(args)
    if args.befehl == "pruefer-setzen":
        return _pruefer_setzen_cli(args)
    if args.befehl == "thema-loeschen":
        return _thema_loeschen_cli(args)
    if args.befehl == "thema-anlegen":
        return _thema_anlegen_cli(args)
    if args.befehl == "master-setzen":
        return _master_setzen_cli(args)
    if args.befehl == "worker-setzen":
        return _worker_setzen_cli(args)
    if args.befehl == "modell-setzen":
        return _modell_setzen_cli(args)
    if args.befehl == "modelle":
        return _modelle_cli(args)
    if args.befehl == "chats":
        return _chats_cli(args)
    if args.befehl == "fenster":
        return _fenster_cli()
    if args.befehl == "quittieren":
        return _quittieren_cli(args)
    if args.befehl == "uebergeben":
        return _uebergeben_cli(args)
    if args.befehl == "fortsetzen":
        return _fortsetzen_cli(args)
    if args.befehl == "postfach":
        return _postfach_cli(args)
    if args.befehl == "automatik-pruefen":
        return _automatik_pruefen(args)
    if args.befehl == "automatik":
        return _automatik_cli(args)
    if args.befehl == "automatik-weg":
        return _automatik_weg_cli(args)
    if args.befehl == "kaskade-status":
        return _kaskade_status_cli(args)
    if args.befehl == "kaskade-pruefen":
        return _kaskade_pruefen_cli(args)
    if args.befehl == "kaskade-rueckweg":
        return _kaskade_rueckweg_cli(args)
    if args.befehl == "rueckgabe":
        return _rueckgabe_cli(args)
    if args.befehl == "claude-auftrag":
        return _claude_auftrag_cli(args)
    if args.befehl == "nachricht":
        return _nachricht_cli(args)
    if args.befehl == "claude-sitzungen":
        return _claude_sitzungen_cli(args)
    if args.befehl == "goal":
        return _goal_cli(args)
    if args.befehl == "goal-setzen":
        return _goal_setzen_cli(args)
    if args.befehl == "kosten":
        return _kosten_cli(args)
    if args.befehl == "sprache":
        return _sprache_cli(args)
    if args.befehl == "mcp":
        return _mcp_cli()
    if args.befehl == "tablet":
        from . import tablet_zugang
        return tablet_zugang.cli(args.aktion, args.geraet, args.port, args.steuern)
    if args.befehl == "web":
        return _web_cli(args)
    if args.befehl == "entscheidung":
        return _entscheidung_cli(args)
    return _status_cli()


if __name__ == "__main__":
    sys.exit(main())
