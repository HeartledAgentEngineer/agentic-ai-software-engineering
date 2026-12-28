"""Starts the OrbitDesk control room with invented data, to look around without any account.

    python scripts/demo_server.py [--port 8799]

What is real: the web page, the HTTP server, Git, and the board logic that turns Git and GitHub data into shuttles,
check states and the landing order. What is invented: the repository, issues, pull requests, agent activity and quota.
Everything lives in a temporary folder. The demo reads no chat, sign-in or quota of this PC, starts no agent and
calls no network service. All write requests are refused.

`GET /demo/next` (same bearer token) moves the example task one step: planned, coding, checks running, ready to land, merged.
"""
from __future__ import annotations

import argparse
import json
import os
import secrets
import subprocess
import tempfile
import threading
from datetime import datetime, timedelta, timezone
from http import HTTPStatus
from pathlib import Path

STAGES = ("planned", "coding", "checks running", "ready to land", "merged")
GREEN = [{"status": "COMPLETED", "conclusion": "SUCCESS"}]
RUNNING = [{"status": "IN_PROGRESS", "conclusion": ""}]
URL = "https://github.com/example/demo"


def ago(minutes: float) -> str:
    return (datetime.now(timezone.utc) - timedelta(minutes=minutes)).isoformat()


def git(folder: Path, *args: str) -> None:
    subprocess.run(["git", "-c", "user.name=Demo", "-c", "user.email=demo@example.invalid", "-c", "commit.gpgsign=false",
                    "-c", "core.hooksPath=/dev/null", *args], cwd=folder, check=True, capture_output=True)


def issue(number: int, project: str, title: str, about: str, benefit: str, steps: list[tuple[str, bool]]) -> dict:
    plan = "\n".join(f"- [{'x' if done else ' '}] {text}" for text, done in steps)
    return {"number": number, "title": title, "labels": [{"name": f"projekt:{project}"}], "updatedAt": ago(20), "url": f"{URL}/issues/{number}",
            "body": f"## Kurzfassung\n**Worum geht es?** {about}\n\n**Was hast du davon?** {benefit}\n\n**Plan**\n{plan}\n"}


def pull(number: int, branch: str, commit: str, title: str, checks: list[dict], merge: str) -> dict:
    return {"number": number, "title": title, "headRefName": branch, "isDraft": False, "updatedAt": ago(3), "url": f"{URL}/pull/{number}",
            "statusCheckRollup": checks, "mergeStateStatus": merge, "reviewDecision": "", "headRefOid": commit, "isCrossRepository": False,
            "baseRefName": "main", "author": {"login": "demo"}}


class Demo:
    """One invented repository. The example task `weather` walks through STAGES, the other projects stand still."""

    WEATHER, SHOP, NOTES = "feat/weather-rain-alert-12", "fix/shop-checkout-total-15", "feat/notes-search-18"

    def __init__(self, folder: Path) -> None:
        self.repo, self.stage = folder / "demo", 0
        self.lock = threading.Lock()
        self.repo.mkdir()
        git(self.repo, "init", "-q", "-b", "main")
        (self.repo / "README.md").write_text("Invented demo repository\n", encoding="utf-8")
        git(self.repo, "add", "README.md")
        git(self.repo, "commit", "-qm", "Start")
        git(self.repo, "update-ref", "refs/remotes/origin/main", "HEAD")
        for project in ("weather", "shop", "notes"):
            git(self.repo, "worktree", "add", "-q", "--detach", str(folder / f"wt-{project}"), "main")
        self._work("shop", self.SHOP, ["test: reproduce the wrong total", "fix: add shipping only once"])
        self._push(self.SHOP)
        self._work("notes", self.NOTES, ["feat: index note titles"], unsaved=True)

    def _work(self, project: str, branch: str, commits: list[str], *, unsaved: bool = False) -> None:
        folder = self.repo.parent / f"wt-{project}"
        git(folder, "switch", "-q", "-c", branch)
        for number, subject in enumerate(commits):
            (folder / f"{project}_{number}.py").write_text(f"# {subject}\n", encoding="utf-8")
            git(folder, "add", ".")
            git(folder, "commit", "-qm", subject)
        if unsaved:
            (folder / f"{project}_draft.py").write_text("# still being written\n", encoding="utf-8")

    def _push(self, branch: str) -> None:
        """Marks the branch as uploaded. There is no server, only the local note Git keeps about one."""
        git(self.repo, "update-ref", f"refs/remotes/origin/{branch}", branch)

    def commit(self, branch: str) -> str:
        return subprocess.run(["git", "rev-parse", branch], cwd=self.repo, check=True, capture_output=True, text=True).stdout.strip()

    def next(self) -> str:
        with self.lock:
            if self.stage < len(STAGES) - 1:
                self.stage += 1
                if self.stage == 1:
                    self._work("weather", self.WEATHER, ["feat: read the hourly forecast"], unsaved=True)
                elif self.stage == 2:
                    folder = self.repo.parent / "wt-weather"
                    git(folder, "add", ".")
                    git(folder, "commit", "-qm", "feat: warn before rain")
                    self._push(self.WEATHER)
                elif self.stage == 4:
                    git(self.repo.parent / "wt-weather", "switch", "-q", "--detach", "main")
            return STAGES[self.stage]

    def github(self, command: list[str]) -> str:
        """Stands in for the GitHub command line: the same JSON fields, invented content."""
        kind, merged = command[1], "merged" in command
        weather_done = self.stage == 4
        if kind == "issue":
            rows = [issue(15, "shop", "Shop v1.4: Correct checkout total", "Shipping is added twice.", "Customers see the right price.",
                          [("Reproduce with a test", True), ("Fix the sum", True), ("Review", False)]),
                    issue(18, "notes", "Notes v0.3: Search", "Find a note by its title.", "No more scrolling.",
                          [("Index titles", True), ("Search field", False)]),
                    issue(21, "shop", "Shop v1.5: Export orders", "Orders as a CSV file.", "Bookkeeping without copying.", [("Choose columns", False)]),
                    issue(22, "weather", "Weather v2.2: Wind warning", "Warn before strong wind.", "Bring the plants inside in time.", [("Set the limit", False)])]
            if not weather_done:
                done = self.stage
                rows.insert(0, issue(12, "weather", "Weather v2.1: Rain alert", "The app warns one hour before rain.", "The washing stays dry.",
                                     [("Read the forecast", done >= 1), ("Send the alert", done >= 2), ("All checks green", done >= 3)]))
        elif merged:
            rows = [{"number": 9, "title": "Notes v0.2: Dark mode", "headRefName": "feat/notes-dark-mode-8", "mergedAt": ago(180), "url": f"{URL}/pull/9"}]
            if weather_done:
                rows.insert(0, {"number": 23, "title": "Weather v2.1: Rain alert", "headRefName": self.WEATHER, "mergedAt": ago(0), "url": f"{URL}/pull/23"})
        else:
            rows = [pull(20, self.SHOP, self.commit(self.SHOP), "Shop v1.4: Correct checkout total", GREEN, "BEHIND" if weather_done else "CLEAN")]
            if self.stage in (2, 3):
                rows.append(pull(23, self.WEATHER, self.commit(self.WEATHER), "Weather v2.1: Rain alert", RUNNING if self.stage == 2 else GREEN,
                                 "BLOCKED" if self.stage == 2 else "CLEAN"))
        return json.dumps(rows)

    def activity(self) -> list[dict]:
        at = self.repo.parent
        rows = [{"thema": "notes", "harness": "Antigravity", "art": "lesen", "text": "liest Dateien", "zeit": ago(0), "cwd": str(at / "wt-notes")}]
        if self.stage in (1, 2, 3):
            art, text = {1: ("schreiben", "schreibt Code"), 2: ("testen", "testet"), 3: ("review", "prüft")}[self.stage]
            rows.append({"thema": "weather", "harness": "Codex" if self.stage == 3 else "Claude", "art": art, "text": text, "zeit": ago(0), "cwd": str(at / "wt-weather")})
        return rows


QUOTA = {"claude": ("Claude", 42, 31), "codex": ("Codex", 18, 55), "agy": ("Antigravity", 63, 24)}


def quota_cards() -> list[dict]:
    return [{"harness": key, "name": name, "gemessen": "Demo", "stand": ago(1), "fehler": "", "messfehler": "",
             "balken": [{"fenster": window, "prozent": value, "text": f"{value} %", "farbe": "#22c55e", "reset": "", "bekannt": True}
                        for window, value in (("5h", short), ("Woche", week))]}
            for key, (name, short, week) in QUOTA.items()]


def build_server(folder: Path, port: int):
    data = folder / "data"
    data.mkdir()
    for name in [n for n in os.environ if n.upper().startswith("GIT_")]:
        del os.environ[name]                 # GIT_DIR and friends would point Git at a real repository
    os.environ.update(ORBITDESK_DATEN=str(data))
    demo = Demo(folder)
    os.environ["ORBITDESK_REPO"] = str(demo.repo)
    from orbitdesk import issue_reihenfolge, leitwarte_aktivitaet, leitwarte_bindung, leitwarte_daten, mobile_server, projekt_folge

    if issue_reihenfolge.PFAD.is_relative_to(data):      # never sort the projects of a real installation
        projekt_folge.aendern({"folge": ["weather", "shop", "notes"]})

    real_run = leitwarte_daten._ausfuehren

    def run(command: list[str], cwd: Path) -> str:
        return demo.github(command) if command[0] == "gh" else real_run(command, cwd)

    leitwarte_daten._ausfuehren = run        # GitHub is invented, Git stays real

    ready: dict[int, dict] = {}

    def board() -> dict:
        with demo.lock:
            if demo.stage not in ready:          # Git is read once per step, that keeps the page quick
                leitwarte_daten.github_verwerfen(demo.repo)
                ready[demo.stage] = leitwarte_daten.board_daten(
                    demo.repo, themen_fn=lambda: [{"thema": name} for name in ("weather", "shop", "notes")], runner=run, wechsel_fn=list,
                    kontingent_fn=lambda: [{"harness": k, "zustand": "FREI", "prozent": float(max(v[1:])), "reset": "", "grund": "Demo"} for k, v in QUOTA.items()],
                    abos_fn=quota_cards, kosten_fn=dict, aktivitaet_fn=demo.activity, gelandet=True)
            result = dict(ready[demo.stage])
            names = {w["name"] for w in result["worktrees"]}
            result["aktivitaet"] = leitwarte_aktivitaet.worktree_zuordnen(demo.activity(), names)
            result["belegungen"] = leitwarte_bindung.belegungen({**result, "stand_alter_s": 0})
        return {**result, "stand_alter_s": 0.0, "github_abruf": ago(0), "signal_abruf": ago(0), "signal_fehler": False, "chatstand": []}

    class DemoHandler(mobile_server._OrbitDeskHandler):
        def _refused(self) -> bool:
            """Same checks as the real server, for every demo route: host, bearer token, origin."""
            if not self._host_erlaubt():
                self._sende_json(HTTPStatus.FORBIDDEN, {"fehler": "Host nicht erlaubt."})
            elif not self._bearer_ok():
                self._sende_json(HTTPStatus.UNAUTHORIZED, {"fehler": "Nicht autorisiert."})
            elif not self._origin_ok():
                self._sende_json(HTTPStatus.FORBIDDEN, {"fehler": "Origin/Referer nicht erlaubt."})
            else:
                return False
            return True

        def do_GET(self) -> None:  # noqa: N802
            path = self.path.split("?")[0]
            if path in DEMO_ROUTES:
                super().do_GET()
            elif path not in DEMO_ANSWERS and path not in ("/demo/next", "/api/aktivitaet"):
                self._sende_json(HTTPStatus.NOT_FOUND, {"fehler": "Not part of the demo."})
            elif self._refused():
                return
            elif path == "/demo/next":
                self._sende_json(HTTPStatus.OK, {"stage": demo.next()})
            elif path == "/api/aktivitaet":
                self._sende_json(HTTPStatus.OK, {key: value for key, value in self.server.leitwartenstand().items() if key in SIGNALS})
            else:
                self._sende_json(HTTPStatus.OK, DEMO_ANSWERS[path])

        def do_POST(self) -> None:  # noqa: N802
            if self._refused():
                return
            if self.path == "/api/board/neu":
                self._sende_json(HTTPStatus.OK, dict(self.server.leitwartenstand(), neu_gelesen=True))
                return
            self._sende_json(HTTPStatus.FORBIDDEN, {"fehler": "Demo: read only."})

    server = mobile_server.OrbitDeskWebServer(
        host="127.0.0.1", port=port, token=secrets.token_hex(32), board_fn=board, status_fn=lambda: {"themen": []},
        orbi_frage_fn=lambda *_: {}, orbi_verlauf_fn=lambda: {"verlauf": [], "traces": []},
        hinweise_fn=lambda: {"hinweise": [], "fehler": {}}, steuerung_stand_fn=lambda: {"themen": [], "warnungen": []}, steuerung_fn=lambda _: {})
    server.RequestHandlerClass = DemoHandler
    return server


# Only routes that serve the page itself or invented data. Everything else could read this PC.
DEMO_ROUTES = {"/leitwarte", "/leitwarte.js", "/three.min.js", "/api/board", "/api/version", "/api/steuerung", "/api/orbi/verlauf",
               "/api/orbi/hinweise", "/orbitdesk.ico"}
DEMO_ANSWERS = {"/api/entscheidungen": {"karten": []}, "/api/orbi/brain": {"modus": "auto", "profile": []},
                "/api/orbi/anruf": {"aktiv": False, "zustand": "bereit", "info": "", "zeilen": []}}
SIGNALS = ("belegungen", "chatstand", "stand_alter_s", "signal_abruf", "signal_fehler")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--port", type=int, default=8799)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="orbitdesk-demo-", ignore_cleanup_errors=True) as folder:
        server = build_server(Path(folder), args.port)
        print(f"Demo with invented data: http://127.0.0.1:{server.server_address[1]}/leitwarte\nToken: {server.token}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
