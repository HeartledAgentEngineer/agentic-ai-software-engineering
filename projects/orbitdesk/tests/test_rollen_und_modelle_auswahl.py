"""Tests für vollständige Harness- und Modellauswahl (Master, Prüfer, Ausführer/Modell, v0.7.15)."""
from __future__ import annotations

import pytest

from orbitdesk import cli, modi, pruefer_wahl, rollen_anzeige


THEMA = "engineering"


def test_pruefer_wahl_erlaubt_alle_harnesse_und_modellkennungen(umgebung, capsys):
    for wert in ("agy", "claude", "agy:gemini-4-neon-high", "codex:gpt-6-luna", "claude:opus"):
        assert pruefer_wahl.setzen(THEMA, wert) is True
        assert pruefer_wahl.wahl(THEMA) == wert

    # CLI pruefer-setzen + profil dürfen bei <provider>:<modell> keinen KeyError werfen
    assert cli.main(["pruefer-setzen", THEMA, "agy:gemini-4-neon-high"]) == 0
    out = capsys.readouterr().out
    assert "Antigravity · Gemini 4 Neon (High)" in out

    umgebung.marke_setzen("codex 2026-11-20T12:00:00+00:00 modus engineering")
    assert cli.main(["profil", THEMA]) == 0
    prof_out = capsys.readouterr().out
    assert "Prüfer Antigravity · Gemini 4 Neon (High)" in prof_out

    # Unzulässige Werte bleiben blockiert (inkl. Hermes mit fremdem Modell)
    for kaputt in ("gpt", "hermes:gpt-6-luna", "agy:", "agy:bad\nline"):
        with pytest.raises(pruefer_wahl.PrueferWahlFehler, match="Unbekannter Prüfer"):
            pruefer_wahl.setzen(THEMA, kaputt)


def test_rollen_anzeige_loest_agy_claude_und_modell_pruefer_auf():
    m, p, a = rollen_anzeige.aufloesen(
        modi.Profil("agy", "agy", "gemini-4-neon-high"),
        "1", "agy", "agy:gemini-4-neon-high", "protokoll", "agy",
    )
    assert "Antigravity" in m
    assert p == "Antigravity · Gemini 4 Neon (High) (gewählt) – gleiche Familie wie Master"
    assert a == "Antigravity · gemini-4-neon-high"
    assert rollen_anzeige.gleiche_familie("agy", "agy:gemini-4-neon-high", "protokoll") is True
    assert rollen_anzeige.gleiche_familie("codex", "agy:gemini-4-neon-high", "protokoll") is False


def test_modi_erlaubt_antigravity_modelle_und_lehnt_unbekannte_ab(umgebung):
    modi.worker_setzen(THEMA, "agy", repo=umgebung.repo)
    for modell_id in ("gemini-4-neon-high", "gemini-4-neon-xhigh", "gemini-4-hydrogen-high",
                      "claude-opus-5-5-high", "claude-sonnet-5-5-low", "gpt-oss-120b-medium",
                      "gemini-3.8-flash"):
        prof = modi.modell_setzen(THEMA, modell_id, repo=umgebung.repo)
        assert prof.worker == "agy" and prof.modell == modell_id

    with pytest.raises(modi.ModusFehler, match="Antigravity-Katalog"):
        modi.modell_setzen(THEMA, "unbekanntes-modell", repo=umgebung.repo)

