"""Startet OrbitDesk Web in einem eigenen Datenordner und prüft es von außen (#346).

Aufruf im Projektordner: `python scripts/web_probe.py [--harness codex] [--paket dist/orbitdesk.exe]`. Legt ein Thema und ein Ziel mit erfundenen Daten an.
Das Thema landet im Repo, aus dem das Paket geladen wird; deshalb läuft die Probe nur in der CI oder mit `--hier-erlaubt`.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

THEMA, PORT = "probe-thema", 8791


def _holen(pfad: str, token: str = "") -> tuple[int, bytes]:
    anfrage = urllib.request.Request(f"http://127.0.0.1:{PORT}{pfad}", headers={"Authorization": f"Bearer {token}"} if token else {})
    try:
        with urllib.request.urlopen(anfrage, timeout=60) as antwort:
            return antwort.status, antwort.read()
    except urllib.error.HTTPError as fehler:
        return fehler.code, b""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--harness", default="", help="dieses Programm muss erkannt werden (claude, codex oder agy)")
    parser.add_argument("--paket", type=Path, help="das gebaute Programm-Paket statt des Quellcodes prüfen (#412)")
    parser.add_argument("--hier-erlaubt", action="store_true")
    args = parser.parse_args()
    if not (os.environ.get("CI") or args.hier_erlaubt):
        print("Nur in der CI oder mit --hier-erlaubt.", file=sys.stderr)
        return 2
    start = [str(args.paket.resolve()) if args.paket else sys.executable, "-m", "orbitdesk.cli"]
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as ordner:
        umgebung = {**os.environ, "ORBITDESK_DATEN": ordner, "PYTHONIOENCODING": "utf-8"}
        if args.paket:      # das Paket liegt in keinem Repo: eigener leerer Repo-Ordner
            repo = Path(ordner) / "repo"
            subprocess.run(["git", "init", "-q", str(repo)], check=True)
            umgebung["ORBITDESK_REPO"] = str(repo)

        def cli(*befehl: str) -> str:
            lauf = subprocess.run([*start, *befehl], env=umgebung, capture_output=True,
                                  text=True, encoding="utf-8", timeout=120)
            assert lauf.returncode == 0, f"{befehl}: {lauf.stdout}{lauf.stderr}"
            return lauf.stdout

        cli("thema-anlegen", THEMA, "--master", "claude")
        cli("goal-setzen", THEMA, "--titel", "Probe", "--ziel", "Erfundenes Ziel für die Probe")
        assert "Erfundenes Ziel" in cli("goal", THEMA), "Ziel nicht lesbar"
        if args.harness:
            erkannt = subprocess.run([sys.executable, "-c", "import sys; from orbitdesk import orbi_harness as h; "
                                      "print(h.programm(sys.argv[1]) or '')", args.harness], env=umgebung, capture_output=True,
                                     text=True, timeout=60).stdout.strip()
            assert erkannt, f"{args.harness} nicht erkannt"
            print("Programm:", erkannt)
        server = subprocess.Popen([*start, "web", "--port", str(PORT)], env=umgebung)
        try:
            for _ in range(60):
                assert server.poll() is None, "Der Webserver ist beendet."
                try:
                    if _holen("/leitwarte")[0] == 200:
                        break
                except OSError:
                    time.sleep(1)
            else:
                raise AssertionError("Der Webserver antwortet nicht.")
            token = json.loads((Path(ordner) / "mobile-token.json").read_text(encoding="utf-8"))["token"]
            for pfad in ("/leitwarte", "/leitwarte.js", "/three.min.js"):
                assert _holen(pfad)[0] == 200, pfad
            assert _holen("/api/status")[0] == 401, "ohne Anmeldung gesperrt"
            for pfad in ("/api/status", "/api/steuerung", "/api/board"):
                code, inhalt = _holen(pfad, token)
                assert code == 200, f"{pfad}: {code}"
                print(pfad, len(inhalt), "Bytes", "mit Thema" if THEMA.encode() in inhalt else "")
            assert THEMA.encode() in _holen("/api/steuerung", token)[1], "Thema fehlt in der Steuerung"
        finally:
            if args.paket and sys.platform == "win32":      # die EXE startet sich selbst ein zweites Mal: beide beenden
                subprocess.run(["taskkill", "/PID", str(server.pid), "/T", "/F"], capture_output=True, check=False)
            else:
                server.terminate()
            server.wait(20)
    print("OrbitDesk Web läuft auf", sys.platform)
    return 0


if __name__ == "__main__":
    sys.exit(main())
