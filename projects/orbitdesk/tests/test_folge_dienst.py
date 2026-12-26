"""Folgestart mit echter lokaler Git-Arbeitskopie, ohne Internet oder Chatversand."""
import json
import os
import subprocess

import pytest

from orbitdesk import folge_dienst as fd, folgestart as fs


def test_git_nur_exakt_geprueften_stand_abraeumen(tmp_path):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    def git(pfad, *args):
        return subprocess.check_output(["git", "-c", "user.name=OrbitDesk Test", "-c",
                                        "user.email=test@example.invalid", *args],
                                       cwd=pfad, env=env, text=True).strip()

    repo, wt = tmp_path / "haupt", tmp_path / "wt-probe"
    repo.mkdir()
    git(repo, "init", "-b", "main")
    git(repo, "commit", "--allow-empty", "-m", "basis")
    git(repo, "worktree", "add", "-b", "fix/probe-teil-1", str(wt))
    (wt / "probe").write_text("eins")
    git(wt, "add", "probe")
    git(wt, "commit", "-m", "probe")
    stand = git(wt, "rev-parse", "HEAD")
    git(repo, "merge", "--no-ff", "-m", "Merge", "fix/probe-teil-1")
    merge = git(repo, "rev-parse", "HEAD")
    git(repo, "remote", "add", "origin", str(repo))
    r = dict(projekt="probe", stand=stand, issue=1)
    def run(args, cwd):
        return git(cwd, *args[1:])
    def check():
        fd.abraeumen(repo, wt, r, "fix/probe-teil-1", merge, run)
    (wt / "probe").write_text("offen")
    with pytest.raises(fs.Warten, match="Änderungen"):
        check()
    assert (wt / "probe").read_text() == "offen"
    (wt / "probe").write_text("eins")
    r["stand"] = "b" * 40
    with pytest.raises(fs.Warten):
        check()
    assert git(wt, "branch", "--show-current") == "fix/probe-teil-1"
    r["stand"] = stand
    check()
    check()
    assert git(wt, "branch", "--show-current") == ""
    assert git(wt, "rev-parse", "HEAD") == merge == git(wt, "rev-parse", "origin/main")
    assert not git(wt, "status", "--porcelain")


@pytest.mark.parametrize("fehler", ["entwurf", "stand", "rot", "keine_checks", "fremd", "issue", "ziel", "projekt", "ok"])
def test_nur_gruenes_passendes_mergeergebnis(fehler, tmp_path):
    pr = dict(number=8, state="MERGED", headRefOid="a"*40, baseRefName="main",
              headRefName="fix/probe-teil-1", mergeCommit=dict(oid="c"*40), isCrossRepository=False,
              closingIssuesReferences=[dict(number=1)])
    checks = [dict(state="SUCCESS")]
    if fehler == "entwurf":
        pr["state"] = "OPEN"
    if fehler == "stand":
        pr["headRefOid"] = "b"*40
    if fehler == "rot":
        checks.append(dict(state="FAILURE"))
    if fehler == "keine_checks":
        checks.clear()
    if fehler == "fremd":
        pr["isCrossRepository"] = True
    if fehler == "issue":
        pr["closingIssuesReferences"] = []
    if fehler == "ziel":
        pr["baseRefName"] = "andere"
    if fehler == "projekt":
        pr["headRefName"] = "fix/andere-teil-1"
    def run(args, cwd):
        return json.dumps(pr if "view" in args else checks)
    def pruefen():
        return fd.mergebeleg(tmp_path, dict(projekt="probe", pr=8, issue=1, stand="a"*40), run)
    if fehler == "ok":
        assert pruefen() == ("fix/probe-teil-1", "c"*40)
    else:
        with pytest.raises(fs.Warten):
            pruefen()
