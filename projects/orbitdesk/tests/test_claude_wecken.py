"""#597: Ein beendeter Claude-Chat wird je Auftrag genau einmal geweckt, nie als Kopie und nie bei unklarer Lage."""
from __future__ import annotations

import json
import os
import re
import time
from datetime import datetime, timedelta, timezone

import pytest

from orbitdesk import chat_inspektor, chat_nachricht as cn, claude_wecken as cw, folge_dienst, folgestart

SID = "abcdef12-0000-4000-8000-000000000001"


class Claude:
    """Erfundenes Claude Code: merkt sich Aufrufe und liefert eine Prozessliste."""

    def __init__(self):
        self.chats, self.aufrufe, self.antwort = [], [], f"backgrounded · {SID[:8]}\n"

    def __call__(self, args, ordner=None, frist=0):
        if args[0] == "agents":
            if self.chats is None:
                raise OSError
            return json.dumps(self.chats)
        self.aufrufe.append((args, ordner))
        if args[0] == "--bg" and "99999999" not in self.antwort and "trusted" not in self.antwort:
            self.chat("busy", kind="background", id=SID[:8])
        return self.antwort

    def chat(self, status, **mehr):
        self.chats = [{"sessionId": SID, "pid": 7, "kind": "interactive", "status": status, **mehr}]


@pytest.fixture()
def claude(tmp_path, monkeypatch):
    monkeypatch.setenv("ORBITDESK_DATEN", str(tmp_path / "daten"))
    monkeypatch.setattr(cw.Path, "home", lambda: tmp_path)
    (tmp_path / "daten").mkdir()
    (tmp_path / "daten/zuordnung.json").write_text(json.dumps({f"claude:{SID}": "alpha"}), encoding="utf-8")
    arbeit = tmp_path / "arbeit"
    arbeit.mkdir()
    protokoll = tmp_path / ".claude/projects" / re.sub(r"[^A-Za-z0-9]", "-", str(arbeit)) / f"{SID}.jsonl"
    protokoll.parent.mkdir(parents=True)
    protokoll.write_text('{"type":"summary"}\n' + json.dumps({"cwd": str(tmp_path)}) + "\n" + json.dumps({"cwd": str(arbeit)}), encoding="utf-8")
    os.utime(protokoll, (time.time() - 3600,) * 2)
    c = Claude()
    c.protokoll, c.arbeit = protokoll, arbeit
    monkeypatch.setattr(cw, "_ausfuehren", c)
    monkeypatch.setattr(cw, "_im_limit", lambda _t: False)
    monkeypatch.setattr(cw, "_vorher", [])
    monkeypatch.setattr(cw, "PROZESS_PAUSE", 0.0)
    monkeypatch.setattr(cw, "_liste", None)
    return c


def _auftrag(sekunden=90.0, thema="alpha"):
    nid = cn.senden("claude", SID, thema, "Bitte weiter").nachricht_id
    datei = cn._sitzung_ordner("claude", SID) / f"{nid}.json"
    roh = json.loads(datei.read_text(encoding="utf-8"))
    roh["zeit"] = (datetime.now(timezone.utc) - timedelta(seconds=sekunden)).isoformat()
    datei.write_text(json.dumps(roh), encoding="utf-8")
    return nid


def test_beendeter_chat_wird_genau_einmal_geweckt_und_im_startordner(claude):
    nid = _auftrag()
    cw.takt()
    cw.takt()
    assert claude.aufrufe == [(["--bg", "--resume", SID, cw.ANSTOSS], str(claude.arbeit))]      # weitere Schalter erzeugen eine Kopie
    stand = cn.nachricht_stand(SID, nid)
    assert stand["status"] == "eingereiht" and "im Hintergrund geweckt" in stand["meldung"]
    assert (cn._sitzung_ordner("claude", SID) / f"{nid}.json").exists()      # abholen tut der Chat selbst


@pytest.mark.parametrize("status", ["idle", "busy", "waiting", "neu"])
def test_ein_laufender_chat_wird_nie_ein_zweites_mal_gestartet(claude, status):
    claude.chat(status)
    _auftrag()
    cw.takt()
    assert claude.aufrufe == []


@pytest.mark.parametrize("fall", ["liste", "alt", "jung", "fremd", "schreibt", "limit", "ordner"])
def test_im_zweifel_wird_nicht_geweckt(claude, monkeypatch, fall):
    _auftrag({"alt": 7 * 3600, "jung": 5}.get(fall, 90), "beta" if fall == "fremd" else "alpha")
    if fall == "liste":
        claude.chats = None
    elif fall == "schreibt":
        os.utime(claude.protokoll)
    elif fall == "limit":
        monkeypatch.setattr(cw, "_im_limit", lambda _t: True)
    elif fall == "ordner":
        claude.protokoll.write_text('{"cwd":"C:/woanders"}', encoding="utf-8")
        os.utime(claude.protokoll, (time.time() - 3600,) * 2)
    cw.takt()
    assert claude.aufrufe == []


def test_eine_kopie_wird_sofort_beendet_und_gemeldet(claude):
    claude.antwort = "note: started a copy as 99999999\nbackgrounded · 99999999\n"
    nid = _auftrag()
    cw.takt()
    assert [a[0][0] for a in claude.aufrufe] == ["--bg", "stop"] and claude.aufrufe[1][0][1] == "99999999"
    stand = cn.nachricht_stand(SID, nid)
    assert stand["status"] == "wartet_auf_weckung" and "ließ sich nicht wecken" in stand["meldung"]


def test_nicht_freigegebener_ordner_wird_genannt(claude):
    claude.antwort = "Workspace not trusted. Run `claude` once"
    nid = _auftrag()
    cw.takt()
    assert "nicht freigegeben" in cn.nachricht_stand(SID, nid)["meldung"]


def _geweckt_vor_einer_stunde(claude):
    """Geweckt und abgeholt; die Prozessliste im Zwischenspeicher stammt noch von vor dem Wecken."""
    nid = _auftrag()
    cw.takt()
    marke = cw._ordner() / f"{nid}.json"
    marke.write_text(json.dumps({**json.loads(marke.read_text()), "zeit": time.time() - 3600}), encoding="utf-8")
    ordner = cn._sitzung_ordner("claude", SID)
    (ordner / f"{nid}.json").replace(ordner / "weg.txt")
    cw._liste = (time.monotonic(), {})
    claude.aufrufe.clear()


def test_geweckter_chat_macht_erst_nach_laengerer_ruhe_feierabend(claude):
    _geweckt_vor_einer_stunde(claude)
    cw.takt()                                                # busy: wartet noch, etwa auf GitHub
    claude.chat("idle", kind="background", id=SID[:8])
    os.utime(claude.protokoll)                               # gerade erst fertig
    cw.takt()
    assert claude.aufrufe == []
    os.utime(claude.protokoll, (time.time() - 3600,) * 2)
    cw.takt()
    assert [a[0] for a in claude.aufrufe] == [["stop", SID[:8]]]


@pytest.mark.parametrize("neu", [{"kind": "interactive"}, {"kind": "background", "id": SID[:8], "pid": 8}])
def test_vom_nutzer_neu_gestarteter_chat_wird_nie_beendet(claude, neu):
    _geweckt_vor_einer_stunde(claude)
    claude.chat("idle", **neu)
    cw.takt()
    claude.chat("idle", kind="background", id=SID[:8])      # auch später nicht mehr: gehört OrbitDesk nicht länger
    cw.takt()
    assert claude.aufrufe == []


def test_neustart_waehrend_des_weckens_schuetzt_den_chat(claude, monkeypatch):
    """Codex-Befund: Der Nutzer öffnet den Chat, während derselbe Durchlauf noch einen anderen weckt."""
    _geweckt_vor_einer_stunde(claude)
    claude.chat("idle", kind="background", id=SID[:8])
    monkeypatch.setattr(cw, "_offene", lambda: [("anderer", "msg-1")])
    monkeypatch.setattr(cw, "_wecken", lambda *_a: claude.chat("busy", kind="background", id=SID[:8], pid=8))
    cw.takt()
    assert claude.aufrufe == []


def test_fehlversuch_haelt_den_naechsten_auftrag_nicht_auf(claude):
    claude.antwort = "Workspace not trusted"
    _auftrag(300)
    cw.takt()
    claude.antwort = f"backgrounded · {SID[:8]}"
    _auftrag(90)
    cw.takt()
    cw.takt()
    assert len(claude.aufrufe) == 2


def test_langsames_claude_code_haelt_die_folgeauftraege_nicht_auf():
    import inspect
    from orbitdesk import cli
    assert "claude_wecken" not in inspect.getsource(folge_dienst.beobachten)
    quelle = inspect.getsource(cli)
    assert "target=claude_wecken.beobachten" in quelle and re.search(r"from \. import [^\n]*\bclaude_wecken\b", quelle)


def test_wartender_chat_steht_am_projekt(claude):
    assert cw.wartende() == {}      # ohne gelesene Liste keine Behauptung und kein Prozessstart
    claude.chat("waiting")
    cw.takt()
    assert cw.wartende() == {"alpha": {"text": "Chat wartet auf dich"}}


@pytest.mark.parametrize("status, grund", [("idle", ""), (None, ""), ("waiting", "Chat wartet auf dich"), ("busy", "Zielchat noch nicht bereit")])
def test_automatik_erreicht_auch_einen_chat_der_laenger_ruht(claude, monkeypatch, status, grund):
    """Bisher blieb sie nach fünf Minuten Ruhe für immer bei „Zielchat noch nicht bereit“ stehen."""
    monkeypatch.setattr(chat_inspektor, "agent_ausfuehrungs_status", lambda *_a, **_k: {"aktiv": False, "status": "inaktiv"})
    if status:
        claude.chat(status)
    if grund:
        with pytest.raises(folgestart.Warten, match=grund):
            folge_dienst._bereit(("claude", SID), "alpha")
    else:
        folge_dienst._bereit(("claude", SID), "alpha")
    with pytest.raises(folgestart.Warten):
        folge_dienst._bereit(("codex", SID), "alpha")


def _uebergabe(monkeypatch, sekunden=90.0, thema="alpha", rolle="neu"):
    from types import SimpleNamespace
    from orbitdesk import postfach
    ordner = postfach.ordner("claude", SID)
    ordner.mkdir(parents=True, exist_ok=True)
    datei = ordner / f"v-1_{rolle}.json"
    datei.write_text("{}", encoding="utf-8")
    zeit = (datetime.now(timezone.utc) - timedelta(seconds=sekunden)).isoformat()
    monkeypatch.setattr(postfach, "vormerken", lambda *a, **k: [SimpleNamespace(datei=datei, inhalt=dict(zeit=zeit, thema=thema, rolle=rolle))])


def test_eine_uebergabe_im_postfach_weckt_den_geschlossenen_chat_einmal(claude, monkeypatch):
    """#630: Die Rückgabe nach dem Limit lag zwei Stunden im Postfach."""
    _uebergabe(monkeypatch)
    cw.takt()
    cw.takt()
    assert claude.aufrufe == [(["--bg", "--resume", SID, cw.ANSTOSS], str(claude.arbeit))]


@pytest.mark.parametrize("fall", [dict(sekunden=7 * 3600), dict(thema="beta"), dict(rolle="abgabe_info")])
def test_alte_fremde_und_reine_infos_wecken_nicht(claude, monkeypatch, fall):
    _uebergabe(monkeypatch, **fall)
    cw.takt()
    assert claude.aufrufe == []


def test_ein_ruhender_chat_wird_mit_abstand_erneut_gerufen(claude, monkeypatch):
    rufe = []
    monkeypatch.setattr(cw, "_gerufen", {})
    monkeypatch.setattr(cw.cn, "_wecke_claude_signal", lambda sid, _z: rufe.append(sid))
    claude.chat("idle")
    _uebergabe(monkeypatch)
    cw.takt()
    cw.takt()
    assert rufe == [SID] and claude.aufrufe == []
    monkeypatch.setattr(cw, "NACHFASSEN", 0.0)
    cw.takt()
    assert rufe == [SID, SID]


def test_nach_vergeblichem_weckversuch_wird_der_ruhende_chat_weiter_gerufen(claude, monkeypatch):
    rufe = []
    monkeypatch.setattr(cw, "_gerufen", {})
    monkeypatch.setattr(cw.cn, "_wecke_claude_signal", lambda sid, _z: rufe.append(sid))
    _uebergabe(monkeypatch)
    cw.takt()
    assert [a[0][0] for a in claude.aufrufe] == ["--bg"]
    claude.chat("idle", kind="background", id=SID[:8])      # geweckt, aber die Übergabe nicht abgeholt
    monkeypatch.setattr(cw, "_liste", None)
    cw.takt()
    assert rufe == [SID] and len(claude.aufrufe) == 1


def test_ein_schreibfehler_haelt_den_naechsten_chat_nicht_auf(claude, monkeypatch):
    versuche = []
    def kaputt(sitzung, _nid):
        versuche.append(sitzung)
        raise OSError
    monkeypatch.setattr(cw, "_nachfassen", kaputt)
    monkeypatch.setattr(cw, "_offene", lambda: [(SID, "a"), (SID, "b")])
    claude.chat("idle")
    cw.takt()
    assert versuche == [SID, SID]
