"""Tests für die Taskleisten-Oberfläche – ohne Fenster: Menüeinträge prüfen, Klicks per Attrappe auslösen."""
import json
import re
import subprocess
from datetime import datetime, timedelta, timezone

import pytest

pystray = pytest.importorskip("pystray")

from orbitdesk import anzeige, leiste, modi, modelle, paare, signale, vorgaenge, zustand  # noqa: E402

JETZT = datetime.now(timezone.utc)
SPAETER = JETZT + timedelta(hours=2)


def _kontingent(master, fuenf, woche):
    return signale.Kontingent(master, (signale.Fenster("5h", fuenf, SPAETER), signale.Fenster("Woche", woche, SPAETER)),
                              stand=JETZT)


class _Icon:
    """Attrappe statt echtem Symbol: sammelt Titel, Bild und Benachrichtigungen."""

    def __init__(self):
        self.title = ""
        self.icon = None
        self.meldungen = []
        self.menue_neu = 0

    def notify(self, text, titel=None):
        self.meldungen.append((titel, text))

    def update_menu(self):
        self.menue_neu += 1

    def stop(self):
        pass


@pytest.fixture
def lst(tmp_path, monkeypatch):
    monkeypatch.setenv("ORBITDESK_DATEN", str(tmp_path / "daten"))
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    monkeypatch.setenv("ORBITDESK_REPO", str(repo))
    monkeypatch.setattr(signale, "alle_lesen",
                        lambda jetzt=None: [_kontingent("Claude", 62, 80), _kontingent("Codex", 1, 32)])
    monkeypatch.setattr(leiste.pystray, "Icon", lambda *args, **kwargs: _Icon())
    l = leiste.Leiste()
    return l


def _staende(lst):
    return [f"{s.thema}: {s.status}" if s.thema else s.status for s in lst._automatik_staende]


def test_tooltip_nennt_lage_und_verbrauch_und_hat_hoechstens_127_zeichen(lst):
    zustand.aendern(lambda z: z.__class__("claude", JETZT.isoformat(), None))
    lst.aktualisieren()
    assert lst.icon.title == "Lage 1 · Claude 62 % · Codex 1 % verbraucht"
    assert len(lst.icon.title) <= 127


def _symbol_spion(monkeypatch):
    gesehen = []
    from orbitdesk import symbol
    original = symbol.bild

    def spion(*args, **kwargs):
        gesehen.append((args, kwargs))
        return original(*args, **kwargs)

    monkeypatch.setattr(symbol, "bild", spion)
    return gesehen


def test_symbol_bekommt_je_abo_den_fuenf_stunden_wert_solange_die_woche_frei_ist(lst, monkeypatch):
    gesehen = _symbol_spion(monkeypatch)
    zustand.aendern(lambda z: z.__class__("codex", JETZT.isoformat(), None))     # der globale Master ändert nichts
    lst.aktualisieren()
    assert gesehen == [((62, 1, None, 97), {})]                                   # Gemini ohne Messdatei: unbekannt


def test_symbol_zeigt_erreichtes_wochenlimit_als_vollen_balken(lst, monkeypatch):
    gesehen = _symbol_spion(monkeypatch)
    monkeypatch.setattr(signale, "alle_lesen",
                        lambda jetzt=None: [_kontingent("Claude", 20, 97), _kontingent("Codex", 1, 32)])
    monkeypatch.setattr(signale, "gemini_lesen", lambda *a, **k: _kontingent("Gemini", 3, 100))
    lst.aktualisieren()
    assert gesehen == [((100.0, 1, 100.0, 97), {})]


def test_symbol_gemini_balken_folgt_den_gemini_fenstern(lst, monkeypatch):
    gesehen = _symbol_spion(monkeypatch)
    gemini = signale.Kontingent("Gemini", (signale.Fenster("Gemini 5h", 45, SPAETER),
                                           signale.Fenster("Gemini Woche", 60, SPAETER)), stand=JETZT)
    monkeypatch.setattr(signale, "gemini_lesen", lambda *a, **k: gemini)
    lst.aktualisieren()
    assert gesehen == [((62, 1, 45, 97), {})]


def test_symbol_gemini_mit_messfehler_bleibt_leer(lst, monkeypatch):
    gesehen = _symbol_spion(monkeypatch)
    monkeypatch.setattr(signale, "gemini_lesen", lambda *a, **k: signale.Kontingent("Gemini", fehler="keine Daten"))
    lst.aktualisieren()
    assert gesehen == [((62, 1, None, 97), {})]


def test_messfehler_wird_gemerkt_mit_429_backoff(lst, monkeypatch):
    def begrenzt():
        raise leiste.claude_messen.MessFehler("Claude-Kontingent konnte nicht gelesen werden", 429)

    monkeypatch.setattr(leiste.claude_messen, "messen", begrenzt)
    lst._messung_ausfuehren()

    assert lst._messung_intervall == 300
    assert "konnte nicht gelesen werden" in lst._messung_fehler


def test_messfehler_zeigt_keine_unerwarteten_exceptiondetails(lst, monkeypatch):
    geheim = "synthetischer-geheim-token"
    monkeypatch.setattr(leiste.claude_messen, "messen", lambda: (_ for _ in ()).throw(RuntimeError(geheim)))

    lst._messung_ausfuehren()

    assert "Claude-Messung konnte nicht gelesen werden" in lst._messung_fehler
    assert geheim not in lst._messung_fehler


def test_erfolg_beendet_429_backoff_und_nutzt_einstellung(lst, monkeypatch, tmp_path):
    datei = tmp_path / "einstellungen.json"
    anzeige.claude_takt_setzen(12, datei)
    monkeypatch.setattr(anzeige, "einstellungen_datei", lambda: datei)
    lst._429_aktiv = True
    lst._messung_intervall = 300
    monkeypatch.setattr(leiste.claude_messen, "messen", lambda: True)

    lst._messung_ausfuehren()

    assert lst._messung_fehler is None
    assert lst._429_aktiv is False
    assert lst._messung_intervall == 12 * 60


def test_parallelmessung_wird_uebersprungen(lst, monkeypatch):
    aufrufe = []
    monkeypatch.setattr(leiste.claude_messen, "messen", lambda: aufrufe.append(True))
    assert lst._messung_sperre.acquire(blocking=False)
    try:
        lst._messung_ausfuehren()
    finally:
        lst._messung_sperre.release()

    assert aufrufe == []


def test_start_fordert_sofortige_hintergrundmessung_an(lst, monkeypatch):
    threads = []

    class ThreadAttrappe:
        def __init__(self, **kw):
            self.kw = kw
            threads.append(self)

        def start(self):
            self.gestartet = True

    monkeypatch.setattr(leiste.threading, "Thread", ThreadAttrappe)
    lst._start(lst.icon)

    assert lst._messung_angefordert.is_set()
    assert threads[0].kw["daemon"] is True
    assert threads[0].gestartet is True


def test_menue_anzeige_bleibt_auch_bei_langem_claude_takt_minutlich(lst, monkeypatch):
    class StopAttrappe:
        anzahl = 0

        def is_set(self):
            self.anzahl += 1
            return self.anzahl > 2

    class AnfrageAttrappe:
        def wait(self, sekunden):
            assert sekunden == leiste.TAKT_SEKUNDEN
            return False

        def clear(self):
            pass

    aktualisierungen = []
    messungen = []
    monkeypatch.setattr(leiste.time, "monotonic", lambda: 100)
    monkeypatch.setattr(lst, "aktualisieren", lambda: aktualisierungen.append(True))
    monkeypatch.setattr(lst, "_messung_ausfuehren", lambda: messungen.append(True))
    lst._stopp = StopAttrappe()
    lst._messung_angefordert = AnfrageAttrappe()
    lst._messung_intervall = 15 * 60

    lst._takt()

    assert aktualisierungen == [True]
    assert messungen == []


def test_429_pause_wird_durch_manuelles_aktualisieren_nicht_umgangen(lst, monkeypatch):
    zeit = [0]

    class StopAttrappe:
        anzahl = 0

        def is_set(self):
            self.anzahl += 1
            return self.anzahl > 10

    class AnfrageAttrappe:
        anzahl = 0

        def wait(self, sekunden):
            assert sekunden == leiste.TAKT_SEKUNDEN
            self.anzahl += 1
            zeit[0] += 60
            return self.anzahl <= 4

        def clear(self):
            pass

    aktualisierungen = []
    messzeiten = []
    monkeypatch.setattr(leiste.time, "monotonic", lambda: zeit[0])
    monkeypatch.setattr(lst, "aktualisieren", lambda: aktualisierungen.append(zeit[0]))
    monkeypatch.setattr(lst, "_messung_ausfuehren", lambda: messzeiten.append(zeit[0]))
    monkeypatch.setattr(lst, "_bestaetigung_anfordern", lambda: None)   # eigener Faden – kein Rennen um die Zählung
    lst._stopp = StopAttrappe()
    lst._messung_angefordert = AnfrageAttrappe()
    lst._messung_intervall = 300
    lst._429_aktiv = True

    lst._takt()

    assert aktualisierungen == [60, 120, 180, 240, 300, 300]
    assert messzeiten == [300]


# --- Automatik (v0.3.0) -------------------------------------------------------

THREAD = "016bccde-1234-7000-8000-000000000001"


class _Sofort:
    """Attrappe statt echtem Faden: führt das Ziel beim Start sofort aus."""

    def __init__(self, target=None, args=(), daemon=None):
        self._ziel = target
        self._args = args

    def start(self):
        self._ziel(*self._args)

    def is_alive(self):
        return False


_ECHTER_THREAD = leiste.threading.Thread


def test_messfehler_werden_mit_zeitstempel_protokolliert(lst, monkeypatch, capsys):
    def kaputt(**kw):
        raise RuntimeError("kaputt")

    monkeypatch.setattr(leiste.claude_messen, "messen", kaputt)
    lst._messung_ausfuehren()
    fehler = capsys.readouterr().err
    assert "Claude-Messung konnte nicht gelesen werden" in fehler
    assert re.search(r"\[\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\]", fehler)


@pytest.mark.parametrize("status, kategorie, erwartet", [
    (503, "http", "[http, HTTP 503]"), (None, "netz", "[netz]"), (None, "antwort", "[antwort]")])
def test_messfehler_protokolliert_fehlerart_und_http_code(lst, monkeypatch, capsys, status, kategorie, erwartet):
    def scheitert(**kw):
        raise leiste.claude_messen.MessFehler("Claude-Kontingent konnte nicht gelesen werden", status, kategorie)

    monkeypatch.setattr(leiste.claude_messen, "messen", scheitert)
    lst._messung_ausfuehren()
    assert f"Claude-Messung fehlgeschlagen: Claude-Kontingent konnte nicht gelesen werden {erwartet}"         in capsys.readouterr().err


def test_automatik_anfordern_ist_bei_aus_still(lst, monkeypatch):
    threads = []
    monkeypatch.setattr(leiste.threading, "Thread", lambda **kw: threads.append(kw))

    lst._automatik_anfordern()

    assert threads == []


def test_automatik_anfordern_startet_bei_an_einen_faden(lst, monkeypatch):
    anzeige.automatik_setzen(True)
    threads = []

    class ThreadAttrappe:
        def __init__(self, **kw):
            threads.append(kw)

        def start(self):
            self.gestartet = True

    monkeypatch.setattr(leiste.threading, "Thread", ThreadAttrappe)

    lst._automatik_anfordern()

    assert threads and threads[0]["daemon"] is True


def test_automatik_ausfuehren_legt_staende_ab(lst, monkeypatch):
    monkeypatch.setattr(leiste.automatik, "lauf",
                        lambda **kw: [leiste.automatik.Stand("engineering", "bereit (trocken)")])
    monkeypatch.setattr(leiste.automatik, "bestaetigungen_pruefen", lambda *a, **kw: [])

    lst._automatik_ausfuehren()

    assert _staende(lst) == ["engineering: bereit (trocken)"]


def test_wechselassistent_ruft_kaskade_nur_einmal_auf(lst, monkeypatch):
    from orbitdesk import agy_automatik, kaskade

    anzeige.automatik_setzen(True)
    anzeige.automatik_weg_setzen(anzeige.WEG_ASSISTENT)
    aufrufe = []
    stand = leiste.automatik.Stand("engineering", "Kaskadenstand")
    monkeypatch.setattr(leiste.claude_vorlauf, "vorbereiten", lambda: [])
    monkeypatch.setattr(kaskade, "lauf", lambda: aufrufe.append("kaskade") or [stand])
    monkeypatch.setattr(leiste.automatik, "lauf", lambda: aufrufe.append("alt") or [])
    monkeypatch.setattr(agy_automatik, "lauf", lambda: aufrufe.append("agy_alt") or [])
    monkeypatch.setattr(leiste.automatik, "bestaetigungen_pruefen",
                        lambda: aufrufe.append("ack") or [])

    lst._automatik_ausfuehren()

    assert aufrufe == ["kaskade", "ack"]
    assert _staende(lst) == ["engineering: Kaskadenstand"]


def test_takt_im_wechselassistent_ruft_kaskade_ohne_doppelte_altpfade(lst, monkeypatch):
    from orbitdesk import agy_automatik, assistent_vorgaenge as av, kaskade

    class AnfrageAttrappe:
        def wait(self, sekunden):
            return False

        def clear(self):
            pass

    class SofortThread:
        def __init__(self, target, **kwargs):
            self.target = target

        def start(self):
            self.target()

    anzeige.automatik_setzen(True)
    anzeige.automatik_weg_setzen(anzeige.WEG_ASSISTENT)
    aufrufe = []
    stand = leiste.automatik.Stand("typefree", "Wechselassistent: im Postfach", "im_postfach")

    def kaskade_einmal():
        aufrufe.append("kaskade")
        lst._stopp.set()   # beendet den Takt robust nach dem ersten Durchlauf
        return [stand]

    monkeypatch.setattr(leiste.threading, "Thread", SofortThread)
    monkeypatch.setattr(lst, "aktualisieren", lambda: None)
    monkeypatch.setattr(lst, "_messung_ausfuehren", lambda: None)
    monkeypatch.setattr(lst, "_codex_takt_pruefen", lambda: None)
    monkeypatch.setattr(lst, "_codex_vor_automatik", lambda: None)
    monkeypatch.setattr(lst, "_modellabgleich_pruefen", lambda: None)
    monkeypatch.setattr(leiste.claude_vorlauf, "vorbereiten", lambda: [])
    monkeypatch.setattr(kaskade, "lauf", kaskade_einmal)
    monkeypatch.setattr(leiste.automatik, "lauf", lambda: aufrufe.append("alt") or [])
    monkeypatch.setattr(agy_automatik, "lauf", lambda: aufrufe.append("agy_alt") or [])
    monkeypatch.setattr(leiste.automatik, "bestaetigungen_pruefen", lambda: aufrufe.append("ack") or [])
    lst._messung_angefordert = AnfrageAttrappe()
    lst._messung_fehler = None
    lst._429_aktiv = False
    lst._messung_intervall = -1

    lst._takt()

    assert aufrufe == ["kaskade", "ack"]
    assert _staende(lst) == ["typefree: Wechselassistent: im Postfach"]
    assert av.lesen_geprueft() == []
    assert vorgaenge.lesen() == []


def test_altweg_ruft_kaskade_nicht_auf(lst, monkeypatch):
    from orbitdesk import agy_automatik, kaskade

    anzeige.automatik_setzen(True)
    anzeige.automatik_weg_setzen(anzeige.WEG_ALT)
    aufrufe = []
    monkeypatch.setattr(leiste.claude_vorlauf, "vorbereiten", lambda: [])
    monkeypatch.setattr(kaskade, "lauf", lambda: aufrufe.append("kaskade") or [])
    monkeypatch.setattr(leiste.automatik, "lauf", lambda: aufrufe.append("alt") or [])
    monkeypatch.setattr(agy_automatik, "lauf", lambda: aufrufe.append("agy_alt") or [])
    monkeypatch.setattr(leiste.automatik, "bestaetigungen_pruefen", lambda: aufrufe.append("ack") or [])

    lst._automatik_ausfuehren()

    assert aufrufe == ["alt", "agy_alt", "ack"]


def test_wechselassistent_kaskade_fehler_meldet_statt_abzustuerzen(lst, monkeypatch):
    from orbitdesk import kaskade

    anzeige.automatik_setzen(True)
    anzeige.automatik_weg_setzen(anzeige.WEG_ASSISTENT)
    monkeypatch.setattr(leiste.claude_vorlauf, "vorbereiten", lambda: [])
    monkeypatch.setattr(kaskade, "lauf", lambda: (_ for _ in ()).throw(RuntimeError("synthetisch")))

    lst._automatik_ausfuehren()

    assert _staende(lst) == ["Automatikprüfung fehlgeschlagen"]
    assert lst._automatik_sperre.acquire(blocking=False)
    lst._automatik_sperre.release()


def test_tray_automatik_mit_kuenstlichem_codex_95_uebergibt_einmalig_an_claude(lst, tmp_path, monkeypatch):
    from orbitdesk import assistent_vorgaenge as av, besitz, chat_nachricht, chat_zuordnung, kaskade

    jetzt = datetime.now(timezone.utc)
    kopf_zeit = jetzt - timedelta(minutes=2)
    reset_ts = int((jetzt + timedelta(hours=3)).timestamp())
    head = "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678"
    claude_chat = "bbbbbbbb-2222-4222-8222-222222222222"
    repo = tmp_path / "repo"

    anzeige.automatik_setzen(True)
    anzeige.automatik_weg_setzen(anzeige.WEG_ASSISTENT)
    anzeige.schwelle_setzen(95)

    laufend = paare.laufend_bilden("typefree")
    modi.thema_anlegen("typefree", master=modi.KONTINGENT, repo=repo)
    datei = repo / laufend
    datei.parent.mkdir(parents=True, exist_ok=True)
    datei.write_text(f"Übergabebereit: ja · {kopf_zeit.isoformat()} · {head[:8]}\n# Stand\n", encoding="utf-8")
    besitz.schreiben(besitz.pfad(repo, laufend), f"codex {kopf_zeit.isoformat()} modus typefree")
    chat_zuordnung.bestaetigen("claude", claude_chat, "typefree")
    chat_nachricht.claude_watch_registrieren(json.dumps({
        "hook_event_name": "SessionStart", "session_id": claude_chat,
    }).encode("utf-8"))

    assert signale.claude_schreiben(
        {"five_hour": {"used_percentage": 10.0, "resets_at": reset_ts},
         "seven_day": {"used_percentage": 20.0, "resets_at": reset_ts}},
        jetzt=jetzt - timedelta(minutes=1),
    )
    assert signale.codex_schreiben(
        {"5h": {"used_percent": 95.0, "resets_at": reset_ts},
         "Woche": {"used_percent": 30.0, "resets_at": reset_ts}},
        jetzt=jetzt - timedelta(minutes=1),
    )

    monkeypatch.setattr(leiste.claude_vorlauf, "vorbereiten", lambda: [])
    monkeypatch.setattr(kaskade.time, "sleep", lambda _s: None)
    monkeypatch.setattr(kaskade.uebergabe, "haupt_wurzel", lambda _r=None: repo)
    monkeypatch.setattr(kaskade.automatik, "kopf_hash", lambda _r, _g=None: head)

    # Mit Schwelle 96 darf ein Codex-Signal bei 95 % noch keinen Vorgang auslösen.
    anzeige.schwelle_setzen(96)
    lst._automatik_ausfuehren()
    assert av.lesen_geprueft() == []

    # Mit Schwelle 95 löst exakt derselbe Stand genau einen Vorgang `codex -> claude` aus.
    anzeige.schwelle_setzen(95)
    lst._automatik_ausfuehren()
    # Ein zweiter Takt im selben Limitfenster darf keinen doppelten Vorgang anlegen.
    lst._automatik_ausfuehren()

    vorgaenge_assistent = av.lesen_geprueft()
    assert len(vorgaenge_assistent) == 1
    vorgang = vorgaenge_assistent[0]
    assert vorgang.thema == "typefree"
    assert vorgang.von == "codex"
    assert vorgang.ziel == "claude"
    assert vorgang.nach_chat == {"werkzeug": "claude", "kennung": claude_chat}
    assert vorgang.phase == "im_postfach"
    assert modi.profil("typefree").master == modi.KONTINGENT
    assert vorgaenge.lesen() == []


def test_automatik_ausfuehren_zeigt_fehler_statt_abzustuerzen(lst, monkeypatch):
    def kaputt(**kw):
        raise RuntimeError("unerwartet")

    monkeypatch.setattr(leiste.automatik, "lauf", kaputt)

    lst._automatik_ausfuehren()

    assert _staende(lst) == ["Automatikprüfung fehlgeschlagen"]


def test_takt_prueft_die_automatik_nach_erfolgreicher_messung(lst, monkeypatch):
    class StopAttrappe:
        def __init__(self):
            self.n = 0

        def is_set(self):
            self.n += 1
            return self.n > 2

    class AnfrageAttrappe:
        def wait(self, sekunden):
            return False

        def clear(self):
            pass

    angefragt = []
    anzeige.automatik_setzen(True)
    monkeypatch.setattr(lst, "aktualisieren", lambda: None)
    monkeypatch.setattr(lst, "_messung_ausfuehren", lambda: None)
    monkeypatch.setattr(lst, "_automatik_anfordern", lambda: angefragt.append(True))
    lst._stopp = StopAttrappe()
    lst._messung_angefordert = AnfrageAttrappe()
    lst._messung_fehler = None
    lst._429_aktiv = False
    lst._messung_intervall = -1   # Intervall gilt sofort als abgelaufen

    lst._takt()

    assert angefragt and all(angefragt)


def test_takt_hakt_uebergaben_ab_wenn_automatik_aus(lst, monkeypatch):
    """v0.3.2: ohne Automatik läuft nach der Messung nur die Bestätigungsprüfung."""
    class StopAttrappe:
        def __init__(self):
            self.n = 0

        def is_set(self):
            self.n += 1
            return self.n > 2

    class AnfrageAttrappe:
        def wait(self, sekunden):
            return False

        def clear(self):
            pass

    abgehakt = []
    anzeige.automatik_setzen(False)
    monkeypatch.setattr(lst, "aktualisieren", lambda: None)
    monkeypatch.setattr(lst, "_messung_ausfuehren", lambda: None)
    monkeypatch.setattr(lst, "_bestaetigung_anfordern", lambda: abgehakt.append(True))
    lst._stopp = StopAttrappe()
    lst._messung_angefordert = AnfrageAttrappe()
    lst._messung_fehler = None
    lst._429_aktiv = False
    lst._messung_intervall = -1

    lst._takt()

    assert abgehakt and all(abgehakt)


def test_takt_prueft_automatik_auch_nach_messfehler(lst, monkeypatch):
    class StopAttrappe:
        def __init__(self):
            self.n = 0

        def is_set(self):
            self.n += 1
            return self.n > 2

    class AnfrageAttrappe:
        def wait(self, sekunden):
            return False

        def clear(self):
            pass

    angefragt = []
    anzeige.automatik_setzen(True)
    monkeypatch.setattr(lst, "aktualisieren", lambda: None)
    monkeypatch.setattr(lst, "_messung_ausfuehren",
                        lambda: setattr(lst, "_messung_fehler", "synthetisch abgelaufener Polltoken"))
    monkeypatch.setattr(lst, "_automatik_anfordern", lambda: angefragt.append(True))
    lst._stopp = StopAttrappe()
    lst._messung_angefordert = AnfrageAttrappe()
    lst._messung_fehler = None
    lst._429_aktiv = False
    lst._messung_intervall = -1

    lst._takt()

    assert angefragt == [True]


def test_claude_login_doppelklick_startet_nur_einen_thread(lst, monkeypatch):
    threads = []

    class ThreadAttrappe:
        def __init__(self, **kwargs):
            self.kwargs = kwargs
            threads.append(self)

        def start(self):
            pass

    monkeypatch.setattr(leiste.threading, "Thread", ThreadAttrappe)
    action = lst._claude_anmelden_aktion

    action(lst.icon)
    action(lst.icon)

    assert len(threads) == 1
    assert lst.icon.meldungen[-1][1] == "Claude-Anmeldung läuft bereits"


def test_claude_login_threadstartfehler_gibt_riegel_frei(lst, monkeypatch):
    versuche = []

    class ThreadAttrappe:
        def __init__(self, **kwargs):
            pass

        def start(self):
            versuche.append(True)
            if len(versuche) == 1:
                raise RuntimeError("synthetischer Threadfehler")

    monkeypatch.setattr(leiste.threading, "Thread", ThreadAttrappe)
    action = lst._claude_anmelden_aktion

    action(lst.icon)
    action(lst.icon)

    assert versuche == [True, True]
    assert lst.icon.meldungen[-1][1] == "Claude-Anmeldung konnte nicht gestartet werden"


def test_claude_login_popenfehler_meldet_nicht_geoeffnet(lst, monkeypatch):
    def popen_fehler(*args, **kwargs):
        raise OSError("synthetischer privater Detailtext")

    class SofortThread:
        def __init__(self, target, **kwargs):
            self.target = target

        def start(self):
            self.target()

    monkeypatch.setattr(leiste.claude_anmeldung.modelle, "claude_programm", lambda: ["claude-synthetic"])
    monkeypatch.setattr(leiste.claude_anmeldung.os, "name", "nt")
    monkeypatch.setattr(leiste.claude_anmeldung.subprocess, "Popen", popen_fehler)
    monkeypatch.setattr(leiste.threading, "Thread", SofortThread)

    lst._claude_anmelden_aktion(lst.icon)

    meldungen = [text for _, text in lst.icon.meldungen]
    assert meldungen == ["Claude-Anmeldung fehlgeschlagen (OSError)"]
    assert "privater Detailtext" not in meldungen[0]
    assert lst._anmeldung_aktiv is False


def test_claude_login_nichtnull_exit_ist_abbruch_ohne_messanforderung(lst, monkeypatch):
    class Prozess:
        def wait(self, timeout):
            assert timeout == 600
            return 7

        def poll(self):
            return 7

    class SofortThread:
        def __init__(self, target, **kwargs):
            self.target = target

        def start(self):
            self.target()

    monkeypatch.setattr(leiste.claude_anmeldung, "login_starten", lambda: Prozess())
    monkeypatch.setattr(leiste.threading, "Thread", SofortThread)

    lst._claude_anmelden_aktion(lst.icon)

    meldungen = [text for _, text in lst.icon.meldungen]
    assert meldungen[-1] == "Claude-Anmeldung abgebrochen"
    assert lst._messung_angefordert.is_set() is False
    assert lst._anmeldung_prozess is None


def test_claude_login_nach_beendetem_prozess_erneut_startbar(lst, monkeypatch):
    codes = iter((7, 0))
    starts = []

    class Prozess:
        def __init__(self, code):
            self.code = code

        def wait(self, timeout):
            return self.code

        def poll(self):
            return self.code

    class SofortThread:
        def __init__(self, target, **kwargs):
            self.target = target

        def start(self):
            self.target()

    def login_starten():
        code = next(codes)
        starts.append(code)
        return Prozess(code)

    monkeypatch.setattr(leiste.claude_anmeldung, "login_starten", login_starten)
    monkeypatch.setattr(leiste.threading, "Thread", SofortThread)
    action = lst._claude_anmelden_aktion

    action(lst.icon)
    action(lst.icon)

    assert starts == [7, 0]
    assert lst._messung_angefordert.is_set()


def test_claude_login_meldet_offenes_konsolenfenster_vor_dem_warten(lst, monkeypatch):
    gemeldet = "Claude-Anmeldung geöffnet – bitte im Browser abschließen."

    class Prozess:
        def wait(self, timeout):
            assert lst.icon.meldungen[-1][1] == gemeldet
            return 0

        def poll(self):
            return 0

    monkeypatch.setattr(leiste.claude_anmeldung, "login_starten", lambda: Prozess())

    lst._claude_anmelden()

    assert lst.icon.meldungen[0][1] == gemeldet


def test_claude_login_erfolg_nach_429_fordert_messung_an_und_laesst_folgetakt_frei(lst, monkeypatch):
    class Prozess:
        pid = 987

        def wait(self, timeout):
            assert timeout == 600
            return 0

        def poll(self):
            return 0

    monkeypatch.setattr(leiste.claude_anmeldung, "login_starten", lambda: Prozess())
    lst._429_aktiv = True
    lst._messung_intervall = 300

    lst._claude_anmelden()

    assert lst._429_aktiv is False
    assert lst._messung_intervall == anzeige.claude_takt_min() * 60
    assert lst._messung_angefordert.is_set()
    assert lst.icon.meldungen[-1][1] == "Claude-Login beendet; neue Messung angefordert"


def test_claude_login_timeout_bei_taskkillfehler_belaesst_prozessriegel(lst, monkeypatch):
    class Prozess:
        pid = 987

        def wait(self, timeout):
            raise subprocess.TimeoutExpired("synthetisch", timeout)

        def poll(self):
            return None

    prozess = Prozess()
    starts = []
    threads = []

    class ThreadAttrappe:
        def __init__(self, **kwargs):
            threads.append(self)

        def start(self):
            starts.append(True)

    monkeypatch.setattr(leiste.claude_anmeldung, "login_starten", lambda: prozess)
    monkeypatch.setattr(leiste.claude_anmeldung, "prozessbaum_beenden",
                        lambda p: (_ for _ in ()).throw(OSError("synthetisch taskkill")))
    monkeypatch.setattr(leiste.threading, "Thread", ThreadAttrappe)

    lst._claude_anmelden()
    lst._claude_anmelden_aktion()

    assert lst._anmeldung_prozess is prozess
    assert starts == []
    assert lst.icon.meldungen[-1][1] == "Claude-Anmeldung läuft bereits"


# --- Rollenprofile und Modellkataloge (v0.4.0) --------------------------------

class _ThreadAttrappe:
    """Fängt Fadenwünsche ab, ohne sie auszuführen – der Klick bleibt beweisbar im Klickfaden."""

    def __init__(self, **kw):
        kw["gestartet"] = False
        self.kw = kw

    def start(self):
        self.kw["gestartet"] = True


def _katalog_schreiben(provider, *eintraege, fehler=None, veraltet=False):
    """Synthetischer Metadatencache – keine Prozesse, kein Netz."""
    pfad = modelle.datei()
    pfad.parent.mkdir(parents=True, exist_ok=True)
    try:
        roh = json.loads(pfad.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        roh = {"version": 1, "anbieter": {}}
    zeit = (datetime.now(timezone.utc) - timedelta(hours=25) if veraltet
            else datetime.now(timezone.utc)).isoformat()
    roh["anbieter"][provider] = {"zeit": zeit, "fehler": fehler,
                                 "modelle": [{"id": kennung, "name": name} for kennung, name in eintraege]}
    pfad.write_text(json.dumps(roh, ensure_ascii=False), encoding="utf-8")


def test_modelle_aktualisieren_ist_hintergrund_und_single_flight(lst, monkeypatch):
    aufrufe = []
    monkeypatch.setattr(leiste.modelle, "alle_aktualisieren", lambda: aufrufe.append(True) or {})
    threads = []
    monkeypatch.setattr(leiste.threading, "Thread", lambda **kw: threads.append(kw) or _ThreadAttrappe(**kw))

    lst._modelle_aktualisieren_aktion()

    assert threads and aufrufe == []                          # nichts im Menüfaden abgefragt

    monkeypatch.setattr(leiste.threading, "Thread", _Sofort)
    assert lst._modelle_sperre.acquire(blocking=False)
    try:
        lst._modelle_aktualisieren()                          # belegt → übersprungen
    finally:
        lst._modelle_sperre.release()
    assert aufrufe == []
    lst._modelle_aktualisieren()                              # frei → genau ein Abgleich
    assert aufrufe == [True]


def test_start_fordert_frischen_katalogabgleich_nur_bei_veraltetem_stand(lst, monkeypatch):
    threads = []
    monkeypatch.setattr(leiste.threading, "Thread", lambda **kw: threads.append(kw) or _ThreadAttrappe(**kw))
    _katalog_schreiben("claude", ("opus", "Opus"))
    _katalog_schreiben("codex", ("gpt-6-luna", "GPT-6 Luna"))

    lst._start(lst.icon)
    assert len(threads) == 4                                  # frisch: Messtakt, Wechselassistent, Aufträge aus dem Fenster, Tablet

    threads.clear()
    lst._kataloge = None
    _katalog_schreiben("codex", ("gpt-6-luna", "GPT-6 Luna"), veraltet=True)
    lst._start(lst.icon)
    assert len(threads) == 5 and all(kw["daemon"] is True for kw in threads)   # drei Takte + Katalogabgleich


def test_modellabgleich_wird_gedrosselt_nicht_doppelt_angefordert(lst, monkeypatch):
    threads = []
    monkeypatch.setattr(leiste.threading, "Thread", lambda **kw: threads.append(kw) or _ThreadAttrappe(**kw))
    _katalog_schreiben("claude", ("opus", "Opus"), veraltet=True)
    lst.aktualisieren()

    lst._modellabgleich_pruefen()
    lst._modellabgleich_pruefen()
    lst._modelle_anfordern()                                  # Drossel greift auch hier

    assert len(threads) == 1


def test_takt_fordert_bei_veraltetem_katalog_einen_hintergrundabgleich(lst, monkeypatch):
    class StopAttrappe:
        def __init__(self):
            self.n = 0

        def is_set(self):
            self.n += 1
            return self.n > 2

    class AnfrageAttrappe:
        def wait(self, sekunden):
            return False

        def clear(self):
            pass

    _katalog_schreiben("claude", ("opus", "Opus"), veraltet=True)
    _katalog_schreiben("codex", ("gpt-6-luna", "GPT-6 Luna"))
    lst.aktualisieren()
    threads = []
    monkeypatch.setattr(leiste.threading, "Thread", lambda **kw: threads.append(kw) or _ThreadAttrappe(**kw))
    monkeypatch.setattr(lst, "aktualisieren", lambda: None)
    monkeypatch.setattr(lst, "_messung_ausfuehren", lambda: None)
    lst._stopp = StopAttrappe()
    lst._messung_angefordert = AnfrageAttrappe()
    lst._messung_fehler = None
    lst._429_aktiv = False
    lst._messung_intervall = 10 ** 9

    lst._takt()

    assert len(threads) == 1 and threads[0]["daemon"] is True


# --- Wechselassistent in der Leiste (v0.5.0, P7a) ------------------------------------------

from orbitdesk import assistent_vorgaenge as av  # noqa: E402


def _wechsel_vorgang(ident="w-1", phase="abgabe_angefragt", thema="engineering", ziel="hermes", von="claude",
                     zeit=None, **felder):
    return av.Vorgang(ident, thema, ziel, von, phase, (zeit or datetime.now(timezone.utc)).isoformat(),
                      {"master": "kontingent", "worker": "workflow", "modell": None}, "", **felder)


def _vorgaenge_ablegen(*liste):
    av.aendern(lambda alt: [*alt, *liste])


# --- Fenster öffnen --------------------------------------------------------------------------

# --- Übersicht öffnen (Linksklick) -----------------------------------------------------------

def test_linksklick_oeffnet_orbitdesk_web_im_eigenen_faden(lst, monkeypatch):
    aufrufe = []
    monkeypatch.setattr("orbitdesk.leitwarte_start.oeffnen", lambda: aufrufe.append(1) or
                        type("E", (), {"ok": True, "text": ""})())
    monkeypatch.setattr(leiste.threading, "Thread", _Sofort)
    lst._web_aktion(lst.icon)
    assert aufrufe == [1] and lst.icon.meldungen == []


# --- Takt des Wechselassistenten --------------------------------------------------------------

def test_assistent_takt_laeuft_alle_zehn_sekunden_bis_zum_stopp(lst, monkeypatch):
    assert leiste.ASSISTENT_TAKT_SEKUNDEN == 10

    class StoppAttrappe:
        def __init__(self):
            self.warten = []
            self.gesetzt = False

        def is_set(self):
            return self.gesetzt

        def wait(self, sekunden):
            self.warten.append(sekunden)
            self.gesetzt = len(self.warten) >= 3
            return self.gesetzt

    schritte = []
    monkeypatch.setattr(lst, "_assistent_schritt", lambda: schritte.append(True))
    lst._stopp = StoppAttrappe()

    lst._assistent_takt()

    assert lst._stopp.warten == [10, 10, 10] and len(schritte) == 2          # nach dem Stopp kein weiterer Schritt


def test_beenden_stoppt_auch_den_assistententakt(lst):
    lst._beenden()
    lst._assistent_takt()                                                       # kehrt sofort zurück
    assert lst._stopp.is_set()


def test_schritt_setzt_jeden_offenen_vorgang_fort_und_keinen_endgueltigen(lst, monkeypatch):
    _vorgaenge_ablegen(_wechsel_vorgang("w-1", "abgabe_angefragt"), _wechsel_vorgang("w-2", "im_postfach"),
                       _wechsel_vorgang("w-3", "bestaetigt"), _wechsel_vorgang("w-4", "verworfen"))
    gerufen = []
    monkeypatch.setattr(leiste.assistent, "fortsetzen", lambda ident, **kw: gerufen.append(ident))

    lst._assistent_schritt()

    assert sorted(gerufen) == ["w-1", "w-2"]


def test_fehler_im_takt_laesst_die_leiste_leben_und_protokolliert_nur_die_klasse(lst, monkeypatch, capsys):
    _vorgaenge_ablegen(_wechsel_vorgang("GEHEIM-ID-1", "abgabe_angefragt"), _wechsel_vorgang("w-2", "im_postfach"))
    gerufen = []

    def kaputt(ident, **kw):
        gerufen.append(ident)
        raise av.AssistentFehler("C:/Users/<user>/geheimer Pfad")

    monkeypatch.setattr(leiste.assistent, "fortsetzen", kaputt)

    lst._assistent_schritt()                                                    # wirft nicht

    assert sorted(gerufen) == ["GEHEIM-ID-1", "w-2"]                            # der zweite Vorgang kommt trotzdem dran
    log = capsys.readouterr().err
    assert log.count("Wechselvorgang nicht fortgesetzt (AssistentFehler)") == 2
    assert "geheimer Pfad" not in log and "GEHEIM-ID-1" not in log
    lst._assistent_schritt()                                                    # und der Riegel ist wieder frei
    assert len(gerufen) == 4


def test_unlesbare_vorgangsdatei_im_takt_wirft_nicht(lst, monkeypatch, capsys):
    monkeypatch.setattr(av, "lesen_geprueft", lambda *a, **k: (_ for _ in ()).throw(OSError("C:/geheim")))
    lst._assistent_schritt()
    log = capsys.readouterr().err
    assert "Wechselvorgänge nicht lesbar (OSError)" in log and "geheim" not in log


def test_parallele_schritte_werden_uebersprungen(lst, monkeypatch):
    _vorgaenge_ablegen(_wechsel_vorgang("w-1", "abgabe_angefragt"))
    gerufen = []
    monkeypatch.setattr(leiste.assistent, "fortsetzen", lambda ident, **kw: gerufen.append(ident))
    assert lst._assistent_sperre.acquire(blocking=False)
    try:
        lst._assistent_schritt()
    finally:
        lst._assistent_sperre.release()
    assert gerufen == []


def test_menue_wird_nach_phasenwechsel_aktualisiert_sonst_nicht(lst, monkeypatch):
    _vorgaenge_ablegen(_wechsel_vorgang("w-1", "abgabe_angefragt"))
    lst.aktualisieren()
    monkeypatch.setattr(leiste.assistent, "fortsetzen", lambda ident, **kw: None)
    vorher = lst.icon.menue_neu

    lst._assistent_schritt()
    assert lst.icon.menue_neu == vorher                                          # nichts geändert

    monkeypatch.setattr(leiste.assistent, "fortsetzen",
                        lambda ident, **kw: av.phase_wechseln(ident, ("abgabe_angefragt",), "abgegeben"))
    lst._assistent_schritt()
    assert lst.icon.menue_neu == vorher + 1


# --- Windows-Hinweise ---------------------------------------------------------------------------

def _meldungen(lst):
    return [text for _, text in lst.icon.meldungen]


def test_hinweis_abgabe_offen_genau_einmal(lst, monkeypatch):
    monkeypatch.setattr(leiste.assistent, "fortsetzen", lambda ident, **kw: None)
    seit = datetime.now(timezone.utc) - timedelta(minutes=3)
    _vorgaenge_ablegen(_wechsel_vorgang("w-1", "abgabe_angefragt", zeit=seit, abgabe_seit=seit.isoformat()))

    lst._assistent_schritt()
    lst._assistent_schritt()

    texte = _meldungen(lst)
    assert len(texte) == 1
    assert texte[0].startswith("engineering: alter Chat hat noch nicht abgegeben – bitte kurz anstoßen (Frist bis ")


def test_kein_hinweis_vor_zwei_minuten(lst, monkeypatch):
    monkeypatch.setattr(leiste.assistent, "fortsetzen", lambda ident, **kw: None)
    seit = datetime.now(timezone.utc) - timedelta(seconds=90)
    _vorgaenge_ablegen(_wechsel_vorgang("w-1", "abgabe_angefragt", zeit=seit, abgabe_seit=seit.isoformat()))
    lst._assistent_schritt()
    assert _meldungen(lst) == []


def test_hinweise_im_verlauf_je_ereignis_einmal(lst, monkeypatch):
    monkeypatch.setattr(leiste.assistent, "fortsetzen", lambda ident, **kw: None)
    _vorgaenge_ablegen(_wechsel_vorgang("w-1", "abgegeben", ziel="codex"))

    lst._assistent_schritt()
    assert _meldungen(lst) == []                                                  # Abgabe erledigt, Rolle noch nicht gesetzt

    av.aktualisieren("w-1", phase="rolle_gesetzt")
    lst._assistent_schritt()
    lst._assistent_schritt()
    assert _meldungen(lst) == ["engineering: Rolle jetzt bei Codex"]

    av.aktualisieren("w-1", phase="gesendet")                                     # weiter in „rolle“: kein zweiter Hinweis
    lst._assistent_schritt()
    assert len(_meldungen(lst)) == 1

    av.aktualisieren("w-1", phase="bestaetigt")
    lst._assistent_schritt()
    lst._assistent_schritt()
    assert _meldungen(lst)[1:] == ["engineering: Codex hat übernommen ✓"]


def test_uebernommen_ohne_zwischenmeldung_sagt_nicht_nachtraeglich_rolle_gesetzt(lst, monkeypatch):
    monkeypatch.setattr(leiste.assistent, "fortsetzen", lambda ident, **kw: None)
    _vorgaenge_ablegen(_wechsel_vorgang("w-1", "bestaetigt", ziel="claude"))
    lst._assistent_schritt()
    av.aktualisieren("w-1", phase="rolle_gesetzt")                                # absurde Rückwärtsphase: nichts doppelt
    lst._assistent_schritt()
    assert _meldungen(lst) == ["engineering: Claude Code hat übernommen ✓"]


@pytest.mark.parametrize("phase", ["fehler", "unklar", "verworfen"])
def test_hinweis_blick_ins_fenster_bei_problemen_genau_einmal(lst, monkeypatch, phase):
    monkeypatch.setattr(leiste.assistent, "fortsetzen", lambda ident, **kw: None)
    _vorgaenge_ablegen(_wechsel_vorgang("w-1", phase, fehler="Grund"))
    lst._assistent_schritt()
    lst._assistent_schritt()
    assert _meldungen(lst) == ["engineering: Wechsel braucht Blick ins Fenster"]


def test_kein_hinweis_bei_abbruch_von_hand_und_nicht_bei_alten_vorgaengen(lst, monkeypatch):
    monkeypatch.setattr(leiste.assistent, "fortsetzen", lambda ident, **kw: None)
    alt = datetime.now(timezone.utc) - timedelta(hours=3)
    _vorgaenge_ablegen(_wechsel_vorgang("w-1", "verworfen", fehler=av.ABBRUCH_GRUND),
                       _wechsel_vorgang("w-2", "bestaetigt", zeit=alt))
    lst._assistent_schritt()
    assert _meldungen(lst) == []


def test_hinweise_je_vorgang_getrennt(lst, monkeypatch):
    monkeypatch.setattr(leiste.assistent, "fortsetzen", lambda ident, **kw: None)
    _vorgaenge_ablegen(_wechsel_vorgang("w-1", "bestaetigt", thema="engineering"),
                       _wechsel_vorgang("w-2", "bestaetigt", thema="anderes-thema", ziel="claude"))
    lst._assistent_schritt()
    assert sorted(_meldungen(lst)) == ["anderes-thema: Claude Code hat übernommen ✓",
                                       "engineering: Hermes hat übernommen ✓"]


def test_fehlgeschlagener_hinweis_wird_nicht_endlos_wiederholt_und_wirft_nicht(lst, monkeypatch):
    monkeypatch.setattr(leiste.assistent, "fortsetzen", lambda ident, **kw: None)
    versuche = []
    monkeypatch.setattr(lst.icon, "notify", lambda *a: versuche.append(a) or (_ for _ in ()).throw(RuntimeError("x")))
    _vorgaenge_ablegen(_wechsel_vorgang("w-1", "bestaetigt"))
    lst._assistent_schritt()
    lst._assistent_schritt()
    assert len(versuche) == 1


def test_hinweise_nutzen_die_uebergebene_zeit(lst, monkeypatch):
    monkeypatch.setattr(leiste.assistent, "fortsetzen", lambda ident, **kw: None)
    jetzt = datetime.now(timezone.utc)
    _vorgaenge_ablegen(_wechsel_vorgang("w-1", "abgabe_angefragt", zeit=jetzt, abgabe_seit=jetzt.isoformat()))
    lst._assistent_schritt(jetzt + timedelta(minutes=1))
    assert _meldungen(lst) == []
    lst._assistent_schritt(jetzt + timedelta(minutes=2, seconds=1))
    assert len(_meldungen(lst)) == 1


# --- Start: Wiederaufnahme und Fäden ----------------------------------------------------------------

def test_start_ruft_die_wiederaufnahme_einmal_und_loggt_nur_zaehler(lst, monkeypatch, capsys):
    aufrufe = []
    ergebnis = [av.Wiederaufnahme("GEHEIM-ID-1", "engineering", "nachholbar", "C:/Users/<user>/geheim"),
                av.Wiederaufnahme("GEHEIM-ID-2", "engineering", "nachholbar", "x"),
                av.Wiederaufnahme("GEHEIM-ID-3", "engineering", "unklar", "y")]
    monkeypatch.setattr(av, "wiederaufnehmen", lambda *a, **k: aufrufe.append(True) or ergebnis)
    monkeypatch.setattr(leiste.threading, "Thread", lambda **kw: _ThreadAttrappe(**kw))

    lst._start(lst.icon)

    assert aufrufe == [True]
    log = capsys.readouterr().err
    assert "Wiederaufnahme der Wechselvorgänge: nachholbar 2, unklar 1" in log
    assert "GEHEIM" not in log and "geheim" not in log


def test_wiederaufnahmefehler_beim_start_haelt_die_leiste_nicht_auf(lst, monkeypatch, capsys):
    monkeypatch.setattr(av, "wiederaufnehmen", lambda *a, **k: (_ for _ in ()).throw(OSError("C:/geheim")))
    threads = []
    monkeypatch.setattr(leiste.threading, "Thread", lambda **kw: threads.append(kw) or _ThreadAttrappe(**kw))

    lst._start(lst.icon)

    assert len(threads) >= 2                                                       # beide Takte laufen trotzdem an
    log = capsys.readouterr().err
    assert "Wiederaufnahme der Wechselvorgänge fehlgeschlagen (OSError)" in log and "geheim" not in log


def test_start_startet_messtakt_und_assistententakt_je_einmal(lst, monkeypatch):
    threads = []
    monkeypatch.setattr(leiste.threading, "Thread", lambda **kw: threads.append(kw) or _ThreadAttrappe(**kw))

    lst._start(lst.icon)

    ziele = [kw["target"] for kw in threads]
    assert lst._takt in ziele and lst._assistent_takt in ziele
    assert all(kw["daemon"] is True for kw in threads)


# --- Automatik-Weg (P8, K7) -----------------------------------------------------------------

# --- Aktive Codex-Messung (v0.5.1, P9) -----------------------------------------------------------

class _StopNachN:
    """Lässt `iterationen` Durchläufe von `_takt` zu (je Durchlauf wird `is_set` zweimal gefragt)."""

    def __init__(self, iterationen):
        self.n = 0
        self.grenze = 2 * iterationen

    def is_set(self):
        self.n += 1
        return self.n > self.grenze


class _KeineAnforderung:
    def wait(self, sekunden):
        return False

    def clear(self):
        pass


def _kontingent_ergebnis(fehler=None):
    return signale.Kontingent("Codex", fehler=fehler)


def test_codex_konstanten_laut_plan():
    assert leiste.CODEX_TAKT_SEKUNDEN == 60 and leiste.CODEX_VOR_ALTER_SEKUNDEN == 120


def test_codex_messen_ausfuehren_protokolliert_nur_die_feste_fehlerklasse(lst, monkeypatch, capsys):
    monkeypatch.setattr(leiste.codex_messen, "messen",
                        lambda: _kontingent_ergebnis("Codex-Messung fehlgeschlagen (Zeitüberschreitung)"))

    lst._codex_messen_ausfuehren()

    assert "Codex-Messung fehlgeschlagen (Zeitüberschreitung)" in capsys.readouterr().err
    assert lst._codex_letzte is not None
    assert lst._codex_sperre.acquire(blocking=False)      # Sperre wieder frei
    lst._codex_sperre.release()


def test_codex_messen_ausfuehren_stuerzt_bei_ausnahme_nicht_ab_und_zeigt_nur_die_klasse(lst, monkeypatch, capsys):
    def kaputt():
        raise RuntimeError("geheimer-text")

    monkeypatch.setattr(leiste.codex_messen, "messen", kaputt)

    lst._codex_messen_ausfuehren()

    fehler = capsys.readouterr().err
    assert "Codex-Messung fehlgeschlagen (RuntimeError)" in fehler and "geheimer-text" not in fehler
    assert lst._codex_sperre.acquire(blocking=False)
    lst._codex_sperre.release()


def test_codex_messung_laeuft_nie_parallel(lst, monkeypatch):
    aufrufe = []
    monkeypatch.setattr(leiste.codex_messen, "messen", lambda: aufrufe.append(True) or _kontingent_ergebnis())
    assert lst._codex_sperre.acquire(blocking=False)
    try:
        lst._codex_messen_ausfuehren()
    finally:
        lst._codex_sperre.release()

    assert aufrufe == []


def test_takt_misst_codex_hoechstens_jede_minute(lst, monkeypatch):
    zeit = [0.0]
    messungen = []

    class Anfrage:
        def wait(self, sekunden):
            zeit[0] += 30
            return False

        def clear(self):
            pass

    daemon, gemini = [], []
    monkeypatch.setattr(leiste.time, "monotonic", lambda: zeit[0])
    monkeypatch.setattr(lst, "aktualisieren", lambda: None)
    monkeypatch.setattr(lst, "_codex_daemon_pruefen", lambda: daemon.append(zeit[0]))
    monkeypatch.setattr(leiste.signale, "gemini_messen", lambda **_: gemini.append(zeit[0]))
    monkeypatch.setattr(lst, "_messung_ausfuehren", lambda: None)
    monkeypatch.setattr(lst, "_bestaetigung_anfordern", lambda: None)
    monkeypatch.setattr(leiste.codex_messen, "messen", lambda: messungen.append(zeit[0]) or _kontingent_ergebnis())
    lst._stopp = _StopNachN(11)
    lst._messung_angefordert = Anfrage()
    lst._messung_intervall = 10 ** 9

    lst._takt()

    # Codex jede Minute, der Daemon weiter nur alle fünf Minuten; Antigravity wartet nicht auf eine Claude-Pause (#373).
    assert messungen == [30.0, 90.0, 150.0, 210.0, 270.0, 330.0]
    assert daemon == [30.0, 330.0]
    assert len(gemini) == 11


def test_takt_messfehler_beendet_den_takt_nicht(lst, monkeypatch):
    aktualisierungen = []
    monkeypatch.setattr(lst, "aktualisieren", lambda: aktualisierungen.append(True))
    monkeypatch.setattr(lst, "_messung_ausfuehren", lambda: None)
    monkeypatch.setattr(lst, "_bestaetigung_anfordern", lambda: None)
    monkeypatch.setattr(leiste.codex_messen, "messen",
                        lambda: (_ for _ in ()).throw(RuntimeError("boom")))
    lst._stopp = _StopNachN(2)
    lst._messung_angefordert = _KeineAnforderung()
    lst._messung_intervall = 10 ** 9

    lst._takt()

    assert len(aktualisierungen) == 2     # beide Takte liefen weiter


def _claude_im_limit_schreiben(prozent_fuenf=95.0):
    jetzt = datetime.now(timezone.utc)
    assert signale.claude_schreiben({
        "five_hour": {"used_percentage": prozent_fuenf, "resets_at": (jetzt + timedelta(hours=2)).timestamp()},
        "seven_day": {"used_percentage": 10.0, "resets_at": (jetzt + timedelta(days=3)).timestamp()},
    }, jetzt=jetzt)


def _codex_stand_schreiben(alter_sekunden):
    jetzt = datetime.now(timezone.utc)
    assert signale.codex_schreiben({
        "5h": {"used_percent": 5.0, "resets_at": (jetzt + timedelta(hours=2)).timestamp()},
        "Woche": {"used_percent": 5.0, "resets_at": (jetzt + timedelta(days=3)).timestamp()},
    }, jetzt=jetzt - timedelta(seconds=alter_sekunden))


def test_vor_automatik_misst_bei_claude_ueber_schwelle_und_altem_codex_stand(lst, monkeypatch):
    anzeige.schwelle_setzen(80)
    _claude_im_limit_schreiben(95.0)
    _codex_stand_schreiben(500)
    messungen = []
    monkeypatch.setattr(leiste.codex_messen, "messen", lambda: messungen.append(True) or _kontingent_ergebnis())

    lst._codex_vor_automatik()

    assert messungen == [True]


def test_vor_automatik_ohne_codex_datei_misst_ebenfalls(lst, monkeypatch):
    anzeige.schwelle_setzen(80)
    _claude_im_limit_schreiben(95.0)
    messungen = []
    monkeypatch.setattr(leiste.codex_messen, "messen", lambda: messungen.append(True) or _kontingent_ergebnis())

    lst._codex_vor_automatik()

    assert messungen == [True]


def test_vor_automatik_misst_nicht_bei_frischem_codex_stand(lst, monkeypatch):
    anzeige.schwelle_setzen(80)
    _claude_im_limit_schreiben(95.0)
    _codex_stand_schreiben(60)
    messungen = []
    monkeypatch.setattr(leiste.codex_messen, "messen", lambda: messungen.append(True) or _kontingent_ergebnis())

    lst._codex_vor_automatik()

    assert messungen == []


def test_vor_automatik_misst_nicht_wenn_claude_unter_der_schwelle_ist(lst, monkeypatch):
    anzeige.schwelle_setzen(80)
    _claude_im_limit_schreiben(40.0)
    _codex_stand_schreiben(500)
    messungen = []
    monkeypatch.setattr(leiste.codex_messen, "messen", lambda: messungen.append(True) or _kontingent_ergebnis())

    lst._codex_vor_automatik()

    assert messungen == []


def test_vor_automatik_misst_nicht_ohne_claude_messung(lst, monkeypatch):
    messungen = []
    monkeypatch.setattr(leiste.codex_messen, "messen", lambda: messungen.append(True) or _kontingent_ergebnis())

    lst._codex_vor_automatik()

    assert messungen == []


def test_vor_automatik_lesefehler_wirft_nicht(lst, monkeypatch, capsys):
    def kaputt(**kw):
        raise OSError("geheimer-pfad")

    monkeypatch.setattr(leiste.signale, "claude_lesen", kaputt)
    messungen = []
    monkeypatch.setattr(leiste.codex_messen, "messen", lambda: messungen.append(True) or _kontingent_ergebnis())

    lst._codex_vor_automatik()

    assert messungen == [] and "geheimer-pfad" not in capsys.readouterr().err


def test_takt_misst_codex_vor_der_automatikpruefung(lst, monkeypatch):
    reihenfolge = []
    anzeige.automatik_setzen(True)
    monkeypatch.setattr(lst, "aktualisieren", lambda: None)
    monkeypatch.setattr(lst, "_messung_ausfuehren", lambda: None)
    monkeypatch.setattr(lst, "_codex_takt_pruefen", lambda: None)
    monkeypatch.setattr(lst, "_codex_vor_automatik", lambda: reihenfolge.append("codex"))
    monkeypatch.setattr(lst, "_automatik_anfordern", lambda: reihenfolge.append("automatik"))
    lst._stopp = _StopNachN(2)
    lst._messung_angefordert = _KeineAnforderung()
    lst._messung_fehler = None
    lst._429_aktiv = False
    lst._messung_intervall = -1

    lst._takt()

    assert reihenfolge[:2] == ["codex", "automatik"]


# --- Hauptschalter Automatik im Menü (asymmetrisch sicher: aus sofort, ein nur über die Übersicht) ----------------

def test_master_folgt_takt_drosselt_auf_60_sekunden(monkeypatch):
    """#265: Der Takt ruft `master_folgt.anwenden` höchstens einmal je 60 s auf und nur bei aktiver Einstellung."""
    instanz = leiste.Leiste.__new__(leiste.Leiste)
    instanz._master_folgt_zuletzt = 0.0
    aufrufe: list[int] = []
    monkeypatch.setattr(leiste.anzeige, "master_folgt_lesen", lambda: True)
    monkeypatch.setattr(leiste.master_folgt, "anwenden", lambda: aufrufe.append(1))
    uhr = iter([100.0, 130.0, 161.0])
    monkeypatch.setattr(leiste.time, "monotonic", lambda: next(uhr))
    instanz._master_folgt_takt()   # 100 s -> laeuft
    instanz._master_folgt_takt()   # 130 s -> gedrosselt
    instanz._master_folgt_takt()   # 161 s -> laeuft
    assert len(aufrufe) == 2
    monkeypatch.setattr(leiste.anzeige, "master_folgt_lesen", lambda: False)
    instanz._master_folgt_takt()
    assert len(aufrufe) == 2
