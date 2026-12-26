"""#392: Eine erzählte Idee wird erst nach „ja“ eine Aufgabe. Kein echtes GitHub, erfundene Daten."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from orbitdesk import issue_anlegen as ia, leitwarte_daten as ld, orbi_planer as op, sprach_agent

REPO = Path(__file__).resolve().parents[3]
LABELS = [{"name": "projekt:orbitdesk"}, {"name": "projekt:typefree"}, {"name": "projektidee"}]
OFFEN = [{"number": 7, "title": "OrbitDesk v0.10.84: Alte Fenster"}, {"number": 9, "title": "OrbitDesk v0.10.9: Älteres"}, {"number": 5, "title": "ohne Muster"}]


@pytest.fixture(autouse=True)
def umfeld(monkeypatch):
    monkeypatch.setattr(ia.chat_inspektor, "ist_sensibles_thema", lambda t: t == "geheim")
    monkeypatch.setattr(ia, "projekte", lambda: {"readfree"})


class Gh:
    def __init__(self, offen=OFFEN, labels=LABELS, antwort="https://github.com/a/b/issues/410\n"):
        self.offen, self.labels, self.antwort, self.erstellt = offen, labels, antwort, []

    def __call__(self, befehl, cwd):
        if befehl[1:3] == ["label", "list"]:
            return json.dumps(self.labels)
        if befehl[1:3] == ["issue", "list"]:
            return json.dumps(self.offen)
        assert befehl[1:3] == ["issue", "create"]
        self.erstellt.append(dict(zip(befehl[3::2], befehl[4::2])))
        if isinstance(self.antwort, Exception):
            raise self.antwort
        return self.antwort


def _anlegen(gh, projekt="orbitdesk", titel="Shuttle leuchtet", text="Das Shuttle soll beim Landen leuchten.", pii=lambda *_: []):
    return ia.anlegen(projekt, titel, text, repo=Path("."), runner=gh, pii_fn=pii)


def test_anlegen_mit_naechster_version_label_und_kurzfassung():
    gh = Gh()
    assert _anlegen(gh) == (410, "OrbitDesk v0.10.85: Shuttle leuchtet")
    (neu,) = gh.erstellt
    assert neu["--label"] == "projekt:orbitdesk" and neu["--title"] == "OrbitDesk v0.10.85: Shuttle leuchtet"
    kurz = ld.kurzfassung(neu["--body"])
    assert kurz["worum"] == "Das Shuttle soll beim Landen leuchten." and len(kurz["plan"]) == 2


def test_neue_aufgabe_erscheint_beim_naechsten_abruf(monkeypatch):
    monkeypatch.setattr(ld, "_cache", {("r", "issue", "f", "open", "100"): (0.0, []), ("r", "pr", "f", "open", "60"): (0.0, [])})
    _anlegen(Gh())
    assert [k[1] for k in ld._cache] == ["pr"]


def test_ohne_bekannte_version_keine_erfundene():
    assert _anlegen(Gh(offen=[]))[1] == "orbitdesk: Shuttle leuchtet"


@pytest.mark.parametrize("gh, kw, grund", [
    (Gh(), dict(projekt="geheim"), "sensibel"), (Gh(), dict(titel="ab"), "Titel"), (Gh(), dict(titel="x" * 81), "Titel"),
    (Gh(), dict(text="x" * 601), "länger"), (Gh(labels=[]), {}, "Projekt-Label"), (Gh(labels=[*LABELS, {"name": "Projekt:OrbitDesk"}]), {}, "Projekt-Label"),
    (Gh(offen=[{"number": 3, "title": "OrbitDesk v0.1.0: shuttle LEUCHTET"}]), {}, "schon als Nummer 3"),
    (Gh(), dict(pii=lambda *_: ["Mobilnummer"]), "Persönliches \\(Mobilnummer\\)"),
])
def test_abgelehntes_wird_nie_angelegt(gh, kw, grund):
    with pytest.raises(ia.Abgelehnt, match=grund):
        _anlegen(gh, **kw)
    assert not gh.erstellt


def test_ohne_funktionierende_pruefung_wird_nichts_angelegt(tmp_path):
    gh = Gh()
    with pytest.raises(ia.Abgelehnt, match="läuft gerade nicht"):
        ia.anlegen("orbitdesk", "Shuttle leuchtet", repo=tmp_path, runner=gh)
    assert not gh.erstellt


@pytest.mark.parametrize("antwort, grund", [(subprocess.TimeoutExpired("gh", 20), "trotzdem da"), ("unklar", "keine Nummer")])
def test_unklares_ergebnis_wird_ehrlich_gesagt_und_nicht_wiederholt(antwort, grund):
    gh = Gh(antwort=antwort)
    with pytest.raises(ia.Abgelehnt, match=grund):
        _anlegen(gh)
    assert len(gh.erstellt) == 1


@pytest.mark.skipif(not (REPO / "werkzeuge" / "pii_schranke.py").is_file(), reason="Kopie ohne Repo-Wurzel")
def test_echte_schranke_findet_adresse_vor_dem_bereinigen_und_nennt_sie_nicht():
    adresse = "vorname.nachname" + "@" + "firma-xy.de"
    with pytest.raises(ia.Abgelehnt) as fehler:
        ia.entwurf("orbitdesk", "Rückmeldung einbauen", f"Bitte an {adresse} schicken.", repo=REPO)
    assert "E-Mail-Adresse" in str(fehler.value) and "firma-xy" not in str(fehler.value)
    assert ia.entwurf("orbitdesk", "Shuttle leuchtet", "Frag @irgendwen danach.", repo=REPO)["text"] == "Frag irgendwen danach."


# --- Orbi: Entwurf, Rückfrage, Ja ------------------------------------------------------------------------------

@pytest.fixture
def ohne_pii(monkeypatch):
    echt = ia.entwurf
    monkeypatch.setattr(ia, "entwurf", lambda *a, **k: echt(*a, **{**k, "repo": Path("."), "pii_fn": lambda *_: []}))


@pytest.mark.parametrize("satz, thema, titel", [
    ("Mir ist zu OrbitDesk etwas eingefallen: Das Shuttle soll leuchten. Am besten beim Landen.", "OrbitDesk", "Das Shuttle soll leuchten"),
    ("mir ist gerade zum Projekt nichts", None, None),
    ("Ich habe für typefree eine Idee, das Diktat soll schneller starten", "typefree", "das Diktat soll schneller starten"),
    ("Leg eine neue Aufgabe für orbitdesk an: Kosten je Woche zeigen", "orbitdesk", "Kosten je Woche zeigen"),
    ("neue Idee zu readfree: Kapitel überspringen", "readfree", "Kapitel überspringen"),
])
def test_idee_wird_auch_ohne_modell_erkannt(satz, thema, titel):
    roh = sprach_agent.einzelschritt_erkennen(satz)
    if thema is None:
        assert roh is None or roh["werkzeug"] != "aufgabe_anlegen"
        return
    assert roh["werkzeug"] == "aufgabe_anlegen" and roh["args"]["thema"] == thema and roh["args"]["titel"] == titel


def test_plan_liest_alles_vor_und_aendert_noch_nichts(ohne_pii, monkeypatch):
    monkeypatch.setattr(ia, "anlegen", lambda *_: pytest.fail("erst nach ja"))
    plan = op.validieren([{"werkzeug": "aufgabe_anlegen", "args": {"thema": "OrbitDesk", "titel": "Shuttle leuchtet", "text": "Beim Landen."}}],
                         ["orbitdesk"], "")
    assert isinstance(plan, op.Plan) and not plan.nur_lesend
    vor = plan.vorlesen()
    assert all(t in vor for t in ("orbitdesk", "„Shuttle leuchtet“", "„Beim Landen.“", "öffentlich auf GitHub", "Passt das?"))


def test_nach_ja_nennt_orbi_nummer_und_version(ohne_pii, monkeypatch):
    aufrufe = []
    monkeypatch.setattr(ia, "anlegen", lambda *a: aufrufe.append(a) or (410, "OrbitDesk v0.10.85: Shuttle leuchtet"))
    plan = op.validieren([{"werkzeug": "aufgabe_anlegen", "args": {"thema": "orbitdesk", "titel": "Shuttle leuchtet"}}], ["orbitdesk"], "")
    erg = op.ausfuehren(plan)
    assert erg.ok and "Aufgabe 410" in erg.text() and "0.10.85" in erg.text() and aufrufe == [("orbitdesk", "Shuttle leuchtet", "")]


@pytest.mark.parametrize("args, frage", [
    ({"titel": "Shuttle leuchtet"}, "Zu welchem Projekt"), ({"thema": "orbitdesk"}, "Worum soll es"),
    ({"thema": "unbekannt", "titel": "Shuttle leuchtet"}, "kenne ich nicht"), ({"thema": "geheim", "titel": "Shuttle leuchtet"}, "sensibel"),
])
def test_unklares_und_sensibles_fuehrt_zur_rueckfrage(ohne_pii, args, frage):
    erg = op.validieren([{"werkzeug": "aufgabe_anlegen", "args": args}], ["orbitdesk", "geheim"], "")
    assert isinstance(erg, op.Rueckfrage) and frage in erg.text


def test_projekt_ohne_chat_thema_ist_erlaubt(ohne_pii):
    plan = op.validieren([{"werkzeug": "aufgabe_anlegen", "args": {"thema": "readfree", "titel": "Kapitel überspringen"}}], ["orbitdesk"], "")
    assert isinstance(plan, op.Plan) and plan.schritte[0].args["thema"] == "readfree"
