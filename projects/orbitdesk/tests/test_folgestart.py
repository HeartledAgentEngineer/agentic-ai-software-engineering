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


def test_ueberholter_folgestart_bei_fremdem_issue_kein_doppelweck_und_spaete_quittung(welt):
    """#562: Belegt inzwischen ein anderes Issue den Arbeitsbaum, bleibt der Auftrag als überholt sichtbar ohne Doppelweck."""
    assert frei()
    welt.update(prs=[], worktrees=[dict(name="wt-probe", branch="", projekt="")], aktivitaet=[],
                gelandet=[dict(nummer=8, projekt="probe", branch="fix/probe-teil-1")])
    gesendet = []
    fs.takt(lambda r: _stand(r, welt), lambda r, nr: gesendet.append(nr) or "zugestellt")
    assert gesendet == [2]
    st = fs.status()["probe"]
    assert st["empfang_bestaetigt"] is False and st["arbeitsbeginn"] is False and st["zeit"]

    # Inzwischen belegt ein anderes Issue (#99) den einzigen Arbeitsbaum
    fremd_board = dict(welt, worktrees=[dict(name="wt-probe", projekt="probe", branch="fix/probe-anderes-99")],
                       belegungen={"probe": {"issue": 99, "status": "aktiv"}})
    geweckt = []
    fs.takt(lambda r: _stand(r, fremd_board), lambda *a: pytest.fail("kein Doppelstart"),
            weck_fn=lambda r: geweckt.append(r) or "Wartet auf Weckung",
            belegung_fn=lambda _r: fremd_board)
    assert geweckt == [], "bei belegtem fremdem Issue darf kein erneutes Wecken laufen"
    assert fs.status()["probe"]["ueberholt"] is True and fs.status()["probe"]["empfang_bestaetigt"] is False

    # Lesende Anreicherung im Board markiert überholt ohne Löschung oder erfundene Quittung
    angereichert = fs.anreichern(fs.status(), fremd_board)["probe"]
    assert angereichert["ueberholt"] is True and angereichert["aktives_issue"] == 99
    assert angereichert["empfang_bestaetigt"] is False

    # Späte Quittung für das ursprüngliche Ziel #2 + anschließender Arbeitsbeginn
    assert fs.quittieren("probe", 8, 2, ZIEL)
    quittiert = fs.status()["probe"]
    assert quittiert["empfang_bestaetigt"] is True and quittiert["empfang_zeit"]
    beginn_board = dict(welt, worktrees=[dict(name="wt-probe", projekt="probe", branch="fix/probe-ziel-2")],
                        belegungen={"probe": {"issue": 2, "status": "aktiv"}})
    assert fs.anreichern(fs.status(), beginn_board)["probe"]["arbeitsbeginn"] is True
    fs.takt(lambda r: _stand(r, dict(beginn_board, aktivitaet=[dict(thema="probe", worktree="wt-probe", harness="Codex")])),
            lambda *a: pytest.fail("kein zweiter Versand"))
    assert fs.status() == {}


def test_oberflaeche_trennt_aufraeumen_von_folgeauftraegen():
    """#562: Aufräumen behält bei 0 Arbeitsresten seinen Leertext; Folgeaufträge stehen unter In Arbeit bzw. Warteschlange."""
    import json
    import shutil
    import subprocess
    from orbitdesk import leitwarte_ui

    node = shutil.which("node")
    if not node:
        pytest.skip("node fehlt")
    js = leitwarte_ui.render_js()
    assert 'dock = el("sp-gelandet")' not in js, "Folgeaufträge dürfen nicht mehr in sp-gelandet landen"
    start = js.index("  function folgestartsZeigen(")
    ende = js.index("\n  }", start) + 4
    code = """
var spalten = {
  "sp-gelandet": { leer: true, kinder: [{ cls: "leer", text: "Alles aufgeräumt." }] },
  "sp-flug": { kinder: [{ cls: "leer", text: "nichts in Arbeit" }] },
  "sp-auftraege": { kinder: [{ cls: "leer", text: "Nichts in der Warteschlange" }] },
};
function wrap(s) {
  return {
    querySelector(sel) { return sel === ".leer" ? s.kinder.find(k => k.cls === "leer") || null : null; },
    insertBefore(node) { s.kinder.unshift(node); },
  };
}
Object.values(spalten).forEach(s => { s.kinder[0].remove = () => { s.kinder = s.kinder.filter(k => k.cls !== "leer"); }; });
function el(id) { return spalten[id] ? wrap(spalten[id]) : null; }
function sichtbar() { return true; }
function datum(z) { return String(z).slice(0, 16); }
function knoten(tag, text, parent, cls) {
  var n = { tag, text: text || "", cls: cls || "", kinder: [] };
  if (parent) parent.kinder.push(n);
  return n;
}
""" + js[start:ende] + """
folgestartsZeigen({
  folgestarts: {
    orbitdesk: { pr: 501, issue: 400, ziel: 401, phase: "versand", zeit: "2026-12-27T12:00:00Z",
                 empfang_bestaetigt: false, arbeitsbeginn: false, ueberholt: true, aktives_issue: 405,
                 satz: "Überholt." },
    typefree: { pr: 502, issue: 410, ziel: null, phase: "offen", zeit: "2026-12-27T12:05:00Z",
                empfang_bestaetigt: false, arbeitsbeginn: false, ueberholt: false, satz: "Wartet." },
  }
});
console.log(JSON.stringify({
  gelandet: spalten["sp-gelandet"].kinder.map(k => k.text),
  flug: spalten["sp-flug"].kinder.map(k => k.kinder.map(c => c.text)),
  auftraege: spalten["sp-auftraege"].kinder.map(k => k.kinder.map(c => c.text)),
}));"""
    r = subprocess.run([node, "-"], input=code, capture_output=True, encoding="utf-8", timeout=20)
    assert r.returncode == 0, r.stderr[-800:]
    erg = json.loads(r.stdout)
    assert erg["gelandet"] == ["Alles aufgeräumt."]
    assert len(erg["flug"]) == 1 and "PR #501 (#400) → #401" in erg["flug"][0][0]
    assert "Empfang unbestätigt" in erg["flug"][0][1] and "ungeklärt/überholt · aktiv #405" in erg["flug"][0][1]
    assert len(erg["auftraege"]) == 1 and "PR #502 (#410) → nächste offene Aufgabe" in erg["auftraege"][0][0]


def _reserviert(welt):
    frei()
    welt.update(prs=[], worktrees=[dict(name="wt-probe", branch="", projekt="")], aktivitaet=[], gelandet=[dict(nummer=8, projekt="probe", branch="fix/probe-teil-1")])


def test_abbruch_vor_dem_senden_gibt_den_auftrag_wieder_frei(welt, monkeypatch, tmp_path):
    """#630: Der Chat schrieb noch, als der Auftrag schon reserviert war."""
    from orbitdesk import folge_dienst as fd
    _reserviert(welt)
    monkeypatch.setattr(fd, "_bindung", lambda *a: ZIEL)
    def belegt(*_a):
        raise fs.Warten("Zielchat noch nicht bereit")
    monkeypatch.setattr(fd, "_bereit", belegt)
    fs.takt(lambda r: _stand(r, welt), lambda r, nr: fd._senden(tmp_path, r, nr))
    assert fs.status()["probe"]["phase"] == "offen" and "nicht bereit" in fs.status()["probe"]["text"]
    gesendet = []
    fs.takt(lambda r: _stand(r, welt), lambda r, nr: gesendet.append(nr) or "eingereiht")
    assert gesendet == [2] and fs.status()["probe"]["phase"] == "versand"


def test_abgeholt_zaehlt_nur_fuer_den_aktuellen_auftrag(monkeypatch, tmp_path):
    """Weder ein älterer noch ein späterer fremder Auftrag darf als Abholung gelten."""
    import json
    from datetime import datetime, timezone
    from orbitdesk import folge_dienst as fd
    ziel = ("claude", "alt")
    monkeypatch.setenv("ORBITDESK_DATEN", str(tmp_path))
    erledigt = fd.chat_nachricht._sitzung_ordner("claude", "alt") / "erledigt"
    erledigt.mkdir(parents=True)
    def ablegen(nid, text):
        (erledigt / f"{nid}.json").write_text(json.dumps(dict(nachricht=text, zeit=datetime.now(timezone.utc).isoformat())), encoding="utf-8")
    r = dict(projekt="probe", pr=8, ziel=2, empfang=fs.bindungsbeleg(ziel))
    monkeypatch.setattr(fd.ld, "worktrees_lesen", lambda _: [])
    monkeypatch.setattr(fd, "_bindung", lambda *a: ziel)
    ablegen("msg-1", "Folgeauftrag: folge_dienst quittieren probe 7 1. weiter")
    ablegen("msg-2", "Etwas ganz anderes")
    assert fd._weckung(tmp_path, r) == ""
    ablegen("msg-0", "Folgeauftrag: folge_dienst quittieren probe 8 2. weiter")
    assert "abgeholt" in fd._weckung(tmp_path, r)


@pytest.mark.parametrize("sekunden,erwartet", [(30, "wartet auf Arbeitsbeginn"), (900, "wartet vermutlich auf dich")])
def test_angenommen_aber_nicht_begonnen_wird_sichtbar(monkeypatch, tmp_path, sekunden, erwartet):
    from datetime import datetime, timedelta, timezone
    from orbitdesk import folge_dienst as fd
    monkeypatch.setattr(fd, "_bindung", lambda *a: ZIEL)
    monkeypatch.setattr(fd.ld, "worktrees_lesen", lambda _: [])
    monkeypatch.setattr(fd.leitwarte_aktivitaet, "aktivitaeten", lambda: [])
    monkeypatch.setattr(fd.chat_inspektor, "agent_ausfuehrungs_status", lambda *a, **k: dict(aktiv=False, status="bereit"))
    seit = (datetime.now(timezone.utc) - timedelta(seconds=sekunden)).isoformat()
    with pytest.raises(fs.Warten, match=erwartet):
        fd._stand(tmp_path, dict(projekt="probe", phase="quittiert", ziel=2, empfang=fs.bindungsbeleg(ZIEL), empfang_zeit=seit))
