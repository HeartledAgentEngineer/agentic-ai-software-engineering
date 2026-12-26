"""Tests fuer den Orbi-Faktensatz (#201)."""
from orbitdesk.orbi_fakten import ANWEISUNG, fakten_text

DATEN = {
    "kontingente": [
        {"harness": "claude", "zustand": "UNBEKANNT", "stand_alter_s": 9 * 86400},
        {"harness": "codex", "zustand": "LIMIT", "stand_alter_s": 60},
        {"harness": "hermes", "zustand": "FREI", "stand_alter_s": 30},
    ],
    "worktrees": [{}, {}],
    "prs": [{}],
    "issues": [{}, {}, {}],
    "gelandet": [{}],
    "fehler": [],
}


def test_fakten_nennen_die_kontingente_mit_alter():
    text = fakten_text(DATEN)
    assert "codex: LIMIT (gerade gemessen)" in text
    assert "hermes: FREI" in text
    assert "claude: UNBEKANNT (vor 9 Tagen)" in text


def test_fakten_nennen_die_zahlen():
    text = fakten_text(DATEN)
    assert "2 Worktrees" in text
    assert "1 offene PRs" in text
    assert "3 offene Issues" in text
    assert "1 gemergte PRs" in text


def test_ohne_zaehlung_keine_lock_behauptung():
    text = fakten_text(DATEN)
    assert "Lock-Dateien: nicht gezaehlt" in text
    assert "Lock-Dateien (live gezaehlt)" not in text


def test_mit_zaehlung_werden_locks_genannt():
    text = fakten_text(DATEN, locks=["index.lock"])
    assert "Lock-Dateien (live gezaehlt): index.lock" in text


def test_anweisung_steht_im_text():
    assert ANWEISUNG in fakten_text(DATEN)
