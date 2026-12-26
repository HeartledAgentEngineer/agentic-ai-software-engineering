"""#357: Offene Issues überstehen einen Neustart, wenn GitHub zu langsam antwortet."""
import json
import shutil
import subprocess

import pytest

from orbitdesk import leitwarte_bindung as lb
from orbitdesk import leitwarte_daten as ld
from orbitdesk import leitwarte_ui

ISSUES = [{"number": 1, "title": "Eins", "labels": [{"name": "projekt:probe"}]}]


@pytest.fixture(autouse=True)
def leer(tmp_path, monkeypatch):
    monkeypatch.setenv("ORBITDESK_DATEN", str(tmp_path / "daten"))
    ld._cache.clear()
    yield
    ld._cache.clear()


def board(tmp_path, *, gh_fehler=None, issues=ISSUES):
    def lesen(cmd, repo):
        if cmd[0] == "gh":
            if gh_fehler:
                raise gh_fehler
            return json.dumps(issues if cmd[1] == "issue" else [])
        return "worktree wt-probe\ndetached\n" if cmd[0] == "git" else "[]"
    return ld.board_daten(tmp_path, themen_fn=lambda: [{"thema": "probe"}], wechsel_fn=lambda: [],
                          runner=lesen, uhr=lambda: 0.0)


FRIST = subprocess.TimeoutExpired("gh", 12)


def test_nach_neustart_letzter_stand_mit_zeit_und_hinweis_am_start(tmp_path):
    assert lb.issue_stand(board(tmp_path))["karten"]["1"]["startklar"]
    ld._cache.clear()                                     # Neustart: Arbeitsspeicher leer
    alt = board(tmp_path, gh_fehler=FRIST)
    stand = lb.issue_stand(alt)
    assert [i["titel"] for i in alt["issues"]] == ["Eins"]
    assert not stand["verfuegbar"] and stand["stand_zeit"]
    assert stand["karten"]["1"]["startklar"] and stand["karten"]["1"]["hinweis"]      # #367: Hinweis statt Sperre
    assert "nicht rechtzeitig" in stand["hinweis"]


def test_ohne_gesicherten_stand_keine_zahl_aber_ein_grund(tmp_path):
    stand = lb.issue_stand(board(tmp_path, gh_fehler=FRIST))
    assert not stand["verfuegbar"] and not stand["stand_zeit"]
    assert "nicht rechtzeitig" in stand["hinweis"]


def test_frische_abfrage_loest_den_alten_stand_ab(tmp_path):
    board(tmp_path)
    ld._cache.clear()
    board(tmp_path, gh_fehler=FRIST)
    neu = board(tmp_path, issues=[])
    stand = lb.issue_stand(neu)
    assert neu["issues"] == [] and stand["verfuegbar"] and not stand["stand_zeit"] and not stand["hinweis"]


def test_beschaedigte_sicherung_zaehlt_als_unbekannt(tmp_path):
    board(tmp_path)
    ld._cache.clear()
    dateien = list((tmp_path / "daten").glob("leitwarte_gh_*.json"))
    assert dateien
    for d in dateien:
        d.write_text("{kaputt", encoding="utf-8")
    alt = board(tmp_path, gh_fehler=FRIST)
    assert alt["issues"] == [] and not lb.issue_stand(alt)["stand_zeit"]


def test_nicht_schreibbare_sicherung_stoert_die_liste_nicht(tmp_path, monkeypatch):
    def kaputt(*a, **k):
        raise PermissionError
    monkeypatch.setattr(ld, "atomar_schreiben", kaputt, raising=False)
    assert lb.issue_stand(board(tmp_path))["verfuegbar"]


def test_pull_requests_kommen_ebenfalls_zurueck_und_gelten_als_alt(tmp_path):
    def lesen(cmd, repo):
        if cmd[:2] == ["gh", "pr"]:
            if weg:
                raise FRIST
            return '[{"number":7,"title":"PR","headRefName":"feat/probe-x-7"}]'
        return "[]" if cmd[0] == "gh" else ""
    def lauf():
        return ld.board_daten(tmp_path, themen_fn=lambda: [], wechsel_fn=lambda: [], runner=lesen, uhr=lambda: 0.0)
    weg = False
    assert lauf()["fehler"] == []
    ld._cache.clear()
    weg = True
    alt = lauf()
    assert [p["nummer"] for p in alt["prs"]] == [7] and alt["fehler"] == ["prs: TimeoutExpired"]


def test_kopfzeile_nennt_nur_bekannte_zahlen():
    node = shutil.which("node")
    if node is None:
        pytest.skip("node fehlt")
    js = leitwarte_ui.render_js()
    fn = js[js.index("function issueKopf("):js.index("function dockZeigen(")]
    code = fn + """
      var jetzt = new Date(2026, 11, 22, 12, 0), heute = new Date(2026, 11, 22, 11, 20).toISOString();
      var gestern = new Date(2026, 11, 21, 9, 5).toISOString();
      console.log(JSON.stringify([
        issueKopf({verfuegbar: true, gesamt: 78, ohne: 3}, 78, jetzt),
        issueKopf({verfuegbar: false, gesamt: 78, ohne: 3, stand_zeit: heute}, 78, jetzt),
        issueKopf({verfuegbar: false, gesamt: 78, ohne: 0, stand_zeit: gestern}, 78, jetzt),
        issueKopf({verfuegbar: false, gesamt: 0, ohne: 0, hinweis: "Grund."}, 0, jetzt),
        issueKopf({verfuegbar: true, gesamt: 0, ohne: 0}, 0, jetzt)]));"""
    frisch, alt, vortag, unbekannt, leer_ = json.loads(
        subprocess.run([node, "-e", code], capture_output=True, encoding="utf-8", check=True).stdout)
    assert frisch["gesamt"] == "78" and frisch["ohne"] == "3 ohne Projekt"
    assert alt["gesamt"] == "78 · Stand von 11:20"
    assert vortag["gesamt"].startswith("78 · Stand von 21.12") and vortag["gesamt"].endswith("09:05")
    assert unbekannt == {"gesamt": "Stand unbekannt", "ohne": "", "leer": "Grund."}
    assert leer_["gesamt"] == "0" and leer_["leer"] == "Nichts in der Warteschlange"


def test_nicht_startbare_issues_heissen_offen_und_nicht_gesperrt():
    """„GESPERRT“ wurde als erledigt gelesen. Offene Arbeit muss offen heißen."""
    assert '"GESPERRT"' not in leitwarte_ui.render_js()
    stand = lb.issue_stand({"themen": [{"thema": "probe"}], "worktrees": [], "fehler": ["worktrees: TimeoutExpired"],   # #367: nur das sperrt noch
                            "issues": [{"nummer": 1, "titel": "x", "labels": ["projekt:probe"]}]})
    assert stand["karten"]["1"]["grund"].startswith("Weiter offen.")
