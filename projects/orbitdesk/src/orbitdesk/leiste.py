"""Taskleisten-Symbol: zeigt Lage und die Kontingente von Claude Code und Codex.

* Mauszeiger darüber: kurze Zeile „Lage 1 · Claude 62 % · Codex 1 % verbraucht" (5-Stunden-Fenster).
* Linksklick: öffnet OrbitDesk im eigenen App-Fenster (#440). Ein Rechtsklick-Menü gibt es seit #393 nicht mehr;
  Einstellungen, Anmelden, Abgleichen und Beenden stehen im Hauptfenster und kommen über `leiste_auftrag` hierher.
* Das Symbol zeigt nur die beiden 5-Stunden-Balken; einen globalen Master zeigt es nicht mehr an.

**Codex-Messung:** Codex-Sitzungsdateien sind nur frisch, solange Codex arbeitet. Deshalb misst der Takt Codex
aktiv (`codex_messen`, kein Tokenverbrauch) – höchstens alle `CODEX_TAKT_SEKUNDEN` (60 s) – und zusätzlich vor
der Automatikprüfung, wenn die frische Claude-Messung die Schwelle erreicht und der Codex-Stand älter als
`CODEX_VOR_ALTER_SEKUNDEN` (120 s) ist. Das läuft im Messfaden; Fehler erscheinen nur
mit ihrer Fehlerklasse im Log.

**Takt des Wechselassistenten:** ein eigener leichter Faden (`ASSISTENT_TAKT_SEKUNDEN` = 10 s), unabhängig vom
60-s-Messtakt, ruft für jeden nicht endgültigen Vorgang `assistent.fortsetzen(id)`. Ein Fehler wird nur mit
seiner Klasse protokolliert und beendet nichts. Danach erscheinen Windows-Hinweise – je Vorgang und Ereignis genau einmal (Merker nur im Speicher; ältere
Vorgänge als `fenster_modell.HINWEIS_ALTER` melden nichts). Beim Start ordnet `wiederaufnehmen()` Absturzreste einmal ein
(Ergebnis nur als Zähler im Log).

Start ohne Konsolenfenster: `.venv\\Scripts\\pythonw.exe -m orbitdesk.leiste`
"""
from __future__ import annotations

import subprocess
import sys
import threading
import time
from collections import Counter
from datetime import datetime, timedelta, timezone

import pystray

from . import aktivierung, leiste_auftrag
from . import (anzeige, assistent, assistent_vorgaenge, automatik, claude_anmeldung, claude_messen, claude_vorlauf,
               codex_daemon, codex_messen, fenster_modell, kaskade, master_folgt, modi,
               modelle, paare, rollen, signale, sprach_zentrale, status, symbol, vorgaenge, zustand)


TAKT_SEKUNDEN = 60
AUFTRAG_TAKT_SEKUNDEN = 1       # Aufträge aus den Einstellungen im Hauptfenster (#393)
LIMIT_NACHMESSEN = (25, 330)   # #545: Sekunden nach einer Limit-Meldung; die zweite Messung, falls eben noch geschrieben wurde
ASSISTENT_TAKT_SEKUNDEN = 10   # Wechselassistent: fortsetzen für jeden offenen Vorgang
MODELLE_TAKT_SEKUNDEN = 1800   # automatischer Katalogabgleich höchstens alle 30 Minuten
CODEX_TAKT_SEKUNDEN = 60       # aktive Codex-Messung (`codex_messen`, rund 1,5 s, keine Tokens) jede Minute
CODEX_DAEMON_TAKT_SEKUNDEN = 300   # Codex-Daemon am Leben halten: seltener als messen
CODEX_VOR_ALTER_SEKUNDEN = 120  # vor der Automatik: Codex-Stand älter als das → vorher frisch messen
# Ein Hinweis zu einem höheren Ereignis macht die niedrigeren desselben Vorgangs überflüssig.
HINWEIS_VERDRAENGT = {"uebernommen": ("rolle",)}


def _protokoll(text: str) -> None:
    """Messfehler mit Zeitstempel ins Protokoll (stderr → `leiste.log` des Starters)."""
    print(f"[{datetime.now().isoformat(timespec='seconds')}] {text}", file=sys.stderr, flush=True)


def _symbolwert(kontingent: signale.Kontingent | None, schwelle: int) -> float | None:
    """Balkenwert eines Abos fürs Symbol: Oder-Anzeige aus 5-Stunden- und Wochenfenster; ohne Daten `None`."""
    if kontingent is None or kontingent.fehler:
        return None
    fuenf = kontingent.fenster_nach_name("5h")
    woche = kontingent.fenster_nach_name("Woche")
    return symbol.anzeige_wert(fuenf.prozent if fuenf else None, woche.prozent if woche else None, schwelle)


class Leiste:
    def __init__(self) -> None:
        self._kontingente: list[signale.Kontingent] = []
        self._zustand = zustand.Zustand()
        self._paare_snapshot: list[paare.Paar] = []
        self._vorgaenge_snapshot: list[vorgaenge.Vorgang] = []
        self._aktivierung_snapshot: dict[str, str] = {}
        self._wechsel_snapshot: list[assistent_vorgaenge.Vorgang] = []   # Vorgänge des Wechselassistenten
        self._modus_snapshot: dict[str, tuple[str, str, bool]] = {}
        self._rollen_snapshot: dict[str, anzeige.Rollenstand] = {}
        self._kataloge: tuple[anzeige.Katalogstand, ...] | None = None
        self._modus_fehler: str | None = None
        self._themen_master: list[str] = []   # Masterrolle je Thema (Momentaufnahme für die Menükopfzeile)
        self._automatik_weg = anzeige.STANDARD_WEG   # Momentaufnahme für Haken und Menüzeilen
        self._automatik_global = False   # Momentaufnahme des Hauptschalters (einstellungen.json, Feld `automatik`)
        self._automatik_fehler: str | None = None   # „Automatik nicht geändert (<Klasse>)“ bis zur nächsten Aktualisierung
        self._lage: str | None = None
        self._grund = ""
        self._stopp = threading.Event()
        self._messung_angefordert = threading.Event()
        self._messung_sperre = threading.Lock()
        self._messung_fehler: str | None = None
        self._429_aktiv = False
        self._messung_intervall = anzeige.claude_takt_min() * 60
        self._anmeldung_sperre = threading.Lock()
        self._anmeldung_aktiv = False
        self._anmeldung_prozess = None
        self._codex_sperre = threading.Lock()
        self._codex_daemon_ok: bool | None = None   # letzter Daemon-Zustand (None = noch nie geprüft)
        self._codex_letzte: float | None = None   # monotone Zeit des letzten Codex-Messversuchs
        self._codex_daemon_geprueft: float | None = None
        self._arbeits_thread = None
        self._assistent_thread = None
        self._assistent_sperre = threading.Lock()
        self._hinweis_gemeldet: set[tuple[str, str]] = set()   # (Vorgang, Ereignis) – nur im Speicher
        self._automatik_sperre = threading.Lock()
        self._limit_gemessen: set[tuple[str, datetime, int]] = set()   # #545: erledigte Nachmessungen je Chat
        self._limit_zuletzt: datetime | None = None
        self._automatik_staende: list[automatik.Stand] = []
        self._bestaetigung_sperre = threading.Lock()
        self._modelle_sperre = threading.Lock()
        self._modellversuch: float | None = None   # monotone Zeit des letzten Katalogabgleichs
        self.icon = pystray.Icon("master-schalter", symbol.bild(None, None, None, anzeige.STANDARD_SCHWELLE),
                                 "OrbitDesk", menu=pystray.Menu(pystray.MenuItem(
                                     "OrbitDesk", self._web_aktion, default=True, visible=False)))

    # --- Hauptfenster -------------------------------------------------------------

    def _web_aktion(self, *_args) -> None:
        """Menüpunkt „🌐 OrbitDesk Web …“ (#440): Webserver bei Bedarf starten, Leitwarte angemeldet öffnen."""
        threading.Thread(target=self._web_oeffnen, daemon=True).start()

    def _web_oeffnen(self) -> None:
        try:
            from . import leitwarte_start
            erg = leitwarte_start.oeffnen()
        except Exception as fehler:  # noqa: BLE001 - ein Startfehler darf die Leiste nicht beenden
            _protokoll(f"OrbitDesk Web konnte nicht geöffnet werden ({type(fehler).__name__})")
            self._melden("OrbitDesk Web konnte nicht geöffnet werden")
            return
        if not erg.ok:
            self._melden(erg.text)

    def _melden(self, text: str) -> None:
        try:
            self.icon.notify(text[:anzeige.HINWEIS_MAX], "OrbitDesk")
        except Exception:  # noqa: BLE001 - Meldefehler dürfen nichts umwerfen
            _protokoll("Hinweis konnte nicht angezeigt werden")

    def _bestaetigung_anfordern(self) -> None:
        """Offene Übergaben abhaken – eigener Faden und eigener Riegel (kein Senden)."""
        if not self._bestaetigung_sperre.acquire(blocking=False):
            return

        def abhaken() -> None:
            try:
                staende = automatik.bestaetigungen_pruefen()
                if staende:
                    self._automatik_staende = staende
            except Exception:  # noqa: BLE001 - das Abhaken darf nie etwas umwerfen
                pass
            finally:
                self._bestaetigung_sperre.release()
            try:
                self.aktualisieren()
            except Exception:  # noqa: BLE001
                pass

        threading.Thread(target=abhaken, daemon=True).start()

    # --- Automatik ----------------------------------------------------------

    def _automatik_anfordern(self) -> None:
        """Prüfung in eigenem Faden starten (die 30-Sekunden-Wartezeit darf den Takt nicht blockieren)."""
        if not anzeige.automatik_an():
            return
        threading.Thread(target=self._automatik_ausfuehren, daemon=True).start()

    def _automatik_ausfuehren(self) -> None:
        if not self._automatik_sperre.acquire(blocking=False):
            return
        try:
            try:
                try:
                    vorbereitet = claude_vorlauf.vorbereiten()
                    if vorbereitet:
                        _protokoll(f"Claude-Fortsetzungspunkt vorbereitet: {len(vorbereitet)} Auftrag/Aufträge")
                except Exception as fehler:  # noqa: BLE001 - lokaler Vorlauf darf den normalen Automatiklauf nicht stören
                    _protokoll(f"Claude-Vorlauf nicht geprüft ({type(fehler).__name__})")
                if anzeige.automatik_weg() == anzeige.WEG_ASSISTENT:
                    self._automatik_staende = list(kaskade.lauf())
                else:
                    self._automatik_staende = list(automatik.lauf())
                    try:
                        from . import agy_automatik
                        agy_staende = agy_automatik.lauf()
                        if agy_staende:
                            self._automatik_staende += agy_staende
                    except Exception as fehler:  # noqa: BLE001 - nur Fehlerklasse, nie Detailtext (G9)
                        _protokoll(f"Antigravity-Automatik nicht geprüft ({type(fehler).__name__})")
                self._automatik_staende += automatik.bestaetigungen_pruefen()
            except Exception as fehler:  # noqa: BLE001 - die Leiste darf nie wegen eines Laufs abstürzen
                _protokoll(f"Automatikprüfung fehlgeschlagen ({type(fehler).__name__})")
                self._automatik_staende = [automatik.Stand("", "Automatikprüfung fehlgeschlagen")]
        finally:
            self._automatik_sperre.release()
        try:
            self.aktualisieren()
        except Exception:  # noqa: BLE001
            pass

    # --- Aktionen -----------------------------------------------------------

    def aktualisieren(self) -> None:
        try:
            self._paare_snapshot = paare.lesen()
            self._vorgaenge_snapshot = vorgaenge.lesen()
            try:
                self._wechsel_snapshot = assistent_vorgaenge.lesen_geprueft()
            except assistent_vorgaenge.AssistentFehler:
                _protokoll("Wechselregister nicht prüfbar; vorhandene Anzeige bleibt unverändert")
            self._kataloge = self._kataloge_lesen()
            self._automatik_weg = anzeige.automatik_weg()
            self._automatik_global = anzeige.automatik_an()
            self._automatik_fehler = None
            try:
                self._modus_snapshot = modi.snapshot([p.thema for p in self._paare_snapshot])
                profile = modi.lesen()
                self._rollen_snapshot = {}
                for p in self._paare_snapshot:
                    wert = profile.get(p.thema, modi.Profil())
                    self._rollen_snapshot[p.thema] = anzeige.Rollenstand(
                        wert.master, wert.worker, wert.modell, self._kataloge or ())
                self._themen_master = [profile.get(name, modi.Profil()).master
                                       for name in sorted(set(profile) | {p.thema for p in self._paare_snapshot})]
                self._modus_fehler = None
            except (modi.ModusFehler, OSError) as fehler:
                self._modus_snapshot = {}
                self._rollen_snapshot = {}
                self._themen_master = []
                self._modus_fehler = f"nicht verfügbar: {fehler}"
            self._kontingente = signale.alle_lesen()
            self._zustand = zustand.lesen()
            schwelle = anzeige.schwelle()
            claude, codex = self._kontingente
            self._lage = rollen.lage(claude, codex, schwelle)
            self._grund = rollen.lage_grund(claude, codex, schwelle)
            kontis = list(self._kontingente)
            gm = None
            try:
                gm = signale.gemini_lesen()
                if gm and not gm.fehler:
                    kontis.append(gm)
                else:
                    gm = None
            except Exception:
                gm = None
            # Drei Balken (Claude, Codex, Gemini), je Abo eine Oder-Anzeige: Woche erreicht → voll, sonst 5 Stunden.
            self.icon.icon = symbol.bild(_symbolwert(claude, schwelle), _symbolwert(codex, schwelle),
                                         _symbolwert(gm, schwelle), schwelle)
            self.icon.title = anzeige.tooltip_symbol(self._lage, kontis)
            self.icon.update_menu()
        except Exception as fehler:  # noqa: BLE001 - Aktualisierung darf die Leiste nicht beenden
            _protokoll(f"Aktualisierung fehlgeschlagen: {fehler}")

    @staticmethod
    def _kataloge_lesen() -> tuple[anzeige.Katalogstand, ...]:
        """Katalogstände aus dem lokalen Metadatencache – nur lesen, nie abfragen."""
        kataloge = []
        for provider in modelle.PROVIDER:
            try:
                katalog = modelle.lesen(provider)
                kataloge.append(anzeige.Katalogstand(
                    katalog.provider, tuple((m.id, m.name) for m in katalog.modelle),
                    katalog.zeit.isoformat() if katalog.zeit else None,
                    katalog.fehler, katalog.veraltet))
            except Exception as fehler:  # noqa: BLE001 - ein kaputter Katalog blockiert nichts
                _protokoll(f"Modellkatalog {provider} nicht lesbar: {fehler}")
                kataloge.append(anzeige.Katalogstand(provider, (), None, modelle.KEINE_DATEN, True))
        return tuple(kataloge)

    def _modellabgleich_pruefen(self) -> None:
        """Automatischer Hintergrundabgleich, wenn die Momentaufnahme einen veralteten Katalog nennt."""
        kataloge = self._kataloge
        if kataloge is None or not any(k.veraltet for k in kataloge):
            return
        self._modelle_anfordern()

    def _modelle_anfordern(self, *, erzwungen: bool = False) -> None:
        """Hintergrundabgleich anfordern – gedrosselt; der Klickfaden wird nie blockiert."""
        jetzt = time.monotonic()
        if not erzwungen and self._modellversuch is not None and \
                jetzt - self._modellversuch < MODELLE_TAKT_SEKUNDEN:
            return
        self._modellversuch = jetzt
        threading.Thread(target=self._modelle_aktualisieren, daemon=True).start()

    def _modelle_aktualisieren(self) -> None:
        """Beide Kataloge einmalig abgleichen; läuft nie parallel (Single-Flight-Riegel)."""
        if not self._modelle_sperre.acquire(blocking=False):
            return
        try:
            modelle.alle_aktualisieren()
        except Exception as fehler:  # noqa: BLE001 - ein Abgleichfehler darf die Leiste nicht umwerfen
            _protokoll(f"Modellkatalog-Abgleich fehlgeschlagen: {fehler}")
        finally:
            self._modelle_sperre.release()
        try:
            self.aktualisieren()
        except Exception:  # noqa: BLE001
            pass

    def _modelle_aktualisieren_aktion(self, *_args) -> None:
        self._modelle_anfordern(erzwungen=True)

    def _claude_anmelden_aktion(self, *_args) -> None:
        """Menüklick: höchstens einen sichtbaren Loginprozess im Hintergrund starten."""
        with self._anmeldung_sperre:
            prozess = self._anmeldung_prozess
            if prozess is not None:
                try:
                    if prozess.poll() is None:
                        prozess_laeuft = True
                    else:
                        self._anmeldung_prozess = None
                        prozess_laeuft = False
                except Exception:
                    prozess_laeuft = True
            else:
                prozess_laeuft = False
            if self._anmeldung_aktiv or prozess_laeuft:
                bereits = True
            else:
                bereits = False
                self._anmeldung_aktiv = True
        if bereits:
            self._melden("Claude-Anmeldung läuft bereits")
            return
        try:
            threading.Thread(target=self._claude_anmelden, daemon=True).start()
        except Exception as fehler:  # noqa: BLE001 - Freigabe auch bei Threadstartfehler
            with self._anmeldung_sperre:
                self._anmeldung_aktiv = False
            _protokoll(f"Claude-Anmeldung konnte nicht gestartet werden ({type(fehler).__name__})")
            self._melden("Claude-Anmeldung konnte nicht gestartet werden")

    def _claude_anmelden(self) -> None:
        """Startet und wartet ausschließlich auf den eigenen interaktiven Loginprozess."""
        prozess = None
        try:
            prozess = claude_anmeldung.login_starten()
            with self._anmeldung_sperre:
                self._anmeldung_prozess = prozess
            self._melden("Claude-Anmeldung geöffnet – bitte im Browser abschließen.")
            try:
                code = prozess.wait(timeout=600)
            except subprocess.TimeoutExpired:
                try:
                    claude_anmeldung.prozessbaum_beenden(prozess)
                except Exception as fehler:  # noqa: BLE001 - Prozessreferenz bleibt als Startriegel
                    _protokoll(f"Claude-Anmeldung konnte nicht beendet werden ({type(fehler).__name__})")
                    self._melden("Claude-Anmeldung Zeitlimit erreicht; Prozess läuft noch")
                else:
                    self._melden("Claude-Anmeldung nach zehn Minuten beendet")
                return
            if code == 0:
                self._429_aktiv = False
                self._messung_intervall = anzeige.claude_takt_min() * 60
                self._messung_angefordert.set()
                self._melden("Claude-Login beendet; neue Messung angefordert")
            else:
                self._melden("Claude-Anmeldung abgebrochen")
        except claude_anmeldung.Anmeldefehler as fehler:
            self._melden(str(fehler))
        except Exception as fehler:  # noqa: BLE001 - keine CLI-Ausgaben oder Details protokollieren
            _protokoll(f"Claude-Anmeldung fehlgeschlagen ({type(fehler).__name__})")
            self._melden(f"Claude-Anmeldung fehlgeschlagen ({type(fehler).__name__})")
        finally:
            with self._anmeldung_sperre:
                self._anmeldung_aktiv = False
                if prozess is not None:
                    try:
                        if prozess.poll() is not None:
                            self._anmeldung_prozess = None
                    except Exception:
                        pass  # Unklarer Prozesszustand sperrt vorsichtshalber einen zweiten Login.

    def _takt(self) -> None:
        letzte_messung = time.monotonic()
        while not self._stopp.is_set():
            angefordert = self._messung_angefordert.wait(TAKT_SEKUNDEN)
            if self._stopp.is_set():
                break
            if angefordert:
                self._messung_angefordert.clear()
            self._codex_takt_pruefen()
            self.aktualisieren()
            intervall_abgelaufen = time.monotonic() - letzte_messung >= self._messung_intervall
            if (angefordert and not self._429_aktiv) or intervall_abgelaufen:
                self._messung_ausfuehren()
                letzte_messung = time.monotonic()
                self.aktualisieren()
                if anzeige.automatik_an():
                    if self._messung_fehler is None:
                        self._codex_vor_automatik()   # Codex ggf. frisch messen, bevor die Automatik ihn liest
                    self._automatik_anfordern()   # eigene Frischegates prüfen auch native Statusline-Werte
                elif self._messung_fehler is None:
                    self._bestaetigung_anfordern()   # offene Übergaben nach erfolgreicher Messung abhaken
            else:
                self._gemini_messen()   # lokal und billig: wartet nicht auf die Claude-Pause (#373)
            self._modellabgleich_pruefen()   # abgelaufener Modellkatalog wird im Hintergrund erneuert
            self._limit_waechter_pruefen()
            self._wirklichkeit_takt_pruefen()

    def _limit_waechter_pruefen(self) -> None:
        """Prüft periodisch wartende Tasks und reaktiviert sie nach Limit-Ablauf."""
        try:
            from . import limit_waechter
            geweckt = limit_waechter.pruefe_und_wecke_faellige_tasks()
            if geweckt:
                for t in geweckt:
                    th = t.get("thema", "")
                    h = t.get("harness", "")
                    _protokoll(f"Limit-Wächter: Chat für {th} in {h} reaktiviert")
        except Exception as fehler:
            _protokoll(f"Limit-Wächter Fehler: {fehler}")

    def _wirklichkeit_takt_pruefen(self) -> None:
        """Prüft periodisch die Master-Wirklichkeit gegen registrierte Chats und protokolliert Abweichungen."""
        try:
            ergebnisse = sprach_zentrale.master_wirklichkeit()
            for e in ergebnisse:
                wirklich = e.get("wirklich")
                master = e.get("master")
                if wirklich and master not in (wirklich, "kontingent", "?"):
                    thema = e.get("thema", "")
                    _protokoll(f"Master-Wirklichkeit: Thema {thema} hat Master {master}, aber aktive Arbeit läuft bei {wirklich}")
        except Exception as fehler:
            _protokoll(f"Master-Wirklichkeit Prüfung fehlgeschlagen ({type(fehler).__name__})")

    # --- Aktive Codex-Messung -----------------------------------------------------------

    def _codex_takt_pruefen(self) -> None:
        """Im Messtakt: Codex höchstens alle `CODEX_TAKT_SEKUNDEN` messen. Wirft nie."""
        letzte = self._codex_letzte
        if letzte is not None and time.monotonic() - letzte < CODEX_TAKT_SEKUNDEN:
            return
        geprueft = self._codex_daemon_geprueft
        if geprueft is None or time.monotonic() - geprueft >= CODEX_DAEMON_TAKT_SEKUNDEN:
            self._codex_daemon_geprueft = time.monotonic()
            self._codex_daemon_pruefen()   # auch beim Start: der erste Takt läuft sofort
        self._codex_messen_ausfuehren()

    def _codex_daemon_pruefen(self) -> None:
        """Codex-Daemon am Leben halten; protokolliert nur bei Zustandswechsel. Wirft nie."""
        try:
            laeuft = codex_daemon.sicherstellen()
        except Exception:  # noqa: BLE001
            laeuft = False
        vorher = self._codex_daemon_ok
        self._codex_daemon_ok = laeuft
        if not laeuft and vorher is not False:
            _protokoll("Codex-Daemon nicht erreichbar – Übergaben an Codex starten nicht von selbst")
        elif laeuft and vorher is False:
            _protokoll("Codex-Daemon läuft wieder")

    def _codex_vor_automatik(self) -> None:
        """Vor der Automatik: bei frischer Claude-Messung ≥ Schwelle und altem Codex-Stand erst frisch messen."""
        try:
            jetzt = datetime.now(timezone.utc)
            im_limit, _ = automatik._claude_im_limit(signale.claude_lesen(jetzt=jetzt), anzeige.schwelle(), jetzt)
            if not im_limit:
                return
            stand = signale.codex_lesen(jetzt=jetzt).stand
            if stand is not None and timedelta(0) <= jetzt - stand <= timedelta(seconds=CODEX_VOR_ALTER_SEKUNDEN):
                return
        except Exception as fehler:  # noqa: BLE001 - die Vorprüfung darf den Takt nie beenden
            _protokoll(f"Codex-Vormessung nicht geprüft ({type(fehler).__name__})")
            return
        self._codex_messen_ausfuehren()

    def _codex_messen_ausfuehren(self) -> None:
        """Eine Codex-Messung; läuft nie parallel zu sich selbst. Im Log nur die feste Fehlerklasse."""
        if not self._codex_sperre.acquire(blocking=False):
            return
        try:
            self._codex_letzte = time.monotonic()
            try:
                kontingent = codex_messen.messen()
            except Exception as fehler:  # noqa: BLE001 - nur die Fehlerklasse, nie Text
                _protokoll(f"Codex-Messung fehlgeschlagen ({type(fehler).__name__})")
                return
            if kontingent.fehler:
                _protokoll(kontingent.fehler)
        finally:
            self._codex_sperre.release()

    # --- Takt des Wechselassistenten --------------------------------------------------

    def _auftrag_takt(self) -> None:
        """Anmelden, Modelle abgleichen und Beenden kommen seit #393 aus den Einstellungen im Hauptfenster."""
        letzte = ""
        while not self._stopp.wait(AUFTRAG_TAKT_SEKUNDEN):
            try:
                auftrag = leiste_auftrag.abholen(letzte)
                if auftrag is None:
                    continue
                letzte, art = auftrag
                {"anmelden": self._claude_anmelden_aktion, "modelle": self._modelle_aktualisieren_aktion,
                 "beenden": self._beenden}[art]()
            except Exception as fehler:  # noqa: BLE001 - ein Auftrag darf das Symbol nicht beenden
                _protokoll(f"Auftrag aus dem Fenster nicht ausgeführt ({type(fehler).__name__})")

    def _assistent_takt(self) -> None:
        """Eigener leichter Faden: alle `ASSISTENT_TAKT_SEKUNDEN` jeden offenen Vorgang einen Schritt weiter."""
        while not self._stopp.is_set():
            if self._stopp.wait(ASSISTENT_TAKT_SEKUNDEN):
                break
            self._assistent_schritt()
            self._limit_meldung_pruefen()

    def _limit_meldung_pruefen(self, jetzt: datetime | None = None) -> bool:
        """#545: Meldet ein Claude-Chat „Limit erreicht“, wird sofort gemessen. Über den Wechsel entscheidet nur die Messung."""
        jetzt = jetzt or datetime.now(timezone.utc)
        try:
            meldungen = status.limit_meldungen("claude", jetzt - timedelta(seconds=2 * LIMIT_NACHMESSEN[-1]))
        except Exception as fehler:  # noqa: BLE001 - der Takt darf nie stehen bleiben
            _protokoll(f"Limit-Meldung nicht lesbar ({type(fehler).__name__})")
            return False
        # Jeder Chat hat seine eigenen Nachmessungen. Fallen mehrere zusammen, genügt eine Messung für alle.
        faellig = {(name, zeit, s) for name, zeit in meldungen.items() for s in LIMIT_NACHMESSEN if (jetzt - zeit).total_seconds() >= s}
        neu = faellig - self._limit_gemessen
        if not neu:
            self._limit_gemessen &= faellig
            return False
        if self._429_aktiv:
            return False      # der Anbieter sperrt gerade die Messung; sie bleibt offen, bis die Sperre endet
        if self._limit_zuletzt is not None and 0 <= (jetzt - self._limit_zuletzt).total_seconds() < LIMIT_NACHMESSEN[0]:
            return False      # eben erst gemessen; bleibt offen und kommt im nächsten Takt
        self._limit_gemessen, self._limit_zuletzt = faellig, jetzt
        _protokoll("Claude meldet das Limit – Kontingent wird sofort nachgemessen")
        self._messung_angefordert.set()
        return True

    def _assistent_schritt(self, jetzt: datetime | None = None) -> None:
        """Ein Durchlauf: `fortsetzen` je offenem Vorgang, Menü bei Phasenwechsel, Hinweise. Wirft nie."""
        if not self._assistent_sperre.acquire(blocking=False):
            return
        try:
            jetzt = jetzt or datetime.now(timezone.utc)
            try:
                offene = [v for v in assistent_vorgaenge.lesen_geprueft() if v.phase not in assistent_vorgaenge.ENDGUELTIG]
            except Exception as fehler:  # noqa: BLE001
                _protokoll(f"Wechselvorgänge nicht lesbar ({type(fehler).__name__})")
                return
            for vorgang in offene:
                try:
                    assistent.fortsetzen(vorgang.id)
                except Exception as fehler:  # noqa: BLE001 - nur die Fehlerklasse, nie Text oder Kennung
                    _protokoll(f"Wechselvorgang nicht fortgesetzt ({type(fehler).__name__})")
            try:
                aktuell = assistent_vorgaenge.lesen_geprueft()
            except Exception as fehler:  # noqa: BLE001
                _protokoll(f"Wechselvorgänge nicht lesbar ({type(fehler).__name__})")
                return
            self._hinweise_pruefen(aktuell, jetzt)
            aktivierung.takt(aktuell, jetzt)
            self._master_folgt_takt()
            belege = {}
            for v in aktuell:
                if fenster_modell.offen(v) or aktivierung.sichtbar(v, jetzt):
                    status = aktivierung.status(v, aktivierung.lesen(v), jetzt)
                    if status:
                        belege[v.id] = status
            if ([(v.id, v.phase) for v in aktuell] != [(v.id, v.phase) for v in self._wechsel_snapshot]
                    or belege != self._aktivierung_snapshot):
                self._wechsel_snapshot = aktuell
                self._aktivierung_snapshot = belege
                try:
                    self.icon.update_menu()
                except Exception:  # noqa: BLE001
                    _protokoll("Menü konnte nicht aktualisiert werden")
        finally:
            self._assistent_sperre.release()

    def _master_folgt_takt(self) -> None:
        """Führt „Master folgt Sitzung“ höchstens alle 60 s aus (Issue #265)."""
        if not anzeige.master_folgt_lesen():
            return
        jetzt_mono = time.monotonic()
        if jetzt_mono - getattr(self, "_master_folgt_zuletzt", 0.0) < 60.0:
            return
        self._master_folgt_zuletzt = jetzt_mono
        try:
            master_folgt.anwenden()
        except Exception as fehler:  # noqa: BLE001 - nur die Fehlerklasse protokollieren
            _protokoll(f"Master folgt Sitzung nicht ausgeführt ({type(fehler).__name__})")

    def _hinweise_pruefen(self, liste: list[assistent_vorgaenge.Vorgang], jetzt: datetime) -> None:
        """Windows-Hinweise: je Vorgang und Ereignis genau einmal (Merker nur im Speicher)."""
        for vorgang in liste:
            try:
                treffer = fenster_modell.hinweis_fuer(vorgang, jetzt)
            except Exception as fehler:  # noqa: BLE001
                _protokoll(f"Hinweis nicht ermittelbar ({type(fehler).__name__})")
                continue
            if treffer is None:
                continue
            ereignis, text = treffer
            if (vorgang.id, ereignis) in self._hinweis_gemeldet:
                continue
            self._hinweis_gemeldet.add((vorgang.id, ereignis))
            for niedriger in HINWEIS_VERDRAENGT.get(ereignis, ()):
                self._hinweis_gemeldet.add((vorgang.id, niedriger))
            self._melden(text)

    def _wiederaufnahme_beim_start(self) -> None:
        """Absturzreste einmal ordnen; im Log nur Zähler je Status – keine Kennungen, keine Hinweistexte."""
        try:
            ergebnisse = assistent_vorgaenge.wiederaufnehmen()
        except Exception as fehler:  # noqa: BLE001
            _protokoll(f"Wiederaufnahme der Wechselvorgänge fehlgeschlagen ({type(fehler).__name__})")
            return
        if ergebnisse:
            zaehler = Counter(e.status for e in ergebnisse)
            _protokoll("Wiederaufnahme der Wechselvorgänge: "
                       + ", ".join(f"{status} {anzahl}" for status, anzahl in sorted(zaehler.items())))

    def _gemini_messen(self) -> None:
        """Antigravity über den lokalen Language-Server messen. Wirft nie."""
        try:
            signale.gemini_messen(jetzt=datetime.now(timezone.utc))
        except Exception:  # noqa: BLE001 - die Gemini-Messung darf die Claude-Messung nicht stören
            pass

    def _messung_ausfuehren(self) -> None:
        if not self._messung_sperre.acquire(blocking=False):
            return
        try:
            self._gemini_messen()
            try:
                claude_messen.messen()
            except claude_messen.MessFehler as fehler:
                self._messung_fehler = str(fehler)
                # Fehlerart und HTTP-Code (nie Antwort- oder Zugangsdaten), damit Ausfälle später erklärbar sind
                code = f", HTTP {fehler.status}" if fehler.status else ""
                _protokoll(f"Claude-Messung fehlgeschlagen: {fehler} [{fehler.kategorie}{code}]")
                if fehler.status == 429:
                    self._429_aktiv = True
                self._messung_intervall = 300 if self._429_aktiv else anzeige.claude_takt_min() * 60
            except Exception:
                self._messung_fehler = "Claude-Messung konnte nicht gelesen werden"
                _protokoll("Claude-Messung konnte nicht gelesen werden")
                self._messung_intervall = 300 if self._429_aktiv else anzeige.claude_takt_min() * 60
            else:
                self._messung_fehler = None
                self._429_aktiv = False
                self._messung_intervall = anzeige.claude_takt_min() * 60
        finally:
            self._messung_sperre.release()

    def _beenden(self) -> None:
        self._stopp.set()
        self._messung_angefordert.set()
        self.icon.stop()

    def _start(self, icon) -> None:
        icon.visible = True
        self._wiederaufnahme_beim_start()
        self.aktualisieren()
        self._messung_angefordert.set()
        if self._arbeits_thread is None or not getattr(self._arbeits_thread, "is_alive", lambda: False)():
            self._arbeits_thread = threading.Thread(target=self._takt, daemon=True)
            self._arbeits_thread.start()
        if self._assistent_thread is None or not getattr(self._assistent_thread, "is_alive", lambda: False)():
            self._assistent_thread = threading.Thread(target=self._assistent_takt, daemon=True)
            self._assistent_thread.start()
        threading.Thread(target=self._auftrag_takt, daemon=True).start()
        self._modellabgleich_pruefen()   # fehlende/veraltete Modellkataloge gleich im Hintergrund holen
        threading.Thread(target=self._tablet_mitstarten, daemon=True).start()

    def _tablet_mitstarten(self) -> None:
        """#488: Ist der Tablet-Zugang an, läuft der Webserver gleich nach der Windows-Anmeldung, ohne Fenster."""
        try:
            from . import leitwarte_start, mobile_server, tablet_dienst
            if tablet_dienst.lesen()["umfang"] != "aus" and not self._stopp.wait(5) and not leitwarte_start.server_laeuft(
                    mobile_server.STANDARD_PORT):
                leitwarte_start.server_starten()
        except Exception as fehler:  # noqa: BLE001 - die Leiste läuft auch ohne Tablet
            _protokoll(f"Tablet-Zugang nicht mitgestartet ({type(fehler).__name__})")

    def run(self) -> None:
        self.icon.run(setup=self._start)


def main() -> None:
    Leiste().run()


if __name__ == "__main__":
    main()
