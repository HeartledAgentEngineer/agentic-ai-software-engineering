"""Tests für die Datenquelle der Web-Leitwarte (Issue #384, Epic #383)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from orbitdesk import leitwarte_daten as ld

REPO = Path("repo")

WORKTREES = """worktree C:/privat/workspace agentic engineering
HEAD abc
branch refs/heads/main

worktree C:/privat/.cisim/wt-orbitdesk-leitwarte-w1
HEAD def
branch refs/heads/feat/orbitdesk-leitwarte-board-daten

worktree C:/privat/.cisim/wt-paa
HEAD 123
branch refs/heads/fix/personal-ai-echo

worktree C:/privat/.cisim/wt-los
HEAD 456
detached
"""

PRS = [
    {"number": 385, "title": "fix(orbitdesk): Weckung", "headRefName": "fix/orbitdesk-codex-aufwachen",
     "isDraft": False, "updatedAt": "2026-12-14T00:10:00Z"},
    {"number": 386, "title": "fix(personal-ai): Echo", "headRefName": "fix/personal-ai-echo",
     "isDraft": True, "updatedAt": "2026-12-14T00:11:00Z"},
]
ISSUES = [{"number": 383, "title": "Epic Leitwarte", "labels": [{"name": "claude-pc"}], "updatedAt": "x"}]


@pytest.fixture(autouse=True)
def _leerer_cache():
    ld._cache.clear()
    yield
    ld._cache.clear()


def _runner(aufrufe: list[list[str]] | None = None, *, kaputt: str = ""):
    def lauf(befehl: list[str], cwd: Path) -> str:
        if aufrufe is not None:
            aufrufe.append(befehl)
        if kaputt and befehl[0] == kaputt:
            raise OSError("nicht erreichbar")
        if befehl[:2] == ["git", "worktree"]:
            return WORKTREES
        if befehl[:2] == ["gh", "pr"]:
            return json.dumps(PRS)
        if befehl[:2] == ["gh", "issue"]:
            return json.dumps(ISSUES)
        raise AssertionError(befehl)
    return lauf


@pytest.mark.parametrize(("branch", "projekt"), [
    ("fix/orbitdesk-codex-aufwachen", "orbitdesk"),
    ("refs/heads/feat/personal-ai-echo", "personal-ai"),
    ("codex/readfree-markierung", "readfree"),
    ("main", "main"),
    ("", ""),
])
def test_projekt_aus_branch(branch, projekt):
    assert ld.projekt_aus_branch(branch) == projekt


def test_worktrees_zeigen_nur_ordnernamen_nie_den_pfad():
    eintraege = ld.worktrees_lesen(REPO, _runner())
    assert [e["name"] for e in eintraege] == ["workspace agentic engineering", "wt-orbitdesk-leitwarte-w1",
                                             "wt-paa", "wt-los"]
    assert all("/" not in e["name"] and "privat" not in e["name"] for e in eintraege)
    assert eintraege[1]["branch"] == "feat/orbitdesk-leitwarte-board-daten"
    assert eintraege[3]["branch"] == "" and eintraege[3]["projekt"] == ""


def test_board_filtert_sensible_projekte_und_zaehlt_sie():
    daten = ld.board_daten(REPO, themen_fn=lambda: [{"thema": "orbitdesk"}], runner=_runner(),
                           wechsel_fn=lambda: [])
    assert [p["nummer"] for p in daten["prs"]] == [385]                      # personal-ai ist sensibel
    assert "wt-paa" not in [w["name"] for w in daten["worktrees"]]
    assert daten["sensibel_anzahl"] == 2                                    # ein Worktree + ein PR
    assert daten["issues"][0] == {"nummer": 383, "titel": "Epic Leitwarte", "kurz": None, "labels": ["claude-pc"],
                                  "erstellt": "", "aktualisiert": "x", "url": ""}
    assert daten["fehler"] == []


def test_gh_ergebnis_wird_60_sekunden_zwischengespeichert():
    aufrufe: list[list[str]] = []
    zeit = [100.0]
    zeiten = []
    for _ in range(2):
        ld.prs_lesen(REPO, _runner(aufrufe), lambda: zeit[0], abruf=zeiten)
    assert len(zeiten) == 2 and zeiten[0] and zeiten[0] == zeiten[1]
    assert sum(1 for a in aufrufe if a[:2] == ["gh", "pr"]) == 1
    zeit[0] += ld.GH_CACHE_SEKUNDEN + 1
    ld.prs_lesen(REPO, _runner(aufrufe), lambda: zeit[0])
    assert sum(1 for a in aufrufe if a[:2] == ["gh", "pr"]) == 2


def test_kaputte_quelle_leert_das_board_nicht():
    daten = ld.board_daten(REPO, themen_fn=lambda: [{"thema": "orbitdesk"}], runner=_runner(kaputt="gh"),
                           wechsel_fn=lambda: [])
    assert daten["themen"] == [{"thema": "orbitdesk"}]
    assert len(daten["worktrees"]) == 3
    assert daten["prs"] == [] and daten["issues"] == []
    assert daten["fehler"] == ["prs: OSError", "issues: OSError"]


def test_wechsel_zeitachse_nur_wechselereignisse_ohne_sensible_themen():
    protokoll = [
        {"zeit": "t1", "vorgang": "v1", "thema": "orbitdesk", "entscheidung": "kaskade_ausgeloest",
         "grund": "limit_wechsel:agy->codex"},
        {"zeit": "t2", "vorgang": "v1", "thema": "orbitdesk", "entscheidung": "neu_zustellweg", "grund": "codex"},
        {"zeit": "t3", "vorgang": "v2", "thema": "personal-ai-agent", "entscheidung": "rolle_gesetzt",
         "grund": "claude"},
        {"zeit": "t4", "vorgang": "v1", "thema": "orbitdesk", "entscheidung": "bestaetigt", "grund": "Zielchat-Beleg"},
    ]
    wechsel = ld.wechsel_lesen(lambda: protokoll)
    assert [(w["zeit"], w["entscheidung"]) for w in wechsel] == [("t1", "kaskade_ausgeloest"), ("t4", "bestaetigt")]


def test_nur_github_links_werden_durchgereicht():
    assert ld._github_url("https://github.com/o/r/pull/1") == "https://github.com/o/r/pull/1"
    assert ld._github_url("javascript:alert(1)") == ""
    assert ld._github_url(None) == ""


def test_lokaler_arbeitsstand_ohne_dateinamen(tmp_path):
    import subprocess
    def git(*args):
        subprocess.run(["git", "-c", "core.hooksPath=keine-hooks", "-c", "user.name=Test",
                        "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false",
                        *args], cwd=tmp_path, check=True, capture_output=True)
    git("init", "-b", "fix/probe-12")
    (tmp_path / "alt").write_text("1")
    git("add", "alt")
    git("commit", "-m", "probe")
    git("update-ref", "refs/remotes/origin/main", "HEAD")
    git("commit", "--allow-empty", "-m", "lokal")
    git("mv", "alt", "umbenannt")
    (tmp_path / "neu").write_text("2")
    stand = ld.arbeitsstand(tmp_path, "fix/probe-12")
    commits = stand.pop("commits")
    assert [c["betreff"] for c in commits] == ["lokal"] and commits[0]["zeit"] and "dateien" not in commits[0]
    assert stand.pop("geaendert") and stand == {"ungesichert": 2, "ungepusht": 1, "eigene": 1}
    git("update-ref", "refs/remotes/origin/probe", "HEAD")
    assert ld.arbeitsstand(tmp_path, "fix/probe-12")["ungepusht"] == 0
    assert ld.arbeitsstand(tmp_path, "falscher-branch") == {}
    assert ld.anzahl_dateien(b"R  neu\0alt\0?? mit\nUmbruch\0") == 2


def test_repo_wurzel_folgt_der_umgebungsvariable(monkeypatch, tmp_path):
    """#412: Das Programm-Paket liegt in keinem Repo; ohne die Variable blieb die Tafel leer."""
    monkeypatch.setenv("ORBITDESK_REPO", str(tmp_path))
    assert ld.repo_wurzel() == tmp_path
