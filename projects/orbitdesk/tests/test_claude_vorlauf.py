from __future__ import annotations

import json
import hashlib
from datetime import datetime, timedelta, timezone

from orbitdesk import (anzeige, auftraege, automatik, besitz, chat_register, chat_zuordnung,
                             claude_vorlauf, claude_vorlauf_registrierung, paare, signale, status)

JETZT = datetime(2026, 11, 20, 10, 0, tzinfo=timezone.utc)
RESET = JETZT + timedelta(hours=2)
SESSION = "11111111-2222-4333-8444-555555555555"
THREAD = "016bccde-1234-7000-8000-000000000001"


def _messung():
    claude = signale.Kontingent("Claude", (
        signale.Fenster("5h", 93, RESET), signale.Fenster("Woche", 40, RESET)), stand=JETZT)
    codex = signale.Kontingent("Codex", (
        signale.Fenster("5h", 5, RESET), signale.Fenster("Woche", 5, RESET)), stand=JETZT)
    return automatik.Messung(claude, codex)


def _paar():
    return paare.Paar("engineering", THREAD, paare.laufend_bilden("engineering"), True)


def _registrierung():
    chat = chat_register.Chat("claude", SESSION, "", "", JETZT, "claude-cli")
    return chat_register.Ergebnis((chat,), {quelle: "ok" for quelle in chat_register.QUELLEN})


def _setup(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    laufend = repo / _paar().laufend
    laufend.parent.mkdir(parents=True)
    laufend.write_text("Übergabebereit: nein · 2026-11-20T09:00:00+00:00 · abcdef1\n", encoding="utf-8")
    daten = tmp_path.parent / ("d" + hashlib.sha256(str(tmp_path).encode()).hexdigest()[:6])
    monkeypatch.setenv("ORBITDESK_DATEN", str(daten))
    monkeypatch.setenv("ORBITDESK_REPO", str(repo))
    paare.setzen("engineering", THREAD, paare.laufend_bilden("engineering"), aktiv=True)
    besitz.schreiben(besitz.pfad(repo, _paar().laufend), f"claude {JETZT.isoformat()}")
    mapping = {f"claude:{SESSION}": "engineering"}
    chat_zuordnung._zuordnung_schreiben(mapping)
    monkeypatch.setattr(automatik, "kopf_hash", lambda _repo: "abcdef123456789")
    monkeypatch.setattr(automatik, "uebergabepunkt", lambda *_args, **_kw: (False, automatik.STATUS_UEBERGABEPUNKT))
    monkeypatch.setattr(claude_vorlauf.chat_register, "lesen", lambda **_kw: _registrierung())
    monkeypatch.setattr(anzeige, "automatik_an", lambda: True)
    monkeypatch.setattr(claude_vorlauf.signale, "claude_lesen", lambda **_kw: _messung().claude)
    monkeypatch.setattr(claude_vorlauf.signale, "codex_lesen", lambda **_kw: _messung().codex)
    status.schreiben("claude", SESSION, status.RUHT, "Stop", JETZT)
    assert claude_vorlauf._sitzung_ruht(SESSION)
    assert claude_vorlauf_registrierung._repo_pfad(str(repo), repo) == repo.resolve()
    assert chat_zuordnung.zuordnung_lesen() == mapping
    assert paare.lesen() == [_paar()]
    paar_pruef, master_pruef = claude_vorlauf_registrierung.modi._paar_pruefen(
        "engineering", repo, laufend=_paar().laufend)
    assert paar_pruef == _paar() and master_pruef is not None
    assert claude_vorlauf_registrierung.modi._besitzer_lesen(master_pruef) == "claude"
    assert claude_vorlauf._quelle_pruefen("engineering", mapping, _registrierung()) == SESSION
    assert claude_vorlauf._claude_besitz_bestaetigt(repo, _paar())
    assert automatik.vorlauf_fenster(_messung(), 90, JETZT) == ("5h",)
    assert claude_vorlauf._kandidat("engineering", _paar(), SESSION, "5h", _messung(), 90, JETZT, repo) is not None
    event = json.dumps({"hook_event_name": "SessionStart", "session_id": SESSION,
                        "source": "startup", "cwd": str(repo)}).encode()
    assert claude_vorlauf_registrierung.registrieren(event, repo=repo) is not None
    return repo, mapping


def test_vorlauf_legt_einen_deterministischen_auftrag_am_stabilen_watchpfad_ab(tmp_path, monkeypatch):
    repo, mapping = _setup(tmp_path, monkeypatch)
    paar = _paar()

    erste = claude_vorlauf.vorbereiten(
        JETZT, repo=repo, paar_liste=[paar], messung=_messung(), schwelle=90, an=True,
        mapping=mapping, registrierung=_registrierung())
    zweite = claude_vorlauf.vorbereiten(
        JETZT, repo=repo, paar_liste=[paar], messung=_messung(), schwelle=90, an=True,
        mapping=mapping, registrierung=_registrierung())

    assert len(erste) == 1 and zweite == []
    assert (auftraege.ordner(SESSION) / f"{erste[0]}.json").is_file()
    watcher = claude_vorlauf.signalpfad(SESSION)
    signal = json.loads(watcher.read_text("utf-8"))
    assert set(signal) == claude_vorlauf.DATEI_FELDER
    assert signal["status"] == "abgelegt" and signal["sitzung"] == SESSION
    assert (repo / ".hermes" / "plans" / f"claude-vorlauf-{erste[0]}.md").is_file()


def test_vorlauf_verlangt_eindeutige_bestaetigte_cli_zuordnung(tmp_path, monkeypatch):
    repo, _ = _setup(tmp_path, monkeypatch)
    mapping = {f"claude:{SESSION}": "engineering",
               "claude:aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee": "engineering"}
    chat_zuordnung._zuordnung_schreiben(mapping)

    assert claude_vorlauf.vorbereiten(
        JETZT, repo=repo, paar_liste=[_paar()], messung=_messung(), schwelle=90, an=True,
        mapping=mapping, registrierung=_registrierung()) == []


def test_vorlauf_legt_bei_aktivem_chat_nur_mailbox_auftrag_ab_ohne_wecksignal(tmp_path, monkeypatch):
    repo, mapping = _setup(tmp_path, monkeypatch)
    status.schreiben("claude", SESSION, status.ARBEITET, "PostToolUse", JETZT)

    assert claude_vorlauf.vorbereiten(
        JETZT, repo=repo, paar_liste=[_paar()], messung=_messung(), schwelle=90, an=True,
        mapping=mapping, registrierung=_registrierung()) == []
    assert list(auftraege.ordner(SESSION).glob("*.json"))
    assert json.loads(claude_vorlauf.signalpfad(SESSION).read_text("utf-8"))["registered"] is True


def test_vorlauf_aktiviert_spaeter_aus_dem_mailboxdatensatz_ohne_doppelauftrag(tmp_path, monkeypatch):
    repo, mapping = _setup(tmp_path, monkeypatch)
    status.datei("claude", SESSION).unlink()
    paar = _paar()
    erster = claude_vorlauf.vorbereiten(
        JETZT, repo=repo, paar_liste=[paar], messung=_messung(), schwelle=90, an=True,
        mapping=mapping, registrierung=_registrierung())
    signal = claude_vorlauf.signalpfad(SESSION)
    assert erster == []  # Unbekannter Status: nur Mailbox, kein Modellweckversuch.
    assert json.loads(signal.read_text("utf-8"))["registered"] is True
    auftragsdateien = [p for p in auftraege.ordner(SESSION).glob("prep-*.json")
                       if not p.name.endswith(".state.json")]
    assert len(auftragsdateien) == 1

    status.schreiben("claude", SESSION, status.RUHT, "Stop", JETZT)
    zweiter = claude_vorlauf.vorbereiten(
        JETZT, repo=repo, paar_liste=[paar], messung=_messung(), schwelle=90, an=True,
        mapping=mapping, registrierung=_registrierung())
    assert len(zweiter) == 1 and zweiter[0] == auftragsdateien[0].stem
    assert len([p for p in auftraege.ordner(SESSION).glob("prep-*.json")
                if not p.name.endswith(".state.json")]) == 1


def test_filechanged_signal_wird_nur_einmal_und_nach_revalidierung_geclaimt(tmp_path, monkeypatch):
    repo, mapping = _setup(tmp_path, monkeypatch)
    paar = _paar()
    monkeypatch.setattr(claude_vorlauf.paare, "aktive", lambda: [paar])
    watcher = claude_vorlauf.signalpfad(SESSION)
    ids = claude_vorlauf.vorbereiten(
        JETZT, repo=repo, paar_liste=[paar], messung=_messung(), schwelle=90, an=True,
        mapping=mapping, registrierung=_registrierung())
    assert len(ids) == 1
    inhalt = json.loads(watcher.read_text("utf-8"))
    status = claude_vorlauf._statuspfad(SESSION, inhalt["id"])
    status.parent.mkdir(parents=True, exist_ok=True)
    status.write_text(json.dumps(inhalt), encoding="utf-8")
    ereignis = json.dumps({"hook_event_name": "FileChanged", "session_id": SESSION,
                           "file_path": str(watcher)}).encode()

    assert claude_vorlauf.weckanspruch(ereignis, registrierung=_registrierung(), jetzt=JETZT,
                                       repo=repo, mapping=mapping) == inhalt["id"]
    assert claude_vorlauf.weckanspruch(ereignis, registrierung=_registrierung(), jetzt=JETZT,
                                       repo=repo, mapping=mapping) is None
    assert json.loads(status.read_text("utf-8"))["status"] == "weckversuch"


def test_falscher_filechanged_pfad_oder_quellbesitz_loest_nicht(tmp_path, monkeypatch):
    repo, mapping = _setup(tmp_path, monkeypatch)
    watcher = claude_vorlauf.signalpfad(SESSION)
    ids = claude_vorlauf.vorbereiten(
        JETZT, repo=repo, paar_liste=[_paar()], messung=_messung(), schwelle=90, an=True,
        mapping=mapping, registrierung=_registrierung())
    assert len(ids) == 1
    inhalt = json.loads(watcher.read_text("utf-8"))
    ereignis = json.dumps({"hook_event_name": "FileChanged", "session_id": SESSION,
                           "file_path": str(watcher) + ".other"}).encode()

    assert claude_vorlauf.weckanspruch(ereignis, registrierung=_registrierung(), jetzt=JETZT,
                                       repo=repo, mapping=mapping) is None
    besitz.schreiben(besitz.pfad(repo, _paar().laufend), "codex other 2026-11-20T10:00:00+00:00")
    ereignis = json.dumps({"hook_event_name": "FileChanged", "session_id": SESSION,
                           "file_path": str(watcher)}).encode()
    assert claude_vorlauf.weckanspruch(ereignis, registrierung=_registrierung(), jetzt=JETZT,
                                       repo=repo, mapping=mapping) is None
