"""Lokale Integrationsprobe vom Claude-Vorlauf bis zur Codex-Quittung."""
import json
from dataclasses import replace
from datetime import timedelta

import pytest

from orbitdesk import (
    anzeige, assistent, assistent_vorgaenge as av, automatik, claude_vorlauf, codex_senden,
)

from test_automatik_assistent import FULL_HEAD, KURZ, _git, _nach_versand, _rollout
from test_claude_vorlauf import JETZT, SESSION, THREAD, _messung, _paar, _setup


@pytest.mark.parametrize("ausloeser", [0, 1], ids=["5h", "Woche"])
def test_vorlauf_und_limitwechsel_bis_zur_quittung(tmp_path, monkeypatch, ausloeser):
    leser = automatik.uebergabepunkt
    kopf_hash = automatik.kopf_hash
    repo, _ = _setup(tmp_path, monkeypatch)
    monkeypatch.setattr(anzeige, "schwelle", lambda: 95)
    monkeypatch.setenv("ORBITDESK_CODEX", "C:/werkzeuge/codex.exe")
    monkeypatch.setenv("ORBITDESK_CODEX_SESSIONS", str(tmp_path / "codex"))
    aufrufe = []
    monkeypatch.setattr(codex_senden, "_transport", lambda args, timeout: aufrufe.append(args) or 0)
    messung = _messung()
    fenster = tuple(replace(fenster, prozent=93 if index == ausloeser else 45)
                    for index, fenster in enumerate(messung.claude.fenster))
    frueh = replace(messung, claude=replace(messung.claude, fenster=fenster))
    monkeypatch.setattr(claude_vorlauf.signale, "claude_lesen", lambda **_kw: frueh.claude)
    paar = _paar()
    datei = repo / paar.laufend

    assert len(claude_vorlauf.vorbereiten(JETZT, repo=repo, messung=frueh, schwelle=95, an=True)) == 1
    signal = claude_vorlauf.signalpfad(SESSION)
    ereignis = json.dumps({"hook_event_name": "FileChanged", "session_id": SESSION,
                           "file_path": str(signal)}).encode()
    assert claude_vorlauf.weckanspruch(ereignis, repo=repo, jetzt=JETZT)
    assert claude_vorlauf.weckanspruch(ereignis, repo=repo, jetzt=JETZT) is None
    assert datei.read_text(encoding="utf-8").startswith("Übergabebereit: nein")

    monkeypatch.setattr(automatik, "uebergabepunkt", leser)
    monkeypatch.setattr(automatik, "kopf_hash", kopf_hash)
    jetzt = JETZT + timedelta(minutes=1)
    voll = automatik.Messung(
        replace(frueh.claude, stand=jetzt, fenster=tuple(
            replace(fenster, prozent=100) if index == ausloeser else fenster
            for index, fenster in enumerate(frueh.claude.fenster))),
        replace(frueh.codex, stand=jetzt),
    )

    def wechsel_takt(zeit):
        return automatik.lauf(jetzt=zeit, repo=repo, messung=voll, paare_liste=[paar],
                              schwelle=95, an=True, vorgangsliste=[], weg=anzeige.WEG_ASSISTENT,
                              git=_git, head=FULL_HEAD, warte=lambda _: None)

    assert av.lesen() == [] and aufrufe == []

    # Modellantwort als Testattrappe: Nur der abgebende Chat schreibt den Punkt.
    datei.write_text(f"Übergabebereit: ja · {JETZT.isoformat()} · {KURZ}\n# Teststand\n",
                     encoding="utf-8")
    wechsel_takt(jetzt)
    vorgang, = av.lesen()
    assert vorgang.phase == "gesendet"
    assert len(aufrufe) == 1 and "--resume" in aufrufe[0]
    assert aufrufe[0][aufrufe[0].index("--thread") + 1] == THREAD
    assert av.automatik_bestaetigen(vorgang.id, repo) is None

    _rollout(f"ACK {vorgang.id}", _nach_versand(vorgang))
    assistent.fortsetzen(vorgang.id, repo=repo, jetzt=jetzt + timedelta(seconds=2), git=_git)
    assert av.finden(vorgang.id).phase == "bestaetigt"
    assert len(aufrufe) == 1
