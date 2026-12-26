"""Tests: GitHub-Aufrufe ohne Konsolenfenster und ohne Board-Haenger (#191)."""
from pathlib import Path


def _quelle() -> str:
    import orbitdesk.leitwarte_daten as ld
    return Path(ld.__file__).read_text(encoding="utf-8")


def test_gh_und_git_starten_ohne_fenster():
    text = _quelle()
    assert 'creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)' in text
    assert "GH_FRIST_SEKUNDEN = 12.0" in text


def test_gh_haenger_behaelt_den_alten_stand():
    from orbitdesk import leitwarte_daten as ld
    ld._cache.clear()
    uhr = [0.0]

    def gut(befehl, cwd):
        return '[{"number": 7}]'

    def haengt(befehl, cwd):
        raise TimeoutError("gh antwortet nicht")

    repo = Path(".")
    erster = ld._gh_json("issue", "number", repo, gut, lambda: uhr[0])
    assert erster == [{"number": 7}]
    uhr[0] = ld.GH_CACHE_SEKUNDEN + 1.0          # Cache abgelaufen, gh haengt jetzt
    zweiter = ld._gh_json("issue", "number", repo, haengt, lambda: uhr[0])
    assert zweiter == [{"number": 7}]
