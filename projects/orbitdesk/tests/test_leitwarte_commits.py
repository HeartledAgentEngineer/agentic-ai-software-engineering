"""#451: Commits am Shuttle mitlesen. Gelesen wird lokal, die Kurzinfo wiederholt die Plakette nicht."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from orbitdesk import leitwarte_daten as ld, leitwarte_ui


@pytest.fixture
def repo(tmp_path):
    def git(*args):
        subprocess.run(["git", "-c", "core.hooksPath=keine-hooks", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                        "-c", "commit.gpgsign=false", *args], cwd=tmp_path, check=True, capture_output=True)
    git("init", "-b", "feat/alpha-neu-11")
    git("commit", "--allow-empty", "-m", "alt")
    git("update-ref", "refs/remotes/origin/main", "HEAD")
    return tmp_path, git


def _lauf(pfad, branch="feat/alpha-neu-11", name=None):
    return lambda befehl, cwd: f"worktree {(pfad.parent / name) if name else pfad}\nbranch refs/heads/{branch}\n"


def test_alle_commits_mit_dateien_neueste_zuerst(repo):
    pfad, git = repo
    (pfad / "app" / "teil").mkdir(parents=True)
    (pfad / "app" / "eins.py").write_text("1", encoding="utf-8")
    git("add", "."); git("commit", "-m", "feat(alpha): Erstes")
    (pfad / "app" / "teil" / "grün mit Leerzeichen.py").write_text("2", encoding="utf-8")
    (pfad / "app" / "eins.py").write_text("3", encoding="utf-8")
    git("add", "."); git("commit", "-m", "Zweites | mit: Zeichen")
    d = ld.commits_der_aufgabe(pfad, pfad.name, _lauf(pfad))
    assert [c["betreff"] for c in d["commits"]] == ["Zweites | mit: Zeichen", "feat(alpha): Erstes"]
    assert sorted(d["commits"][0]["dateien"]) == ["eins.py", "teil/grün mit Leerzeichen.py"] and d["ordner"] == "app"
    assert d["commits"][1]["dateien"] == ["eins.py"] and d["commits"][1]["dateien_anzahl"] == 1 and not d["mehr"] and d["grund"] == ""


def test_ohne_commits_steht_ein_satz(repo):
    pfad, _ = repo
    assert ld.commits_der_aufgabe(pfad, pfad.name, _lauf(pfad)) == {"commits": [], "ordner": "", "mehr": False, "grund": "Noch keine Commits."}


def test_unbekannter_ordner_main_und_sensibles_liefern_nichts(repo, monkeypatch):
    pfad, git = repo
    git("commit", "--allow-empty", "-m", "GEHEIM")
    for name, lauf in (("../fremd", _lauf(pfad)), (pfad.name, _lauf(pfad, "main")), ("", _lauf(pfad))):
        d = ld.commits_der_aufgabe(pfad, name, lauf)
        assert d["commits"] == [] and "keine Aufgabe" in d["grund"]
    monkeypatch.setattr(ld, "_sensibel", lambda p: p == "alpha")
    assert ld.commits_der_aufgabe(pfad, pfad.name, _lauf(pfad))["commits"] == []


def test_git_antwortet_nicht(repo, monkeypatch):
    pfad, _ = repo
    monkeypatch.setattr(ld, "_git", lambda *a: (_ for _ in ()).throw(subprocess.TimeoutExpired("git", 8)))
    assert "nicht lesen" in ld.commits_der_aufgabe(pfad, pfad.name, _lauf(pfad))["grund"]


@pytest.mark.skipif(shutil.which("node") is None, reason="node fehlt")
def test_kurzinfo_wiederholt_die_plakette_nicht():
    js = leitwarte_ui.render_js()
    teil = js[js.index("  function commitText("):js.index("  var hoverShuttle = null;")]
    code = teil + """
    function zeitKurz(z) { return z; } function landePlatz(n) { return n === 9 ? { platz: 1, hinweis: "Prüfung läuft" } : null; }
    var issue = { kurz: { worum: "Darum geht es." } };
    var s = { eigene: 2, ungesichert: 3, taetig: { art: "schreiben" }, git: "3 Dateien geändert · 2 Commits", pr: { nummer: 9 },
              commits: [{ zeit: "07:10", betreff: "feat(alpha): Suche schneller" }, { zeit: "06:50", betreff: "Aufräumen" }] };
    console.log(JSON.stringify([kurzinfoZeilen(s, issue), kurzinfoZeilen({ eigene: 0, ungesichert: 4 }, null),
      kurzinfoZeilen({ zustand: "gelandet", eigene: 0, pr: { nummer: 8 } }, null), kurzinfoZeilen({ ohneBaum: true, eigene: 0 }, null)]));"""
    lauf = subprocess.run(["node", "-"], input=code, capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert lauf.returncode == 0, lauf.stderr[-900:]
    voll, ohne, gelandet, fern = [[z[1] for z in zeilen] for zeilen in json.loads(lauf.stdout)]
    assert voll == ["Darum geht es.", "07:10  Suche schneller", "06:50  Aufräumen", "Seitdem 3 Dateien geändert.",
                    "Pull Request 9 · 🛬 Landereihe Platz 1 · Prüfung läuft"]
    assert ohne == ["Noch keine Commits."] and gelandet == ["Pull Request 8"] and fern == []


def test_karte_laedt_die_commits():
    js = leitwarte_ui.render_js()
    assert "commitsZeigen(inh, daten.commitsVon)" in js and 'fetch("/api/commits?ordner="' in js
    assert '"/api/commits"' in Path(ld.__file__).with_name("mobile_server.py").read_text(encoding="utf-8")
