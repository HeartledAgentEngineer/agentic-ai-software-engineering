"""Bereichsaufteilung für schnelle lokale OrbitDesk-Tests und parallele Windows-CI (#176).

Teilt alle `tests/test_*.py`-Dateien eindeutig und vollständig auf vier Bereiche auf:
- `uebersicht_github` (Dashboard, Themenübersicht, GitHub-Workflow, CLI, Starter, Rollen)
- `uebergaben` (Assistent, Automatik, Besitz, Paare, Postfach, Hooks, Vorlauf)
- `quoten` (Kontingentmessung, Signale, Leiste, Symbol, Budgets, Matrix)
- `orbi` (Orbi-Sprachsteuerung, Brain, Chat-Inspektion, Proaktiv-Wächter)

Jede Testdatei landet deterministisch in genau einem Bereich (kein Doppeltest, kein Verlust).

`--passend` (#440, #605) ist der Kurztest vor dem Commit: Grundtest, geänderte Testdateien und die gleichnamigen Tests
geänderter Module, höchstens zwei Minuten. Alles andere prüft GitHub vor dem Merge.
"""
from __future__ import annotations

import argparse
import fnmatch
import subprocess
import sys
import tempfile
import time
from pathlib import Path

BEREICHE: tuple[str, ...] = ("uebersicht_github", "uebergaben", "quoten", "orbi")

# Geordnete Musterregeln; erster Treffer gewinnt, unbekannte neue Testdateien fallen
# deterministisch in `uebersicht_github`, damit kein neuer Test still verloren geht.
_REGELN: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "orbi",
        (
            "test_orbi_*.py",
            "test_sprach_*.py",
            "test_proaktiv_*.py",
            "test_chat_*.py",
            "test_desktop_steuerung.py",
        ),
    ),
    (
        "quoten",
        (
            "test_signale*.py",
            "test_claude_messen*.py",
            "test_claude_anmeldung*.py",
            "test_codex_messen*.py",
            "test_limit_*.py",
            "test_limits_*.py",
            "test_kosten_budget*.py",
            "test_messfehler*.py",
            "test_symbol*.py",
            "test_leiste*.py",
            "test_matrix_konfiguration*.py",
            "test_modelle*.py",
        ),
    ),
    (
        "uebergaben",
        (
            "test_uebergabe*.py",
            "test_hop_kette*.py",
            "test_kaskade*.py",
            "test_assistent*.py",
            "test_automatik*.py",
            "test_agy_*.py",
            "test_claude_hook*.py",
            "test_claude_vorlauf*.py",
            "test_codex_senden*.py",
            "test_orbitdesk_vorlauf*.py",
            "test_ack*.py",
            "test_alle*.py",
            "test_auftraege*.py",
            "test_modi*.py",
            "test_paare*.py",
            "test_postfach*.py",
            "test_rueckgabe*.py",
            "test_thema_ohne_paar*.py",
            "test_vorgaenge*.py",
            "test_wartet*.py",
            "test_wechsel*.py",
            "test_zustand*.py",
        ),
    ),
    (
        "uebersicht_github",
        (
            "test_uebersicht*.py",
            "test_github_workflow*.py",
            "test_themenstatus_uebersicht*.py",
            "test_fenster*.py",
            "test_dialog*.py",
            "test_kurz*.py",
            "test_anzeige*.py",
            "test_cli*.py",
            "test_orbitdesk_starter*.py",
            "test_rollen*.py",
            "test_pruefer_wahl*.py",
            "test_arbeitsweise*.py",
            "test_ziele*.py",
            "test_entscheidungen*.py",
            "test_mobile_*.py",
            "test_protokoll*.py",
            "test_mcp_server*.py",
            "test_bereichstests*.py",
        ),
    ),
)


def projekt_wurzel() -> Path:
    return Path(__file__).resolve().parent.parent


def bereich_fuer_datei(dateiname: str) -> str:
    for bereich, muster in _REGELN:
        if any(fnmatch.fnmatch(dateiname, m) for m in muster):
            return bereich
    return "uebersicht_github"


def aufteilen(tests_dir: Path | None = None) -> dict[str, list[str]]:
    basis = tests_dir if tests_dir is not None else projekt_wurzel() / "tests"
    gruppen: dict[str, list[str]] = {b: [] for b in BEREICHE}
    for pfad in sorted(basis.glob("test_*.py"), key=lambda p: p.name):
        gruppen[bereich_fuer_datei(pfad.name)].append(f"tests/{pfad.name}")
    return gruppen


def pruefen(tests_dir: Path | None = None) -> tuple[bool, list[str]]:
    basis = tests_dir if tests_dir is not None else projekt_wurzel() / "tests"
    alle = sorted(f"tests/{p.name}" for p in basis.glob("test_*.py"))
    gruppen = aufteilen(basis)
    fehler: list[str] = []

    gesehen: dict[str, str] = {}
    for bereich in BEREICHE:
        dateien = gruppen[bereich]
        if not dateien:
            fehler.append(f"Bereich '{bereich}' ist leer.")
        for datei in dateien:
            if datei in gesehen:
                fehler.append(f"Doppelt zugeordnet: {datei} ({gesehen[datei]} und {bereich})")
            gesehen[datei] = bereich

    zugeordnet = sorted(gesehen.keys())
    fehlend = sorted(set(alle) - set(zugeordnet))
    ueberzaehlig = sorted(set(zugeordnet) - set(alle))
    if fehlend:
        fehler.append(f"Nicht zugeordnet: {', '.join(fehlend)}")
    if ueberzaehlig:
        fehler.append(f"Unbekannte Dateien: {', '.join(ueberzaehlig)}")
    return not fehler, fehler


GRUNDTEST = ("tests/test_grundtest.py", "tests/test_version_konsistenz.py")
KURZTEST_SEKUNDEN = 120   # danach beginnt kein weiterer Test mehr; ein laufender darf zu Ende laufen
_kurztest = {"ende": float("inf"), "offen": 0}


def passende(pfade: list[str], wurzel: Path) -> list[str]:
    """Testdateien für den Kurztest zu geänderten Pfaden (relativ zum Repo): Grundtest, geänderte Tests, gleichnamige Tests."""
    vorne = f"02_Softwareentwicklung_IT/{wurzel.name}/"
    tests = sorted(f"tests/{p.name}" for p in (wurzel / "tests").glob("test_*.py"))
    eigene = [p[len(vorne):] for p in pfade if p.startswith(vorne) and p.endswith(".py")]
    namen = [Path(p).stem for p in eigene if not p.startswith("tests/")]
    gleichnamig = [t for t in tests if any(t == f"tests/test_{n}.py" or t.startswith(f"tests/test_{n}_") for n in namen)]
    # Reihenfolge zählt: Läuft die Zeit ab, fallen zuerst die nur verwandten Tests weg.
    return list(dict.fromkeys(t for t in (*GRUNDTEST, *eigene, *gleichnamig) if t in tests))


# Die folgenden Hooks wirken nur, wenn der Kurztest diese Datei mit `-p scripts.testbereiche` als pytest-Erweiterung lädt.
def pytest_configure(config) -> None:
    _kurztest.update(ende=time.monotonic() + KURZTEST_SEKUNDEN, offen=0)


def pytest_runtest_setup(item) -> None:
    if time.monotonic() > _kurztest["ende"] and f"tests/{item.path.name}" not in GRUNDTEST:      # der Grundtest läuft immer
        import pytest
        _kurztest["offen"] += 1
        pytest.skip("Zeitgrenze des Kurztests, prüft GitHub")


def pytest_terminal_summary(terminalreporter) -> None:
    if _kurztest["offen"]:
        terminalreporter.write_line(f"Zeitgrenze erreicht: {_kurztest['offen']} ausgewählte Tests übernimmt GitHub.")


def alle_nebeneinander(befehle: dict[str, list[str]], wurzel: Path) -> int:
    """Alle Bereiche gleichzeitig ausführen (#129); jede Ausgabe erscheint am Stück, rot sobald ein Bereich rot ist."""
    laeufe = {}
    for bereich, befehl in befehle.items():
        ausgabe = tempfile.TemporaryFile()
        laeufe[bereich] = (subprocess.Popen(befehl, cwd=wurzel, stdout=ausgabe, stderr=subprocess.STDOUT), ausgabe)
    rot = []
    for bereich, (prozess, ausgabe) in laeufe.items():
        code = prozess.wait()
        with ausgabe:
            ausgabe.seek(0)
            text = ausgabe.read().decode("utf-8", "replace")
        zeilen = text.splitlines()
        print(f"== {bereich}: {'grün' if code == 0 else f'ROT (Exit {code})'} {zeilen[-1] if zeilen else ''}", flush=True)
        if code:
            rot.append(bereich)
            print(text, flush=True)
    return 1 if rot else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="OrbitDesk-Bereichstests auflisten, prüfen oder ausführen.")
    gruppe = parser.add_mutually_exclusive_group(required=True)
    gruppe.add_argument("--pruefen", action="store_true", help="Vollständigkeit und Eindeutigkeit der Aufteilung prüfen.")
    gruppe.add_argument("--liste", choices=BEREICHE, help="Testdateien eines Bereichs ausgeben.")
    gruppe.add_argument("--run", choices=BEREICHE, help="Pytest für einen Bereich ausführen.")
    gruppe.add_argument("--passend", action="store_true",
                        help="Kurztest zu den geänderten Pfaden (einer je Zeile auf der Standardeingabe) ausführen, höchstens zwei Minuten.")
    gruppe.add_argument("--alle", action="store_true", help="Alle Bereiche gleichzeitig ausführen.")
    parser.add_argument("pytest_args", nargs="*", help="Zusätzliche Argumente für pytest (nach --).")
    args = parser.parse_args(argv)

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    wurzel = projekt_wurzel()
    gruppen = aufteilen(wurzel / "tests")

    if args.pruefen:
        ok, fehler = pruefen(wurzel / "tests")
        gesamt = sum(len(v) for v in gruppen.values())
        for b in BEREICHE:
            print(f"{b}: {len(gruppen[b])} Dateien")
        print(f"Gesamt: {gesamt} Testdateien")
        if not ok:
            for meldung in fehler:
                print(f"FEHLER: {meldung}", file=sys.stderr)
            return 1
        return 0

    if args.liste:
        for datei in gruppen[args.liste]:
            print(datei)
        return 0

    extra = [a for a in args.pytest_args if a != "--"]
    if args.passend:
        roh = sys.stdin.buffer.read().decode("utf-8", "replace")
        dateien = passende([z.strip() for z in roh.splitlines() if z.strip()], wurzel)
        gesamt = sum(len(v) for v in gruppen.values())
        print(f"Kurztest: {len(dateien)} von {gesamt} Testdateien. Die volle Suite, auch die übrigen {gesamt - len(dateien)}, "
              "prüft GitHub vor dem Merge.", flush=True)
        return subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "scripts.testbereiche", "-m", "not nur_github",
                               *dateien, *extra], cwd=wurzel, check=False).returncode
    if args.alle:
        ok, fehler = pruefen(wurzel / "tests")
        if not ok:
            print("\n".join(f"FEHLER: {m}" for m in fehler), file=sys.stderr)
            return 1
        # ohne gemeinsamen pytest-Zwischenspeicher: vier Läufe schrieben sonst in dieselben Dateien
        return alle_nebeneinander({b: [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *gruppen[b], *extra]
                                   for b in BEREICHE}, wurzel)
    befehl = [sys.executable, "-m", "pytest", "-q", *gruppen[args.run], *extra]
    return subprocess.run(befehl, cwd=wurzel, check=False).returncode


if __name__ == "__main__":
    raise SystemExit(main())
