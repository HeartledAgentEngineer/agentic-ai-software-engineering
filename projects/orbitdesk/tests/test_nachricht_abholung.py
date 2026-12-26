"""#425: Ein Auftrag wird genau einmal ausgegeben, geht nicht verloren, und sein Stand ist belegt."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from orbitdesk import chat_nachricht as cn, claude_hook, claude_vorlauf, folgestart

SID = "sess-abholung-1"
SRC = str(Path(cn.__file__).resolve().parents[1])


@pytest.fixture(autouse=True)
def daten(tmp_path, monkeypatch):
    monkeypatch.setenv("ORBITDESK_DATEN", str(tmp_path))
    (tmp_path / "zuordnung.json").write_text(json.dumps({f"claude:{SID}": "orbitdesk"}), encoding="utf-8")
    claude_hook.verarbeiten(_ereignis("SessionStart"), ausgabe=lambda _t: None)
    return tmp_path


def _ereignis(name: str, **extra) -> bytes:
    daten = {"hook_event_name": name, "session_id": SID, **extra}
    if name == "FileChanged":
        daten.setdefault("file_path", str(claude_vorlauf.signalpfad(SID)))
    return json.dumps(daten).encode()


def _senden(text="Bitte Grün prüfen"):
    erg = cn.senden("claude", SID, "orbitdesk", text)
    assert erg.ok and erg.nachricht_id
    return erg.nachricht_id


def _hook(name: str, **extra) -> tuple[int, str]:
    r = subprocess.run([sys.executable, "-m", "orbitdesk.claude_hook"], input=_ereignis(name, **extra), capture_output=True,
                       env={**os.environ, "PYTHONPATH": SRC}, timeout=60)
    return r.returncode, (r.stdout + r.stderr).decode("utf-8")


def _altern(nid: str, sekunden: float) -> None:
    datei = cn._sitzung_ordner("claude", SID) / f"{nid}.json"
    roh = json.loads(datei.read_text(encoding="utf-8"))
    roh["zeit"] = (datetime.now(timezone.utc) - timedelta(seconds=sekunden)).isoformat()
    datei.write_text(json.dumps(roh), encoding="utf-8")


def test_ueberlappende_prozesse_geben_den_auftrag_genau_einmal_aus(tmp_path):
    nid = _senden()
    # Beide lesen den offenen Auftrag, warten aufeinander und gehen erst dann weiter, wie im Befund.
    code = """import sys, time, pathlib
from orbitdesk import chat_nachricht as cn, claude_hook
echt, tor = cn.file_changed_vormerken, pathlib.Path(sys.argv[1])
def warten(e):
    t = echt(e); (tor / sys.argv[2]).touch()
    while len(list(tor.iterdir())) < 2: time.sleep(.005)
    return t
cn.file_changed_vormerken = warten
sys.exit(claude_hook.main())"""
    tor = tmp_path / "tor"
    tor.mkdir()
    laeufe = [subprocess.Popen([sys.executable, "-c", code, str(tor), n], stdin=subprocess.PIPE, stderr=subprocess.PIPE,
                               env={**os.environ, "PYTHONPATH": SRC}) for n in "ab"]
    for lauf in laeufe:
        lauf.stdin.write(_ereignis("FileChanged"))
        lauf.stdin.close()
    aus = [lauf.stderr.read().decode("utf-8") for lauf in laeufe]
    assert sorted(lauf.wait(60) for lauf in laeufe) == [0, 2]
    assert sum("Bitte Grün prüfen" in a for a in aus) == 1 and cn.ist_zugestellt(SID, nid)


def test_gleichzeitiger_anspruch_gelingt_genau_einem():
    """`os.replace` allein genügt nicht: Unter Windows gelingt es zwei gleichzeitigen Aufrufern an derselben Datei."""
    for _ in range(60):
        _senden()
        offen, start, erhalten = cn.vormerken("claude", SID), threading.Barrier(4), []

        def versuch():
            start.wait()
            erhalten.append(len(cn.beanspruchen(SID, offen)))
        faeden = [threading.Thread(target=versuch) for _ in range(4)]
        [f.start() for f in faeden]
        [f.join() for f in faeden]
        assert sorted(erhalten) == [0, 0, 0, 1]


def test_belegte_sperre_laesst_den_auftrag_offen(monkeypatch):
    _senden()
    monkeypatch.setattr(cn, "SPERRE_FRIST", 0.1)
    offen = cn.vormerken("claude", SID)
    with cn._anspruch_sperre(cn._sitzung_ordner("claude", SID)) as frei:
        assert frei and cn.beanspruchen(SID, offen) == []
    assert len(cn.beanspruchen(SID, offen)) == 1


def test_umlaute_kommen_beim_weckruf_als_utf8_an_und_nichts_doppelt():
    nid = _senden("Prüfe Größe")
    rc, text = _hook("FileChanged")
    assert rc == 2 and "Rückmeldung zu orbitdesk: Prüfe Größe" in text and f"[OrbitDesk-Auftrag {nid}]" in text
    assert _hook("FileChanged")[0] == 0 and "Prüfe" not in _hook("UserPromptSubmit")[1]


def test_abbruch_zwischen_anspruch_und_ausgabe_verliert_nichts(monkeypatch):
    nid = _senden()
    assert len(cn.beanspruchen(SID, cn.vormerken("claude", SID))) == 1      # Hook stirbt hier
    assert cn.vormerken("claude", SID) == [] and not cn.ist_zugestellt(SID, nid)
    jetzt = time.time()
    monkeypatch.setattr(cn.time, "time", lambda: jetzt + cn.ANSPRUCH_FRIST + 1)
    aus: list[str] = []
    claude_hook.verarbeiten(_ereignis("UserPromptSubmit"), ausgabe=aus.append)
    assert len(aus) == 1 and "Bitte Gr" in aus[0] and cn.ist_zugestellt(SID, nid)


@pytest.mark.parametrize("ereignis", ["UserPromptSubmit", "Stop", "FileChanged"])
def test_gescheiterte_ausgabe_gibt_den_auftrag_sofort_frei(monkeypatch, ereignis):
    _senden()

    def kaputt(_text):
        raise OSError("geschlossen")
    monkeypatch.setattr(claude_hook, "_fehlerkanal", kaputt)
    assert claude_hook.verarbeiten(_ereignis(ereignis), ausgabe=kaputt) is None
    assert len(cn.vormerken("claude", SID)) == 1


def test_signaldatei_weg_verzeichniswechsel_und_spaeter_prompt():
    claude_vorlauf.signalpfad(SID).unlink()
    nid = _senden()
    assert claude_vorlauf.signalpfad(SID).is_file()      # wird für den Weckruf neu angelegt
    aus: list[str] = []
    claude_hook.verarbeiten(_ereignis("CwdChanged"), ausgabe=aus.append)
    assert "watchPaths" in aus[0] and not cn.ist_zugestellt(SID, nid)
    claude_hook.verarbeiten(_ereignis("UserPromptSubmit"), ausgabe=aus.append)
    claude_hook.verarbeiten(_ereignis("FileChanged"), ausgabe=aus.append)
    assert len(aus) == 2 and nid in aus[1]


def test_stand_unterscheidet_eingereiht_abgeholt_und_begonnen(tmp_path):
    nid = _senden()
    protokoll = tmp_path / "chat.jsonl"
    protokoll.write_text(json.dumps({"type": "assistant", "message": "davor"}) + "\n", encoding="utf-8")
    assert cn.nachricht_stand(SID, protokoll=protokoll)["status"] == "eingereiht"
    _hook("UserPromptSubmit")
    assert cn.nachricht_stand(SID, nid, protokoll=protokoll)["status"] == "abgeholt"
    with protokoll.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"type": "queue-operation", "content": nid}) + "\n" + json.dumps({"type": "assistant", "message": "noch die alte Arbeit"}) + "\n")
    assert cn.nachricht_stand(SID, protokoll=protokoll)["status"] == "abgeholt"
    with protokoll.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"type": "attachment", "attachment": f"[OrbitDesk-Auftrag {nid}]"}) + "\n")
    assert cn.nachricht_stand(SID, protokoll=protokoll)["status"] == "abgeholt"       # angekommen ist noch nicht begonnen
    with protokoll.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"type": "assistant", "message": "ich fange an"}) + "\n")
    assert cn.nachricht_stand(SID, protokoll=protokoll) | {"zeit": ""} == {
        "id": nid, "status": "begonnen", "meldung": "Abgeholt, danach hat der Chat weitergearbeitet.", "zeit": ""}


def test_nach_60_sekunden_wartet_auf_weckung_mit_dem_passenden_grund():
    nid = _senden()
    _altern(nid, 59)
    assert cn.nachricht_stand(SID)["status"] == "eingereiht"
    _altern(nid, 61)
    marke = cn.watch_pfad(SID)
    stand = cn.nachricht_stand(SID)
    assert stand["status"] == "wartet_auf_weckung" and "kam aber nicht an" in stand["meldung"] and "nicht noch einmal" in stand["meldung"]
    assert SID not in stand["meldung"] and "Grün" not in stand["meldung"]
    assert "nicht mehr zugeordnet" in cn.nachricht_stand(SID, zuordnung={f"claude:{SID}": "anderes"})["meldung"]
    voll = json.loads(marke.read_text(encoding="utf-8"))
    marke.write_text(json.dumps({**voll, "zeit": "2026-01-01T00:00:00+00:00"}), encoding="utf-8")
    assert "älter als einen Tag" in cn.nachricht_stand(SID)["meldung"]
    marke.write_text(json.dumps({**voll, "signal_path": "C:/woanders/wake.json"}), encoding="utf-8")
    assert "alte Stelle" in cn.nachricht_stand(SID)["meldung"]
    marke.unlink()
    assert "nicht für den Weckruf angemeldet" in cn.nachricht_stand(SID)["meldung"]
    assert cn.nachricht_stand("sess-unbekannt") == {}


def test_folgeauftrag_nennt_den_grund_und_sendet_nicht_erneut(monkeypatch):
    gemeldet = []
    zeile = {"pr": 1, "projekt": "orbitdesk", "phase": "versand", "text": "Eingereiht · wartet auf Quittung", "erlaubt": "alle"}
    monkeypatch.setattr(folgestart, "_offen", lambda: [zeile])
    monkeypatch.setattr(folgestart, "_melden", lambda r, text, phase=None: gemeldet.append((text, phase)))

    def nie(*_a):
        raise AssertionError("kein zweiter Versand")
    folgestart.takt(nie, nie, lambda r: "Wartet auf Weckung.")
    folgestart.takt(nie, nie, lambda r: "")
    folgestart.takt(nie, nie)
    assert gemeldet == [("Wartet auf Weckung.", None)]
