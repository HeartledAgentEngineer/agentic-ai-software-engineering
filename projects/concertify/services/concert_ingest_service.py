"""
Concert Ingest Service.
Fetches, matches and filters official concert dates for followed artists.
"""

import re
from typing import Any
from matcher import normalise

_TRIBUTE_PATTERNS = [
    r"\btribute\b",
    r"\bcandlelight\b",
    r"\bperformed by\b",
    r"\bgala\b",
    r"\bcoverband\b",
    r"\bcover band\b",
    r"\ba tribute to\b",
    r"\bhommage an\b",
]


def is_tribute_or_cover(event_name: str) -> bool:
    """Returns True if the event name indicates a tribute, cover, or candlelight show."""
    lower = event_name.lower()
    for pat in _TRIBUTE_PATTERNS:
        if re.search(pat, lower):
            return True
    return False


def match_events_to_artists(
    followed_artists: list[dict[str, Any]],
    events: list[dict[str, Any]],
) -> dict[str, list[dict[str, Any]]]:
    """
    Matches a list of raw concert events against followed Spotify artists.
    Filters out tribute/cover shows and ensures exact artist name matching.
    Returns {artist_name: [event_dict, ...]}.
    """
    matched: dict[str, list[dict[str, Any]]] = {}

    for artist_obj in followed_artists:
        raw_name = artist_obj.get("name", "").strip()
        if not raw_name:
            continue
        norm_name = normalise(raw_name)
        if not norm_name:
            continue

        artist_events: list[dict[str, Any]] = []
        name_word_pattern = rf"(?:\b|^){re.escape(norm_name)}(?:\b|$)"

        for ev in events:
            ev_name = ev.get("event_name", "")
            if is_tribute_or_cover(ev_name):
                continue

            # Check attractions first
            attractions = ev.get("attraction_names", [])
            has_attraction_match = any(normalise(a) == norm_name for a in attractions)

            # Check title word boundary
            norm_ev_name = normalise(ev_name)
            has_title_match = bool(re.search(name_word_pattern, norm_ev_name))

            if has_attraction_match or has_title_match:
                artist_events.append(ev)

        if artist_events:
            # Deduplicate events by date
            seen_dates = set()
            unique_events = []
            for e in artist_events:
                d = e.get("date", "")
                if d and d not in seen_dates:
                    seen_dates.add(d)
                    unique_events.append(e)
            if unique_events:
                matched[raw_name] = unique_events

    return matched


def build_city_artists_dict(
    matched_events: dict[str, list[dict[str, Any]]],
    default_city: str = "Hamburg",
) -> dict[str, dict[str, Any]]:
    """
    Builds the standard dictionary structure expected by templates/index.html.
    Schema:
    {
      "Artist": {
        "dates": ["YYYY-MM-DD", ...],
        "venue": "Venue Name",
        "venues": {"YYYY-MM-DD": "Venue Name"},
        "city": "Hamburg"
      }
    }
    """
    result: dict[str, dict[str, Any]] = {}
    for artist, ev_list in matched_events.items():
        if not ev_list:
            continue
        sorted_evs = sorted(ev_list, key=lambda x: x.get("date", ""))
        dates = [e.get("date", "") for e in sorted_evs if e.get("date")]
        venues_map = {e.get("date", ""): (e.get("venue") or default_city) for e in sorted_evs if e.get("date")}
        primary_venue = sorted_evs[0].get("venue") or default_city
        city = sorted_evs[0].get("city") or default_city

        result[artist] = {
            "dates": dates,
            "venue": primary_venue,
            "venues": venues_map,
            "city": city,
        }
    return result
