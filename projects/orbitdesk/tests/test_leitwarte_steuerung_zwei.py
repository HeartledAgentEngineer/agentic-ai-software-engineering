"""#125: Steuerung Teil 2 – Automatik-Weg, Modell, Wechselassistent, offene Übergaben, Thema anlegen."""
from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from orbitdesk import anzeige, assistent, assistent_vorgaenge, leitwarte_steuerung as ls, leitwarte_ui, modi
from orbitdesk import uebersicht_modell as um


def _zeile(thema: str, master: str = "kontingent") -> um.ThemaZeile:
    return um.ThemaZeile(thema=thema, master=um.MASTER_TEXTE[master], besitz="", pruefer="Automatisch",
                         ausfuehrer="Workflow", auto="", master_wert=master)


def _snap(tmp_path: Path, **felder) -> um.Uebersicht:
    (tmp_path / ".git").mkdir(exist_ok=True)
    basis = replace(um.leer("test"), automatik=False, kaskade_rueckweg=False, schwelle=97, repo=tmp_path,
                    schreiben=True, schreib_hinweis="", wechsel_pruefbar=True,
                    themen=(_zeile("orbitdesk"), _zeile("typefree", "claude")))
    return replace(basis, **felder)


def test_stand_mit_weg_vorgaengen_und_modellen(tmp_path):
    vorgaenge = [{"id": "v1", "thema": "orbitdesk", "phase": "gesendet"}]
    stand = ls.stand(lambda: _snap(tmp_path), vorgaenge_fn=lambda: vorgaenge)
    assert stand["automatik_weg"] == anzeige.automatik_weg()
    assert [w["wert"] for w in stand["wege"]] == list(anzeige.AUTOMATIK_WEGE)
    assert stand["vorgaenge"] == vorgaenge
    assert all(t["modelle"] == [] for t in stand["themen"])      # Workflow hat kein wählbares Modell
    json.dumps(stand)


def test_offene_vorgaenge_ohne_endgueltige_und_sensible(monkeypatch):
    endg = next(iter(assistent_vorgaenge.ENDGUELTIG))
    monkeypatch.setattr(assistent_vorgaenge, "lesen", lambda: [
        SimpleNamespace(id="a", thema="orbitdesk", phase="gesendet"),
        SimpleNamespace(id="b", thema="orbitdesk", phase=endg),
        SimpleNamespace(id="c", thema="personal-ai-agent", phase="gesendet"),
    ])
    assert ls.offene_vorgaenge() == [{"id": "a", "thema": "orbitdesk", "phase": "gesendet"}]

    def kaputt():
        raise OSError("weg")
    monkeypatch.setattr(assistent_vorgaenge, "lesen", kaputt)
    assert ls.offene_vorgaenge() == []


def test_weg_zweistufig(tmp_path):
    ziel = next(w for w in anzeige.AUTOMATIK_WEGE if w != anzeige.automatik_weg())
    frage = ls.ausfuehren({"art": "weg", "wert": ziel}, lambda: _snap(tmp_path))
    assert frage["wartet"] is True and anzeige.automatik_weg() != ziel
    fertig = ls.ausfuehren({"art": "weg", "wert": ziel, "bestaetigt": True}, lambda: _snap(tmp_path))
    assert fertig["ok"] is True and anzeige.automatik_weg() == ziel
    with pytest.raises(ls.SteuerFehler, match="schon"):
        ls.ausfuehren({"art": "weg", "wert": ziel}, lambda: _snap(tmp_path))
    with pytest.raises(ls.SteuerFehler, match="Automatik-Weg"):
        ls.ausfuehren({"art": "weg", "wert": "beamen"}, lambda: _snap(tmp_path))


def test_fortsetzen_nur_offene_vorgaenge(tmp_path, monkeypatch):
    monkeypatch.setattr(ls, "offene_vorgaenge", lambda: [{"id": "v1", "thema": "orbitdesk", "phase": "gesendet"}])
    aufrufe = []
    monkeypatch.setattr(assistent, "fortsetzen",
                        lambda i: aufrufe.append(i) or SimpleNamespace(id=i, thema="orbitdesk", phase="bestaetigt"))
    frage = ls.ausfuehren({"art": "fortsetzen", "wert": "v1"}, lambda: _snap(tmp_path))
    assert "orbitdesk (gesendet)" in frage["frage"] and aufrufe == []
    fertig = ls.ausfuehren({"art": "fortsetzen", "wert": "v1", "bestaetigt": True}, lambda: _snap(tmp_path))
    assert fertig["ok"] is True and aufrufe == ["v1"] and "bestaetigt" in fertig["text"]
    with pytest.raises(ls.SteuerFehler, match="Unbekannter"):
        ls.ausfuehren({"art": "fortsetzen", "wert": "fremd"}, lambda: _snap(tmp_path))
    monkeypatch.setattr(ls, "offene_vorgaenge", lambda: [])
    with pytest.raises(ls.SteuerFehler, match="Kein offener"):
        ls.ausfuehren({"art": "fortsetzen", "wert": None}, lambda: _snap(tmp_path))


def test_fortsetzen_fehler_wird_gemeldet(tmp_path, monkeypatch):
    monkeypatch.setattr(ls, "offene_vorgaenge", lambda: [{"id": "v1", "thema": "orbitdesk", "phase": "gesendet"}])

    def scheitert(_i):
        raise assistent_vorgaenge.AssistentFehler("Besitz passt nicht")
    monkeypatch.setattr(assistent, "fortsetzen", scheitert)
    fertig = ls.ausfuehren({"art": "fortsetzen", "wert": "v1", "bestaetigt": True}, lambda: _snap(tmp_path))
    assert fertig["ok"] is False and "Besitz passt nicht" in fertig["text"]


def test_thema_anlegen_prueft_name_master_und_dubletten(tmp_path, monkeypatch):
    angelegt = []
    monkeypatch.setattr(modi, "thema_anlegen", lambda t, m: angelegt.append((t, m)) or "angelegt")
    for wert, muster in (({"thema": "Gross Klein", "master": "claude"}, "Themenname"),
                         ({"thema": "neu", "master": "gpt"}, "Masterrolle"),
                         ({"thema": "orbitdesk", "master": "claude"}, "gibt es schon"),
                         ("neu", "erforderlich")):
        with pytest.raises(ls.SteuerFehler, match=muster):
            ls.ausfuehren({"art": "thema_anlegen", "wert": wert}, lambda: _snap(tmp_path))
    frage = ls.ausfuehren({"art": "thema_anlegen", "wert": {"thema": "neu-thema", "master": "hermes"}},
                          lambda: _snap(tmp_path))
    assert "„neu-thema“" in frage["frage"] and angelegt == []
    fertig = ls.ausfuehren({"art": "thema_anlegen", "wert": {"thema": "neu-thema", "master": "hermes"},
                            "bestaetigt": True}, lambda: _snap(tmp_path))
    assert fertig["ok"] is True and angelegt == [("neu-thema", "hermes")]


def test_modell_nutzt_modell_aktion_und_themensperre(tmp_path, monkeypatch):
    gebaut = []

    def modell_aktion(snap, thema, modell):
        gebaut.append((thema, modell))
        return um.Aktion("Modell setzen", "Modell?", lambda: um.Ergebnis(True, "ok"))
    monkeypatch.setattr(um, "modell_aktion", modell_aktion)
    ls.ausfuehren({"art": "modell", "thema": "typefree", "wert": None}, lambda: _snap(tmp_path))
    assert gebaut == [("typefree", None)]
    with pytest.raises(ls.SteuerFehler, match="Modell"):
        ls.ausfuehren({"art": "modell", "thema": "typefree", "wert": 5}, lambda: _snap(tmp_path))
    with pytest.raises(ls.SteuerFehler, match="Übergabe läuft"):
        ls.ausfuehren({"art": "modell", "thema": "typefree", "wert": None},
                      lambda: _snap(tmp_path, wechsel_themen=("typefree",)))


def test_ui_hat_teil_zwei():
    js = leitwarte_ui.render_js()
    for teil in ('steuerAktion("weg"', 'verwOeffnen("uebergabe")', 'steuerAktion("fortsetzen"',
                 'steuerAktion("thema_anlegen"', '"modell", function', "Übergabe von Hand",
                 "Offene Übergabe: ", 'neuName.id = "thema-neu"'):
        assert teil in js, teil
