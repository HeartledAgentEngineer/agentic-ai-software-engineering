"""#381: Der Server durchsuchte fortlaufend alle Protokollordner und brauchte dafür fast einen Prozessorkern."""
import os
import time
from pathlib import Path

import pytest

from orbitdesk import chat_inspektor as ci, leitwarte_aktivitaet as la, pfadsuche

SID = "11111111-0000-4000-8000-000000000001"


@pytest.fixture
def gelesen(monkeypatch):
    ordner, echt = [], pfadsuche._einlesen
    monkeypatch.setattr(pfadsuche, "_einlesen", lambda o: ordner.append(Path(o).name) or echt(o))
    return ordner


def lege(pfad):
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_text("{}\n", encoding="utf-8")
    return pfad


def beruhigen(basis):
    """Ordner so datieren, als wäre dort seit einer Minute nichts passiert."""
    alt = time.time() - 60
    for o in (basis, *(p for p in basis.rglob("*") if p.is_dir())):
        os.utime(o, (alt, alt))


def test_zwei_aenderungen_mit_gleichem_zeitstempel(tmp_path):
    """Die Uhr des Dateisystems ist grob: Der Zeitstempel eines eben geänderten Ordners beweist nichts."""
    jetzt = time.time_ns()
    erste = lege(tmp_path / "x-1.jsonl")
    os.utime(tmp_path, ns=(jetzt, jetzt))
    assert pfadsuche.finden(tmp_path, "x-*") == [erste]
    zweite = lege(tmp_path / "x-2.jsonl")
    os.utime(tmp_path, ns=(jetzt, jetzt))
    assert pfadsuche.finden(tmp_path, "x-*") == [erste, zweite]


def test_gleich_wie_eine_vollsuche(tmp_path):
    for n in ("a/x-1.jsonl", "a/b/x-2.jsonl", "c/y-1.jsonl", "x-3.jsonl", "a/x-1.txt"):
        lege(tmp_path / n)
    for muster in ("x-*.jsonl", "y-1.jsonl", "*.txt", "fehlt"):
        assert pfadsuche.finden(tmp_path, muster) == sorted(tmp_path.rglob(muster))
    assert pfadsuche.finden(tmp_path / "gibt-es-nicht", "*") == []


def test_nur_geaenderte_ordner_werden_neu_gelesen(tmp_path, gelesen):
    erste = lege(tmp_path / "a" / "x-1.jsonl")
    lege(tmp_path / "b" / "y-1.jsonl")
    beruhigen(tmp_path)
    pfadsuche.finden(tmp_path, "x-*")
    assert len(gelesen) == 3
    gelesen.clear()
    for _ in range(10):
        assert pfadsuche.finden(tmp_path, "x-*") == [erste]
    assert gelesen == []
    zweite = lege(tmp_path / "a" / "x-2.jsonl")           # neue Datei: sofort sichtbar
    assert pfadsuche.finden(tmp_path, "x-*") == [erste, zweite] and gelesen == ["a"]
    erste.unlink()
    assert pfadsuche.finden(tmp_path, "x-*") == [zweite]
    neu = lege(tmp_path / "c" / "d" / "x-9.jsonl")        # neuer Ordner
    assert pfadsuche.finden(tmp_path, "x-*") == [zweite, neu]


def test_messung_durchsucht_die_ordner_nur_einmal(tmp_path, monkeypatch, gelesen):
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    sitzungen = tmp_path / ".codex" / "sessions"
    lege(sitzungen / "2026" / f"rollout-x-{SID}.jsonl")
    lege(tmp_path / ".claude" / "projects" / "p" / f"{SID}.jsonl")
    beruhigen(tmp_path)
    vollsuchen, echt = [], Path.rglob
    monkeypatch.setattr(Path, "rglob", lambda self, m: vollsuchen.append(m) or echt(self, m))
    for _ in range(10):
        ci._codex_rollout_status(SID, sitzungen, 0.0)
        assert la.protokoll_finden("codex", SID) and la.protokoll_finden("claude", SID)
        assert ci.extrahiere_claude_stand(SID)
    assert vollsuchen == [] and len(gelesen) == 4
