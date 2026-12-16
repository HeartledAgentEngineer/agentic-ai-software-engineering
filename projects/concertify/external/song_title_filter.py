"""Plausibilitaets-Filter fuer Songtitel aus Web-/KI-Quellen.

Die Setlist-Vorhersagen stammen aus Websuchen (Tavily, Gemini, Claude). Deren
Rohtexte enthalten neben Songtiteln auch Seiten-Fragmente wie "Set Times:",
"Doors: 6:30 PM", "Dec 1 2026" oder "Play Video". Solche Fragmente landeten
frueher als "Songs" in concert_data.json und mussten von Hand geloescht werden.

Der Filter ist bewusst konservativ: Er verwirft nur eindeutige Fragmente
(Labels mit Doppelpunkt, Uhrzeiten, Datumsangaben, Klammer-Platzhalter,
Video-Hinweise, Preisangaben). Echte Titel wie "Keys Open Doors", "21 Guns"
oder "The Court of the Crimson King" bleiben erhalten.
"""

import re

_MAX_WORDS = 10
_MAX_CHARS = 60

_JUNK_PATTERNS = (
    re.compile(r":\s*$"),                                    # Label: "Set Times:", "Artist:"
    re.compile(r"\d{1,2}:\d{2}"),                            # Uhrzeit: "Doors: 6:30 PM", "19:00"
    re.compile(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+\d{1,2},?\s+\d{4}\b", re.I),
    re.compile(r"\b\d{1,2}[./]\d{1,2}[./]\d{2,4}\b"),        # 22.01.2027
    re.compile(r"\b\d{4}-\d{2}-\d{2}\b"),                    # 2027-01-22
    re.compile(r"[\[\]{}]"),                                 # "Artist: [...]"
    re.compile(r"\bplay video\b", re.I),
    re.compile(r"\bdoors?\s*[:0-9]"),                        # "Doors:", "Doors 19:00"
    re.compile(r"\b(set ?times?|start ?time|show ?time)\b", re.I),
    re.compile(r"[€$£]"),                                    # Preisangaben
    re.compile(r"\b(tickets?|sold ?out)\b.*(:|ab |€)", re.I),
)


def looks_like_song_title(title: str) -> bool:
    """True, wenn der Text plausibel ein Songtitel ist (kein Webseiten-Fragment)."""
    t = (title or "").strip()
    if len(t) < 2:
        return False
    if not any(ch.isalpha() for ch in t):        # "2027", "---", "12345"
        return False
    if len(t) > _MAX_CHARS:
        return False
    if len(t.split()) > _MAX_WORDS:
        return False
    return not any(p.search(t) for p in _JUNK_PATTERNS)
