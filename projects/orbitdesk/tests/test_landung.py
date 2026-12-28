"""#432: Vom grünen Pull Request bis zum Merge. Künstliche Pull Requests, kein GitHub, kein echter Chat."""
from __future__ import annotations

import json
import threading
from types import SimpleNamespace

import pytest

from orbitdesk import folge_dienst as fd, folgestart as fs, issue_anlegen, issue_reihenfolge as ir, kaskade, landung
from orbitdesk import leitwarte_daten as ld, leitwarte_steuerung as ls, leitwarte_ui, orbi_proaktiv, orbi_ueberblick, projekt_folge as pf
from test_leitwarte_weiter import _snap

A, B = "a" * 40, "b" * 40


class Welt:
    """Gestelltes GitHub, gestellte Chats und eine Uhr. Ein Takt sind 30 Sekunden."""

    def __init__(self, tmp_path):
        self.repo, self.zeit, self.prs, self.gesendet, self.frisch = tmp_path, 1_000_000.0, [], [], {}
        self.ziele, self.master = {"claude": ("claude", "c1"), "codex": ("codex", "x1"), "hermes": ("hermes", "h1")}, "claude"
        self.messung, self.chat, self.ok, self.aufrufe = kaskade.FREI, {"status": "inaktiv", "aktiv": False}, True, 0

    def pr(self, nummer=8, ci="SUCCESS", merge="CLEAN", oid=A, projekt="probe", branch="", **kw):
        roh = {"number": nummer, "title": "GEHEIMER TITEL", "headRefName": branch or f"feat/{projekt}-teil-1", "headRefOid": oid,
               "mergeStateStatus": merge, "isCrossRepository": False, "baseRefName": "main", "author": {"login": "ich"},
               "statusCheckRollup": [{"status": "COMPLETED", "conclusion": ci}] if ci else [], "state": "OPEN", **kw}
        self.prs = [p for p in self.prs if p["number"] != nummer] + [roh]
        return roh

    def run(self, args, _):
        assert args[:3] == ["gh", "pr", "view"]
        self.aufrufe += 1
        roh = next(p for p in self.prs if str(p["number"]) == args[3])
        return json.dumps({**roh, **self.frisch})

    def takt(self, mal=1, schritt=30.0):
        for _ in range(mal):
            self.zeit += schritt
            landung.takt(self.repo, lambda: self.zeit, lambda: [ld.pr_eintrag(p) for p in self.prs], self.run)

    def text(self, nummer=8):
        return landung.status()[str(nummer)]["text"]


@pytest.fixture
def welt(tmp_path, monkeypatch):
    w = Welt(tmp_path)
    monkeypatch.setattr(ir, "PFAD", tmp_path / "folge.sqlite")
    monkeypatch.setattr(fs.chat_inspektor, "ist_sensibles_thema", lambda t: t == "geheim")
    monkeypatch.setattr(fd.anzeige, "automatik_an", lambda: False)
    monkeypatch.setattr(fd.paare, "lesen", lambda: [])
    monkeypatch.setattr(fd.besitz, "lesen", lambda _: "marke")
    monkeypatch.setattr(fd.besitz, "besitzer", lambda _: w.master)
    monkeypatch.setattr(fd.chat_inspektor, "gebundene_sitzung", lambda *a, **k: w.ziele.get(w.master))
    monkeypatch.setattr(fd.chat_inspektor, "agent_ausfuehrungs_status", lambda *a, **k: dict(w.chat))
    monkeypatch.setattr(fd.kaskade, "alle_verfuegbarkeiten", lambda **_: {h: kaskade.HarnessStand(h, w.messung if h == "claude" else kaskade.FREI) for h in w.ziele})
    monkeypatch.setattr(landung.chat_nachricht, "nachricht_stand", lambda *a, **k: {"meldung": "Wartet auf Weckung."})

    def senden(harness, sitzung, thema, text, **_):
        w.gesendet.append((harness, thema, text))
        if w.ok is None:
            raise OSError("weg")
        return SimpleNamespace(ok=w.ok, status="eingereiht", nachricht_id="n1")
    monkeypatch.setattr(landung.chat_nachricht, "senden", senden)
    pf.landen_setzen("probe", True)
    return w


@pytest.mark.parametrize("p, code", [
    (dict(ci="gruen", merge="bereit"), "gruen"), (dict(ci="gruen", merge="nachziehen"), "main_fehlt"), (dict(ci="rot", merge="blockiert"), "rot"),
    (dict(ci="rot", merge="entwurf"), "entwurf"), (dict(ci="rot", merge="bereit", entwurf=True), "entwurf"), (dict(ci="gruen", merge="konflikt"), "konflikt"),
    (dict(ci="laeuft", merge="blockiert"), "laeuft"), (dict(ci="gruen", merge="blockiert", freigabe_fehlt=True), "freigabe_fehlt"),
    (dict(ci="gruen", merge="bereit", freigabe_fehlt=True), "freigabe_fehlt"), (dict(ci="rot", merge="blockiert", freigabe_fehlt=True), "freigabe_fehlt"),
    (dict(ci="gruen", merge="blockiert"), "pflicht_fehlt"), (dict(ci="", merge="bereit"), "keine_pruefung"),
    (dict(ci="gruen", merge="unbekannt"), "unbekannt"), (dict(ci="gruen", merge="gelandet"), "gelandet")])
def test_landezustand(p, code):
    assert ld.landezustand(p) == code
    assert code != "gruen" or ld.landestand(p)["frei"]


def test_vorgabe_ist_aus_und_ruft_nichts_ab(welt):
    pf.landen_setzen("probe", False)
    landung.takt(welt.repo, lambda: 0.0, lambda: pytest.fail("kein Abruf"))
    assert pf.landen() == {} and landung.status() == {}


@pytest.mark.parametrize("ci, merge, stelle", [("SUCCESS", "CLEAN", "gh pr merge 8 --merge --match-head-commit " + A),
                                               ("FAILURE", "BLOCKED", "Ursache"), ("SUCCESS", "BEHIND", "gh pr update-branch 8")])
def test_je_zustand_und_commit_genau_eine_nachricht(welt, ci, merge, stelle):
    welt.pr(ci=ci, merge=merge)
    welt.takt(3)
    assert not welt.gesendet                                   # erst nach zwei ruhigen Minuten
    welt.takt(10)
    assert len(welt.gesendet) == 1 and stelle in welt.gesendet[0][2] and "GEHEIM" not in welt.gesendet[0][2]
    assert "Issue #1" in welt.gesendet[0][2] and "informiert" in welt.text()
    welt.pr(ci=ci, merge=merge, oid=B)
    welt.takt(10)
    assert len(welt.gesendet) == 2 and B in welt.gesendet[1][2]
    welt.pr(ci=None if ci == "x" else "", merge="UNKNOWN", oid=B)
    welt.takt()
    welt.pr(ci=ci, merge=merge, oid=B)
    welt.takt(10)
    assert len(welt.gesendet) == 2                             # derselbe Zustand kehrt zurück: keine neue Nachricht


@pytest.mark.parametrize("kw", [dict(merge="DIRTY"), dict(isDraft=True), dict(reviewDecision="REVIEW_REQUIRED"), dict(ci="FAILURE", reviewDecision="REVIEW_REQUIRED"), dict(merge="BLOCKED"), dict(ci="")])
def test_hindernisse_werden_nur_angezeigt(welt, kw):
    welt.pr(**kw)
    welt.takt(20)
    assert not welt.gesendet and "nur angezeigt" in welt.text()


@pytest.mark.parametrize("kw", [dict(projekt="geheim"), dict(projekt="andere"), dict(isCrossRepository=True), dict(isCrossRepository=None),
                                dict(baseRefName="anders"), dict(oid="kurz")])
def test_fremdes_und_sensibles_bleibt_aussen_vor(welt, kw):
    pf.landen_setzen("geheim", True)
    welt.pr(**kw)
    welt.takt(20)
    assert not welt.gesendet and landung.status() == {}


def test_neustart_nach_dem_reservieren_sendet_nicht_noch_einmal(welt, monkeypatch):
    welt.pr()

    def absturz(*_a, **_k):
        raise KeyboardInterrupt
    with monkeypatch.context() as m, pytest.raises(KeyboardInterrupt):
        m.setattr(landung.chat_nachricht, "senden", absturz)
        welt.takt(10)
    welt.takt(5)
    assert not welt.gesendet and "nicht bestätigt" in welt.text()
    welt.takt(65)
    assert not welt.gesendet and "Versand ungeklärt" in welt.text()


@pytest.mark.parametrize("ok", [False, None])
def test_fehlgeschlagener_versand_wird_nicht_wiederholt(welt, ok):
    welt.ok = ok
    welt.pr()
    welt.takt(80)
    assert len(welt.gesendet) == 1 and "nicht bestätigt" in welt.text()


def test_zwei_gleichzeitige_takte_senden_zusammen_einmal(welt):
    welt.pr()
    welt.takt(3)
    welt.zeit += 200
    faeden = [threading.Thread(target=lambda: landung.takt(welt.repo, lambda: welt.zeit, lambda: [ld.pr_eintrag(p) for p in welt.prs], welt.run))
              for _ in range(4)]
    [f.start() for f in faeden]
    [f.join() for f in faeden]
    assert len(welt.gesendet) == 1


@pytest.mark.parametrize("frisch", [{"headRefOid": B}, {"state": "MERGED"}, {"mergeStateStatus": "DIRTY"}, {"isDraft": True}])
def test_frische_abfrage_vor_dem_versand_entscheidet(welt, frisch):
    welt.pr()
    welt.frisch = frisch
    welt.takt(10)
    assert not welt.gesendet and "gerade geändert" in welt.text()


def test_alter_github_stand_loest_nichts_aus(welt, monkeypatch):
    monkeypatch.setattr(ld, "prs_lesen", lambda repo, bei_alt: bei_alt("", OSError()))
    with pytest.raises(fs.Warten):
        landung.takt(welt.repo)
    assert landung.status() == {}


def test_unvollstaendige_liste_loest_nichts_aus(welt):
    welt.pr(8)
    welt.takt(10)
    voll = [ld.pr_eintrag(welt.pr(100 + n, branch=f"feat/probe-teil-{n}")) for n in range(ld.GH_LIMIT)]
    with pytest.raises(fs.Warten, match="nicht vollständig"):
        landung.takt(welt.repo, lambda: welt.zeit + 500, lambda: voll, welt.run)
    assert len(welt.gesendet) == 1 and "informiert" in welt.text()


def test_im_limit_wartet_die_nachricht_und_folgt_dem_wechsel(welt):
    welt.messung = kaskade.LIMIT
    welt.pr()
    welt.takt(20)
    assert not welt.gesendet and "im Limit" in welt.text() and not welt.aufrufe
    welt.master = "codex"                                      # die Kaskade hat übergeben, die Landung wechselt nie selbst
    welt.takt(20)
    assert [g[0] for g in welt.gesendet] == ["codex"]


def test_limit_vorbei_ohne_wechsel(welt):
    welt.messung = kaskade.LIMIT
    welt.pr()
    welt.takt(20)
    welt.messung = kaskade.FREI
    welt.takt(20)
    assert [g[0] for g in welt.gesendet] == ["claude"]


def test_schweigender_chat_wird_sichtbar_und_nur_ein_neuer_chat_geweckt(welt):
    welt.pr()
    welt.takt(10)
    welt.takt(70)
    assert len(welt.gesendet) == 1 and "meldet sich nicht" in welt.text() and "Wartet auf Weckung" in welt.text()
    welt.master = "codex"
    welt.takt(10)
    assert [g[0] for g in welt.gesendet] == ["claude", "codex"]
    welt.master = "claude"
    welt.takt(150)
    assert len(welt.gesendet) == 2                             # höchstens zwei Versuche


def test_zuruecktausch_vor_dem_zweiten_versand_weckt_den_ersten_nicht_erneut(welt):
    welt.pr()
    welt.takt(75)
    welt.master = "codex"
    welt.takt(1)                                               # wieder geöffnet, die Ruhezeit läuft noch
    welt.master = "claude"
    welt.takt(20)
    assert [g[0] for g in welt.gesendet] == ["claude"] and "schon bekommen" in welt.text()


def test_gleichzeitige_reservierung_vergibt_nur_einen_landeplatz(welt):
    welt.pr(8)
    welt.pr(9, branch="feat/probe-teil-2")
    welt.takt(2)
    acht, neun = sorted(landung._zeilen(), key=lambda z: z["pr"])        # beide Durchgänge haben eine freie Reihe gelesen
    assert landung._reservieren(acht, "x", {8, 9}, welt.zeit)
    assert not landung._reservieren(acht, "x", {8, 9}, welt.zeit)
    with pytest.raises(fs.Warten, match="landet gerade"):
        landung._reservieren(neun, "x", {8, 9}, welt.zeit)


def test_arbeitender_chat_wird_nicht_gestoert_und_gilt_nicht_als_schweigend(welt):
    welt.chat = {"status": "rechnet", "aktiv": True}
    welt.pr()
    welt.takt(10)
    assert not welt.gesendet and "arbeitet gerade" in welt.text()
    welt.chat = {"status": "bereit", "aktiv": False}
    welt.takt()
    welt.chat = {"status": "rechnet", "aktiv": True}
    welt.takt(80)
    assert len(welt.gesendet) == 1 and "informiert" in welt.text()


def test_unklarer_chat_und_hermes_werden_nicht_geweckt(welt):
    welt.pr()
    welt.chat = {"status": "unbekannt", "aktiv": False}
    welt.takt(10)
    assert "unklar" in welt.text()
    welt.master = "hermes"
    welt.takt(10)
    assert not welt.gesendet and "kostet Geld" in welt.text()


def test_immer_nur_ein_pull_request_landet(welt):
    welt.pr(8)
    welt.pr(9, branch="feat/probe-teil-2")
    welt.pr(10, ci="FAILURE", branch="feat/probe-teil-3")
    welt.takt(10)
    assert sorted(g[2].split(" (")[0] for g in welt.gesendet) == ["OrbitDesk zu PR #10", "OrbitDesk zu PR #8"]
    assert "Ein anderer Pull Request landet" in welt.text(9)
    welt.prs = [p for p in welt.prs if p["number"] != 8]       # 8 ist gemergt
    welt.takt()
    assert len(welt.gesendet) == 3 and "PR #9" in welt.gesendet[2][2] and "8" not in landung.status()


def test_schweigender_haelt_die_reihe_nicht_auf(welt):
    welt.pr(8)
    welt.pr(9, branch="feat/probe-teil-2")
    welt.takt(80)
    assert len(welt.gesendet) == 2


def test_ausschalten_nimmt_wartendes_zurueck(welt):
    welt.pr()
    welt.takt(2)
    pf.landen_setzen("probe", False)
    assert landung.status() == {} and landung._zeilen() == []


def test_automatische_updates_werden_genau_einmal_zur_aufgabe(welt, monkeypatch):
    (welt.repo / ".githooks").mkdir()
    (welt.repo / ".githooks" / "branch-projekte.txt").write_text("# x\n@immer A.md\nprobe|pr  02_X/probe/  .github/workflows/p.yml\ngeheim 02_X/geheim/\n", encoding="utf-8")
    rufe = []
    neu = lambda *a, **k: rufe.append((a, k)) or (77, "x")     # noqa: E731
    pf.landen_setzen("geheim", True)
    for nr, ordner in ((20, "pip/02_X/probe/lib-1"), (21, "pip/02_X/geheim/lib-1"), (22, "github_actions/actions/x-1")):
        welt.pr(nr, branch="dependabot/" + ordner, author={"login": "app/dependabot"})
    prs = [ld.pr_eintrag(p) for p in welt.prs]
    for _ in range(3):
        landung.updates(welt.repo, prs, pf.landen(), 1.0, neu)
    assert len(rufe) == 1 and rufe[0][0][0] == "probe" and rufe[0][1]["herkunft"] == "Von OrbitDesk"
    assert "Aufgabe #77" in welt.text(20) and "21" not in landung.status() and "ohne Projekt" in welt.text(22)
    monkeypatch.setattr(landung, "updates", lambda *a, **k: None)
    welt.takt(10)
    assert not welt.gesendet and "Aufgabe #77" in welt.text(20)


def test_aufgabe_nennt_ihre_herkunft():
    assert "Von OrbitDesk angelegt" in issue_anlegen._text("T", "x", "Von OrbitDesk") and "Über Orbi angelegt" in issue_anlegen._text("T", "x")


def test_schalter_fragt_erst_und_sperrt_sensible(tmp_path, welt):
    pf.landen_setzen("probe", False)
    auf = lambda: _snap(tmp_path)                              # noqa: E731
    frage = ls.ausfuehren({"art": "landen", "thema": "probe", "wert": True}, auf)
    assert frage["wartet"] and "selbst zusammenführen" in frage["frage"] and pf.landen() == {}
    assert ls.ausfuehren({"art": "landen", "thema": "probe", "wert": True, "bestaetigt": True}, auf)["ok"]
    themen = {t["thema"]: t for t in ls.stand(auf, lambda: [], dict)["themen"]}
    assert themen["probe"]["landen"] is True and themen["probe"]["weiter"] is False and themen["geheim"]["landen"] is None
    with pytest.raises(ls.SteuerFehler):
        ls.ausfuehren({"art": "landen", "thema": "geheim", "wert": True, "bestaetigt": True}, auf)


def test_orbi_berichtet_je_zustand_einmal_und_schweigen_dringend():
    p = {"nummer": 8, "titel": "x", "ci": "gruen", "merge": "bereit", "oid": A, "aktualisiert": "1"}
    eins, zwei = orbi_proaktiv.pr_hinweise([p])[0], orbi_proaktiv.pr_hinweise([{**p, "aktualisiert": "2"}])[0]
    assert eins["kennung"] == zwei["kennung"] and "Prüfung grün" in eins["text"] and eins["stufe"] == 1
    klemmt = orbi_proaktiv.pr_hinweise([p], {"8": {"phase": "schweigt", "text": "Chat meldet sich nicht"}})[0]
    assert klemmt["stufe"] == 2 and "meldet sich nicht" in klemmt["text"] and klemmt["kennung"] != eins["kennung"]
    assert orbi_proaktiv.pr_hinweise([{**p, "ci": "laeuft"}]) == []
    board = {"prs": [{**p, "projekt": "orbitdesk", "branch": "feat/orbitdesk-x-5"}], "landungen": {"8": {"text": "Claude Code ist informiert"}}}
    assert "Der Projektchat in Claude Code weiß Bescheid" in orbi_ueberblick._landung(board, 5).text


def test_oberflaeche_und_kein_merge_im_modul():
    js = leitwarte_ui.render_js()
    assert "Pull Requests zu Ende bringen" in js and 'wache.satz || wache.text' in js and "OrbitDesk führt nicht selbst zusammen" in js
    quelle = open(landung.__file__, encoding="utf-8").read()
    assert '"merge",' not in quelle and "auto-merge" not in quelle and quelle.count("run([") == 1
