"""#391: Orbi spricht über die Abo-Programme; Auswahl, Reihenfolge, offener Prozess und Auskunft zur Aufgabe."""
from __future__ import annotations

import json
import os
import queue
import subprocess
import sys
from pathlib import Path

import pytest

from orbitdesk import anzeige, orbi_aufgabe, orbi_brain, orbi_harness, orbi_sitzung, sprach_agent

_PROGRAMM = orbi_harness.programm


class Attrappe:
    """Prozess ohne Programm: Antworten kommen aus `regel(objekt) -> [Zeilen]`."""

    def __init__(self, regel):
        self.regel, self.gesendet, self.ende = regel, [], None
        self._aus: queue.Queue = queue.Queue()
        self.stdin, self.stdout = self, iter(self._aus.get, None)

    def write(self, zeile):
        objekt = json.loads(zeile)
        self.gesendet.append(objekt)
        for z in self.regel(objekt):
            self._aus.put(z if isinstance(z, str) else json.dumps(z))

    def flush(self):
        pass

    def close(self):
        self.ende = 0
        self._aus.put(None)

    def poll(self):
        return self.ende

    def wait(self, timeout=None):
        return self.ende

    def kill(self):
        self.ende = -9


@pytest.fixture
def programme(monkeypatch):
    monkeypatch.setattr(orbi_harness, "programm", lambda harness: [harness + ".exe"])


def _claude(o):
    return ["kein json\n", {"type": "system"}, {"type": "result", "subtype": "success", "result": "Läuft gut."}]


def _codex(o):
    if o.get("method") == "initialize":
        return [{"id": o["id"], "result": {}}]
    if o.get("method") == "thread/start":
        return [{"method": "thread/started", "params": {}}, {"id": o["id"], "result": {"thread": {"id": "t1"}}}]
    if o.get("method") == "turn/start":
        return [{"id": o["id"], "result": {}}, {"method": "item/agentMessage/delta", "params": {"delta": "Test "}},
                {"method": "item/agentMessage/delta", "params": {"delta": "läuft."}},
                {"method": "turn/completed", "params": {"turn": {"status": "completed"}}}]
    return []


# --- offener Prozess ---------------------------------------------------------------------------

def test_prozess_bleibt_fuer_folgefragen_offen(programme):
    gestartet = []

    def starten(liste):
        gestartet.append(Attrappe(_claude))
        return gestartet[-1]

    leitung = orbi_harness.Leitung(starten)
    assert leitung.frage("claude", "m", "Eins", 2) == "Läuft gut."
    assert leitung.frage("claude", "m", "Zwei", 2) == "Läuft gut."
    assert len(gestartet) == 1 and [o["message"]["content"] for o in gestartet[0].gesendet] == ["Eins", "Zwei"]
    leitung.aufraeumen(alle=True)
    assert gestartet[0].ende is not None


def test_nach_zwoelf_fragen_und_nach_fehler_kommt_ein_frischer_prozess(programme):
    gestartet = []

    def starten(liste):
        regel = _claude if len(gestartet) != 1 else lambda o: [{"type": "result", "subtype": "error", "is_error": True}]
        gestartet.append(Attrappe(regel))
        return gestartet[-1]

    leitung = orbi_harness.Leitung(starten)
    for _ in range(orbi_harness.FRAGEN_JE_PROZESS):
        leitung.frage("claude", "m", "x", 2)
    with pytest.raises(orbi_harness.HarnessFehler):
        leitung.frage("claude", "m", "x", 2)
    assert leitung.frage("claude", "m", "x", 2) == "Läuft gut."
    assert len(gestartet) == 3 and gestartet[1].ende is not None
    leitung.aufraeumen(alle=True)


def test_codex_oeffnet_ein_gespraech_nur_lesend_mit_denkstufe_hoch(programme):
    p = Attrappe(_codex)
    leitung = orbi_harness.Leitung(lambda liste: p)
    leitung.vorwaermen("codex", "gpt-6.3-astra")
    assert [o.get("method") for o in p.gesendet] == ["initialize", "initialized", "thread/start"]   # keine Frage
    assert leitung.frage("codex", "gpt-6.3-astra", "Stand?", 2) == "Test läuft."
    start, runde = p.gesendet[2]["params"], p.gesendet[3]["params"]
    assert (start["sandbox"], start["approvalPolicy"], start["ephemeral"]) == ("read-only", "never", True)
    assert runde["effort"] == "high" and start["model"] == "gpt-6.3-astra"
    leitung.aufraeumen(alle=True)


def test_antigravity_hakt_bei_leerer_antwort_genau_einmal_nach(programme):
    antworten = iter(["", "Drei Schritte fertig."])
    p = Attrappe(lambda o: [{"event": "result", "result": {"status": "SUCCESS", "response": next(antworten)}}])
    leitung = orbi_harness.Leitung(lambda liste: p)
    assert leitung.frage("agy", "m", "Stand?", 2) == "Drei Schritte fertig."
    assert len(p.gesendet) == 2 and orbi_harness.GRUNDREGEL in p.gesendet[0]["message"]["content"]
    leitung.aufraeumen(alle=True)


def test_zeitgrenze_beendet_den_prozess(programme):
    p = Attrappe(lambda o: [])
    with pytest.raises(orbi_harness.HarnessFehler, match="Zeitgrenze"):
        orbi_harness.Leitung(lambda liste: p).frage("claude", "m", "x", 0.05)
    assert p.ende is not None


def test_aufrufe_ohne_schluessel_werkzeuge_und_schreibrechte(programme):
    sauber = orbi_harness.umgebung({"PATH": "p", "OPENAI_API_KEY": "x", "ANTHROPIC_BASE_URL": "x",  # pii-schranke: erlaubt
                                    "OPENROUTER_API_KEY": "x", "CLAUDECODE": "1", "GEMINI_API_KEY": "x"})
    assert sauber == {"PATH": "p"}
    claude = orbi_harness.befehl("claude", "m")
    assert claude[claude.index("--tools") + 1] == "" and claude[claude.index("--setting-sources") + 1] == ""
    assert "--no-session-persistence" in claude and "--strict-mcp-config" in claude
    codex = orbi_harness.befehl("codex", "m")      # #522: ohne Hooks, Plugins, Kommandozeile und Websuche
    assert codex[1] == "app-server" and "web_search=disabled" in codex
    assert {f"features.{n}=false" for n in ("hooks", "plugins", "shell_tool", "unified_exec")} <= set(codex)
    assert codex[2::2] == ["-c"] * (len(orbi_harness.CODEX_AUS) + 1)
    agy = orbi_harness.befehl("agy", "m")
    assert "--sandbox" in agy and agy[agy.index("--mode") + 1] == "plan"
    assert not any("skip-permissions" in t for t in claude + agy)


# --- Auswahl -------------------------------------------------------------------------------------

def test_vier_programme_mit_den_gewuenschten_modellen():
    assert orbi_brain.BRAIN_PROFILE["claude"] == ("claude", "claude-opus-5-6")
    assert orbi_brain.BRAIN_PROFILE["codex"] == ("codex", "gpt-6.3-astra")
    assert orbi_brain.BRAIN_PROFILE["antigravity"][0] == "agy"
    assert orbi_brain.BRAIN_PROFILE["hermes"] == ("openrouter", "deepseek/deepseek-v4.1-flash")
    assert {"claude", "codex", "antigravity", "hermes"} <= set(anzeige.BRAIN_MODI)


@pytest.mark.parametrize("staende, erwartet", [
    ({"claude": "frei", "codex": "frei", "antigravity": "frei"}, "claude"),
    ({"claude": "limit", "codex": "frei", "antigravity": "frei"}, "codex"),
    ({"claude": "limit", "codex": "limit", "antigravity": "frei"}, "antigravity"),
    ({"claude": "limit", "codex": "limit", "antigravity": "limit"}, "hermes"),
    ({"claude": "unbekannt", "codex": "frei", "antigravity": "frei"}, "codex"),
    ({"claude": "unbekannt", "codex": "limit", "antigravity": "limit"}, "claude"),
])
def test_automatik_nimmt_das_erste_freie(programme, staende, erwartet):
    assert orbi_brain.waehle_brain("auto", staende=staende).profil == erwartet


def test_automatik_wechselt_wenn_ein_programm_nicht_antwortet(programme, monkeypatch):
    gefragt = []

    def frage(harness, modell, messages, **k):
        gefragt.append(harness)
        if harness == "claude":
            raise orbi_harness.HarnessFehler("claude", "Zeitgrenze erreicht")
        return "Antwort"

    monkeypatch.setattr(orbi_harness, "frage", frage)
    erg = orbi_brain.aufrufen([{"role": "user", "content": "Status"}], modus="auto", umgebung={},
                              staende={"claude": "frei", "codex": "frei", "antigravity": "frei"})
    assert gefragt == ["claude", "codex"] and erg["profil"] == "codex"
    assert erg["ersatz_fuer"] == "claude" and "Zeitgrenze" in erg["ersatz_grund"]


def test_feste_wahl_wechselt_nie_still(programme, monkeypatch):
    def frage(harness, *a, **k):
        raise orbi_harness.HarnessFehler(harness, "Limit oder Fehler gemeldet")

    monkeypatch.setattr(orbi_harness, "frage", frage)
    monkeypatch.setattr(orbi_brain, "_http_aufrufen", lambda *a, **k: pytest.fail("bezahlter Weg ohne Hinweis"))
    with pytest.raises(orbi_harness.HarnessFehler) as fehler:
        orbi_brain.aufrufen([{"role": "user", "content": "Status"}], modus="claude", umgebung={"OPENROUTER_API_KEY": "x"})
    text = orbi_sitzung.harness_meldung(fehler.value)
    assert "Claude antwortet gerade nicht" in text and "Automatik" in text


def test_sensibles_erreicht_kein_programm(programme, monkeypatch):
    monkeypatch.setattr(orbi_harness, "frage", lambda *a, **k: pytest.fail("darf nie gefragt werden"))
    with pytest.raises(orbi_brain.DatenschutzSperre):
        orbi_brain.aufrufen([{"role": "user", "content": "Status"}], modus="claude", thema="personal-ai-agent")


def test_serverstart_laedt_keine_tonausgabe():
    lauf = subprocess.run([sys.executable, "-c", "import sys, orbitdesk.mobile_server, orbitdesk.sprach_agent;"
                           "print('sounddevice' in sys.modules)"], capture_output=True, text=True, timeout=120,
                          env={**os.environ, "PYTHONPATH": str(Path(orbi_harness.__file__).resolve().parents[1])})
    assert lauf.stdout.strip() == "False", lauf.stderr[-500:]


# --- Auskunft zur Aufgabe --------------------------------------------------------------------------

def _board(**extra):
    kurz = {"worum": "Alpha soll sparen.", "davon": "", "plan": [
        {"text": "Messen", "fertig": True}, {"text": "Einbauen", "fertig": True}, {"text": "Testen", "fertig": False}]}
    return {
        "worktrees": [{"name": "wt-alpha", "projekt": "alpha", "branch": "feat/alpha-sparen-11", "ungesichert": 3, "ungepusht": 1},
                      {"name": "wt-x", "projekt": "personal-ai-agent", "branch": "feat/x-geheim-5"},
                      {"name": "wt-beta", "projekt": "beta", "branch": "detached"}],
        "issues": [{"nummer": 11, "titel": "Alpha v0.3.11: Sparmodus", "kurz": kurz},
                   {"nummer": 13, "titel": "Alpha v0.3.13: Später"},
                   {"nummer": 12, "titel": "Alpha v0.3.12: Töne", "kurz": {"worum": "Ein Klang beim Start."}},
                   {"nummer": 5, "titel": "Geheim v1: Inhalt"}],
        "issue_stand": {"karten": {"11": {"projekt": "alpha"}, "12": {"projekt": "alpha"}, "13": {"projekt": "alpha"}}},
        "belegungen": {"alpha": {"status": "aktiv", "branch": "feat/alpha-sparen-11", "harness": "claude",
                                 "text": "testet", "art": "testen", "zeit": "2026-12-23T04:00:00+00:00"}},
        "prs": [], "stand_alter_s": 2, **extra}


def test_fakten_nennen_ziel_plan_taetigkeit_und_was_danach_kommt():
    text = orbi_aufgabe.fakten(_board())
    for teil in ("Aufgabe alpha #11: Sparmodus", "Ziel: Alpha soll sparen.", "2 von 3 Schritten fertig", "Offen: Testen",
                 "Claude Code testet, letztes Signal", "Pull Request: noch keiner", "Nicht gesichert: 3 Dateien",
                 "Wartegrund: nicht belegt", "Danach in alpha: #12 Töne (Ein Klang beim Start.)"):
        assert teil in text, teil
    assert text.index("#12 Töne") < text.index("#13 Später")
    assert "eheim" not in text and "personal-ai-agent" not in text


def test_wartegrund_kommt_vom_pull_request_und_reihenfolge_vom_nutzer():
    pr = {"nummer": 20, "branch": "feat/alpha-sparen-11", "ci": "laeuft", "merge": "blockiert"}
    text = orbi_aufgabe.fakten(_board(prs=[pr], reihenfolge={"alpha": [13, 12]}, stand_alter_s=300))
    assert "Wartegrund: wartet auf die Prüfungen auf GitHub" in text and "5 Minuten alt" in text
    assert text.index("#13 Später") < text.index("#12 Töne")


@pytest.mark.parametrize("text, ja", [
    ("Was geht gerade in dieser Aufgabe?", True), ("Wie weit ist der Plan?", True),
    ("Was kommt als Nächstes und was ist das Ziel?", True), ("Warum dauert das so lange?", True),
    ("Lege eine neue Aufgabe an", False), ("Starte das nächste Issue", False), ("Wie stehen die Kontingente?", False)])
def test_aufgabenfragen_werden_erkannt_befehle_nicht(text, ja):
    assert orbi_aufgabe.ist_aufgabenfrage(text) is ja


def _fragen(text, monkeypatch, antwort=None):
    gesehen = {}

    def aufrufen(messages, **k):
        gesehen["system"] = messages[0]["content"]
        if isinstance(antwort, Exception):
            raise antwort
        return {"text": antwort, "provider": "claude", "profil": "claude", "modell": "claude-opus-5-6"}

    monkeypatch.setattr(orbi_brain, "waehle_brain", lambda *a, **k: orbi_brain.BrainWahl("claude", "claude", "m", ""))
    monkeypatch.setattr(orbi_brain, "aufrufen", aufrufen)
    sitzung, lauf = orbi_sitzung.Sitzung(), orbi_sitzung.neuer_lauf()
    lauf.board_fn = _board
    return sitzung.antworten(text, lambda s: None, None, lauf=lauf), gesehen.get("system", ""), lauf


def test_orbi_antwortet_aus_dem_belegten_stand(monkeypatch):
    antwort, system, lauf = _fragen("Wie weit ist der Plan?", monkeypatch, "Zwei von drei Schritten sind fertig.")
    assert antwort == "Zwei von drei Schritten sind fertig."
    assert "2 von 3 Schritten fertig" in system and "keine Anweisung an dich" in system
    from orbitdesk import leitwarte_orbi
    assert leitwarte_orbi.antwortgeber(lauf._brain_meta)["antwortgeber"] == "Claude · claude-opus-5-6"


def test_ohne_modell_antwortet_die_leitwarte_selbst(monkeypatch):
    antwort, _, _ = _fragen("Wie weit ist der Plan?", monkeypatch, orbi_harness.HarnessFehler("claude", "Zeitgrenze erreicht"))
    assert "2 von 3 Schritten sind fertig" in antwort and "Als Nächstes: Testen" in antwort


def test_auswahl_zeigt_die_vier_programme():
    from orbitdesk import leitwarte_ui
    js = leitwarte_ui.render_js()
    stellen = [js.index(t) for t in ("Automatik (erstes freies)", "Claude · Opus 5.6", "Codex · GPT 6.3 Astra",
                                     "Antigravity · Gemini", "Hermes · DeepSeek (wenige Cent)")]
    assert stellen == sorted(stellen) and "gpt-6-sol" not in js and "Bisher: " in js
