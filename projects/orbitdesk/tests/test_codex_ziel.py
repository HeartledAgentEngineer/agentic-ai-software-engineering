"""#593: Nur ein vom Limit angehaltenes Codex-Ziel läuft weiter, je Limit einmal und nur, solange Codex das Projekt führt."""
from __future__ import annotations

import time
from types import SimpleNamespace

import pytest

from orbitdesk import codex_messen, codex_ziel as cz, issue_reihenfolge as ir, leitwarte_steuerung as steuerung


@pytest.fixture()
def welt(tmp_path, monkeypatch):
    monkeypatch.setattr(ir, "PFAD", tmp_path / "folge.sqlite")
    w = SimpleNamespace(besitz=("codex", "chat-1"), stand="usageLimited", seit=time.time() - 3600, ok=True, status="zugestellt", ruht=True, frei=True, rpc=[], gesendet=[])
    monkeypatch.setattr(cz.chat_inspektor, "ist_sensibles_thema", lambda t: t == "geheim")
    monkeypatch.setattr(cz.chat_inspektor, "gebundene_sitzungen", lambda **k: [("alpha", "codex", "chat-1"), ("geheim", "codex", "chat-2")])
    monkeypatch.setattr(cz.chat_inspektor, "gebundene_sitzung", lambda t, **k: ("codex", "chat-1"))
    monkeypatch.setattr(cz.chat_inspektor, "agent_ausfuehrungs_status", lambda *a, **k: {"aktiv": False})
    monkeypatch.setattr(cz.zusammenhang, "chat_ruht", lambda *a: w.ruht)
    monkeypatch.setattr(cz.fd, "_bindung", lambda *a, **k: w.besitz)
    monkeypatch.setattr(cz.projekt_folge, "weiter", lambda: {"alpha": ""})

    def frei(*_a):
        if not w.frei:
            raise cz.fs.Warten("Codex ist im Limit")
    monkeypatch.setattr(cz.fd, "_frei", frei)
    monkeypatch.setattr(cz.chat_nachricht, "senden", lambda h, s, t, text, **k: w.gesendet.append((h, s, text)) or SimpleNamespace(ok=w.ok, status=w.status))

    def rpc(auftraege):
        antwort = []
        for methode, werte in auftraege:
            w.rpc.append((methode, werte))
            if methode.endswith("set"):
                w.stand, w.seit = werte["status"], time.time()
            antwort.append({"status": w.stand, "updatedAt": w.seit, "objective": "GEHEIMER TEXT"})
        return antwort
    w.antworten = rpc
    w.takt = lambda spaeter=0: cz.takt(tmp_path, rpc, lambda: time.time() + spaeter)
    w.knopf = lambda spaeter=0: cz.fortsetzen(tmp_path, "alpha", vom_nutzer=True, rpc=rpc, uhr=lambda: time.time() + spaeter)
    w.gesetzt = lambda: [x for m, x in w.rpc if m.endswith("set")]
    return w


def test_nach_dem_limit_laeuft_das_ziel_genau_einmal_weiter(welt):
    welt.takt()
    welt.takt(400)
    assert welt.gesetzt() == [{"threadId": "chat-1", "status": "active", "origin": "automatic"}]      # der Zieltext bleibt unberührt
    assert len(welt.gesendet) == 1 and "Besitzdatei" in welt.gesendet[0][2]
    stand = cz.status()["alpha"]
    assert stand["stand"] == "active" and "selbst fortgesetzt" in stand["text"] and not stand["knopf"]


@pytest.mark.parametrize("stand", ["paused", "blocked", "budgetLimited", "complete", "active"])
def test_andere_ziele_bleiben_unberuehrt(welt, stand):
    welt.stand = stand
    welt.takt()
    with pytest.raises(cz.fs.Warten):
        welt.knopf()
    assert not welt.gesetzt() and not welt.gesendet
    assert cz.status()["alpha"]["stand"] == stand


@pytest.mark.parametrize("hindernis", [dict(besitz=("claude", "chat-9")), dict(besitz=("codex", "chat-9")), dict(frei=False), dict(ruht=False)])
def test_nie_neben_einem_anderen_programm_und_nie_im_limit(welt, hindernis):
    vars(welt).update(hindernis)
    welt.takt()
    assert not welt.gesetzt() and not welt.gesendet and cz.status()["alpha"]["knopf"]
    vars(welt).update(besitz=("codex", "chat-1"), frei=True, ruht=True)
    welt.takt(400)
    assert len(welt.gesendet) == 1      # das Hindernis hat den Versuch nicht verbraucht


def test_gleich_wieder_im_limit_gibt_es_keine_schleife(welt):
    welt.takt()
    welt.stand, welt.seit = "usageLimited", time.time() + 60
    welt.takt(400)
    assert len(welt.gesendet) == 1 and cz.status()["alpha"]["text"] == "Codex-Ziel steht seit dem Limit"
    welt.takt(4000)
    assert len(welt.gesendet) == 2      # ein neues Limit, frühestens nach einer Stunde


def test_unbestaetigtes_wecken_wird_nicht_wiederholt(welt):
    welt.ok, limit = False, welt.seit
    welt.takt()
    welt.stand, welt.seit = "usageLimited", limit      # Codex zeigt noch dasselbe Limit
    welt.takt(9000)
    assert len(welt.gesendet) == 1


def test_nicht_aufgewacht_behaelt_den_knopf_und_weckt_nur_noch_einmal(welt):
    """Der Versand meldet auch ohne Aufwachen Erfolg. Das darf nicht als fortgesetzt gelten."""
    welt.status = "wartet_auf_weckung"
    welt.takt()
    welt.takt(400)
    stand = cz.status()["alpha"]
    assert stand["knopf"] and "nicht aufgewacht" in stand["text"] and len(welt.gesendet) == 1
    welt.status = "zugestellt"
    with pytest.raises(cz.fs.Warten, match="schon fortgesetzt"):
        welt.knopf(60)      # der erste Versuch kann noch laufen
    assert welt.knopf(200) == "Codex-Ziel fortgesetzt" and welt.gesendet[1][2].startswith("Erneuter Weckruf")
    assert len(welt.gesendet) == 2 and len(welt.gesetzt()) == 1 and not cz.status()["alpha"]["knopf"]


def test_ein_zwischendurch_geaendertes_ziel_wird_nicht_fortgesetzt(welt):
    cz.lesen(welt.antworten)
    welt.seit += 500
    with pytest.raises(cz.fs.Warten, match="geändert"):
        welt.knopf()
    assert not welt.gesetzt()


def test_knopf_und_automatik_gleichzeitig_setzen_nur_einmal_fort(welt, tmp_path):
    cz.lesen(welt.antworten)

    def rpc(auftraege):
        antwort = welt.antworten(auftraege)
        if not welt.gesetzt() and not getattr(welt, "drin", False):      # der andere war beim Nachlesen schneller
            welt.drin = True
            welt.knopf()
        return antwort
    with pytest.raises(cz.fs.Warten, match="schon fortgesetzt"):
        cz.fortsetzen(tmp_path, "alpha", rpc=rpc)
    assert len(welt.gesendet) == 1 and len(welt.gesetzt()) == 1


def test_wechsel_waehrend_der_abfrage_haelt_an(welt, tmp_path):
    cz.lesen(welt.antworten)

    def rpc(auftraege):
        antwort = welt.antworten(auftraege)
        welt.besitz = ("claude", "chat-9")
        return antwort
    with pytest.raises(cz.fs.Warten, match="Programm gewechselt"):
        cz.fortsetzen(tmp_path, "alpha", vom_nutzer=True, rpc=rpc)
    assert not welt.gesetzt() and not welt.gesendet


def test_chat_mit_anderem_namen_gehoert_zum_projekt(welt, monkeypatch):
    monkeypatch.setattr(cz.chat_inspektor, "gebundene_sitzungen", lambda **k: [("weiterbildung", "codex", "chat-1")])
    monkeypatch.setattr(cz.projekt_folge, "weiter", lambda: {"examtrainer": ""})
    welt.takt()
    assert len(welt.gesendet) == 1 and set(cz.status()) == {"examtrainer"}


def test_entwicklungsstand_liest_nur(welt, tmp_path):
    cz.takt(tmp_path, welt.antworten, darf=lambda: False)
    assert cz.status()["alpha"]["knopf"] and not welt.gesetzt() and not welt.gesendet


def test_abgeschaltet_und_altes_ziel_setzt_nur_der_knopf_fort(welt):
    cz.schalten("alpha", False)
    welt.takt()
    assert not welt.gesendet
    cz.schalten("alpha", True)
    welt.seit = time.time() - 8 * 86400
    welt.takt(400)
    assert not welt.gesendet
    assert welt.knopf() == "Codex-Ziel fortgesetzt" and welt.gesetzt()[0]["origin"] == "user"


def test_sensibles_und_zieltext_tauchen_nirgends_auf(welt):
    welt.takt()
    assert all(x["threadId"] == "chat-1" for _m, x in welt.rpc)
    assert "GEHEIM" not in str(cz._zeilen()) + str(cz.status()) + str(welt.gesendet)


def test_jeder_name_in_den_einstellungen_ist_eindeutig():
    """„ziel“ war schon das Projektziel: Der Knopf hätte das Falsche ausgelöst."""
    assert len(set(steuerung.ARTEN)) == len(steuerung.ARTEN) and {"zielstart", "zielweiter"} <= set(steuerung.THEMEN_ARTEN)


def test_unbekannter_chat_haelt_andere_nicht_auf(monkeypatch):
    class G:
        nr = 0

        def senden(self, _daten):
            self.nr += 1

        def antwort(self, _k):
            if self.nr == 1:
                raise codex_messen.MessFehler(codex_messen.FEHLERANTWORT)
            return {"goal": None} if self.nr == 2 else {"goal": {"status": "paused"}}
    monkeypatch.setattr(cz.codex_senden, "programm", lambda: "codex")
    monkeypatch.setattr(codex_messen, "_abfragen", lambda _p, _f, fragen, _x: fragen(G()))
    assert cz._ziel_rpc([("thread/goal/get", {})] * 3) == [None, {}, {"status": "paused"}]
