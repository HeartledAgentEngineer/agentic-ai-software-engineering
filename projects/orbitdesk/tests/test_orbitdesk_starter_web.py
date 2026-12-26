"""Tests: Starter oeffnet die Web-Leitwarte, nicht die alte Tk-Uebersicht (#208)."""
from pathlib import Path

from orbitdesk import orbitdesk_starter


def _quelle() -> str:
    return Path(orbitdesk_starter.__file__).read_text(encoding="utf-8")


def test_starter_oeffnet_die_web_leitwarte():
    text = _quelle()
    assert "leitwarte_start.oeffnen()" in text
    assert "uebersicht.main()" not in text


def test_gui_starter_meldet_fehler_statt_abzustuerzen(monkeypatch):
    from orbitdesk import leitwarte_start
    monkeypatch.setattr(leitwarte_start, "oeffnen",
                        lambda: leitwarte_start.Ergebnis(False, "Server antwortet nicht"))
    orbitdesk_starter._gui_starter()          # darf nicht werfen


def test_modulaufruf_im_paket_reicht_argumente_und_endcode_durch(monkeypatch):
    """#412: Im Paket ruft `modul_starten` `orbitdesk.exe -m orbitdesk.cli web …` auf."""
    import sys
    gesehen = []

    def run_module(name, run_name):
        gesehen.append((name, run_name, sys.argv[1:]))
        raise SystemExit(3)
    monkeypatch.setattr(orbitdesk_starter.runpy, "run_module", run_module)
    monkeypatch.setattr(sys, "argv", ["orbitdesk.exe"])
    assert orbitdesk_starter.main(["-m", "orbitdesk.cli", "web", "--port", "8791"]) == 3
    assert gesehen == [("orbitdesk.cli", "__main__", ["web", "--port", "8791"])]


def test_fremde_module_startet_das_paket_nicht(monkeypatch):
    from orbitdesk import cli
    monkeypatch.setattr(orbitdesk_starter.runpy, "run_module", lambda *a, **k: 1 / 0)
    monkeypatch.setattr(cli, "main", lambda argumente: 2)
    assert orbitdesk_starter.main(["-m", "http.server"]) == 2


def test_ohne_argumente_haelt_die_leiste_das_programm_am_leben(monkeypatch):
    import threading
    fenster, ablauf = threading.Event(), []
    monkeypatch.setattr(orbitdesk_starter, "_gui_starter", fenster.set)
    monkeypatch.setattr(orbitdesk_starter, "_leiste_starter", lambda: ablauf.append(fenster.wait(5)))
    assert orbitdesk_starter.main([]) == 0
    assert ablauf == [True]


def test_paket_startet_den_webserver_mit_eigenem_ordner(monkeypatch):
    import sys
    from orbitdesk import uebersicht_modell
    umgebungen = []
    monkeypatch.setattr(uebersicht_modell.subprocess, "Popen", lambda *a, **k: umgebungen.append(k["env"]))
    monkeypatch.delenv("PYINSTALLER_RESET_ENVIRONMENT", raising=False)
    uebersicht_modell.modul_starten("cli", "web")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    uebersicht_modell.modul_starten("cli", "web")
    assert [u.get("PYINSTALLER_RESET_ENVIRONMENT") for u in umgebungen] == [None, "1"]
