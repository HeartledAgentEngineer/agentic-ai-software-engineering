"""#282 · keine echten Chats, keine echten Arbeitskopien und kein GitHub-Zugriff."""
from concurrent.futures import ThreadPoolExecutor

import pytest

from orbitdesk import folgestart as fs, issue_reihenfolge as ir


@pytest.fixture
def welt(tmp_path, monkeypatch):
    monkeypatch.setattr(ir, "PFAD", tmp_path / "folge.sqlite")
    monkeypatch.setattr(fs.chat_inspektor, "ist_sensibles_thema", lambda _: False)
    return dict(issues=[dict(nummer=n, labels=["projekt:probe" if n < 10 else "projekt:zwei"]) for n in (1, 2, 3, 10)],
                worktrees=[dict(name="wt-probe", projekt="probe", branch="fix/probe-teil-1")],
                aktivitaet=[dict(thema="probe", worktree="wt-probe", harness="Codex")],
                prs=[dict(projekt="probe", branch="fix/probe-teil-1", nummer=8, ci="gruen")])


def frei(**kw):
    d = dict(projekt="probe", pr=8, issue=1, stand="a"*40, autoren=["gpt-6-sol", "gpt-6-luna"],
             pruefer="deepseek-v4.1-flash", urteil="FREI", erlaubt=[2, 3])
    return fs.vormerken(**{**d, **kw})


@pytest.mark.parametrize("kw", [
    {"autoren": []}, {"autoren": ["gpt-6-sol", "deepseek-v4-pro"]},
    {"pruefer": "gpt-5.5"}, {"pruefer": "unbekannt"}, {"urteil": "EINWAND"},
    {"stand": "abcdef"}, {"erlaubt": [1]}, {"erlaubt": []}, {"projekt": "../probe"},
])
def test_unzulaessige_freigabe(welt, kw):
    with pytest.raises(ValueError):
        frei(**kw)
    assert not fs.status()


ZIEL = ("codex", "test-empfang")


def _stand(r, welt):
    r["bindung"] = ZIEL
    return welt


def test_neustart_und_nur_ein_folgestart(welt):
    assert frei()
    ir.tauschen(welt, 2, 3)
    gesendet = []
    def senden(r, ziel):
        gesendet.append(ziel)
        return "eingereiht"
    def tick():
        fs.takt(lambda r: _stand(r, welt), senden)
    tick()
    assert not gesendet and "Merge" in fs.status()["probe"]["text"]
    welt.update(prs=[], gelandet=[dict(nummer=8, projekt="probe", branch="fix/probe-teil-1")])
    tick()
    assert not gesendet and "Arbeits" in fs.status()["probe"]["text"]
    welt.update(worktrees=[dict(name="wt-probe", branch="", projekt="")], aktivitaet=[])
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(lambda _: tick(), range(4)))
    tick()
    assert gesendet == [3] and ir.lesen(welt)["zwei"] == [10]
    assert not frei()
    assert fs.status()["probe"]["ziel"] == 3
    assert "Quittung" in fs.status()["probe"]["text"]
    assert "Eingereiht" in fs.status()["probe"]["text"]
    assert ZIEL[1] not in str(fs.status())
    assert not fs.quittieren("probe", 8, 2, ZIEL)
    assert not fs.quittieren("probe", 8, 3, ("codex", "anderer-chat"))
    assert fs.quittieren("probe", 8, 3, ZIEL)
    assert not fs.quittieren("probe", 8, 3, ZIEL)
    assert "Arbeitsbeginn" in fs.status()["probe"]["text"]
    tick()
    assert gesendet == [3]
    welt.update(worktrees=[dict(name="wt-probe", projekt="probe", branch="fix/probe-neu-3")],
                aktivitaet=[dict(thema="probe", worktree="wt-probe", harness="Codex")])
    tick()
    assert not fs.status() and not frei()
    assert gesendet == [3]


def test_fehler_nach_reservierung_keine_wiederholung(welt):
    frei()
    welt.update(prs=[], worktrees=[dict(name="wt-probe", branch="", projekt="")], aktivitaet=[], gelandet=[dict(nummer=8, projekt="probe", branch="fix/probe-teil-1")])
    versuche = []
    def unsicher(*args):
        versuche.append(1)
        raise TimeoutError("privat")
    for _ in range(2):
        fs.takt(lambda r: _stand(r, welt), unsicher)
    assert versuche == [1]
    assert "privat" not in str(fs.status())
    assert "ungeklärt" in fs.status()["probe"]["text"]


def test_keine_automatische_uebernahme_unbekannter_issues(welt):
    frei(erlaubt=[3])
    welt.update(prs=[], worktrees=[dict(name="wt-probe", branch="", projekt="")], aktivitaet=[], gelandet=[dict(nummer=8, projekt="probe", branch="fix/probe-teil-1")])
    fs.takt(lambda _: welt, lambda *_: pytest.fail("falsche Aufgabe"))
    assert "freigegeben" in fs.status()["probe"]["text"]



def test_vom_merge_zum_gebundenen_chat_und_start(welt, monkeypatch, tmp_path):
    from types import SimpleNamespace
    from orbitdesk import folge_dienst as fd
    assert frei()
    ir.tauschen(welt, 2, 3)
    ziel = list(ZIEL)
    monkeypatch.setattr(fd, "_bindung", lambda *a: tuple(ziel))
    monkeypatch.setattr(fd, "mergebeleg", lambda *a: ("fix/probe-teil-1", "c"*40))
    monkeypatch.setattr(fd.ld, "worktrees_lesen", lambda _: list(welt["worktrees"]))
    monkeypatch.setattr(fd.leitwarte_aktivitaet, "aktivitaeten", lambda: list(welt["aktivitaet"]))
    monkeypatch.setattr(fd.chat_inspektor, "agent_ausfuehrungs_status", lambda *a, **k: dict(
        aktiv=bool(welt["aktivitaet"]), status="rechnet" if welt["aktivitaet"] else "bereit"))
    def sauber(*args):
        welt["worktrees"] = [dict(name="wt-probe", branch="", projekt="")]
        return "c"*40
    monkeypatch.setattr(fd, "abraeumen", sauber)
    def run(args, cwd):
        if args[0] == "gh":
            return '[{"number":2,"labels":[{"name":"projekt:probe"}]},{"number":3,"labels":[{"name":"projekt:probe"}]}]'
        return "c"*40 if "rev-parse" in args else ""
    monkeypatch.setattr(fd.ld, "_ausfuehren", run)
    sendungen = []
    def senden(h, sid, thema, text, **kw):
        assert sid == ZIEL[1] and sid not in text and "Issue #3" in text
        sendungen.append((h, thema))
        return SimpleNamespace(ok=True, status="eingereiht")
    monkeypatch.setattr(fd.chat_nachricht, "senden", senden)
    def tick():
        fs.takt(lambda r: fd._stand(tmp_path, r), lambda r, nr: fd._senden(tmp_path, r, nr))
    tick()
    assert not sendungen
    welt["aktivitaet"] = []
    tick()
    tick()
    assert sendungen == [("codex", "probe")]
    assert fs.quittieren("probe", 8, 3, ZIEL)
    welt.update(worktrees=[dict(name="wt-probe", projekt="probe", branch="fix/probe-neu-3")],
                aktivitaet=[dict(thema="probe", cwd="/probe/wt-probe", harness="Codex")])
    ziel[1] = "neuer-chat"
    tick()
    assert "Chatbindung geändert" in fs.status()["probe"]["text"]
    ziel[1] = ZIEL[1]
    tick()
    assert not fs.status() and len(sendungen) == 1


def test_kurzname_kann_folgestart_nicht_umgehen(welt, monkeypatch):
    from orbitdesk import leitwarte_bindung as lb, leitwarte_orbi as lo
    monkeypatch.setattr(lo.issue_thema, "laden", lambda: {})
    assert frei(projekt="personal-ai")
    assert set(fs.status()) == {"personal-ai-agent"}
    assert not frei(projekt="personal-ai-agent", pr=9)
    b = dict(themen=[dict(thema="personal-ai-agent")], folgestarts=fs.status(),
             issues=[dict(nummer=3, labels=["projekt:personal-ai"])])
    with pytest.raises(lo.FrageFehler, match="Folgeauftrag"):
        lo.starten(3, "auto", board=b, vorschlagen_fn=lambda *a: pytest.fail("Doppelstart"))
    for name in ("personal-ai", "personal-ai-agent"):
        assert "Folgeauftrag" in lb.startsperre(name)


def test_kurzname_vor_sensibilitaet_aufloesen(welt, monkeypatch):
    monkeypatch.setattr(fs.chat_inspektor, "ist_sensibles_thema", lambda t: t == "personal-ai-agent")
    with pytest.raises(ValueError):
        frei(projekt="personal-ai")
    assert not ir.PFAD.exists()


def test_folgestart_ohne_arbeitskopie_bleibt_offen(welt):
    assert frei()
    welt.update(prs=[], worktrees=[], aktivitaet=[],
                gelandet=[dict(nummer=8, projekt="probe", branch="fix/probe-teil-1")])
    fs.takt(lambda r: _stand(r, welt), lambda *a: pytest.fail("Keine Arbeitskopie"))
    assert fs.status()["probe"]["phase"] == "offen"
