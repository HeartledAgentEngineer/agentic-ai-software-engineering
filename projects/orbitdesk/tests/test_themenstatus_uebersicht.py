"""Synthetische Tests für Sitzungsaktivität und Besitzbestätigung in der Themenübersicht."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from orbitdesk import kurz, modi, paare, wartet
from orbitdesk import uebersicht_modell as um

UTC = timezone.utc
JETZT = datetime(2026, 11, 26, 12, 0, tzinfo=UTC)
THREAD = "00000000-0000-4000-8000-0000000000e1"


def test_codex_sitzung_wird_aus_paarregistrierung_zugeordnet(monkeypatch):
    sitzung = kurz.Sitzung("codex", THREAD, "arbeitet", JETZT)
    monkeypatch.setattr(kurz.status, "ordner", lambda: _SitzungsOrdner([sitzung]))
    monkeypatch.setattr(kurz.status, "lesen", lambda _werkzeug, _kennung: ("arbeitet", JETZT))
    monkeypatch.setattr(kurz.chat_zuordnung, "zuordnung_lesen", lambda: {})
    monkeypatch.setattr(paare, "lesen", lambda: [paare.Paar("thema-a", THREAD, paare.laufend_bilden("thema-a"))])

    gemeldet = kurz._sitzungen()

    assert gemeldet[0].thema == "thema-a"


def test_themenzeile_zeigt_fehende_besitzbestaetigung_und_aktivitaet_unbekannt():
    zeile = um.ThemaZeile("thema-a", "Claude", "", "Codex", "Workflow", "Aus", "claude",
                          besitz_bestaetigt=False)

    assert not zeile.besitz_bestaetigt
    assert zeile.aktivitaet == "Aktivität unbekannt"
    assert zeile.wartet_auf == ""


def test_frische_sitzung_und_veraltete_sitzung_werden_unterschieden():
    frisch = kurz.Sitzung("codex", THREAD, "arbeitet", JETZT - timedelta(minutes=4), "thema-a")
    alt = kurz.Sitzung("codex", THREAD, "arbeitet", JETZT - timedelta(minutes=31), "thema-a")

    assert um._themen_aktivitaet("thema-a", [frisch], [], JETZT) == "Codex arbeitet"
    assert um._themen_aktivitaet("thema-a", [alt], [], JETZT) == "Aktivität unbekannt"


def test_offene_uebergabe_hat_vorrang_vor_frischer_sitzung():
    sitzung = kurz.Sitzung("codex", THREAD, "arbeitet", JETZT, "thema-a")
    vorgang = type("VorgangStub", (), {"thema": "thema-a", "phase": "abgabe_angefragt"})()

    assert um._themen_aktivitaet("thema-a", [sitzung], [vorgang], JETZT) == "Wartet auf Abgabe"


def test_wartemeldung_ist_aktivitaet_unterhalb_eines_uebergabevorgangs():
    vorgang = type("VorgangStub", (), {"thema": "thema-a", "phase": "abgabe_angefragt"})()

    assert um._themen_aktivitaet("thema-a", [], [], JETZT, wartemeldung=True) == "Wartet"
    assert um._themen_aktivitaet("thema-a", [], [vorgang], JETZT, wartemeldung=True) == \
        "Wartet auf Abgabe"


def test_fehlende_und_leere_besitzmarke_sind_nicht_bestaetigt(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    laufend = paare.laufend_bilden("thema-a")
    marke = repo / ".hermes" / "uebergabe" / "laufend" / "thema-a.master"
    monkeypatch.setattr(modi, "lesen", lambda: {"thema-a": modi.Profil()})
    monkeypatch.setattr(paare, "lesen", lambda: [paare.Paar("thema-a", THREAD, laufend)])

    thema, _ = kurz._themen(repo)
    assert not thema[0].besitz_bestaetigt

    marke.parent.mkdir(parents=True)
    marke.write_text("  \n", encoding="utf-8")
    thema, _ = kurz._themen(repo)
    assert not thema[0].besitz_bestaetigt


def test_wartemeldung_und_rollentexte_fliessen_in_themenzeile_ein():
    profil = modi.Profil(master="claude", worker="codex")
    thema = kurz.Thema("thema-a", profil, "claude", None, "claude")
    meldung = wartet.Meldung("thema-a", "Codex-Prüfung", JETZT)

    zeile = um._thema_zeile(thema, False, sitzungen=(), wechsel=(), wartemeldungen=(meldung,), jetzt=JETZT)

    assert zeile.wartet_auf.startswith("Wartet worauf: thema-a: Codex-Prüfung")
    assert zeile.pruefer.startswith("Codex")
    assert zeile.ausfuehrer.startswith("Codex")


class _SitzungsOrdner:
    """Kleiner Dateisystemersatz; nur ein registrierter Sitzungsstatus wird geliefert."""

    def __init__(self, sitzungen):
        self.sitzungen = sitzungen

    def is_dir(self):
        return True

    def glob(self, _muster):
        from pathlib import Path
        return [Path(f"{s.werkzeug}-{s.kennung}.json") for s in self.sitzungen]
