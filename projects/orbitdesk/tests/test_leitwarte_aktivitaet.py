"""#120: Tätigkeit je Chat aus dem Ende des Sitzungsprotokolls – nur Werkzeugnamen, nie Inhalte."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from orbitdesk import leitwarte_aktivitaet as la


def _claude(*eintraege) -> list[dict]:
    return [{"type": typ, "message": {"role": typ, "content": bloecke}} for typ, bloecke in eintraege]


def _schreiben(pfad: Path, zeilen) -> Path:
    pfad.write_text("\n".join(json.dumps(z) for z in zeilen) + "\n", encoding="utf-8")
    return pfad


@pytest.mark.parametrize("name, befehl, art", [
    ("Grep", "", "suchen"), ("Read", "", "suchen"), ("Edit", "", "schreiben"), ("Write", "", "schreiben"),
    ("TodoWrite", "", "planen"), ("WebSearch", "", "recherche"), ("Agent", "", "delegieren"),
    ("Bash", "python -m pytest -q", "testen"), ("Bash", "git status", "befehl"), ("shell", "npm run test", "testen"),
    ("apply_patch", "", "schreiben"), ("update_plan", "", "planen"), ("mcp__github__list_prs", "", "werkzeug"),
])
def test_einordnen(name, befehl, art):
    assert la.einordnen(name, befehl)["art"] == art


def test_mcp_werkzeug_kurz_benannt():
    assert la.einordnen("mcp__github__list_prs")["text"] == "nutzt list_prs"


def test_claude_letztes_werkzeug_und_testlauf(tmp_path):
    datei = _schreiben(tmp_path / "s.jsonl", _claude(
        ("user", [{"type": "text", "text": "Bitte prüfen"}]),
        ("assistant", [{"type": "text", "text": "Ich teste."},
                       {"type": "tool_use", "name": "Bash", "input": {"command": "python -m pytest tests -q"}}]),
    ))
    assert la.letzte_taetigkeit(datei) == {"art": "testen", "text": "testet"}


def test_claude_werkzeugrueckgabe_und_fertig(tmp_path):
    rueck = _schreiben(tmp_path / "a.jsonl", _claude(
        ("assistant", [{"type": "tool_use", "name": "Grep", "input": {"pattern": "x"}}]),
        ("user", [{"type": "tool_result", "content": "geheimer Treffer"}]),
    ))
    assert la.letzte_taetigkeit(rueck)["art"] == "auswerten"
    fertig = _schreiben(tmp_path / "b.jsonl", _claude(("assistant", [{"type": "text", "text": "Fertig."}])))
    assert la.letzte_taetigkeit(fertig)["art"] == "wartet"


def test_codex_protokoll(tmp_path):
    datei = _schreiben(tmp_path / "rollout-x.jsonl", [
        {"type": "response_item", "payload": {"type": "reasoning"}},
        {"type": "response_item", "payload": {"type": "function_call", "name": "shell",
                                              "arguments": json.dumps({"command": ["bash", "-lc", "pytest -q"]})}},
    ])
    assert la.letzte_taetigkeit(datei)["art"] == "testen"
    _schreiben(datei, [{"type": "response_item", "payload": {"type": "custom_tool_call", "name": "apply_patch"}}])
    assert la.letzte_taetigkeit(datei)["art"] == "schreiben"


def test_ausgabe_enthaelt_nie_inhalte(tmp_path):
    datei = _schreiben(tmp_path / "s.jsonl", _claude(
        ("assistant", [{"type": "tool_use", "name": "Bash", "input": {"command": "cat geheim.txt && pytest"}}]),
    ))
    text = json.dumps(la.letzte_taetigkeit(datei))
    assert "geheim" not in text and "cat" not in text


def test_nur_ende_der_datei_und_kaputte_zeilen(tmp_path, monkeypatch):
    monkeypatch.setattr(la, "ENDE_BYTES", 400)
    zeilen = [json.dumps(z) for z in _claude(("assistant", [{"type": "tool_use", "name": "Edit", "input": {}}]))]
    datei = tmp_path / "gross.jsonl"
    datei.write_text("x" * 5000 + "\n{kaputt\n" + "\n".join(zeilen) + "\n", encoding="utf-8")
    assert la.letzte_taetigkeit(datei)["art"] == "schreiben"
    assert la.letzte_taetigkeit(tmp_path / "fehlt.jsonl") is None


def test_aktivitaeten_ohne_sensible_themen_und_mit_rueckfall(tmp_path, monkeypatch):
    monkeypatch.setattr(la, "HERMES_KOSTEN", tmp_path / "kosten.jsonl")
    datei = _schreiben(tmp_path / "s.jsonl", _claude(("assistant", [{"type": "tool_use", "name": "Grep"}])))
    rechnende = [
        {"thema": "orbitdesk", "harness": "Claude", "session_id": "abc", "detail": "Session aktiv", "zeit": "z1"},
        {"thema": "personal-ai-agent", "harness": "Claude", "session_id": "geheim", "detail": ""},
        {"thema": "typefree", "harness": "Antigravity", "session_id": "x", "detail": "Führt Edit aus"},
        {"thema": "", "harness": "Codex", "session_id": "y"},
    ]
    erg = la.aktivitaeten(lambda: rechnende, lambda h, s: datei if s == "abc" else None)
    assert [(a["thema"], a["art"]) for a in erg] == [("orbitdesk", "suchen"), ("typefree", "schreiben")]


def test_protokoll_finden_lehnt_fremde_kennungen_ab():
    assert la.protokoll_finden("Claude", "../../etc") is None
    assert la.protokoll_finden("Hermes", "0123456789") is None


def test_board_liefert_aktivitaet_und_scheitert_einzeln(tmp_path):
    from orbitdesk import leitwarte_daten as ld

    def runner(args, cwd):
        return ""
    eins = [{"thema": "orbitdesk", "harness": "Claude", "art": "testen", "text": "testet", "zeit": ""}]
    gut = ld.board_daten(tmp_path, themen_fn=lambda: [], runner=runner, aktivitaet_fn=lambda: eins)
    assert gut["aktivitaet"] == [dict(eins[0], worktree="")]
    def kaputt():
        raise OSError("weg")
    schlecht = ld.board_daten(tmp_path, themen_fn=lambda: [], runner=runner, aktivitaet_fn=kaputt)
    assert schlecht["aktivitaet"] == [] and "aktivitaet: OSError" in schlecht["fehler"]


def test_ui_zeigt_taetigkeit_an_shuttle_und_karte():
    from orbitdesk import leitwarte_ui
    js = leitwarte_ui.render_js()
    for teil in ("function taetigkeitVon", "function taetigWort", "if (!pr && !angefangen(w)) { return; }",
                 "Lage: "):
        assert teil in js, teil
    assert "TAETIG_ICON" in js and "🧪" in js and "💻" in js
    assert 'return symbol ? symbol + " " + text : text;' in js


def test_arbeitsordner_claude_und_codex(tmp_path):
    claude = _schreiben(tmp_path / "c.jsonl", [{"type": "user", "cwd": "/x/alt"},
                                               {"type": "assistant", "cwd": "/x/wt-neu/sub", "message": {}}])
    assert la.arbeitsordner(claude) == "/x/wt-neu/sub"
    codex = _schreiben(tmp_path / "rollout.jsonl", [{"type": "session_meta", "payload": {"cwd": "/y/wt-codex"}},
                                                    {"type": "response_item", "payload": {"type": "reasoning"}}])
    assert la.arbeitsordner(codex) == "/y/wt-codex"
    assert la.arbeitsordner(tmp_path / "fehlt.jsonl") == ""


def test_worktree_zuordnung_ohne_pfad_im_ergebnis():
    liste = [{"thema": "orbitdesk", "art": "testen", "cwd": "C:/geheim/.cisim/wt-orbitdesk-a/02/master-schalter"},
             {"thema": "orbitdesk", "art": "planen", "cwd": "C:/geheim/hauptordner"},
             {"thema": "typefree", "art": "denkt"}]
    erg = la.worktree_zuordnen(liste, {"wt-orbitdesk-a", "wt-orbitdesk-b"})
    assert [a["worktree"] for a in erg] == ["wt-orbitdesk-a", "", ""]
    assert "geheim" not in json.dumps(erg) and all("cwd" not in a for a in erg)


def test_board_entfernt_pfad_und_ordnet_worktree_zu(tmp_path):
    from orbitdesk import leitwarte_daten as ld
    porcelain = f"worktree {tmp_path / 'wt-orbitdesk-a'}\nbranch refs/heads/feat/orbitdesk-a\n\n"

    def runner(args, cwd):
        return porcelain if args[:2] == ["git", "worktree"] else ("[]" if args[0] == "gh" else "")
    akt = [{"thema": "orbitdesk", "harness": "Claude", "art": "testen", "text": "testet", "zeit": "",
            "cwd": str(tmp_path / "wt-orbitdesk-a" / "unterordner")}]
    board = ld.board_daten(tmp_path, themen_fn=lambda: [], runner=runner, aktivitaet_fn=lambda: akt)
    assert board["aktivitaet"][0]["worktree"] == "wt-orbitdesk-a"
    assert str(tmp_path) not in json.dumps(board["aktivitaet"])


def test_ui_ordnet_taetigkeit_dem_worktree_zu():
    from orbitdesk import leitwarte_ui
    js = leitwarte_ui.render_js()
    assert "a.worktree === worktree" in js and "taetigkeitVon(w.projekt, w.name)" in js
