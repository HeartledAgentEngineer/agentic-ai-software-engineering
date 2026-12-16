"""
tests/external/test_song_title_filter.py
========================================
Regression: Web-/KI-Setlist-Quellen (Tavily, Gemini, Claude) lieferten
Seiten-Fragmente als "Songs" ("Set Times:", "Doors: 6:30 PM", "Dec 1 2026",
"Play Video", "Artist: [...]"). Belegt am 08.12.2026 bei Amorphis: 10 solche
Eintraege landeten in concert_data.json und mussten von Hand geloescht werden.

Der Filter muss Fragmente verwerfen und echte Titel behalten.
"""

import pytest

from external.song_title_filter import looks_like_song_title

JUNK = [
    "Set Times:",
    "Artist:",
    "Doors: 6:30 PM",
    "Doors: 7:00 PM",
    "Dec 1 2026",
    "Nov 30 2026",
    "Nov 28 2026",
    "Artist: [...]",
    "Play Video",
    "Start time:",
    "22.01.2027",
    "2027-01-22",
    "Tickets ab 46 €",
    "19:00",
    "---",
    "12345",
    "",
]

ECHT = [
    "The Castaway",
    "Black Winter Day",
    "House of Sleep",
    "Silver Bride",
    "Keys Open Doors",            # echter Titel mit "Doors"
    "21 Guns",                    # Zahl am Anfang
    "The Court of the Crimson King",
    "Don't Fear the Reaper",
    "Schöne Neue Welt",
    "Wannsee",
    "Sampo",
    "The Bee",
]


@pytest.mark.parametrize("text", JUNK)
def test_fragmente_werden_verworfen(text):
    assert looks_like_song_title(text) is False


@pytest.mark.parametrize("text", ECHT)
def test_echte_titel_bleiben(text):
    assert looks_like_song_title(text) is True
