"""#421: Seite „Verlauf“ (Erledigtes, Branches, Aufgeräumtes) statt des alten GitHub-Fensters."""
from __future__ import annotations

import json
import subprocess
import threading
from datetime import datetime, timedelta, timezone

import pytest

from orbitdesk import leitwarte_ui, leitwarte_verlauf as lv, leitwarte_verwaltung

T0 = datetime(2026, 12, 23, 12, 0, tzinfo=timezone.utc)


class Welt:
    """Antwortet statt `git` und `gh`."""

    def __init__(self):
        self.lokal = ["main", "feat/orbitdesk-a-1"]
        self.github = ["main", "feat/orbitdesk-a-1", "feat/personal-ai-b-2"]
        self.baeume = {"C:/arbeit/wt-orbitdesk": "feat/orbitdesk-a-1", "C:/arbeit/wt-personal-ai": "feat/personal-ai-b-2"}
        self.kaputt: set[str] = set()

    def __call__(self, befehl, _repo):
        art = " ".join(befehl[:3])
        name = {"git for-each-ref --format=%(refname:short)": "lokal", "gh api --paginate": "github", "git worktree list": "baeume",
                "gh issue list": "aufgaben", "gh pr list": "prs"}.get(art, "")
        if name in self.kaputt:
            raise subprocess.TimeoutExpired(befehl, 1)
        if art == "git remote get-url":
            return "https://github.com/Wer/lab.git\n"
        if name in ("lokal", "github"):
            return "\n".join(getattr(self, name))
        if name == "baeume":
            return "\n\n".join(f"worktree {p}\nbranch refs/heads/{b}" for p, b in self.baeume.items())
        if name == "aufgaben":
            return json.dumps([
                {"number": 1, "title": "OrbitDesk: alt", "labels": [{"name": "projekt:orbitdesk"}], "closedAt": "2026-12-01T10:00:00Z",
                 "url": "https://github.com/Wer/lab/issues/1"},
                {"number": 3, "title": "OrbitDesk: neu", "labels": [], "closedAt": "2026-12-03T10:00:00Z", "url": "javascript:x"},
                {"number": 2, "title": "Geheim", "labels": [{"name": "projekt:personal-ai-agent"}], "closedAt": "2026-12-02T10:00:00Z"}])
        assert name == "prs", befehl
        return json.dumps([
            {"number": 8, "title": "drin", "headRefName": "fix/orbitdesk-x-8", "mergedAt": "2026-12-02T10:00:00Z", "closedAt": "2026-12-02T10:00:00Z"},
            {"number": 9, "title": "verworfen", "headRefName": "fix/orbitdesk-y-9", "mergedAt": None, "closedAt": "2026-12-03T10:00:00Z"}])


@pytest.fixture()
def welt(tmp_path, monkeypatch):
    monkeypatch.setenv("ORBITDESK_DATEN", str(tmp_path / "daten"))
    w = Welt()
    w.lesen = lambda minuten=0: lv.daten(tmp_path, runner=w, jetzt=T0 + timedelta(minutes=minuten))
    w.datei = lv._datei(tmp_path)
    return w


def test_zeigt_erledigtes_neuestes_zuerst_und_nichts_sensibles(welt):
    d = welt.lesen()
    assert d["fehler"] == []
    assert [(a["nummer"], a["url"]) for a in d["aufgaben"]] == [(3, ""), (1, "https://github.com/Wer/lab/issues/1")]
    assert [(p["nummer"], p["gemergt"]) for p in d["prs"]] == [(9, False), (8, True)]
    assert d["branches"] == [{"name": "feat/orbitdesk-a-1", "projekt": "orbitdesk", "pc": True, "github": True, "baum": "wt-orbitdesk"}]
    text = json.dumps(d)
    assert "personal-ai" not in text and "C:/arbeit" not in text


def test_aufgeraeumtes_wird_bemerkt_und_bleibt(welt):
    assert welt.lesen()["aufgeraeumt"] == []
    welt.lokal, welt.github, welt.baeume = ["main"], ["main"], {}
    nachher = welt.lesen(1)["aufgeraeumt"]
    assert sorted((a["art"], a["name"], a["branch"]) for a in nachher) == [
        ("Arbeitsbaum", "wt-orbitdesk", "feat/orbitdesk-a-1"), ("Branch auf GitHub", "feat/orbitdesk-a-1", ""),
        ("Branch auf dem PC", "feat/orbitdesk-a-1", "")]
    assert welt.lesen(2)["aufgeraeumt"] == nachher


def test_unlesbare_quelle_gilt_nicht_als_aufgeraeumt(welt):
    welt.lesen()
    welt.kaputt = {"github", "baeume", "aufgaben"}
    d = welt.lesen(1)
    assert d["fehler"] == ["aufgaben", "baeume", "github"] and d["aufgeraeumt"] == [] and len(d["prs"]) == 2
    welt.kaputt = set()
    assert welt.lesen(2)["aufgeraeumt"] == []


def test_datei_des_alten_fensters_laeuft_weiter(welt):
    welt.datei.parent.mkdir(parents=True)
    alt = {"art": "Worktree", "name": "C:/arbeit/wt-alt", "beobachtet": "2026-12-01T00:00:00+00:00", "branch": "fix/orbitdesk-alt-5"}
    welt.datei.write_text(json.dumps({"version": 1, "zeit": "2026-12-14T00:00:00+00:00", "abgaenge": [alt], "quellen": {
        "lokaler Branch": ["main", "fix/orbitdesk-weg-7"], "Branch auf GitHub:anderes/repo": {"main": "", "fern": ""}}}), encoding="utf-8")
    assert [a["name"] for a in welt.lesen()["aufgeraeumt"]] == ["fix/orbitdesk-weg-7", "wt-alt"]


def test_unverstandene_datei_bleibt_unberuehrt(welt):
    welt.datei.parent.mkdir(parents=True)
    welt.datei.write_text('{"version": 2}', encoding="utf-8")
    d = welt.lesen()
    assert d["fehler"] == ["aufgeraeumt"] and d["aufgaben"]
    assert welt.datei.read_text(encoding="utf-8") == '{"version": 2}'


def test_webserver_merkt_aufgeraeumtes_auch_ohne_besuch(welt, tmp_path):
    welt.lesen(-60 * 24 * 365)
    welt.lokal = ["main"]
    stop, runden = threading.Event(), []
    stop.wait = lambda _s: runden.append(1) or len(runden) > 2
    welt.kaputt = {"github"}
    lv.beobachten(stop, tmp_path, runner=welt)
    assert [a["name"] for a in json.loads(welt.datei.read_text(encoding="utf-8"))["abgaenge"]] == ["feat/orbitdesk-a-1"]


def test_seite_ist_angeschlossen(monkeypatch):
    monkeypatch.setattr(lv, "daten", lambda: {"aufgaben": []})
    assert leitwarte_verwaltung.daten("verlauf") == {"aufgaben": []}
    assert 'verwOeffnen("verlauf")' in leitwarte_ui.render_js() and "verlauf: verwVerlauf" in leitwarte_ui.render_js()
