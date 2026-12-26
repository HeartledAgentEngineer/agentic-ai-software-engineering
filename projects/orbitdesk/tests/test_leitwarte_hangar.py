"""#98: Datenquellen der Hangar-Ansicht (gelandete PRs, Kontingente) und Start nur mit der Weboberfläche."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from orbitdesk import leitwarte_daten as ld, leitwarte_start, leitwarte_ui

REPO = Path("repo")
GEMERGT = [
    {"number": 95, "title": "OrbitDesk Web per Klick", "headRefName": "feat/orbitdesk-app-fenster",
     "mergedAt": "2026-12-15T23:10:00Z", "url": "https://github.com/x/y/pull/95"},
    {"number": 90, "title": "Echo", "headRefName": "fix/personal-ai-echo", "mergedAt": "2026-12-15T10:00:00Z",
     "url": "javascript:alert(1)"},
]


@pytest.fixture(autouse=True)
def _leerer_cache():
    ld._cache.clear()
    yield
    ld._cache.clear()


def _runner(aufrufe):
    def lauf(befehl, cwd):
        aufrufe.append(befehl)
        if befehl[:2] == ["git", "worktree"]:
            return ""
        if befehl[:2] == ["gh", "pr"] and "merged" in befehl:
            return json.dumps(GEMERGT)
        return "[]"
    return lauf


def test_gelandet_liest_gemergte_prs_mit_eigenem_cache_schluessel():
    aufrufe = []
    daten = ld.gelandet_lesen(REPO, _runner(aufrufe))
    assert [d["nummer"] for d in daten] == [95, 90]
    assert daten[0] == {"nummer": 95, "titel": "OrbitDesk Web per Klick", "branch": "feat/orbitdesk-app-fenster",
                        "gemergt": "2026-12-15T23:10:00Z", "projekt": "orbitdesk",
                        "url": "https://github.com/x/y/pull/95"}
    assert daten[1]["url"] == ""                                  # nur echte GitHub-Links
    assert aufrufe[0][:5] == ["gh", "pr", "list", "--state", "merged"]
    ld.prs_lesen(REPO, _runner(aufrufe))                          # offene PRs nicht aus dem Merged-Cache
    assert aufrufe[-1][:5] == ["gh", "pr", "list", "--state", "open"]


def test_ci_zustand_aus_dem_rollup():
    assert ld.ci_zustand(None) == "" and ld.ci_zustand([]) == ""
    assert ld.ci_zustand([{"status": "COMPLETED", "conclusion": "SUCCESS"},
                          {"status": "COMPLETED", "conclusion": "SKIPPED"}]) == "gruen"
    assert ld.ci_zustand([{"status": "IN_PROGRESS", "conclusion": ""},
                          {"status": "COMPLETED", "conclusion": "SUCCESS"}]) == "laeuft"
    assert ld.ci_zustand([{"state": "PENDING"}]) == "laeuft"
    assert ld.ci_zustand([{"status": "COMPLETED", "conclusion": "FAILURE"},
                          {"status": "IN_PROGRESS"}]) == "rot"
    assert ld.ci_zustand([{"state": "ERROR"}]) == "rot"


def test_prs_tragen_den_ci_stand():
    roh = [{"number": 5, "title": "t", "headRefName": "feat/orbitdesk-x", "isDraft": False, "updatedAt": "",
            "url": "https://github.com/a/b/pull/5", "statusCheckRollup": [{"status": "COMPLETED", "conclusion": "SUCCESS"}]}]
    aufrufe = []

    def lauf(befehl, cwd):
        aufrufe.append(befehl)
        return json.dumps(roh)
    assert ld.prs_lesen(REPO, lauf)[0]["ci"] == "gruen"
    assert "statusCheckRollup" in aufrufe[0][-1]


def test_kontingente_aus_der_kaskade():
    reset = datetime(2026, 12, 20, 22, 0, tzinfo=timezone.utc)
    staende = {"claude": SimpleNamespace(harness="claude", zustand="unbekannt", grund="Messung fehlt",
                                         max_prozent=None, reset=None),
               "codex": SimpleNamespace(harness="codex", zustand="limit", grund="Woche >= 95 %",
                                        max_prozent=100.0, reset=reset)}
    assert ld.kontingente_lesen(lambda: staende) == [
        {"harness": "claude", "zustand": "UNBEKANNT", "prozent": None, "reset": "", "grund": "Messung fehlt"},
        {"harness": "codex", "zustand": "LIMIT", "prozent": 100.0, "reset": reset.isoformat(),
         "grund": "Woche >= 95 %"},
    ]


def test_board_mit_gelandet_und_kontingenten_sensibles_bleibt_aussen():
    aufrufe = []
    b = ld.board_daten(REPO, themen_fn=lambda: [], runner=_runner(aufrufe), wechsel_fn=lambda: [],
                       kontingent_fn=lambda: [{"harness": "hermes", "zustand": "FREI"}], gelandet=True)
    assert [g["nummer"] for g in b["gelandet"]] == [95]          # personal-ai ist sensibel
    assert b["sensibel_anzahl"] == 1
    assert b["kontingente"] == [{"harness": "hermes", "zustand": "FREI"}]
    assert b["fehler"] == []


def test_board_ohne_neue_quellen_bleibt_wie_bisher():
    aufrufe = []
    b = ld.board_daten(REPO, themen_fn=lambda: [], runner=_runner(aufrufe), wechsel_fn=lambda: [])
    assert b["gelandet"] == [] and b["kontingente"] == []
    assert not any("merged" in a for a in aufrufe)


def test_kaputte_kontingentquelle_leert_das_board_nicht():
    def kaputt():
        raise RuntimeError("Messung weg")
    b = ld.board_daten(REPO, themen_fn=lambda: [], runner=_runner([]), wechsel_fn=lambda: [], kontingent_fn=kaputt)
    assert b["kontingente"] == [] and b["fehler"] == ["kontingente: RuntimeError"]


def test_start_skript_oeffnet_nur_die_weboberflaeche():
    cmd = (Path(__file__).resolve().parents[1] / "orbitdesk.cmd").read_text(encoding="utf-8")
    assert "-m orbitdesk.leitwarte_start" in cmd
    assert "-m orbitdesk.uebersicht" not in cmd
    assert "-m orbitdesk.leiste" in cmd                     # Tray startet weiter
    assert r"cli\s+web\b" in cmd                                 # Alt-Webserver beim Neustart mitbeenden (#138)


def test_main_meldet_ergebnis(monkeypatch, capsys):
    monkeypatch.setattr(leitwarte_start, "oeffnen", lambda: leitwarte_start.Ergebnis(True, "OrbitDesk Web geöffnet."))
    assert leitwarte_start.main() == 0 and "geöffnet" in capsys.readouterr().out
    monkeypatch.setattr(leitwarte_start, "oeffnen", lambda: leitwarte_start.Ergebnis(False, "Server startet nicht."))
    assert leitwarte_start.main() == 1


def test_hangar_seite_hat_die_bereiche():
    html = leitwarte_ui.render_html()
    for kennung in ("orbit", "energie", "baum", "dock", "sp-auftraege", "sp-flug", "sp-schild", "sp-gelandet",
                    "orbi-liste", "orbi-form"):
        assert f'id="{kennung}"' in html
    js = leitwarte_ui.render_js()
    assert "document.hidden" in js                                # Animation ruht im Hintergrund
    assert "ohneTreibstoff" in js and "kontingente" in js and "gelandet" in js
    assert 'id="schnell"' in html and "Welche Chats arbeiten gerade?" in html     # Schnellknöpfe an Orbi
    # Hangarhalle: Plasmafeld im Tor (= CI-Schild), Start-/Landeprozedur, Pult, anhaltbarer Probeflug
    for teil in ("feldZeichnen", "halleZeichnen", "pultZeichnen", "FELD_AUS", "FELD_EIN", "probeflug"):
        assert teil in js, teil


def test_abos_und_kosten_uebernehmen_1_zu_1_alte_app(tmp_path):
    from orbitdesk import kosten_budget, uebersicht_modell as um

    snap = SimpleNamespace(abos=(
        um.Abo("Claude", (
            um.Balken("Claude", "5h", 42, "42 % verbraucht", "#f0905f", "Reset in 2 h", True),
            um.Balken("Claude", "Woche", 68, "68 % verbraucht", "#f0905f", "Reset in 4 d", True),
        ), "gemessen 05:50", None, None),
        um.Abo("Gemini", (
            um.Balken("Gemini", "Gemini 5h", 15, "15 % verbraucht", "#5fb0ff", "", True),
            um.Balken("Gemini", "Gemini Woche", 30, "30 % verbraucht", "#5fb0ff", "", True),
            um.Balken("Gemini", "GPT/Claude 5h", 10, "10 % verbraucht", "#5fb0ff", "", True),
        ), "gemessen 05:50", None, None),
    ))
    abos = ld.abos_lesen(lambda: snap)
    assert [a["name"] for a in abos] == ["Claude", "Antigravity"]
    assert [b["fenster"] for b in abos[0]["balken"]] == ["5h", "Woche"]
    assert [b["fenster"] for b in abos[1]["balken"]] == ["Gemini 5h", "Gemini Woche", "GPT/Claude 5h"]

    kosten_budget.verbrauch_buchen(
        "orbitdesk", modell="deepseek-v4.1-flash", input_tokens=100_000, output_tokens=50_000, basis=tmp_path
    )
    kosten_budget.verbrauch_buchen(
        "personal-ai-agent", modell="deepseek-v4.1-flash", input_tokens=200_000, output_tokens=50_000, basis=tmp_path
    )
    k = ld.kosten_lesen(tmp_path)
    assert [p["thema"] for p in k["je_projekt"]] == ["orbitdesk"]
    assert k["sensibel_usd"] > 0 and k["gesamt_usd"] > k["je_projekt"][0]["kosten_usd"]
    assert "deepseek-v4.1-flash" in k["je_modell"]


def test_github_sprache_und_detailkarte_im_glaspult():
    html = leitwarte_ui.render_html()
    for begriff in (
        "Kontingente (5h / Woche / API-Kosten)",
        "Angefangen · noch kein Pull Request",
        "Vor der Landung · Pull Request offen",
        "Noch aufzuräumen",
        "Orbi (Superagent)",
        'id="detailkarte"',
        'id="kurzinfo"',
    ):
        assert begriff in html, begriff
    for veraltet in ("Schildcheck", "Bordcomputer"):
        assert veraltet not in html
