"""#428: Wartende Shuttles fortsetzen – Vorschau ohne Wirkung, ein „ja“, kein Doppelstart, getrennte Belege."""
from __future__ import annotations

import json
import threading
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from orbitdesk import (besitz, chat_inspektor, chat_nachricht, chat_zuordnung, entscheidungen, fortsetzen as fo, kaskade, leitwarte_daten as ld,
                             leitwarte_orbi, leitwarte_ui, modi, orbi_sitzung, sprach_agent)

PROJEKTE = ["shotreader", "readfree", "orbitdesk", "personal-ai-agent"]


def vor(minuten):
    return (datetime.now(timezone.utc) - timedelta(minutes=minuten)).isoformat()


@pytest.mark.parametrize("text, art, projekt, programm", [
    ("ShotReader bitte in Claude fortführen", "eins", "shotreader", "claude"), ("Shot Reader in Antigravity fortsetzen", "eins", "shotreader", "agy"),
    ("Hey, schau wieder ShotReader bitte fortführen in Anthropic.", "eins", "shotreader", "claude"),
    ("Führe readFREE in Codex weiter", "eins", "readfree", "codex"), ("Setze das Projekt OrbitDesk fort", "eins", "orbitdesk", ""),
    ("Mach mit ShotReader weiter", "eins", "shotreader", ""),
    ("Setze alle wartenden Shuttles fort", "alle", "", ""), ("Alle wartenden Projekte in Codex fortsetzen", "alle", "", "codex"),
    ("Lass alle weitermachen", "alle", "", ""), ("Alle wartenden Shuttles nach Kontingent fortsetzen", "alle", "", ""),
    ("Die fehlgeschlagenen noch einmal versuchen", "nochmal", "", ""), ("Was wurde fortgesetzt?", "stand", "", ""),
    ("ShotReder in Claude fortführen", "rueckfrage", "", ""), ("ShotReader in Klotz fortführen", "rueckfrage", "shotreader", ""),
    ("Banane in Claude fortführen", "rueckfrage", "", ""),
])
def test_befehle(text, art, projekt, programm):
    b = fo.befehl(text, PROJEKTE)
    assert b is not None and (b.art, b.projekt, b.programm) == (art, projekt, programm)
    assert art != "rueckfrage" or "nichts gestartet" in b.text


@pytest.mark.parametrize("text", ["Was macht ShotReader?", "Setz ShotReader auf Codex", "ja", "Mach das Fenster weiter", "Wer hat noch Kontingent?",
                                  "Übergib ShotReader an Codex", "Lande #21", "Erzähl weiter"])
def test_anderes_bleibt_beim_bisherigen_weg(text):
    assert fo.befehl(text, PROJEKTE) is None


@pytest.fixture
def welt(monkeypatch, umgebung):
    """Projekte mit echtem Profil und echter Besitzmarke im Wegwerfordner; Versand und Messung sind erfunden."""
    monkeypatch.setattr(chat_inspektor, "ist_sensibles_thema", lambda t: t == "geheim")
    w = SimpleNamespace(gesendet=[], neu=[], chats={("alpha", "claude"): "sitzung-a", ("alpha", "codex"): "sitzung-c", ("beta", "claude"): "sitzung-b"},
                        frei={"claude", "codex", "agy"}, ergebnis=chat_nachricht.SendeErgebnis(True, "eingereiht", "claude", "x", "ok", nachricht_id="msg-1"), fragen=set())
    for p in ("alpha", "beta", "gamma"):
        modi.thema_anlegen(p, modi.KONTINGENT, repo=umgebung.repo)
    monkeypatch.setattr(kaskade, "alle_verfuegbarkeiten", lambda **k: {h: kaskade.HarnessStand(h, kaskade.FREI if h in w.frei else kaskade.LIMIT, "", 40.0) for h in fo.NAME})
    monkeypatch.setattr(chat_inspektor, "gebundene_sitzung", lambda t, harness=None, **k: (harness, w.chats[(t, harness)]) if (t, harness) in w.chats else None)
    monkeypatch.setattr(chat_inspektor, "gebundene_sitzungen", lambda t=None, harness=None, **k: [(a, h, s) for (a, h), s in w.chats.items() if a == t and h == harness])
    monkeypatch.setattr(chat_nachricht, "senden", lambda h, sid, t, text, **k: (w.gesendet.append((h, sid, t, text)), w.ergebnis)[1])
    monkeypatch.setattr(entscheidungen, "offene_lesen", lambda t=None, **k: [1] if t in w.fragen else [])
    baum = lambda p, nr, **k: dict(name="wt-" + p, projekt=p, branch=f"feat/{p}-x-{nr}", ungesichert=0, ungepusht=0, eigene=1, geaendert=vor(200), commits=[]) | k  # noqa: E731
    w.board = dict(stand_alter_s=1, fehler=[], prs=[], gelandet=[], issues=[dict(nummer=11, titel="Alpha v0.1: Suche", kurz=None)], folgestarts={},
                   worktrees=[baum("alpha", 11, ungesichert=8), baum("beta", 21), baum("gamma", 31), baum("geheim", 41), dict(name="wt-frei", projekt="frei", branch="detached")],
                   belegungen={"alpha": dict(status="unbekannt", zuletzt=dict(harness="Claude", zeit=vor(95)))})
    w.umgebung = umgebung
    monkeypatch.setattr(fo.zusammenhang, "von_hand", lambda *a: "")
    monkeypatch.setattr(fo.zusammenhang, "vor_zustellung", lambda *a: True)
    monkeypatch.setattr(fo.zusammenhang, "freitext_erlaubt", lambda *a: "Ada" not in a[0])      # die Notiz (#279) braucht ein echtes Git-Repo, eigene Tests
    return w


def eintrag(w, projekt, programm=""):
    return next(e for e in fo.vorschau(w.board, programm) if e.projekt == projekt)


def test_vorschau_nennt_alles_und_aendert_nichts(welt):
    vorher = {p: welt.umgebung.marke(p) for p in ("alpha", "beta", "gamma")}
    text, start = fo.vorschau_text(fo.vorschau(welt.board))
    assert text.startswith("2 fortsetzen?") and [e.projekt for e in start] == ["alpha", "beta"]
    assert "alpha #11: wartet seit 2 Std., zuletzt Claude, weiter in Claude (40 % verbraucht), 8 ungesicherte Dateien bleiben unberührt." in text
    assert "gamma #31: übersprungen, Claude hat keinen Chat dazu, Codex hat keinen Chat dazu, Antigravity hat keinen Chat dazu." in text
    assert "geheim" not in text and "Hermes" not in text
    assert welt.gesendet == [] and not fo._datei().exists() and vorher == {p: welt.umgebung.marke(p) for p in vorher}


@pytest.mark.parametrize("aenderung, grund", [
    (lambda w: w.board["belegungen"].update(alpha=dict(status="aktiv", branch="feat/alpha-x-11", harness="Claude Code", art="testen")), "arbeitet schon daran"),
    (lambda w: w.board["belegungen"].update(alpha=dict(status="aktiv", branch="feat/alpha-x-11", harness="claude", art="wartet")), "Antwort von dir"),
    (lambda w: w.fragen.add("alpha"), "Antwort von dir"),
    (lambda w: w.board["belegungen"].update(alpha=dict(status="mehrdeutig")), "nicht eindeutig"),
    (lambda w: w.board["prs"].append(dict(nummer=5, branch="feat/alpha-x-11", ci="laeuft", merge="blockiert")), "nur auf Prüfung oder Merge"),
    (lambda w: w.board["prs"].append(dict(nummer=5, branch="feat/alpha-x-11", ci="gruen", merge="bereit", landung=dict(frei=True))), "nur auf Prüfung oder Merge"),
    (lambda w: w.board["gelandet"].append(dict(nummer=5, branch="feat/alpha-x-11")), "Aufräumen"),
    (lambda w: w.board["worktrees"].append(dict(w.board["worktrees"][0], name="wt-alpha2", branch="fix/alpha-y-12")), "mehrere Arbeitsordner"),
    (lambda w: w.board["worktrees"][0].update(gesperrt=True), "gesperrt"),
    (lambda w: w.board["folgestarts"].update(alpha=dict(phase="versand")), "Folgeauftrag"),
    (lambda w: w.board["worktrees"][0].update(geaendert=vor(1)), "eben noch gearbeitet"),
    (lambda w: w.frei.clear(), "ist im Limit"),
    (lambda w: w.umgebung.marke_setzen("reserviert x y", "alpha"), "Zuständigkeit ist nicht eindeutig"),
])
def test_uebersprungen_mit_grund(welt, aenderung, grund):
    aenderung(welt)
    assert grund in eintrag(welt, "alpha").grund


def test_rote_pruefung_und_konflikt_sind_arbeit(welt):
    welt.board["prs"].append(dict(nummer=5, branch="feat/alpha-x-11", ci="rot", merge="blockiert"))
    welt.board["prs"][0]["landung"] = ld.landestand(welt.board["prs"][0])
    assert eintrag(welt, "alpha").ziel == "claude"


def test_limit_wechselt_das_programm_ohne_dauerhafte_profilaenderung(welt):
    welt.frei.discard("claude")
    e = eintrag(welt, "alpha")
    assert (e.ziel, e.wechsel, e.fest) == ("codex", "claude", False)
    ok, text = fo.starten(json.loads(fo.als_auswahl([e])), lambda: welt.board)
    assert ok and welt.gesendet[0][:3] == ("codex", "sitzung-c", "alpha")
    assert besitz.besitzer(welt.umgebung.marke("alpha")) == "codex" and modi.profil("alpha").master == modi.KONTINGENT


def test_fester_master_gilt_beim_sammelbefehl_und_wird_beim_nennen_angesagt(welt):
    modi.master_setzen("alpha", "claude", repo=welt.umgebung.repo)
    welt.frei.discard("claude")
    assert "Claude ist im Limit" in eintrag(welt, "alpha").grund
    assert "der feste Master wechselt mit" in fo.zeile(eintrag(welt, "alpha", "codex"))


def test_start_gibt_stand_mit_und_startet_nie_doppelt(welt):
    auswahl = json.loads(fo.als_auswahl([eintrag(welt, "alpha")]))
    ok, text = fo.starten(auswahl, lambda: welt.board)
    assert ok and "1 von 1 fortgesetzt" in text and "eingereiht, noch nicht abgeholt" in text
    nachricht = welt.gesendet[0][3]
    for teil in ("Issue #11", "wt-alpha", "feat/alpha-x-11", "8 Dateien sind noch nicht gesichert", "nichts verwerfen"):
        assert teil in nachricht, teil
    ok, text = fo.starten(auswahl, lambda: welt.board)
    assert not ok and "schon fortgesetzt" in text and len(welt.gesendet) == 1


def test_gleichzeitige_starts_senden_einmal(welt):
    e, tor, ergebnisse = eintrag(welt, "alpha"), threading.Barrier(4), []

    def lauf():
        tor.wait()
        ergebnisse.append(fo._einen_starten(e)[0])
    faeden = [threading.Thread(target=lauf) for _ in range(4)]
    [f.start() for f in faeden], [f.join() for f in faeden]
    assert len(welt.gesendet) == 1 and ergebnisse.count("gesendet") == 1


def test_zustandswechsel_nach_der_vorschau_haelt_nur_dieses_projekt_an(welt):
    auswahl = json.loads(fo.als_auswahl([eintrag(welt, "alpha"), eintrag(welt, "beta")]))
    welt.board["belegungen"]["alpha"] = dict(status="aktiv", branch="feat/alpha-x-11", harness="codex", art="schreiben")
    ok, text = fo.starten(auswahl, lambda: welt.board)
    assert ok and "1 von 2" in text and "alpha: nicht gestartet, Codex arbeitet schon daran." in text and [g[2] for g in welt.gesendet] == ["beta"]
    welt.board["stand_alter_s"] = 900
    assert "veraltet" in fo.starten(auswahl[1:], lambda: welt.board)[1] and len(welt.gesendet) == 1


def test_geaendertes_ziel_braucht_eine_neue_bestaetigung(welt):
    auswahl = json.loads(fo.als_auswahl([eintrag(welt, "alpha")]))
    welt.chats[("alpha", "claude")] = "sitzung-neu"
    del welt.chats[("alpha", "claude")]
    ok, text = fo.starten(auswahl, lambda: welt.board)
    assert not ok and "seit der Vorschau hat sich etwas geändert" in text and welt.gesendet == []


def test_nur_fehlgeschlagene_werden_wiederholt_unklare_nie(welt, monkeypatch):
    welt.ergebnis = chat_nachricht.SendeErgebnis(False, "fehler", "claude", "x", "kaputt")
    assert not fo.starten(json.loads(fo.als_auswahl([eintrag(welt, "alpha")])), lambda: welt.board)[0]
    assert fo.fehlgeschlagene() == {"alpha": "claude"} and eintrag(welt, "alpha").grund == ""

    def kaputt(*a, **k):
        raise RuntimeError("mittendrin")
    monkeypatch.setattr(chat_nachricht, "senden", kaputt)
    ok, text = fo.starten(json.loads(fo.als_auswahl([eintrag(welt, "beta")])), lambda: welt.board)
    assert not ok and "Zustellung unklar" in text and "beta" not in fo.fehlgeschlagene() and "schon fortgesetzt" in eintrag(welt, "beta").grund


def test_belege_trennen_zugestellt_abgeholt_und_arbeitet(welt, monkeypatch):
    fo.starten(json.loads(fo.als_auswahl([eintrag(welt, "alpha")])), lambda: welt.board)
    assert "alpha (Claude): eingereiht, noch nicht abgeholt, Arbeit noch nicht belegt." in fo.belege(welt.board)
    monkeypatch.setattr(chat_nachricht, "nachricht_stand", lambda sid, nid: dict(status="abgeholt"))
    assert "alpha (Claude): abgeholt, Arbeit noch nicht belegt." in fo.belege(welt.board)
    alle = fo._lesen()
    fo._merken("alpha", dict(alle["alpha"], zeit=vor(2)))
    welt.board["belegungen"]["alpha"] = dict(status="aktiv", harness="Codex", zeit=vor(0), branch="feat/alpha-x-11")
    assert "arbeitet wirklich" not in fo.belege(welt.board)      # ein anderes Programm ist kein Beleg
    welt.board["belegungen"]["alpha"]["harness"] = "Claude Code"
    assert "alpha (Claude): arbeitet wirklich weiter." in fo.belege(welt.board)


def test_neuer_chat_nur_bei_genanntem_programm_mit_ansage(welt, monkeypatch, tmp_path):
    ordner = tmp_path / "wt-gamma"
    ordner.mkdir()
    monkeypatch.setattr(ld, "repo_wurzel", lambda: tmp_path)
    monkeypatch.setattr(ld, "worktrees_lesen", lambda repo, lokal=False: [dict(name="wt-gamma", branch="feat/gamma-x-31", pfad=str(ordner))])
    aufrufe = []
    monkeypatch.setattr(fo.subprocess, "Popen", lambda args, **k: aufrufe.append((args, k)))
    monkeypatch.setattr("shutil.which", lambda n: "C:/x/claude.cmd")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "geheim")
    e = eintrag(welt, "gamma", "claude")
    assert "hat keinen Chat" in eintrag(welt, "gamma", "hermes").grund
    assert e.neu and "dafür lege ich einen neuen Claude-Chat an" in fo.zeile(e)
    ok, text = fo.starten(json.loads(fo.als_auswahl([e])), lambda: welt.board)
    assert ok and "neuer Claude-Chat" in text and len(aufrufe) == 1
    args, k = aufrufe[0]
    assert args[1] == "--session-id" and chat_zuordnung.zuordnung_lesen()["claude:" + args[2]] == "gamma"
    assert k["cwd"] == str(ordner) and "ANTHROPIC_API_KEY" not in k["env"]


def test_projekt_ohne_profil_wird_erst_beim_start_angelegt(welt):
    welt.board["worktrees"].append(dict(welt.board["worktrees"][0], name="wt-delta", projekt="delta", branch="feat/delta-bild"))
    welt.chats[("delta", "codex")] = "sitzung-d"
    e = eintrag(welt, "delta", "codex")
    assert e.grund == "" and "delta" not in modi.lesen()
    assert fo.starten(json.loads(fo.als_auswahl([e])), lambda: welt.board)[0]
    assert modi.profil("delta").master == modi.KONTINGENT and besitz.besitzer(welt.umgebung.marke("delta")) == "codex"
    assert "die angefangene Arbeit" in welt.gesendet[0][3]


def test_gespraech_vorschau_dann_ja(welt, monkeypatch):
    s = orbi_sitzung.Sitzung()
    monkeypatch.setattr(orbi_sitzung, "_SITZUNG", s)
    monkeypatch.setattr(s, "_roh_vom_modell", lambda *a, **k: pytest.fail("kein Modell"))
    monkeypatch.setattr(sprach_agent, "kontext_neu_anstossen", lambda: None)
    frage = lambda t: leitwarte_orbi.frage(t, board_fn=lambda: welt.board)  # noqa: E731
    erg = frage("Alle wartenden Shuttles fortsetzen")
    assert erg["wartet"] and erg["intent"] == "fortsetzen" and "2 fortsetzen?" in erg["antwort"] and welt.gesendet == []
    assert "nichts geändert" in frage("nein")["antwort"] and "wartet" not in frage("Banane in Claude fortführen")
    frage("Alpha in Claude fortführen")
    assert "1 von 1 fortgesetzt" in frage("ja")["antwort"] and len(welt.gesendet) == 1
    assert "eingereiht" in frage("Was wurde fortgesetzt?")["antwort"]


def test_oberflaeche():
    js, html = leitwarte_ui.render_js(), leitwarte_ui.render_html()
    assert "Alle wartenden Shuttles fortsetzen" in html
    assert 'fortführen …"' in js and "if (x.d.wartet) { bestaetigen(antwort, " in js
