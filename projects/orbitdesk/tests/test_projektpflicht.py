from pathlib import Path
import json

import pytest

from orbitdesk import issue_thema, leitwarte_bindung as lb, leitwarte_daten as ld
from orbitdesk import leitwarte_orbi as lo, orbi_fakten


@pytest.fixture
def board(monkeypatch, tmp_path):
    monkeypatch.setenv("ORBITSESK_ISSUE_THEMA", str(tmp_path / "zuordnung.json"))
    return dict(themen=[dict(thema="probe")], issues=[dict(nummer=1, titel="probe", labels=["projekt:probe"])],
                worktrees=[dict(name="wt-probe", branch="", projekt="")])


def test_alle_issues_ohne_abschneiden(tmp_path):
    daten = [dict(number=n, labels=[]) for n in range(1, 202)]
    def gh(cmd, repo):
        return json.dumps(daten[:int(cmd[cmd.index("--limit") + 1])])
    assert len(ld.issues_lesen(tmp_path, gh)) == 201


def test_projektzahlen_und_keine_titelvermutung(board):
    board["issues"] += [dict(nummer=n, titel="probe", labels=labels) for n, labels in [
        (2, []), (3, ["projekt:probe", "projekt:anderes"]), (4, []), (5, ["projekt:probe"]),
        (6, ["projekt:agentic-engineering"])]]
    issue_thema.setzen(4, "probe")
    issue_thema.setzen(5, "anderes")
    stand = lb.issue_stand(board)
    assert stand["gesamt"] == 6 and stand["ohne"] == 3
    assert stand["projekte"] == {"probe": 2, "agentic-engineering": 1}
    assert stand["karten"]["4"]["startklar"]
    assert not stand["karten"]["6"]["startklar"]
    for nr in [2, 3, 5]:
        with pytest.raises(lo.FrageFehler):
            lo.starten(nr, "auto", board=board, vorschlagen_fn=lambda *a: pytest.fail("Start"))
    fakten = orbi_fakten.fakten_text(board)
    assert "probe: 2" in fakten and "ohne eindeutiges Projekt: 3" in fakten


@pytest.mark.parametrize("baeume", [
    [], [dict(name="wt-fremd", branch="")], [dict(name="wt-probe", branch="")] * 2,
    [dict(name="wt-probe", branch="docs/sonstiges", projekt="sonstiges")],
    [dict(name="wt-probe", branch=""), dict(name="wt-alt", branch="fix/probe-alt", projekt="probe")],
    [dict(name="wt-probe", branch="", gesperrt=True)]])
def test_sperre_auf_karte_und_direkt(board, baeume):
    board["worktrees"] = baeume
    assert not lb.issue_stand(board)["karten"]["1"]["startklar"]
    with pytest.raises(lo.FrageFehler):
        lo.starten(1, "auto", board=board, vorschlagen_fn=lambda *a: pytest.fail("Start"))


def test_bestaetigung_nach_umhaengen_oder_schliessen(board, monkeypatch):
    from orbitdesk import folgestart
    monkeypatch.setattr(folgestart, "status", lambda: {})
    monkeypatch.setattr(ld, "worktrees_lesen", lambda _: board["worktrees"])
    monkeypatch.setattr(ld, "repo_wurzel", lambda: Path("."))
    gh = dict(number=1, state="OPEN", labels=[dict(name="projekt:probe")])
    monkeypatch.setattr(ld, "_ausfuehren", lambda *a: json.dumps(gh))
    assert not lb.startsperre("probe", 1)
    issue_thema.setzen(1, "anderes")
    assert lb.startsperre("probe", 1)
    issue_thema.entfernen(1)
    gh["state"] = "CLOSED"
    assert lb.startsperre("probe", 1)
    gh.update(state="OPEN", labels=[dict(name="projekt:fremd")])
    assert lb.startsperre("probe", 1)


def test_alter_stand_sichtbar_und_start_mit_bestandspruefung(board, tmp_path):
    """#367: Ein alter Stand sperrt nicht mehr. Der Auftrag beginnt dafür mit der Prüfung des Issues."""
    def lesen(cmd, repo):
        if cmd[:2] == ["gh", "issue"]:
            if zeit[0]:
                raise TimeoutError
            return '[{"number":1,"labels":[{"name":"projekt:probe"}]}]'
        if cmd[0] == "git":
            return "worktree wt-probe\ndetached\n"
        return "[]"
    zeit = [0]
    def stand():
        return ld.board_daten(tmp_path, themen_fn=lambda: board["themen"], wechsel_fn=lambda: [],
                              runner=lesen, uhr=lambda: zeit[0])
    assert lb.issue_stand(stand())["karten"]["1"]["startklar"]
    zeit[0] = 100
    alt = stand()
    assert len(alt["issues"]) == 1
    assert not lb.issue_stand(alt)["verfuegbar"]
    karte = lb.issue_stand(alt)["karten"]["1"]
    assert karte["startklar"] and karte["hinweis"] == lb.STARTHINWEIS


def test_lokal_zugeordnet_ist_sortierbar_aber_widerspruch_nicht(board, tmp_path):
    from orbitdesk import issue_reihenfolge as ir
    board["issues"].append(dict(nummer=2, labels=[]))
    issue_thema.setzen(2, "probe")
    assert ir.tauschen(board, 1, 2, tmp_path / "sort.sqlite") == {"probe": [2, 1]}
    issue_thema.setzen(1, "fremd")
    assert ir.lesen(board, tmp_path / "sort.sqlite") == {"probe": [2]}
