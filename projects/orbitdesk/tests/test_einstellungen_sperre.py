"""#551: Eine kurz gesperrte Einstellungsdatei ist weder „aus“ noch leer."""
import json
from pathlib import Path

import pytest

from orbitdesk import anzeige, signale, tablet_dienst as td

GERAET = "100.64.0.7"      # erfunden


@pytest.fixture
def datei(tmp_path, monkeypatch):
    ziel = tmp_path / "einstellungen.json"
    ziel.write_text(json.dumps({"schwelle": 90, "tablet": {"geraet": GERAET, "umfang": "bedienen"}}), encoding="utf-8")
    monkeypatch.setattr(anzeige, "einstellungen_datei", lambda: ziel)
    monkeypatch.setattr(signale, "SPERRE_PAUSEN_S", (0, 0, 0))
    return ziel


def sperren(monkeypatch, ziel, mal):
    """`mal` Zugriffe scheitern wie unter Windows beim Austausch, danach geht es wieder."""
    echt, offen = Path.read_text, [mal]

    def lesen(self, *a, **k):
        if self == ziel and offen[0] > 0:
            offen[0] -= 1
            raise PermissionError(13, "gesperrt")
        return echt(self, *a, **k)
    monkeypatch.setattr(Path, "read_text", lesen)


def test_kurze_sperre_schaltet_das_tablet_nicht_aus(datei, monkeypatch):
    sperren(monkeypatch, datei, 3)
    assert td.lesen() == {"geraet": GERAET, "umfang": "bedienen"}


def test_dauerhaft_unlesbar_bleibt_aus(datei, monkeypatch):
    sperren(monkeypatch, datei, 99)
    assert td.lesen()["umfang"] == "aus"


@pytest.mark.parametrize("setzen", [
    lambda: anzeige.schwelle_setzen(95), lambda: anzeige.claude_takt_setzen(5), lambda: anzeige.automatik_setzen(True),
    lambda: anzeige.automatik_weg_setzen("assistent"), lambda: anzeige._einstellung_setzen("orbi_stimme", "x")])
def test_speichern_loescht_bei_lesefehler_nichts(datei, monkeypatch, setzen):
    vorher = datei.read_bytes()
    sperren(monkeypatch, datei, 99)
    with pytest.raises(PermissionError):
        setzen()
    assert datei.read_bytes() == vorher


def test_austausch_wird_wiederholt(datei, monkeypatch):
    echt, offen = signale.os.replace, [2]

    def ersetzen(a, b):
        if offen[0]:
            offen[0] -= 1
            raise PermissionError(13, "gesperrt")
        return echt(a, b)
    monkeypatch.setattr(signale.os, "replace", ersetzen)
    anzeige.schwelle_setzen(95)
    neu = json.loads(datei.read_text(encoding="utf-8"))
    assert neu["schwelle"] == 95 and neu["tablet"]["geraet"] == GERAET
    assert not list(datei.parent.glob("*.tmp"))
