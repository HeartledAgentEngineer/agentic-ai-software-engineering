"""Titel und Beschreibung eines Issues oder Pull Requests lesen und auf ausdrücklichen Klick speichern (#437).

Vor dem Speichern wird der Stand auf GitHub noch einmal gelesen. Passt er nicht zu dem, was der Nutzer gesehen hat, wird
nichts geschrieben. GitHub kennt kein bedingtes Schreiben, deshalb bleibt zwischen Lesen und Schreiben ein Rest von
unter einer Sekunde.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any, Callable

from .leitwarte_daten import _github_url

FRIST_SEKUNDEN = 20.0
ARTEN = ("issue", "pr")
TITEL_MIN, TITEL_MAX, TEXT_MAX = 3, 200, 65536
Runner = Callable[..., str]


class Konflikt(Exception):
    """Auf GitHub steht inzwischen etwas anderes."""

    def __init__(self, stand: dict[str, Any]) -> None:
        super().__init__("Auf GitHub wurde der Text inzwischen geändert.")
        self.stand = stand


def _ausfuehren(befehl: list[str], cwd: Path, eingabe: str | None = None) -> str:
    return subprocess.run(
        befehl, cwd=cwd, input=eingabe, capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=FRIST_SEKUNDEN, check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout


def _zeilen(text: Any) -> str:
    return str(text or "").replace("\r\n", "\n").replace("\r", "\n")


def _pruefen(art: Any, nummer: Any) -> tuple[str, int]:
    if art not in ARTEN:
        raise ValueError("Nur Issues und Pull Requests haben eine Beschreibung.")
    if isinstance(nummer, bool) or not str(nummer).isdecimal() or int(nummer) <= 0:
        raise ValueError("Ungültige Nummer.")
    return str(art), int(nummer)


def lesen(art: Any, nummer: Any, *, repo: Path, runner: Runner = _ausfuehren) -> dict[str, Any]:
    art, nr = _pruefen(art, nummer)
    roh = json.loads(runner(["gh", art, "view", str(nr), "--json", "number,title,body,updatedAt,url,state"], repo))
    titel, text = str(roh.get("title") or ""), _zeilen(roh.get("body"))
    return {"art": art, "nummer": nr, "titel": titel, "text": text, "zeit": roh.get("updatedAt") or "",
            "url": _github_url(roh.get("url")), "offen": roh.get("state") == "OPEN",
            "fassung": hashlib.sha256(json.dumps([titel, text]).encode()).hexdigest()}


def speichern(art: Any, nummer: Any, *, titel: Any, text: Any, fassung: Any, repo: Path,
              runner: Runner = _ausfuehren) -> dict[str, Any]:
    art, nr = _pruefen(art, nummer)
    if not isinstance(titel, str) or not isinstance(text, str) or not isinstance(fassung, str) or not fassung:
        raise ValueError("Titel, Beschreibung und gelesene Fassung sind nötig.")
    titel, text = " ".join(titel.split()), _zeilen(text)
    if not TITEL_MIN <= len(titel) <= TITEL_MAX:
        raise ValueError(f"Der Titel muss {TITEL_MIN} bis {TITEL_MAX} Zeichen haben.")
    if len(text) > TEXT_MAX:
        raise ValueError(f"Die Beschreibung darf höchstens {TEXT_MAX} Zeichen haben.")
    jetzt = lesen(art, nr, repo=repo, runner=runner)
    if jetzt["fassung"] != fassung:
        raise Konflikt(jetzt)
    if (titel, text) != (jetzt["titel"], jetzt["text"]):
        runner(["gh", art, "edit", str(nr), "--title", titel, "--body-file", "-"], repo, text)
        jetzt = lesen(art, nr, repo=repo, runner=runner)
    return jetzt
