"""Tests für den Weg „assistent" der Limit-Automatik (P8, K7): Entscheidung und Wege sind getrennt.

Alle Tests laufen mit Attrappen (`uebergeber`, `sender`, Codex-Transport) und `tmp_path`.
"""
import json
import threading
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from orbitdesk import (ack, anzeige, assistent, assistent_vorgaenge as av, automatik, besitz, codex_senden, modi,
                             paare, protokoll, signale, vorgaenge, zustand)

THREAD = "016bccde-1234-7000-8000-000000000001"
JETZT = datetime(2026, 10, 15, 12, 0, tzinfo=timezone.utc)
ENDE = JETZT + timedelta(hours=3)
FULL_HEAD = "abcdef1234567890abcdef1234567890abcdef12"
KURZ = "abcdef1"
SCHWELLE = 90
KENNUNG = f"engineering@{int(ENDE.timestamp())}"


@pytest.fixture
def umgebung(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    monkeypatch.setenv("ORBITDESK_DATEN", str(tmp_path / "daten"))
    monkeypatch.setenv("ORBITDESK_CODEX_SESSIONS", str(tmp_path / "codex"))
    monkeypatch.setenv("ORBITDESK_REPO", str(repo))
    monkeypatch.setenv("ORBITDESK_CODEX", "C:/werkzeuge/codex.exe")
    paare.setzen("engineering", THREAD, paare.laufend_bilden("engineering"), aktiv=True)
    return repo


def _git(repo, args):
    if args[:2] == ["rev-parse", "--short"]:
        return KURZ + "\n"
    if args[:2] == ["rev-parse", "HEAD"]:
        return FULL_HEAD + "\n"
    if args[:2] == ["rev-list", "--count"]:
        return "42\n"
    if args[0] == "status":
        return ""
    raise AssertionError(args)


def _paar(thema="engineering", aktiv=True):
    return paare.Paar(thema, THREAD, f".hermes/uebergabe/laufend/{thema}.md", aktiv)


def _messung(claude_f=95):
    claude = signale.Kontingent("Claude", (signale.Fenster("5h", claude_f, ENDE),
                                           signale.Fenster("Woche", 50, ENDE)), stand=JETZT)
    codex = signale.Kontingent("Codex", (signale.Fenster("5h", 5, ENDE), signale.Fenster("Woche", 5, ENDE)),
                               stand=JETZT)
    return automatik.Messung(claude, codex)


def _laufend(repo, bereit="ja"):
    datei = repo / ".hermes" / "uebergabe" / "laufend" / "engineering.md"
    datei.parent.mkdir(parents=True, exist_ok=True)
    datei.write_text(f"Übergabebereit: {bereit} · {(JETZT - timedelta(minutes=5)).isoformat()} · {KURZ}\n# Inhalt\n",
                     encoding="utf-8")
    return datei


def _master(repo):
    return besitz.lesen(besitz.pfad(repo, ".hermes/uebergabe/laufend/engineering.md"))


def _vorgang(vorgang_id="wechsel-1", phase="gesendet"):
    return av.Vorgang(vorgang_id, "engineering", "codex", "claude", phase, JETZT.isoformat(),
                      {"master": "kontingent", "worker": "workflow", "modell": None}, "claude x")


class _Uebergeber:
    """Attrappe für `assistent.fortsetzen` (Vertrag seit Ausführungsauftrag A): bekommt die ID des **bereits
    gespeicherten** Automatikvorgangs; sammelt Aufrufe und prüft Zustand zur Aufrufzeit."""

    def __init__(self, repo, ergebnis=None, fehler=None):
        self.repo = repo
        self.aufrufe = []
        self.ergebnis = ergebnis
        self.fehler = fehler

    def __call__(self, vorgang_id, **kw):
        vorgang = av.finden(vorgang_id)
        with zustand.thema_sperre(vorgang.thema) as frei:
            sperre_frei = frei
        self.aufrufe.append({"id": vorgang_id, "vorgang": vorgang, "thema": vorgang.thema, "ziel": vorgang.ziel,
                             "kw": kw, "sperre_frei": sperre_frei,
                             "automatik_ids": {v.automatik_id for v in av.lesen()}, "marke": _master(self.repo)})
        if self.fehler is not None:
            raise self.fehler
        return self.ergebnis or replace(vorgang, phase="gesendet")


def _stumm(vorgang_id, **kw):
    """Fortsetzer, der nichts tut: der Vorgang bleibt wie angelegt (Absturz vor dem Transport)."""
    return av.finden(vorgang_id)


def _sender_verboten(*a, **k):
    raise AssertionError("der alte Weg darf nicht senden")


def _lauf(umgebung, *, weg, uebergeber=None, sender=None, warte=None, head=FULL_HEAD, messung=None,
          paare_liste=None):
    return automatik.lauf(jetzt=JETZT, repo=umgebung, sender=sender, warte=warte or (lambda s: None), head=head,
                          git=_git, paare_liste=paare_liste or [_paar()], messung=messung or _messung(),
                          schwelle=SCHWELLE, an=True, vorgangsliste=[], lauf_id="lauf-1", weg=weg,
                          uebergeber=uebergeber)


# --- Entscheidung: ausgelöste Kennungen zählen wie bekannte Vorgänge --------------------

def test_faellige_ueberspringt_ausgeloeste_kennungen():
    auftraege = automatik.faellige([_paar()], _messung(), SCHWELLE, True, [], JETZT)
    assert [a.id for a in auftraege] == [KENNUNG]
    assert automatik.faellige([_paar()], _messung(), SCHWELLE, True, [], JETZT, ausgeloest={KENNUNG}) == []
    # ein neues Limitfenster ist ein neues Paar aus Thema und Reset
    neu = automatik.faellige([_paar()], _messung(), SCHWELLE, True, [], JETZT,
                             ausgeloest={f"engineering@{int(ENDE.timestamp()) - 1}"})
    assert len(neu) == 1


def test_ausgeloest_datei_ist_robust_gegen_kaputtes(umgebung):
    assert automatik.ausgeloest_lesen() == frozenset()
    for inhalt in ("kein json", "[]", '{"kennungen": []}', '{"kennungen": {"a": 1, "b": "x"}}'):
        automatik.ausgeloest_datei().write_text(inhalt, encoding="utf-8")
        assert automatik.ausgeloest_lesen() <= {"b"}


def test_ausgeloest_vermerken_ist_dauerhaft_und_ergaenzt(umgebung):
    automatik.ausgeloest_vermerken("a@1", JETZT)
    automatik.ausgeloest_vermerken("b@2", JETZT)
    automatik.ausgeloest_vermerken("a@1", JETZT)
    assert automatik.ausgeloest_lesen() == {"a@1", "b@2"}


# --- (a) der alte Weg bleibt der alte Weg -------------------------------------------------

def test_alt_ruft_weiter_den_sender_und_nie_den_assistenten(umgebung):
    _laufend(umgebung)
    uebergeber = _Uebergeber(umgebung)
    gesendet = []

    def sender(a, repo, master, reservierung, jetzt, git=None):
        gesendet.append(a.id)
        return codex_senden.Ergebnis("gesendet", None)

    staende = _lauf(umgebung, weg="alt", uebergeber=uebergeber, sender=sender)

    assert gesendet == [KENNUNG] and uebergeber.aufrufe == []
    assert staende[0].status == "gesendet"
    assert automatik.ausgeloest_lesen() == frozenset()     # der alte Weg vermerkt nichts


def test_unbekannter_weg_gilt_als_alt(umgebung):
    _laufend(umgebung)
    uebergeber = _Uebergeber(umgebung)
    gesendet = []

    def sender(a, repo, master, reservierung, jetzt, git=None):
        gesendet.append(a.id)
        return codex_senden.Ergebnis("gesendet", None)

    _lauf(umgebung, weg="quatsch", uebergeber=uebergeber, sender=sender)
    assert gesendet == [KENNUNG] and uebergeber.aufrufe == []


# --- (b) der Assistent wird einmal, außerhalb der Themensperre gerufen --------------------

def test_assistent_wird_genau_einmal_ausserhalb_der_themensperre_gerufen(umgebung):
    _laufend(umgebung)
    uebergeber = _Uebergeber(umgebung)

    staende = _lauf(umgebung, weg="assistent", uebergeber=uebergeber, sender=_sender_verboten)

    assert len(uebergeber.aufrufe) == 1
    aufruf = uebergeber.aufrufe[0]
    assert aufruf["thema"] == "engineering" and aufruf["ziel"] == "codex"
    assert aufruf["sperre_frei"] is True                        # die Themensperre war frei
    gespeichert = aufruf["vorgang"]                             # steht schon dauerhaft in assistent.json
    assert gespeichert.von_chat is None and gespeichert.nach_chat == {"werkzeug": "codex", "kennung": THREAD}
    assert gespeichert.automatik_id == KENNUNG and gespeichert.phase == "abgabe_uebersprungen"
    assert gespeichert.vorzustand_marke == ""
    assert set(gespeichert.abgabe_nachweis) == {"head", "kopfzeit", "datei_sha256", "geprueft_zeit"}
    assert gespeichert.abgabe_nachweis["head"] == FULL_HEAD
    assert aufruf["kw"]["repo"] == umgebung
    assert aufruf["marke"] == ""     # der ursprüngliche leere Besitz ist wiederhergestellt
    assert [(s.thema, s.phase) for s in staende] == [("engineering", "gesendet")]
    assert staende[0].status == "Wechselassistent: In Warteschlange · Bestätigung offen"
    assert vorgaenge.lesen() == []                              # nichts im alten Vorgangsspeicher
    assert automatik.ausgeloest_lesen() == frozenset()          # kein separater Merker mehr
    eintraege = [e for e in protokoll.lesen(50) if e["entscheidung"] == "automatik_ausgeloest"]
    assert [(e["vorgang"], e["thema"]) for e in eintraege] == [(aufruf["id"], "engineering")]
    assert KENNUNG not in str(eintraege) and THREAD not in str(eintraege)


def test_einstellung_steuert_den_weg_wenn_keiner_uebergeben_wird(umgebung):
    _laufend(umgebung)
    uebergeber = _Uebergeber(umgebung)
    anzeige.automatik_weg_setzen("assistent")
    automatik.lauf(jetzt=JETZT, repo=umgebung, sender=_sender_verboten, warte=lambda s: None, head=FULL_HEAD,
                   git=_git, paare_liste=[_paar()], messung=_messung(), schwelle=SCHWELLE, an=True,
                   vorgangsliste=[], lauf_id="lauf-1", uebergeber=uebergeber)
    assert len(uebergeber.aufrufe) == 1


def test_standard_ohne_einstellung_sendet_ueber_den_alten_weg(umgebung, monkeypatch):
    _laufend(umgebung)
    uebergeber = _Uebergeber(umgebung)
    aufrufe = []
    monkeypatch.setattr(codex_senden, "_transport", lambda liste, timeout: aufrufe.append(liste) or 0)
    staende = automatik.lauf(jetzt=JETZT, repo=umgebung, warte=lambda s: None, head=FULL_HEAD, git=_git,
                             paare_liste=[_paar()], messung=_messung(), schwelle=SCHWELLE, an=True,
                             vorgangsliste=[], lauf_id="lauf-1", uebergeber=uebergeber)
    assert staende[0].status == "gesendet", staende
    assert uebergeber.aufrufe == [] and len(aufrufe) == 1
    assert staende[0].status == "gesendet"


# --- (c) Kennung vor dem Aufruf vermerkt, im selben Fenster nur ein Versuch -----------------

def test_kennung_steht_vor_dem_aufruf_und_zweiter_lauf_ruft_nichts(umgebung):
    _laufend(umgebung)
    uebergeber = _Uebergeber(umgebung)

    _lauf(umgebung, weg="assistent", uebergeber=uebergeber, sender=_sender_verboten)
    assert uebergeber.aufrufe[0]["automatik_ids"] == {KENNUNG}   # schon zur Aufrufzeit in assistent.json

    zweiter = _lauf(umgebung, weg="assistent", uebergeber=uebergeber, sender=_sender_verboten)
    assert len(uebergeber.aufrufe) == 1
    assert zweiter[0].status == "kein fälliges Paar"
    # auch der alte Weg sendet im selben Fenster nicht mehr
    dritter = _lauf(umgebung, weg="alt", sender=_sender_verboten)
    assert dritter[0].status == "kein fälliges Paar"


def test_neues_limitfenster_loest_erneut_aus(umgebung):
    _laufend(umgebung)
    uebergeber = _Uebergeber(umgebung)
    _lauf(umgebung, weg="assistent", uebergeber=uebergeber)
    av.abbrechen(uebergeber.aufrufe[0]["id"])  # der erste Vorgang darf den neuen nicht mehr blockieren
    neu = signale.Kontingent("Claude", (signale.Fenster("5h", 95, ENDE + timedelta(hours=5)),
                                        signale.Fenster("Woche", 50, ENDE + timedelta(hours=5))), stand=JETZT)
    messung = automatik.Messung(neu, _messung().codex)
    _lauf(umgebung, weg="assistent", uebergeber=uebergeber, messung=messung)
    assert len(uebergeber.aufrufe) == 2


def test_vermerk_nicht_moeglich_loest_nichts_aus_und_gibt_die_reservierung_frei(umgebung, monkeypatch):
    _laufend(umgebung)
    uebergeber = _Uebergeber(umgebung)

    def kaputt(*a, **k):
        raise PermissionError("C:\\geheim\\pfad")

    monkeypatch.setattr(av, "automatik_anlegen", kaputt)
    staende = _lauf(umgebung, weg="assistent", uebergeber=uebergeber)

    assert staende[0].status == "Vermerk nicht möglich – kein Wechsel"
    assert "geheim" not in staende[0].status
    assert uebergeber.aufrufe == [] and av.lesen() == []
    assert _master(umgebung) == ""


# --- (d) Fehler im Assistenten: fester Text, Kennung bleibt vermerkt --------------------------

@pytest.mark.parametrize("fehler,klasse", [
    (assistent.AssistentFehler("Wechsel läuft bereits C:\\geheim\\x"), "AssistentFehler"),
    (RuntimeError("Absturz in " + THREAD), "RuntimeError"),
])
def test_fehler_im_assistenten_ergibt_festen_text_und_haelt_die_kennung(umgebung, fehler, klasse):
    _laufend(umgebung)
    uebergeber = _Uebergeber(umgebung, fehler=fehler)

    staende = _lauf(umgebung, weg="assistent", uebergeber=uebergeber)

    assert staende[0].status == f"Wechsel nicht gestartet ({klasse})" and staende[0].phase == "fehler"
    assert "geheim" not in staende[0].status and THREAD not in staende[0].status
    assert {v.automatik_id for v in av.lesen()} == {KENNUNG}     # Vorgang bleibt gespeichert, Tray setzt fort
    eintrag = [e for e in protokoll.lesen(50) if e["entscheidung"] == "automatik_nicht_gestartet"]
    assert [(e["vorgang"], e["grund"]) for e in eintrag] == [("", klasse)]
    # auch nach dem Fehler: im selben Fenster kein zweiter Versuch
    _lauf(umgebung, weg="assistent", uebergeber=uebergeber)
    assert len(uebergeber.aufrufe) == 1


def test_ursache_des_assistentenfehlers_gibt_die_klasse(umgebung):
    _laufend(umgebung)
    try:
        try:
            raise PermissionError("C:\\geheim")
        except PermissionError as ursache:
            raise assistent.AssistentFehler("Wechsel nicht gestartet: Besitz- oder Datendatei nicht lesbar") \
                from ursache
    except assistent.AssistentFehler as fehler:
        uebergeber = _Uebergeber(umgebung, fehler=fehler)
    staende = _lauf(umgebung, weg="assistent", uebergeber=uebergeber)
    assert staende[0].status == "Wechsel nicht gestartet (PermissionError)"


# --- (e) jeder Schutzschritt greift weiter und ruft den Assistenten nie -----------------------

def _ohne_aufruf(umgebung, uebergeber):
    assert uebergeber.aufrufe == []
    assert automatik.ausgeloest_lesen() == frozenset()
    assert av.lesen() == []


def test_schutz_kopfzeile_nein(umgebung):
    _laufend(umgebung, bereit="nein")
    uebergeber = _Uebergeber(umgebung)
    staende = _lauf(umgebung, weg="assistent", uebergeber=uebergeber)
    assert staende[0].status == automatik.STATUS_UEBERGABEPUNKT
    _ohne_aufruf(umgebung, uebergeber)


def test_schutz_kopfzeile_wird_waehrend_der_wartezeit_nein(umgebung):
    _laufend(umgebung)
    uebergeber = _Uebergeber(umgebung)
    staende = _lauf(umgebung, weg="assistent", uebergeber=uebergeber, warte=lambda s: _laufend(umgebung, "nein"))
    assert staende[0].status == automatik.STATUS_CLAUDE_HOERT
    _ohne_aufruf(umgebung, uebergeber)
    assert _master(umgebung).startswith("claude ")


def test_schutz_head_aendert_sich_waehrend_der_wartezeit(umgebung):
    _laufend(umgebung)
    uebergeber = _Uebergeber(umgebung)
    head = {"wert": FULL_HEAD}

    def warte(sekunden):
        head["wert"] = "1234567" + FULL_HEAD[7:]

    staende = _lauf(umgebung, weg="assistent", uebergeber=uebergeber, warte=warte, head=lambda: head["wert"])
    assert staende[0].status == automatik.STATUS_VERALTET
    _ohne_aufruf(umgebung, uebergeber)


def test_schutz_fremder_head_vor_der_reservierung(umgebung):
    _laufend(umgebung)
    uebergeber = _Uebergeber(umgebung)
    staende = _lauf(umgebung, weg="assistent", uebergeber=uebergeber, head="9999999" + FULL_HEAD[7:])
    assert staende[0].status == automatik.STATUS_VERALTET
    _ohne_aufruf(umgebung, uebergeber)


def test_schutz_reservierung_wird_ersetzt(umgebung):
    _laufend(umgebung)
    uebergeber = _Uebergeber(umgebung)
    master = besitz.pfad(umgebung, ".hermes/uebergabe/laufend/engineering.md")
    staende = _lauf(umgebung, weg="assistent", uebergeber=uebergeber,
                    warte=lambda s: besitz.schreiben(master, f"reserviert fremd {JETZT.isoformat()}"))
    assert staende[0].status == "Reservierung ersetzt – kein Versand"
    _ohne_aufruf(umgebung, uebergeber)
    assert _master(umgebung).startswith("reserviert fremd")


def test_schutz_codex_ist_schon_master(umgebung):
    _laufend(umgebung)
    besitz.schreiben(besitz.pfad(umgebung, ".hermes/uebergabe/laufend/engineering.md"),
                     f"codex fremd@1 {JETZT.isoformat()}")
    uebergeber = _Uebergeber(umgebung)
    staende = _lauf(umgebung, weg="assistent", uebergeber=uebergeber)
    assert staende[0].status == automatik.STATUS_CODEX_MASTER
    _ohne_aufruf(umgebung, uebergeber)


def test_schutz_belegte_themensperre(umgebung):
    _laufend(umgebung)
    uebergeber = _Uebergeber(umgebung)
    with zustand.thema_sperre("engineering") as frei:
        assert frei is True
        staende = _lauf(umgebung, weg="assistent", uebergeber=uebergeber)
    assert "Sperre belegt" in staende[0].status
    _ohne_aufruf(umgebung, uebergeber)


@pytest.mark.parametrize("master", ["claude", "codex", "hermes"])
def test_schutz_feste_masterrolle(umgebung, master):
    _laufend(umgebung)
    modi.master_setzen("engineering", master, repo=umgebung)
    uebergeber = _Uebergeber(umgebung)
    staende = _lauf(umgebung, weg="assistent", uebergeber=uebergeber)
    assert staende[0].status == "kein fälliges Paar"
    _ohne_aufruf(umgebung, uebergeber)


def test_schutz_automatik_aus(umgebung):
    _laufend(umgebung)
    uebergeber = _Uebergeber(umgebung)
    staende = automatik.lauf(jetzt=JETZT, repo=umgebung, paare_liste=[_paar()], messung=_messung(),
                             schwelle=SCHWELLE, an=False, weg="assistent", uebergeber=uebergeber)
    assert [s.status for s in staende] == [automatik.STATUS_AUS]
    _ohne_aufruf(umgebung, uebergeber)


def test_trockenlauf_ruft_den_assistenten_nicht(umgebung):
    _laufend(umgebung)
    uebergeber = _Uebergeber(umgebung)
    staende = automatik.lauf(jetzt=JETZT, repo=umgebung, paare_liste=[_paar()], messung=_messung(),
                             schwelle=SCHWELLE, an=True, trocken=True, vorgangsliste=[], weg="assistent",
                             uebergeber=uebergeber)
    assert staende[0].status == "bereit (trocken)"
    _ohne_aufruf(umgebung, uebergeber)


# --- Zusammenspiel mit dem echten Assistenten (nur Attrappe für den Codex-Transport) ----------

def test_echter_assistent_uebernimmt_ueber_die_codex_queue(umgebung, monkeypatch):
    _laufend(umgebung)
    transporte = []

    def transport(liste, timeout):
        with zustand.thema_sperre("engineering") as frei:
            transporte.append((list(liste), frei))
        return 0

    monkeypatch.setattr(codex_senden, "_transport", transport)

    staende = _lauf(umgebung, weg="assistent", sender=_sender_verboten)

    assert len(transporte) == 1
    liste, sperre_frei = transporte[0]
    assert sperre_frei is True                                  # nie unter der Themensperre
    assert liste[1] == "queue" and liste[liste.index("--thread") + 1] == THREAD
    assert liste[-1] == "--resume" and liste.count("--resume") == 1     # automatischer Vorgang: Fortsetzungs-Flag
    vorgangsliste = av.lesen()
    assert len(vorgangsliste) == 1
    v = vorgangsliste[0]
    assert (v.thema, v.ziel, v.von_chat, v.phase) == ("engineering", "codex", None, "gesendet")
    assert v.nach_chat == {"werkzeug": "codex", "kennung": THREAD} and v.automatik_id == KENNUNG
    assert staende[0].phase == "gesendet"
    assert staende[0].status == "Wechselassistent: In Warteschlange · Bestätigung offen"
    assert besitz.assistent_marke(_master(umgebung))[:2] == ("codex", "engineering")
    assert vorgaenge.lesen() == []
    entscheidungen = [e["entscheidung"] for e in protokoll.lesen(50)]
    assert "automatik_ausgeloest" in entscheidungen and "rolle_gesetzt" in entscheidungen
    # zweiter Lauf im selben Fenster: nichts mehr
    _lauf(umgebung, weg="assistent", sender=_sender_verboten)
    assert len(transporte) == 1 and len(av.lesen()) == 1


def test_echter_assistent_fehler_wird_zum_festen_text(umgebung, monkeypatch):
    _laufend(umgebung)
    monkeypatch.setattr(codex_senden, "_transport", lambda liste, timeout: 1)   # nach dem Start: unklar
    staende = _lauf(umgebung, weg="assistent", sender=_sender_verboten)
    # `uebergeben` liefert auch bei unklarer Zustellung einen Vorgang (Phase unklar), kein Wiederholen
    assert staende[0].phase == "unklar"
    assert {v.automatik_id for v in av.lesen()} == {KENNUNG}
    _lauf(umgebung, weg="assistent", sender=_sender_verboten)
    assert len(av.lesen()) == 1


# --- Anzeige: der aktive Weg ist sichtbar ----------------------------------------------------

def test_status_zeile_und_menue_nennen_den_weg_nur_bei_assistent():
    assert automatik.status_zeile(_paar(), [], JETZT) == "bereit"
    assert automatik.status_zeile(_paar(), [], JETZT, anzeige.WEG_ALT) == "bereit"
    assert automatik.status_zeile(_paar(), [], JETZT, anzeige.WEG_ASSISTENT) == "bereit · über Wechselassistent"
    assert automatik.menue_zeilen([_paar()], [], JETZT) == ["engineering: bereit"]
    assert automatik.menue_zeilen([_paar()], [], JETZT, anzeige.WEG_ASSISTENT) == \
        ["engineering: bereit · über Wechselassistent"]


def test_protokoll_klartext_der_automatik():
    from orbitdesk import fenster_modell as fm
    ok = fm.protokoll_klartext({"zeit": JETZT.isoformat(), "thema": "engineering",
                                "entscheidung": "automatik_ausgeloest", "grund": "wechselassistent",
                                "vorgang": "wechsel-1"}, JETZT)
    assert "Automatik" in ok and "wechsel-1" not in ok
    fehler = fm.protokoll_klartext({"zeit": JETZT.isoformat(), "thema": "engineering",
                                    "entscheidung": "automatik_nicht_gestartet", "grund": "PermissionError"}, JETZT)
    assert "nicht gestartet (PermissionError)" in fehler
    fremd = fm.protokoll_klartext({"zeit": JETZT.isoformat(), "thema": "engineering",
                                   "entscheidung": "automatik_nicht_gestartet", "grund": "C:\\x y"}, JETZT)
    assert "C:" not in fremd and "(Fehler)" in fremd


# --- (f) Einstellung ---------------------------------------------------------------------------

def test_einstellung_standard_und_kaputt_ergeben_alt(tmp_path):
    datei = tmp_path / "einstellungen.json"
    assert anzeige.automatik_weg(datei) == "alt"                 # Datei fehlt
    for inhalt in ("kein json", "[]", "{}", '{"automatik_weg": 1}', '{"automatik_weg": true}',
                   '{"automatik_weg": "ASSISTENT"}', '{"automatik_weg": "irgendwas"}', '{"automatik_weg": null}'):
        datei.write_text(inhalt, encoding="utf-8")
        assert anzeige.automatik_weg(datei) == "alt", inhalt


def test_einstellung_setzen_erhaelt_andere_felder(tmp_path):
    datei = tmp_path / "einstellungen.json"
    anzeige.schwelle_setzen(90, datei)
    anzeige.automatik_setzen(True, datei)
    anzeige.automatik_weg_setzen("assistent", datei)
    assert anzeige.automatik_weg(datei) == "assistent"
    assert anzeige.schwelle(datei) == 90 and anzeige.automatik_an(datei) is True
    anzeige.automatik_weg_setzen("alt", datei)
    assert anzeige.automatik_weg(datei) == "alt" and anzeige.schwelle(datei) == 90
    # die anderen Setzer lassen den Weg stehen
    anzeige.automatik_weg_setzen("assistent", datei)
    anzeige.schwelle_setzen(80, datei)
    anzeige.automatik_setzen(False, datei)
    assert anzeige.automatik_weg(datei) == "assistent"


@pytest.mark.parametrize("wert", ["", "ASSISTENT", "geheim-123", None, 1, True])
def test_einstellung_setzen_lehnt_ungueltiges_ab_ohne_echo(tmp_path, wert):
    datei = tmp_path / "einstellungen.json"
    with pytest.raises(ValueError) as fehler:
        anzeige.automatik_weg_setzen(wert, datei)
    assert "geheim-123" not in str(fehler.value)
    assert not datei.exists()


# === Ausführungsauftrag A: automatischer Empfängerstart absturzfest (assistent.json, `--resume`) ===========
# Kernfall: Prozessende vor bzw. nach der Vorgangsanlage; dazu Nebenläufigkeit, Absturz ab `sende`, Blockade bei
# abgelaufenem Punkt / neuem HEAD / geänderter Datei / gewechseltem Besitz, verspätete Quittung, Argumentliste.

MASTER_REL = ".hermes/uebergabe/laufend/engineering.md"


class _Prozessende(BaseException):
    """Simuliert ein hartes Prozessende (wird von keinem `except Exception` verschluckt)."""


def _transport_zaehler():
    aufrufe = []

    def transport(liste, timeout):
        aufrufe.append(list(liste))
        return 0

    return aufrufe, transport


def _angelegt(umgebung):
    """Automatikvorgang anlegen, ohne dass ein Transport läuft (Prozess endet vor dem Takt)."""
    _lauf(umgebung, weg="assistent", uebergeber=_stumm)
    (vorgang,) = av.lesen()
    return vorgang


def _fortsetzen(vorgang_id, umgebung, transport, *, jetzt=JETZT, git=_git):
    return assistent.fortsetzen(vorgang_id, repo=umgebung, jetzt=jetzt, transport=transport, git=git)


def test_absturz_vor_der_vorgangsanlage_laesst_den_kandidaten_im_fenster(umgebung, monkeypatch):
    _laufend(umgebung)

    def prozessende(*a, **k):
        raise _Prozessende()

    with monkeypatch.context() as m:
        m.setattr(av, "automatik_anlegen", prozessende)
        with pytest.raises(_Prozessende):
            _lauf(umgebung, weg="assistent", uebergeber=_Uebergeber(umgebung))

    # nichts hinterlassen: kein Vorgang, kein Altmerker, Besitz zurück auf claude (Fenster verfügbar)
    assert av.lesen() == [] and automatik.ausgeloest_lesen() == frozenset()
    assert _master(umgebung) == ""
    # der nächste Lauf findet denselben Kandidaten wieder und legt genau einen Vorgang an
    folge = _Uebergeber(umgebung)
    _lauf(umgebung, weg="assistent", uebergeber=folge)
    assert len(folge.aufrufe) == 1 and [v.automatik_id for v in av.lesen()] == [KENNUNG]


def test_absturz_nach_anlage_vor_transport_der_takt_setzt_den_gespeicherten_vorgang_fort(umgebung):
    _laufend(umgebung)

    def prozessende(vorgang_id, **kw):
        raise _Prozessende()

    with pytest.raises(_Prozessende):
        _lauf(umgebung, weg="assistent", uebergeber=prozessende)
    (vorgang,) = av.lesen()
    assert vorgang.phase == "abgabe_uebersprungen" and vorgang.automatik_id == KENNUNG
    _lauf(umgebung, weg="assistent", uebergeber=_stumm)           # neuer Automatiklauf legt nichts Zweites an
    assert len(av.lesen()) == 1

    aufrufe, transport = _transport_zaehler()
    neu = _fortsetzen(vorgang.id, umgebung, transport)           # Tray-Takt
    assert neu.phase == "gesendet" and len(aufrufe) == 1
    liste = aufrufe[0]
    assert liste[1:4] == ["queue", "--thread", THREAD] and liste[-1] == "--resume"
    assert liste[liste.index("--message") + 1] != "--resume"     # --resume ist eigenes Argument am Ende
    _fortsetzen(vorgang.id, umgebung, transport)                  # weiterer Takt: kein zweiter Versand
    assert len(aufrufe) == 1


def test_zwei_gleichzeitige_takte_ein_vorgang_ein_transportversuch(umgebung):
    _laufend(umgebung)
    vorgang = _angelegt(umgebung)
    aufrufe, transport = _transport_zaehler()
    start = threading.Barrier(2)

    def takt():
        try:
            start.wait(5)
            _fortsetzen(vorgang.id, umgebung, transport)
        except assistent.AssistentFehler:     # belegte Sperre: der andere Takt arbeitet bereits
            pass

    faeden = [threading.Thread(target=takt) for _ in range(2)]
    for f in faeden:
        f.start()
    for f in faeden:
        f.join(15)
    assert len(aufrufe) == 1 and len(av.lesen()) == 1
    assert av.finden(vorgang.id).phase == "gesendet"


def test_anlage_ist_je_kennung_und_thema_einmalig(umgebung):
    _laufend(umgebung)
    vorgang = _angelegt(umgebung)
    nachweis, ziel = vorgang.abgabe_nachweis, vorgang.nach_chat
    # gleiche Kennung und blockierender Vorgang desselben Themas: kein zweiter Eintrag
    assert av.automatik_anlegen("engineering", KENNUNG, ziel, vorgang.vorzustand_marke, nachweis, JETZT) is None
    andere = f"engineering@{int(ENDE.timestamp()) + 1}"
    assert av.automatik_anlegen("engineering", andere, ziel, vorgang.vorzustand_marke, nachweis, JETZT) is None
    av.phase_wechseln(vorgang.id, ("abgabe_uebersprungen",), "bestaetigt")    # auch verbraucht: Kennung bleibt belegt
    assert av.automatik_anlegen("engineering", KENNUNG, ziel, vorgang.vorzustand_marke, nachweis, JETZT) is None
    assert len(av.lesen()) == 1
    automatik.ausgeloest_vermerken(andere, JETZT)                              # alter Merker zählt konservativ mit
    assert av.automatik_anlegen("engineering", andere, ziel, vorgang.vorzustand_marke, nachweis, JETZT) is None


def test_absturz_ab_sende_erzeugt_keinen_zweiten_start(umgebung):
    _laufend(umgebung)
    vorgang = _angelegt(umgebung)
    gesehen = {}

    def prozessende(liste, timeout):
        gesehen["phase"] = av.finden(vorgang.id).phase
        raise _Prozessende()

    with pytest.raises(_Prozessende):
        _fortsetzen(vorgang.id, umgebung, prozessende)
    assert gesehen["phase"] == "sende"                            # Versandabsicht stand vor dem Aufruf auf der Platte
    aufrufe, transport = _transport_zaehler()
    assert [w.status for w in av.wiederaufnehmen(umgebung)] == ["unklar"]
    assert av.finden(vorgang.id).phase == "unklar"
    _fortsetzen(vorgang.id, umgebung, transport)
    _lauf(umgebung, weg="assistent", uebergeber=_stumm)
    assert aufrufe == [] and len(av.lesen()) == 1


def _git_anderer_head(repo, args):
    if args[:2] == ["rev-parse", "HEAD"]:
        return "1234567" + FULL_HEAD[7:] + "\n"
    return _git(repo, args)


@pytest.mark.parametrize("fall", ["abgelaufen", "neuer_head", "datei_geaendert", "zukunft"])
def test_neustart_mit_ungueltigem_punkt_blockiert_den_transport_vor_der_rolle(umgebung, fall):
    datei = _laufend(umgebung)
    vorgang = _angelegt(umgebung)
    aufrufe, transport = _transport_zaehler()
    jetzt, git = JETZT, _git
    if fall == "abgelaufen":
        jetzt = JETZT + timedelta(hours=3)
    elif fall == "neuer_head":
        git = _git_anderer_head
    elif fall == "datei_geaendert":
        datei.write_text(datei.read_text(encoding="utf-8") + "# später ergänzt\n", encoding="utf-8")
    else:                                   # Kopfzeit liegt nach der Prüfzeit
        jetzt = JETZT - timedelta(hours=1)

    neu = _fortsetzen(vorgang.id, umgebung, transport, jetzt=jetzt, git=git)

    assert aufrufe == []                                           # kein Transport
    assert neu.phase == "abgabe_uebersprungen" and neu.fehler == assistent.AUTOMATIK_PUNKT_GRUND
    assert _master(umgebung) == ""      # Rolle nicht gewechselt
    assert av.finden(vorgang.id).fehler == assistent.AUTOMATIK_PUNKT_GRUND   # sichtbar im Register
    _fortsetzen(vorgang.id, umgebung, transport, jetzt=jetzt, git=git)        # erneuter Takt: gleicher Zustand
    assert aufrufe == []
    assert len([e for e in protokoll.lesen(50) if e["entscheidung"] == "automatik_punkt_blockiert"]) == 1


def test_punkt_wird_auch_vor_dem_wechsel_nach_sende_geprueft(umgebung):
    """Rolle ist gesetzt (`rolle_gesetzt`), dann ändert sich der HEAD: Transport bleibt aus, Grund sichtbar."""
    _laufend(umgebung)
    vorgang = _angelegt(umgebung)
    aufrufe, transport = _transport_zaehler()
    zaehler = {"n": 0}

    def git(repo, args):                    # erste Prüfung (Rolle) gültig, zweite (vor `sende`) neuer HEAD
        if args[:2] == ["rev-parse", "HEAD"]:
            zaehler["n"] += 1
            return (FULL_HEAD if zaehler["n"] == 1 else "1234567" + FULL_HEAD[7:]) + "\n"
        return _git(repo, args)

    neu = _fortsetzen(vorgang.id, umgebung, transport, git=git)

    assert aufrufe == [] and neu.phase == "rolle_gesetzt" and neu.fehler == assistent.AUTOMATIK_PUNKT_GRUND
    assert besitz.assistent_marke(_master(umgebung))[:2] == ("codex", "engineering")


def test_gewechselter_besitz_blockiert_den_transport(umgebung):
    _laufend(umgebung)
    vorgang = _angelegt(umgebung)
    besitz.schreiben(besitz.pfad(umgebung, MASTER_REL), f"claude {(JETZT + timedelta(minutes=1)).isoformat()}")
    aufrufe, transport = _transport_zaehler()
    neu = _fortsetzen(vorgang.id, umgebung, transport)
    assert aufrufe == [] and neu.phase == "verworfen"


def test_verspaetete_fremde_quittung_wird_vor_dem_versand_abgelehnt(umgebung):
    _laufend(umgebung)
    vorgang = _angelegt(umgebung)
    with pytest.raises(assistent.AssistentFehler):
        av.quittieren(vorgang.id, "neu", umgebung)                 # nichts zugestellt: keine echte Antwort möglich
    assert av.finden(vorgang.id).phase == "abgabe_uebersprungen"


def _rollout(text, zeit, *, rolle="assistant", thread=THREAD):
    """Synthetische Rollout-Zeile des Zielchats (nur lokal, in tmp_path)."""
    ordner = signale.codex_ordner() / "2026" / "11"
    ordner.mkdir(parents=True, exist_ok=True)
    zeile = {"timestamp": zeit.isoformat(), "type": "response_item",
             "payload": {"type": "message", "role": rolle, "content": [{"type": "output_text", "text": text}]}}
    with (ordner / f"rollout-2026-{thread}.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(zeile) + "\n")


def _gesendet(umgebung):
    """Automatikvorgang bis `gesendet` (Transport-Attrappe, Exit 0); liefert Vorgang und gesendete Texte."""
    _laufend(umgebung)
    vorgang = _angelegt(umgebung)
    aufrufe, transport = _transport_zaehler()
    assert _fortsetzen(vorgang.id, umgebung, transport).phase == "gesendet"   # Exit 0 = nur Queue-Annahme
    return av.finden(vorgang.id), aufrufe


def _nach_versand(vorgang, sekunden=1):
    return datetime.fromisoformat(vorgang.zustellung_seit) + timedelta(seconds=sekunden)


def test_gueltige_quittung_bestaetigt_den_gestarteten_vorgang_nachtraeglich(umgebung):
    vorgang, _ = _gesendet(umgebung)
    _rollout(f"ACK {vorgang.id}", _nach_versand(vorgang))     # echte (synthetische) Antwort des Zielchats
    assert av.quittieren(vorgang.id, "neu", umgebung).phase == "bestaetigt"


def test_versandbeleg_wird_beim_uebergang_nach_sende_gespeichert_und_nicht_ueberschrieben(umgebung):
    vorgang, aufrufe = _gesendet(umgebung)
    beleg = vorgang.versandbeleg
    assert vorgang.zustellung_seit == beleg["zeit"] and beleg["vorgang"] == vorgang.id
    assert beleg["thema"] == "engineering" and beleg["ziel"] == "codex" and beleg["codex_thread"] == THREAD
    assert beleg["uebergabe"] == MASTER_REL and beleg["besitzzeile"] == _master(umgebung).strip()
    av.phase_wechseln(vorgang.id, ("gesendet",), "unklar")
    assert av.finden(vorgang.id).versandbeleg == beleg
    # der automatische Text verlangt die erste Antwortzeile ACK, keinen CLI-Aufruf
    nachricht = aufrufe[0][aufrufe[0].index("--message") + 1]
    assert f"`ACK {vorgang.id}`" in nachricht and "quittieren" not in nachricht


def test_fingierte_quittung_ohne_zielchat_beleg_aendert_nichts(umgebung):
    vorgang, _ = _gesendet(umgebung)
    # Roter Fehler: künstlicher Vorgang mit Versandabsicht, aber ohne Beleg und ohne Transport
    av.aktualisieren(vorgang.id, phase="sende", versandbeleg=None, zustellung_seit=None)
    with pytest.raises(assistent.AssistentFehler):
        av.quittieren(vorgang.id, "neu", umgebung)
    assert av.automatik_bestaetigen(vorgang.id, umgebung) is None
    assert av.finden(vorgang.id).phase == "sende"


def test_ohne_antwort_bleibt_gesendet_und_wird_nie_neu_eingereiht(umgebung):
    vorgang, aufrufe = _gesendet(umgebung)
    with pytest.raises(assistent.AssistentFehler):
        av.quittieren(vorgang.id, "neu", umgebung)
    _, transport = _transport_zaehler()
    assert _fortsetzen(vorgang.id, umgebung, transport).phase == "gesendet"   # Takt: kein Beleg, kein neuer Versand
    assert len(aufrufe) == 1


@pytest.mark.parametrize("fall", ["nutzer", "falscher_chat", "suffix", "praefix", "zweite_zeile", "vor_versand"])
def test_unbelegte_antworten_bestaetigen_nicht(umgebung, fall):
    vorgang, _ = _gesendet(umgebung)
    nach, ack_text = _nach_versand(vorgang), f"ACK {vorgang.id}"
    if fall == "nutzer":
        _rollout(ack_text, nach, rolle="user")
    elif fall == "falscher_chat":
        _rollout(ack_text, nach, thread="11111111-2222-3333-4444-555555555555")
    elif fall == "suffix":
        _rollout(ack_text + "-x", nach)                       # gleiche Kennung plus Suffix
    elif fall == "praefix":
        _rollout("Ok. " + ack_text, nach)
    elif fall == "zweite_zeile":
        _rollout("Prüfe die Marke.\n" + ack_text, nach)
    else:
        _rollout(ack_text, _nach_versand(vorgang, -1))        # Antwort vor dem Versand
    with pytest.raises(assistent.AssistentFehler):
        av.quittieren(vorgang.id, "neu", umgebung)
    assert av.automatik_bestaetigen(vorgang.id, umgebung) is None
    assert av.finden(vorgang.id).phase == "gesendet"


def test_takt_bestaetigt_mit_echtem_ack_auch_aus_unklar(umgebung):
    vorgang, _ = _gesendet(umgebung)
    av.phase_wechseln(vorgang.id, ("gesendet",), "unklar")
    _rollout(f"ACK {vorgang.id}\nMarke geprüft.", _nach_versand(vorgang, 0))   # Zeit == Versandzeit zählt
    _, transport = _transport_zaehler()
    assert _fortsetzen(vorgang.id, umgebung, transport).phase == "bestaetigt"


def test_besitzerwechsel_nach_dem_ack_verhindert_die_bestaetigung(umgebung):
    vorgang, _ = _gesendet(umgebung)
    _rollout(f"ACK {vorgang.id}", _nach_versand(vorgang))
    besitz.schreiben(besitz.pfad(umgebung, MASTER_REL), f"claude {(JETZT + timedelta(minutes=1)).isoformat()}")
    assert av.automatik_bestaetigen(vorgang.id, umgebung) is None
    assert av.finden(vorgang.id).phase == "gesendet"


def test_ack_pruefung_exakt_nur_auf_anforderung_standard_bleibt_praefix(umgebung):
    zeit = JETZT
    _rollout("ACK abc-1 und mehr", zeit)
    assert ack.pruefen("abc-1", THREAD, zeit)                  # Direktpfad: Präfix wie bisher
    assert not ack.pruefen("abc-1", THREAD, zeit, exakt=True)
    _rollout("ACK abc-1", zeit)
    assert ack.pruefen("abc-1", THREAD, zeit, exakt=True)


def test_gespeicherter_punkt_mit_fruehem_anker_wird_nicht_gesendet(umgebung):
    _laufend(umgebung)
    vorgang = _angelegt(umgebung)
    # Kopfzeit (JETZT-5 min) liegt nicht strikt vor dem gespeicherten Reservierungsanker
    av.aktualisieren(vorgang.id, abgabe_seit=(JETZT - timedelta(minutes=10)).isoformat())
    aufrufe, transport = _transport_zaehler()
    neu = _fortsetzen(vorgang.id, umgebung, transport)
    assert aufrufe == [] and neu.fehler == assistent.AUTOMATIK_PUNKT_GRUND


def test_quittung_nach_ueberholendem_wechsel_wird_abgelehnt(umgebung):
    _laufend(umgebung)
    vorgang = _angelegt(umgebung)
    _, transport = _transport_zaehler()
    _fortsetzen(vorgang.id, umgebung, transport)
    besitz.schreiben(besitz.pfad(umgebung, MASTER_REL),
                     besitz.assistent_zeile("codex", JETZT.isoformat(), "engineering", "anderer-vorgang"))
    with pytest.raises(assistent.AssistentFehler):
        av.quittieren(vorgang.id, "neu", umgebung)
    assert av.finden(vorgang.id).phase == "gesendet"


def test_argumentliste_mit_resume_nur_fuer_automatische_ziele(monkeypatch):
    monkeypatch.setenv("ORBITDESK_CODEX", "C:/werkzeuge/codex.exe")
    gesehen = []

    def transport(liste, timeout):
        gesehen.append(list(liste))
        return 0

    assert assistent._codex_senden("kennung-1", "Text", transport) == "ok"                 # manuell/Legacy
    assert assistent._codex_senden("kennung-1", "Text", transport, resume=True) == "ok"    # automatisch
    # #229: `--resume` hängt jetzt immer an (der Parameter `resume` ist wirkungslos).
    assert gesehen[0] == ["C:/werkzeuge/codex.exe", "queue", "--thread", "kennung-1", "--message", "Text", "--resume"]
    assert gesehen[1] == gesehen[0]


def test_vorhandene_register_ohne_automatikfeld_bleiben_lesbar(umgebung):
    av.aendern(lambda liste: [*liste, _vorgang("alt-1")])
    (gelesen,) = av.lesen()
    assert gelesen.automatik_id is None
    assert av.automatik_id_gueltig(KENNUNG, "engineering") and not av.automatik_id_gueltig(KENNUNG, "anderes")
    assert not av.automatik_id_gueltig("engineering@abc", "engineering")


@pytest.mark.parametrize("zeitpunkt", ["vor_rolle", "vor_versand"])
@pytest.mark.parametrize("aenderung", ["deaktiviert", "anderes_ziel"])
def test_geaenderte_zuordnung_blockiert_automatischen_versand(umgebung, zeitpunkt, aenderung):
    _laufend(umgebung)
    vorgang = _angelegt(umgebung)
    if zeitpunkt == "vor_versand":
        vorversand = assistent._rolle_setzen(vorgang, repo=umgebung, jetzt=JETZT, transport=None, git=_git)
        assert vorversand.phase == "rolle_gesetzt"
    if aenderung == "deaktiviert":
        paare.aktiv_setzen("engineering", False)
    else:
        anderer_chat = "016bccde-1234-7000-8000-000000000002"
        paare.setzen("engineering", anderer_chat, paare.laufend_bilden("engineering"), aktiv=True)
    aufrufe, transport = _transport_zaehler()

    _fortsetzen(vorgang.id, umgebung, transport)

    assert aufrufe == []
    if zeitpunkt == "vor_rolle":
        assert besitz.besitzer(_master(umgebung)) == besitz.CLAUDE


def test_geaendertes_paar_nach_versandabsicht_blockiert_transport(umgebung, monkeypatch):
    _laufend(umgebung)
    vorgang = _angelegt(umgebung)
    phase_gewinnen = av.phase_gewinnen

    def deaktivieren(kennung, von, nach, *args, **kwargs):
        result = phase_gewinnen(kennung, von, nach, *args, **kwargs)
        if kennung == vorgang.id and nach == "sende" and result[1]:
            paare.aktiv_setzen("engineering", False)
        return result

    monkeypatch.setattr(av, "phase_gewinnen", deaktivieren)
    aufrufe, transport = _transport_zaehler()

    neu = _fortsetzen(vorgang.id, umgebung, transport)
    _fortsetzen(vorgang.id, umgebung, transport)

    assert neu.phase == "verworfen"
    assert neu.fehler == assistent.AUTOMATIK_ZIEL_GRUND
    assert aufrufe == []


def test_statuskreis_belegt_einreihung_aktivierung_quittung_und_start(umgebung, monkeypatch):
    from orbitdesk import aktivierung, uebersicht_modell

    _laufend(umgebung)
    versandt = []

    def transport(befehl, timeout):
        versandt.append(befehl[-2])
        return 0

    monkeypatch.setattr(codex_senden, "_transport", transport)
    _lauf(umgebung, weg="assistent", sender=_sender_verboten)
    vorgang, = av.lesen()
    basis = datetime.fromisoformat(vorgang.zustellung_seit)
    pfad = signale.codex_ordner() / f"rollout-test-{THREAD}.jsonl"
    pfad.parent.mkdir(parents=True, exist_ok=True)

    def zeile(rolle, text, sekunden):
        zeit = basis + timedelta(seconds=sekunden)
        with pfad.open("a", encoding="utf-8") as datei:
            datei.write(json.dumps({"timestamp": zeit.isoformat(), "type": "response_item",
                                    "payload": {"type": "message", "role": rolle, "content": text}}) + "\n")

    def status(zeit):
        return uebersicht_modell._themen_aktivitaet("engineering", (), av.lesen(), zeit)

    assert len(versandt) == 1
    assert f"START {vorgang.id}" in versandt[0]
    assert "In Warteschlange" in status(basis + timedelta(seconds=1))
    zeile("user", versandt[0], 2)
    assert aktivierung.takt(av.lesen(), basis + timedelta(seconds=3))
    assert "Im Chat · Quittung offen" in status(basis + timedelta(seconds=3))

    zeile("assistant", f"ACK {vorgang.id}", 4)
    zeile("assistant", f"START {vorgang.id}", 3)
    assert av.automatik_bestaetigen(vorgang.id, umgebung) is not None
    assert "Quittiert · Start offen" in status(basis + timedelta(seconds=5))

    zeile("assistant", f"ACK {vorgang.id}", 2)  # später gefundener älterer ACK
    zeile("assistant", f"START {vorgang.id}", 6)
    bestaetigt = datetime.fromisoformat(av.lesen()[0].zeit)
    taktzeit = max(basis + timedelta(seconds=7), bestaetigt)
    assert aktivierung.takt(av.lesen(), taktzeit)
    assert "Arbeit begonnen" in status(basis + timedelta(seconds=7))
    assert not aktivierung.takt(av.lesen(), taktzeit + timedelta(seconds=1))
    assert len(versandt) == 1


@pytest.mark.parametrize("hindernis", ["ungueltige_datei", "schreibfehler"])
def test_aktivierungsbeleg_kann_quittung_nicht_blockieren(umgebung, monkeypatch, hindernis):
    from orbitdesk import aktivierung

    _laufend(umgebung)
    monkeypatch.setattr(codex_senden, "_transport", lambda liste, timeout: 0)
    _lauf(umgebung, weg="assistent", sender=_sender_verboten)
    vorgang, = av.lesen()
    belegdatei = signale.daten_ordner() / "aktivierung" / f"{vorgang.id}.json"
    if hindernis == "ungueltige_datei":
        belegdatei.write_text("ungueltig", encoding="utf-8")
    else:
        def gesperrt(*_args):
            raise OSError("Datei gesperrt")

        monkeypatch.setattr(aktivierung, "_speichern", gesperrt)
    vor_quittung = belegdatei.read_bytes()

    rollout = signale.codex_ordner() / f"rollout-test-{THREAD}.jsonl"
    rollout.parent.mkdir(parents=True, exist_ok=True)
    rollout.write_text(json.dumps({
        "timestamp": vorgang.zustellung_seit, "type": "response_item",
        "payload": {"type": "message", "role": "assistant", "content": f"ACK {vorgang.id}"},
    }) + "\n", encoding="utf-8")
    assert av.automatik_bestaetigen(vorgang.id, umgebung).phase == "bestaetigt"
    assert belegdatei.read_bytes() == vor_quittung


def test_ack_suche_gibt_thema_waehrend_protokoll_laeuft_frei(umgebung, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor

    _laufend(umgebung)
    monkeypatch.setattr(codex_senden, "_transport", lambda liste, timeout: 0)
    _lauf(umgebung, weg="assistent", sender=_sender_verboten)
    vorgang, = av.lesen()
    assert vorgang.phase == "gesendet"

    rollout = signale.codex_ordner() / f"rollout-test-{THREAD}.jsonl"
    rollout.parent.mkdir(parents=True, exist_ok=True)
    rollout.write_text(json.dumps({
        "timestamp": vorgang.zustellung_seit, "type": "response_item",
        "payload": {"type": "message", "role": "assistant", "content": f"ACK {vorgang.id}"},
    }) + "\n", encoding="utf-8")

    leser_bereit = threading.Event()
    weiterlesen = threading.Event()

    def scan(*_args, **_kwargs):
        leser_bereit.set()
        if not weiterlesen.wait(5):
            raise TimeoutError("Der Test hat die künstlich gehaltene ACK-Suche nicht freigegeben.")
        return True

    monkeypatch.setattr(ack, "pruefen", scan)
    with ThreadPoolExecutor(max_workers=1) as pool:
        beobachtung = pool.submit(av.automatik_bestaetigen, vorgang.id, umgebung)
        try:
            assert leser_bereit.wait(5), "OrbitDesk hat die ACK-Suche nicht begonnen."
            with zustand.thema_sperre(vorgang.thema) as parallel_frei:
                sperre_waehrend_suche_erhalten = parallel_frei
        finally:
            weiterlesen.set()
        ergebnis = beobachtung.result(timeout=5)

    assert ergebnis is not None and ergebnis.phase == "bestaetigt"
    assert sperre_waehrend_suche_erhalten, "Die ACK-Suche darf die Themensperre nicht halten."
