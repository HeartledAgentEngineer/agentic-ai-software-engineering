"""#357: Der letzte Chatstand kommt vom Dateiende; Sitzungsdateien sind mehrere hundert MB gross."""
import json
import threading
from pathlib import Path

import pytest

from orbitdesk import chat_inspektor as ci
from orbitdesk import leitwarte_daten as ld
from orbitdesk import leitwarte_ui

SID = "0123abcd-0000-4000-8000-000000000001"


def _claude(rolle, text):
    return json.dumps({"type": rolle, "message": {"role": rolle, "content": text}}, ensure_ascii=False)


@pytest.fixture
def kein_volltext(monkeypatch):
    def verboten(self, *a, **k):
        raise AssertionError("ganze Datei gelesen")
    monkeypatch.setattr(Path, "read_text", verboten)


def test_claude_codex_und_antigravity_lesen_nur_das_ende(tmp_path, kein_volltext):
    alt = _claude("assistant", "alt " + "x" * 5000) + "\n"
    (tmp_path / f"{SID}.jsonl").write_text(
        alt * 200 + _claude("user", "Frage ü") + "\n" + _claude("assistant", "Neuer Stand ä") + "\n", encoding="utf-8")
    stand = ci.extrahiere_claude_stand(SID, ordner=tmp_path)
    assert (stand["content"], stand["user_content"]) == ("Neuer Stand ä", "Frage ü")

    codex = tmp_path / "codex"
    codex.mkdir()
    (codex / f"{SID}.jsonl").write_text(
        "\n".join(json.dumps(z) for z in ({"role": "user", "content": "Bitte"}, {"role": "assistant", "content": "Fertig"})),
        encoding="utf-8")
    assert ci.extrahiere_codex_stand(SID, ordner=codex)["content"] == "Fertig"

    log = tmp_path / "transcript.jsonl"
    log.write_text(json.dumps({"type": "PLANNER_RESPONSE", "content": "Plan"}) + "\n{kaputt\n", encoding="utf-8")
    assert ci.extrahiere_antigravity_stand_aus_datei(log)["content"] == "Plan"


def test_rueckwaerts_liefert_dieselben_zeilen_wie_vorwaerts(tmp_path):
    datei = tmp_path / "z.jsonl"
    zeilen = ["kurz", "", "ü" * 700, "a\u2028b", "x" * 3000, "ende"]
    for schluss in ("", "\n"):
        datei.write_bytes(("\r\n".join(zeilen[:3]) + "\n" + "\n".join(zeilen[3:]) + schluss).encode("utf-8"))
        for block in (1, 7, 64, 100_000):
            assert [z.rstrip("\r") for z in ci._zeilen_rueckwaerts(datei, block) if z.strip()] == [z for z in reversed(zeilen) if z]
    datei.write_bytes(b"")
    assert not [z for z in ci._zeilen_rueckwaerts(datei) if z]


def test_hinweise_laufen_nie_doppelt():
    """Viele Abfragen waehrend eines langsamen Laufs starten keinen zweiten."""
    from orbitdesk import mobile_server
    start, weiter, laeufe = threading.Event(), threading.Event(), []

    def langsam():
        laeufe.append(1)
        start.set()
        weiter.wait(5)
        return {"hinweise": [], "fehler": {}}

    fn = mobile_server.hinweise_vorhalten(langsam)
    faeden = [threading.Thread(target=fn) for _ in range(5)]
    for f in faeden:
        f.start()
    assert start.wait(5)
    weiter.set()
    for f in faeden:
        f.join(5)
    assert len(laeufe) == 1
    assert isinstance(ld.Vorhalter, type)


def test_seite_stapelt_keine_hinweise_und_meldet_langes_warten():
    js = leitwarte_ui.render_js()
    assert "if (!token() || hinweiseLaeuft) { return; }" in js
    assert "Orbi arbeitet noch" in js
