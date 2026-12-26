"""Tests: Issue-Aktionen (schliessen, umbenennen) (#235)."""
import pytest

from orbitdesk import issue_aktionen as ia


def _sammler():
    aufrufe = []

    def runner(befehl, cwd):
        aufrufe.append(befehl)
        return ""

    return aufrufe, runner


def test_schliessen_ruft_gh_issue_close():
    aufrufe, runner = _sammler()
    ergebnis = ia.ausfuehren("schliessen", 235, runner=runner)
    assert aufrufe == [["gh", "issue", "close", "235"]]
    assert ergebnis["ok"] is True and "235" in ergebnis["text"]


def test_titel_mit_laenge_pruefen():
    aufrufe, runner = _sammler()
    ia.ausfuehren("titel", 7, wert="Neuer Titel", runner=runner)
    assert aufrufe == [["gh", "issue", "edit", "7", "--title", "Neuer Titel"]]
    with pytest.raises(ia.AktionsFehler):
        ia.ausfuehren("titel", 7, wert="ab", runner=runner)


def test_unbekannte_aktion_und_kaputte_nummer():
    _, runner = _sammler()
    with pytest.raises(ia.AktionsFehler):
        ia.ausfuehren("loeschen", 1, runner=runner)
    with pytest.raises(ia.AktionsFehler):
        ia.ausfuehren("schliessen", "abc", runner=runner)
