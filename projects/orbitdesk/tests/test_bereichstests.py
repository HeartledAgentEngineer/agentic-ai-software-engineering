"""Verifikation der OrbitDesk-Bereichstests und der parallelen Windows-CI (#176)."""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest


def _lade_testbereiche():
    skript = Path(__file__).resolve().parent.parent / "scripts" / "testbereiche.py"
    spec = importlib.util.spec_from_file_location("testbereiche", skript)
    assert spec is not None and spec.loader is not None
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


def test_alle_testdateien_genau_einmal_zugeordnet():
    tb = _lade_testbereiche()
    tests_dir = Path(__file__).resolve().parent
    alle = sorted(f"tests/{p.name}" for p in tests_dir.glob("test_*.py"))
    gruppen = tb.aufteilen(tests_dir)

    assert tuple(gruppen.keys()) == ("uebersicht_github", "uebergaben", "quoten", "orbi")
    assert all(len(dateien) > 0 for dateien in gruppen.values())

    flach = [d for dateien in gruppen.values() for d in dateien]
    assert len(flach) == len(set(flach)), "Testdatei wurde mehrfach zugeordnet"
    assert sorted(flach) == alle

    ok, fehler = tb.pruefen(tests_dir)
    assert ok and fehler == []


def test_bekannte_bereiche_liegen_richtig():
    tb = _lade_testbereiche()
    assert tb.bereich_fuer_datei("test_github_workflow.py") == "uebersicht_github"
    assert tb.bereich_fuer_datei("test_themenstatus_uebersicht.py") == "uebersicht_github"
    assert tb.bereich_fuer_datei("test_assistent.py") == "uebergaben"
    assert tb.bereich_fuer_datei("test_signale.py") == "quoten"
    assert tb.bereich_fuer_datei("test_orbi_eval_ai300.py") == "orbi"
    assert tb.bereich_fuer_datei("test_sprach_agent.py") == "orbi"
    # Unbekannte künftige Testdatei geht nicht verloren
    assert tb.bereich_fuer_datei("test_zukuenftiges_modul.py") in tb.BEREICHE


def test_cli_pruefen_und_liste(capsys):
    tb = _lade_testbereiche()
    assert tb.main(["--pruefen"]) == 0
    ausgabe = capsys.readouterr().out
    assert "Gesamt:" in ausgabe

    for bereich in tb.BEREICHE:
        assert tb.main(["--liste", bereich]) == 0
        zeilen = [z for z in capsys.readouterr().out.splitlines() if z.strip()]
        assert len(zeilen) > 0
        assert all(z.startswith("tests/test_") and z.endswith(".py") for z in zeilen)


@pytest.mark.skipif(not (Path(__file__).resolve().parents[3] / ".github/workflows/orbitdesk.yml").is_file(), reason="Kopie ohne Repo-Wurzel")
def test_ci_workflow_parallisiert_alle_bereiche_und_sichert_release_und_ok():
    repo_wurzel = Path(__file__).resolve().parents[3]
    workflow = repo_wurzel / ".github" / "workflows" / "orbitdesk.yml"
    text = workflow.read_text(encoding="utf-8")

    for bereich in ("uebersicht_github", "uebergaben", "quoten", "orbi"):
        assert bereich in text
    assert "testbereiche.py --pruefen" in text
    assert "testbereiche.py --run ${{ matrix.bereich }}" in text
    assert "needs: [test, paket]" in text
    assert "name: OrbitDesk ok" in text
    assert "needs: [changes, test, linux, paket]" in text
    assert "web_probe.py --paket dist/orbitdesk.exe" in text
    assert '[ "$LINUX" = "success" ]' in text and "scripts/web_probe.py --harness codex" in text      # #346


def test_alle_nebeneinander_meldet_rot_und_zeigt_die_ausgabe(tmp_path, capsys):
    import sys
    tb = _lade_testbereiche()
    gut, schlecht = [sys.executable, "-c", "print('3 passed')"], [sys.executable, "-c", "print('mein Fehler'); raise SystemExit(3)"]
    assert tb.alle_nebeneinander({"a": gut, "b": gut}, tmp_path) == 0
    assert "== a: grün 3 passed" in capsys.readouterr().out
    assert tb.alle_nebeneinander({"a": gut, "b": schlecht}, tmp_path) == 1
    aus = capsys.readouterr().out
    assert "== b: ROT (Exit 3)" in aus and "mein Fehler" in aus


P = "02_Softwareentwicklung_IT/OrbitDesk/"


@pytest.fixture()
def kleines_projekt(tmp_path):
    wurzel = tmp_path / "OrbitDesk"
    (wurzel / "tests").mkdir(parents=True)
    texte = {"test_grundtest": "", "test_version_konsistenz": "", "test_alpha": "import alpha", "test_alpha_mehr": "",
             "test_alphabet": "", "test_nutzer": "from x import alpha", "test_fremd": ""}
    texte.update({f"test_viele_{i}": "import kern" for i in range(20)})
    texte["test_kern"] = "import kern"
    for name, text in texte.items():
        (wurzel / "tests" / f"{name}.py").write_text(text, encoding="utf-8")
    return wurzel


GRUND = {"tests/test_grundtest.py", "tests/test_version_konsistenz.py"}


@pytest.mark.parametrize("pfade, erwartet", [
    ([P + "src/m/alpha.py"], {"tests/test_alpha.py", "tests/test_alpha_mehr.py", "tests/test_nutzer.py"}),
    ([P + "src/m/kern.py"], {"tests/test_kern.py"}),                       # Kernmodul: die Breite prüft GitHub
    ([P + "tests/test_fremd.py"], {"tests/test_fremd.py"}),
    ([P + "tests/test_geloescht.py", P + "README.md", "AGENTS.md"], set()),
])
def test_passende_waehlt_nur_was_zur_aenderung_gehoert(kleines_projekt, pfade, erwartet):
    assert set(_lade_testbereiche().passende(pfade, kleines_projekt)) == GRUND | erwartet


@pytest.mark.parametrize("pfad", [P + "tests/conftest.py", P + "src/m/ganz_neu.py", '"' + P + 'src/m/\\303\\274.py"'])
def test_passende_nimmt_alles_wenn_unklar(kleines_projekt, pfad):
    assert _lade_testbereiche().passende([pfad], kleines_projekt) is None


def test_grundtest_dateien_gibt_es_wirklich():
    tb = _lade_testbereiche()
    assert all((tb.projekt_wurzel() / d).is_file() for d in tb.GRUNDTEST)
