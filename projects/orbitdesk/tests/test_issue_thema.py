"""Tests: Issue einem Projekt (Thema) zuordnen (#235)."""
import pytest

from orbitdesk import issue_thema
from orbitdesk import leitwarte_orbi


@pytest.fixture()
def ablage(tmp_path, monkeypatch):
    datei = tmp_path / "issue-thema.json"
    monkeypatch.setenv("ORBITSESK_ISSUE_THEMA", str(datei))
    return datei


def test_setzen_laden_entfernen(ablage):
    issue_thema.setzen(42, "orbitdesk")
    assert issue_thema.laden() == {42: "orbitdesk"}
    issue_thema.setzen(43, "typefree")
    assert issue_thema.laden() == {42: "orbitdesk", 43: "typefree"}
    issue_thema.entfernen(42)
    assert issue_thema.laden() == {43: "typefree"}


def test_leere_oder_kaputte_werte(ablage):
    with pytest.raises(ValueError):
        issue_thema.setzen(1, "   ")
    with pytest.raises(ValueError):
        issue_thema.setzen("abc", "orbitdesk")
    with pytest.raises(ValueError):
        issue_thema.setzen(1, "x" * 81)
    assert issue_thema.laden() == {}


def test_kaputte_datei_ergibt_leere_zuordnung(ablage):
    ablage.write_text("kein json", encoding="utf-8")
    assert issue_thema.laden() == {}


def test_thema_fuer_issue_nimmt_die_zuordnung_vor_dem_titel(ablage):
    issue_thema.setzen(99, "readfree")
    thema = leitwarte_orbi.thema_fuer_issue({"nummer": 99, "titel": "orbitdesk: irgendwas"}, ["orbitdesk", "readfree"])
    assert thema == "readfree"


def test_ohne_zuordnung_ist_der_titel_kein_beleg(ablage):
    thema = leitwarte_orbi.thema_fuer_issue({"nummer": 7, "titel": "orbitdesk: etwas"}, ["orbitdesk"])
    assert thema == ""
