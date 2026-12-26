"""Tests: Master folgt der aktiven Sitzung (Issue #265)."""
import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from orbitdesk import anzeige, assistent_vorgaenge as av, master_folgt as mf, modi, protokoll

THEMA = "orbitdesk"
JETZT = datetime(2026, 12, 14, 19, 0, tzinfo=timezone.utc)


@pytest.fixture
def umgebung(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    monkeypatch.setenv("ORBITDESK_DATEN", str(tmp_path / "daten"))
    monkeypatch.setenv("ORBITDESK_REPO", str(repo))
    modi.thema_anlegen(THEMA, "claude", repo=repo)
    anzeige.master_folgt_setzen(True)
    return repo


def _sitzung(werkzeug="codex", zustand="arbeitet", sekunden_alt=10, thema=THEMA):
    return SimpleNamespace(werkzeug=werkzeug, kennung="a" * 8, thema=thema, zustand=zustand,
                           zeit=JETZT - timedelta(seconds=sekunden_alt))


def _protokoll_zeilen():
    return [json.loads(z) for z in protokoll.datei().read_text(encoding="utf-8").splitlines()]


def test_kandidat_nur_frisches_arbeiten():
    assert mf.kandidat(THEMA, [_sitzung()], JETZT).werkzeug == "codex"
    assert mf.kandidat(THEMA, [_sitzung(zustand="ruht")], JETZT) is None
    assert mf.kandidat(THEMA, [_sitzung(sekunden_alt=400)], JETZT) is None


def test_kandidat_mehrere_werkzeuge_ist_unklar():
    assert mf.kandidat(THEMA, [_sitzung("codex"), _sitzung("claude")], JETZT) is None
    neueste = mf.kandidat(THEMA, [_sitzung("codex", sekunden_alt=30), _sitzung("codex", sekunden_alt=5)], JETZT)
    assert neueste.zeit == JETZT - timedelta(seconds=5)


def test_anwenden_schaltet_und_protokolliert(umgebung):
    gewechselt = mf.anwenden(JETZT, [_sitzung()], repo=umgebung)
    assert gewechselt == [(THEMA, "claude", "codex")]
    assert modi.profil(THEMA).master == "codex"
    assert any(z["entscheidung"] == "master_folgt" and z["thema"] == THEMA for z in _protokoll_zeilen())
    notiz = json.loads(mf.notiz_datei().read_text(encoding="utf-8"))
    assert notiz[THEMA]["alt"] == "claude" and notiz[THEMA]["neu"] == "codex"


def test_ohne_einstellung_kein_wechsel(umgebung):
    anzeige.master_folgt_setzen(False)
    assert mf.anwenden(JETZT, [_sitzung()], repo=umgebung) == []
    assert modi.profil(THEMA).master == "claude"


def test_sensibles_thema_bleibt(umgebung, monkeypatch):
    monkeypatch.setattr(anzeige, "sensible_themen_lesen", lambda datei=None: (THEMA,))
    assert mf.anwenden(JETZT, [_sitzung()], repo=umgebung) == []
    assert modi.profil(THEMA).master == "claude"


def test_offener_wechsel_blockiert(umgebung):
    av.aendern(lambda alt: [*alt, av.Vorgang(
        id="20261214T190000Z-blocker", thema=THEMA, ziel="hermes", von="claude", phase="gesendet",
        zeit=JETZT.isoformat(), vorzustand_profil={}, vorzustand_marke="",
    )])
    assert mf.anwenden(JETZT, [_sitzung()], repo=umgebung) == []
    assert modi.profil(THEMA).master == "claude"


def test_gleicher_master_ist_noop(umgebung):
    assert mf.anwenden(JETZT, [_sitzung("claude")], repo=umgebung) == []
    assert modi.profil(THEMA).master == "claude"
    assert not mf.notiz_datei().exists()


def test_rueckgaengig_stellt_alt_her(umgebung):
    mf.anwenden(JETZT, [_sitzung()], repo=umgebung)
    assert mf.rueckgaengig(THEMA) == "ok"
    assert modi.profil(THEMA).master == "claude"


def test_rueckgaengig_verweigert_nach_manuellem_wechsel(umgebung):
    mf.anwenden(JETZT, [_sitzung()], repo=umgebung)
    modi.master_setzen(THEMA, "hermes", repo=umgebung)
    assert mf.rueckgaengig(THEMA) != "ok"
    assert modi.profil(THEMA).master == "hermes"


def test_rueckgaengig_verweigert_bei_veralteter_notiz(umgebung):
    mf.anwenden(JETZT, [_sitzung()], repo=umgebung)
    daten = json.loads(mf.notiz_datei().read_text(encoding="utf-8"))
    daten[THEMA]["profil_sha"] = "0" * 64
    mf.notiz_datei().write_text(json.dumps(daten), encoding="utf-8")
    assert mf.rueckgaengig(THEMA) != "ok"
    assert modi.profil(THEMA).master == "codex"
