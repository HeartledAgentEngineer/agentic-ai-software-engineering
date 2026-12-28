"""#521: quer durch die Chats, mit erfundenen Protokollen."""
import json
import os
from datetime import datetime, timedelta

from unittest.mock import MagicMock, patch

import pytest

from orbitdesk import anzeige, chat_inspektor, chat_mitlesen, chat_quer as cq, leitwarte_bindung, orbi_harness, orbi_sitzung, sprach_agent, zusammenhang

JETZT = datetime.now().astimezone().replace(hour=12, minute=0, second=0, microsecond=0)
SCHLUESSEL = "sk-" + "erfunden" * 3


@pytest.fixture
def welt(tmp_path, monkeypatch):
    class W:
        bindung, gelesen, gefragt = [], [], []

        def chat(self, thema, harness, sid, *beitraege, tage=0):
            zeit = JETZT - timedelta(days=tage, hours=1)
            pfad = tmp_path / f"{sid}.jsonl"
            zeilen = []
            for i, (rolle, text) in enumerate(beitraege):
                z = (zeit + timedelta(minutes=i)).isoformat()
                if harness == "codex":
                    zeilen.append({"type": "response_item", "timestamp": z, "payload": {"type": "message", "role": "assistant" if rolle == "agent" else "user",
                                                                                        "content": [{"type": "output_text", "text": text}]}})
                else:
                    zeilen.append({"type": "assistant" if rolle == "agent" else "user", "timestamp": z, "message": {"content": text}})
            pfad.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in zeilen) + "\n", encoding="utf-8")
            os.utime(pfad, (zeit.timestamp(),) * 2)
            self.bindung.append((thema, harness, sid))

        def frage(self, harness, modell, messages, **k):
            self.gefragt.append((harness, modell, messages[-1]["content"]))
            namen = [z[4:] for z in messages[-1]["content"].splitlines() if z.startswith("### ")]
            return "\n".join(f"**{n}**: Kurz gesagt läuft es." for n in namen)
    w = W()
    w.bindung, w.gelesen, w.gefragt = [], [], []

    def datei(h, sid):
        w.gelesen.append(sid)
        return tmp_path / f"{sid}.jsonl"
    monkeypatch.setattr(chat_inspektor, "ist_sensibles_thema", lambda t: t == "geheim")
    monkeypatch.setattr(chat_inspektor, "_ist_sensibler_kontext", lambda t: "geheim" in t.casefold())
    monkeypatch.setattr(chat_inspektor, "gebundene_sitzungen", lambda *a, **k: list(w.bindung))
    monkeypatch.setattr(leitwarte_bindung, "projekt", lambda t: t)
    monkeypatch.setattr(chat_mitlesen, "_datei", datei)
    monkeypatch.setattr(anzeige, "sensibel_modus_lesen", lambda: False)
    monkeypatch.setattr(zusammenhang, "freitext_erlaubt", lambda t, repo: "sk-" not in t)
    return w


def tag(w, *projekte, fragen=None):
    return cq.tag(list(projekte), None, JETZT, fragen or w.frage)


@pytest.mark.parametrize("text,soll", [
    ("Was ist heute in allen Chats passiert?", ("tag", "")), ("Orbi, was war heute los?", ("tag", "")), ("Tagesüberblick bitte", ("tag", "")),
    ("Fass alle Chats von heute zusammen", ("tag", "")),
    ("Haben wir schon mal über Leuchttürme gesprochen?", ("suche", "leuchttürme")), ("In welchem Chat ging es um die rote Boje?", ("suche", "die rote boje")),
    ("Durchsuche alle Chats nach Hafenplan", ("suche", "hafenplan")),
    ("Was macht der Chat von Alpha?", None), ("Starte Alpha", None), ("Was ist bei Alpha offen?", None), ("Haben wir über es gesprochen?", None)])
def test_nur_ganze_fragen(text, soll):
    assert cq.frage(text) == soll


def test_jeder_chat_geht_nur_an_sein_programm(welt):
    welt.chat("alpha", "claude", "aaaa", ("nutzer", "Bau den Hafen"), ("agent", "Hafen steht."))
    welt.chat("beta", "codex", "bbbb", ("nutzer", "Mal die Boje an"), ("agent", "Boje ist rot."))
    antwort = tag(welt, "alpha", "beta")
    an = {h: t for h, _m, t in welt.gefragt}
    assert set(an) == {"claude", "codex"} and "Boje" not in an["claude"] and "Hafen" not in an["codex"]
    assert "in 2 Projekten" in antwort and "alpha, Claude" in antwort and "Kurz gesagt läuft es." in antwort


@pytest.mark.parametrize("antwort,namen,soll", [
    ("alpha: Steht.\nbeta: Offen.", ["alpha", "beta"], {"alpha": "Steht.", "beta": "Offen."}),
    ("- **Alpha**: Steht.\n\n### beta\nOffen ist viel.\nBitte prüfen.", ["alpha", "beta"], {"alpha": "Steht.", "beta": "Offen ist viel. Bitte prüfen."}),
    ("Heute steht der Hafen.", ["alpha"], {"alpha": "Heute steht der Hafen."}),
    ("Heute steht der Hafen.", ["alpha", "beta"], {}), ("", ["alpha"], {})])
def test_antwort_wird_auch_in_anderer_form_verstanden(antwort, namen, soll):
    assert cq._je_projekt(antwort, namen) == soll


def test_ohne_antwort_nie_ein_anderes_programm(welt):
    welt.chat("alpha", "claude", "aaaa", ("agent", "Hafen steht."))
    welt.chat("beta", "codex", "bbbb", ("agent", "Boje ist rot."))

    def fragen(harness, *a, **k):
        if harness == "claude":
            welt.gefragt.append((harness, "", ""))
            raise orbi_harness.HarnessFehler("claude", "Limit")
        return welt.frage(harness, *a, **k)
    antwort = tag(welt, "alpha", "beta", fragen=fragen)
    assert sorted(h for h, _m, _t in welt.gefragt) == ["claude", "codex"]
    assert not any("Hafen" in t for _h, _m, t in welt.gefragt) and "Zuletzt schrieb der Agent: Hafen steht." in antwort


def test_sensibles_und_hermes_werden_nie_gelesen(welt):
    welt.chat("geheim", "claude", "gggg", ("agent", "Hafen privat"))
    welt.chat("alpha", "hermes", "hhhh", ("agent", "Hafen Hermes"))
    welt.chat("alpha", "claude", "dddd", ("agent", "Hafen doppelt"))
    welt.bindung.append(("geheim", "claude", "dddd"))      # derselbe Chat hängt auch am sensiblen Thema
    for projekte in (["alpha", "geheim"], ["geheim"]):
        assert "noch nichts" in cq.tag(projekte, None, JETZT, welt.frage)
        assert "keinen Chat" in cq.suchen(projekte, "hafen")
    assert welt.gelesen == [] and welt.gefragt == []
    assert "bleibt bei Hermes" in cq.suchen(["alpha"], "geheim")


def test_sensibel_modus_sperrt_alles(welt, monkeypatch):
    welt.chat("alpha", "claude", "aaaa", ("agent", "Hafen steht."))
    monkeypatch.setattr(anzeige, "sensibel_modus_lesen", lambda: True)
    assert "Sensibel-Modus" in tag(welt, "alpha") and "keinen Chat" in cq.suchen(["alpha"], "hafen") and welt.gelesen == []


def test_schluessel_sensible_namen_und_gestriges_bleiben_hier(welt):
    welt.chat("alpha", "claude", "aaaa", ("nutzer", "x" * 900 + SCHLUESSEL), ("agent", "Etwas zu Geheim."), ("agent", "Hafen steht."))
    welt.chat("beta", "claude", "bbbb", ("agent", "Von gestern."), tage=1)
    antwort = tag(welt, "alpha", "beta")
    text = welt.gefragt[0][2]
    assert "in einem Projekt" in antwort and "Hafen steht." in text and "sk-" not in text and "xxx" not in text and "Geheim" not in text and "gestern" not in text and "beta" not in antwort


def test_suche_nennt_projekt_zeit_und_stelle_ohne_modell(welt):
    welt.chat("alpha", "claude", "aaaa", ("nutzer", "Der Hafenplan braucht eine Mole."), ("agent", "Mache ich."))
    welt.chat("beta", "codex", "bbbb", ("agent", "Vorher anderes. Den Hafenplan habe ich gezeichnet."), tage=2)
    welt.chat("gamma", "codex", "cccc", ("agent", "Hafenplan geheim"))
    antwort = cq.suchen(["alpha", "beta", "gamma"], "hafenplan")
    zeilen = antwort.splitlines()
    assert "in 2 Chats" in zeilen[0] and zeilen[1].startswith("alpha, Claude Code, ") and "du: Der Hafenplan" in zeilen[1]
    assert "Den Hafenplan habe ich gezeichnet." in zeilen[2] and "geheim" not in antwort and welt.gefragt == []
    assert "finde ich nichts" in cq.suchen(["alpha"], "leuchtturm")


def test_suche_sagt_wenn_sie_nicht_alles_gelesen_hat(welt):
    welt.chat("alpha", "claude", "aaaa", ("agent", "Hafen steht."))
    takt = iter(range(0, 1000, 5))
    assert "nur im neueren Teil" in cq.suchen(["alpha"], "mole", uhr=lambda: next(takt))


def test_im_anruf_liest_nur_die_windows_stimme_und_der_verlauf_bleibt_leer(welt, monkeypatch):
    welt.chat("alpha", "claude", "aaaa", ("agent", "Der Hafenplan ist fertig."))
    monkeypatch.setattr(sprach_agent, "kontext_neu_anstossen", lambda: None)
    s, saetze = orbi_sitzung.Sitzung(), []

    def frage(text):
        lauf = orbi_sitzung.neuer_lauf(stt_ms=0)
        lauf.board_fn = lambda: dict(stand_alter_s=1, fehler=[], worktrees=[dict(projekt="alpha")], prs=[], themen=[], gelandet=[], belegungen={})
        saetze.clear()
        return s.antworten(text, saetze.append, None, lauf=lauf)
    assert "Der Hafenplan ist fertig." in frage("Haben wir schon mal über Hafenplan gesprochen?")
    assert saetze and all(isinstance(x, sprach_agent.NurLokal) for x in saetze)
    assert "ist fertig" not in str(s.verlauf[-1]) and s.verlauf[-1]["nur_lokal"]
    frage("Was machen alle Projekte?")
    assert saetze and not any(isinstance(x, sprach_agent.NurLokal) for x in saetze)      # sonst Orbis übliche Stimme


def test_lokaler_satz_erreicht_keinen_sprachdienst(monkeypatch):
    satz, eng = sprach_agent.NurLokal("Hafen."), MagicMock(spec=sprach_agent.KlausVoiceEngine)
    pipeline = type("P", (), {"klaus_engine": eng, "_pcm_ok": lambda self: True})()
    assert sprach_agent.FullDuplexVoicePipeline._audio_erzeugen_sync(pipeline, satz) == ("sapi", satz)
    eng.pcm_erzeugen.assert_not_called()
    engine = sprach_agent.KlausVoiceEngine()
    monkeypatch.setattr(engine, "mp3_erzeugen", lambda t: pytest.fail("Sprachdienst gefragt"))
    monkeypatch.setattr(engine, "abspielen_sapi_fallback", lambda t, async_play: True)
    assert engine.sprechen(satz)


def test_text_steht_nie_im_powershell_befehl():
    boese = "Hallo’); Write-Output AUSGEBROCHEN; #"      # PowerShell nimmt ’ als Anführungszeichen
    with patch("subprocess.Popen") as start:
        assert sprach_agent.KlausVoiceEngine().abspielen_sapi_fallback(boese)
    (befehl,), mehr = start.call_args
    assert "AUSGEBROCHEN" not in " ".join(befehl) and mehr["env"]["ORBI_SATZ"] == boese
