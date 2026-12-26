"""Einheitlicher Starter für die Standalone-Windows-Executable (orbitdesk.exe).

Bedienung:
    orbitdesk.exe                   # Startet Leiste (Tray) und Hauptfenster
    orbitdesk.exe --uebersicht      # Öffnet nur das Hauptfenster
    orbitdesk.exe --leiste          # Startet nur das Taskleistensymbol
    orbitdesk.exe status            # Führt 'masterwechsel status' aus
    orbitdesk.exe <befehl> ...      # Reicht alle Argumente an die Befehlszeile weiter
"""
from __future__ import annotations

import multiprocessing
import runpy
import sys
import threading


def _gui_starter() -> None:
    # #208: Das Standardfenster ist die Web-Leitwarte - die alte Tk-Uebersicht wird nicht mehr geoeffnet.
    from orbitdesk import leitwarte_start
    ergebnis = leitwarte_start.oeffnen()
    if not ergebnis.ok:
        print(ergebnis.text)


def _leiste_starter() -> None:
    from orbitdesk import leiste
    leiste.main()


def _modul_starten(name: str, argumente: list[str]) -> int:
    """`-m orbitdesk.<modul> …`: So startet `modul_starten` im Paket den Webserver, denn dort gibt es kein python.exe."""
    sys.argv = [name, *argumente]
    try:
        runpy.run_module(name, run_name="__main__")
    except SystemExit as ende:
        return ende.code if isinstance(ende.code, int) else int(ende.code is not None)
    return 0


def main(argv: list[str] | None = None) -> int:
    multiprocessing.freeze_support()
    argumente = sys.argv[1:] if argv is None else list(argv)

    if not argumente:
        # Fenster nebenbei öffnen; die Leiste hält das Programm am Leben, bis man sie beendet
        threading.Thread(target=_gui_starter, daemon=True).start()
        _leiste_starter()
        return 0

    if len(argumente) > 1 and argumente[0] == "-m" and argumente[1].startswith(("orbitdesk.", "master_schalter.")):
        return _modul_starten("orbitdesk." + argumente[1].partition(".")[2], argumente[2:])      # alter Name #212

    if argumente == ["--uebersicht"]:
        _gui_starter()
        return 0

    if argumente == ["--leiste"]:
        _leiste_starter()
        return 0

    # Alle anderen Argumente gehen an das CLI (masterwechsel)
    from orbitdesk import cli
    return cli.main(argumente)


if __name__ == "__main__":
    sys.exit(main())
