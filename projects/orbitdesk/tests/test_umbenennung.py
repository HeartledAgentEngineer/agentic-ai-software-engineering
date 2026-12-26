"""#212: Das Paket heißt `orbitdesk`; der alte Name und die alten Umgebungsvariablen wirken weiter."""
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from orbitdesk import orbitdesk_starter, signale, uebersicht_modell, umgebungsvariablen

WURZEL = Path(__file__).resolve().parents[1]
REPO = WURZEL.parents[1]


def _python(*args, **umgebung):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("ORBITDESK_", "MASTER_SCHALTER_"))}
    env.update(PYTHONPATH=str(WURZEL / "src"), PYTHONIOENCODING="utf-8", **umgebung)
    return subprocess.run([sys.executable, *args], env=env, capture_output=True, text=True, encoding="utf-8", timeout=60)


@pytest.mark.parametrize("name", ["master_schalter", "orbitdesk"])
def test_beide_modulnamen_starten_dasselbe(name, tmp_path):
    lauf = _python("-m", f"{name}.cli", "--help", ORBITDESK_DATEN=str(tmp_path))
    assert lauf.returncode == 0 and "web" in lauf.stdout, lauf.stderr


def test_alter_import_liefert_die_neuen_dateien(tmp_path):
    code = ("import master_schalter, sys; from master_schalter import signale; import master_schalter.claude_hook; "
            "print(master_schalter.__version__, signale.__file__, 'orbitdesk.signale' in sys.modules, sep='|')")
    lauf = _python("-c", code, ORBITDESK_DATEN=str(tmp_path))
    version, datei, doppelt = lauf.stdout.strip().split('|')
    import orbitdesk
    assert version == orbitdesk.__version__ and Path(datei).parent.name == "orbitdesk" and doppelt == "False"


def test_zuordnung_liest_den_umgelenkten_datenordner():
    """Der Pfad stand früher schon beim Import fest, Tests lasen dadurch die echte Datei."""
    from orbitdesk import issue_thema
    assert issue_thema._pfad() == signale.daten_ordner() / "issue-thema.json" and "keine-echten-daten" in str(issue_thema._pfad())


def test_im_alten_ordner_liegt_nur_die_weiterleitung():
    assert [p.name for p in (WURZEL / "src/master_schalter").iterdir() if p.name != "__pycache__"] == ["__init__.py"]


@pytest.mark.parametrize("neu, alt, erwartet", [("n", "a", "n"), (None, "a", "a"), ("", "a", "a"), ("n", None, "n"), (None, None, None)])
def test_neue_variable_gewinnt_alte_wirkt_weiter(monkeypatch, neu, alt, erwartet):
    for vorn, wert in (("ORBITDESK_", neu), ("MASTER_SCHALTER_", alt)):
        monkeypatch.delenv(vorn + "DATEN", raising=False)
        if wert is not None:
            monkeypatch.setenv(vorn + "DATEN", wert)
    assert umgebungsvariablen.lesen("DATEN") == erwartet
    assert signale.daten_ordner() == (Path(erwartet) if erwartet else Path.home() / ".master-schalter")


def test_alle_variablen_laufen_ueber_die_gemeinsame_stelle():
    """Wer `os.environ` direkt fragt, übersieht den alten Namen."""
    direkt = re.compile(r"""environ(?:\.get\(|\[)\s*["'](?:ORBITDESK|MASTER_SCHALTER)_|getenv\(\s*["'](?:ORBITDESK|MASTER_SCHALTER)_""")
    assert [p.name for p in (WURZEL / "src/orbitdesk").glob("*.py") if p.name != "umgebungsvariablen.py" and direkt.search(p.read_text(encoding="utf-8"))] == []


def test_der_alte_name_steht_nur_noch_in_den_weiterleitungen():
    erlaubt = {"orbitdesk_starter.py", "umgebungsvariablen.py"}
    assert {p.name for p in (WURZEL / "src/orbitdesk").rglob("*.py") if "master_schalter" in p.read_text(encoding="utf-8").lower()} == erlaubt


@pytest.mark.parametrize("name", ["master_schalter.cli", "orbitdesk.cli"])
def test_paket_nimmt_beide_modulnamen_an(monkeypatch, name):
    gesehen = []
    monkeypatch.setattr(orbitdesk_starter.runpy, "run_module", lambda n, run_name: gesehen.append(n))
    monkeypatch.setattr(sys, "argv", ["orbitdesk.exe"])
    assert orbitdesk_starter.main(["-m", name, "web"]) == 0 and gesehen == ["orbitdesk.cli"]
    assert uebersicht_modell.modul_befehl("cli")[-1] == "orbitdesk.cli"


@pytest.mark.parametrize("datei", [WURZEL / "orbitdesk.cmd", WURZEL / "orbitdesk.ps1", pytest.param(REPO / ".githooks/post-merge", id="post-merge", marks=pytest.mark.skipif(
    not (REPO / ".githooks/post-merge").is_file(), reason="Kopie ohne Repo-Wurzel"))], ids=lambda p: p.name)
def test_startdateien_erkennen_alte_und_neue_prozesse(datei):
    text = datei.read_text(encoding="utf-8")
    assert "(master_schalter|orbitdesk)" in text and "master_schalter." not in text.replace("(master_schalter|orbitdesk)", "")
    for modul in re.findall(r"""-m['", ]+orbitdesk\.([a-z_]+)""", text):
        assert (WURZEL / "src/orbitdesk" / f"{modul}.py").is_file(), modul
