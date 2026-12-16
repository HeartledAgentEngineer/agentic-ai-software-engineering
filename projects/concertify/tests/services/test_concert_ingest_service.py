import pytest
from services.concert_ingest_service import (
    match_events_to_artists,
    is_tribute_or_cover,
    build_city_artists_dict,
)


def test_is_tribute_or_cover():
    assert is_tribute_or_cover("The Iron Maidens - All Female Tribute to Iron Maiden") is True
    assert is_tribute_or_cover("Candlelight: A Tribute to Queen") is True
    assert is_tribute_or_cover("Linkin 50 - Performed by Coverband") is True
    assert is_tribute_or_cover("Puccini-Gala") is True
    assert is_tribute_or_cover("ACCEPT - 50th Anniversary Tour 2026") is False
    assert is_tribute_or_cover("Linkin Park - From Zero World Tour") is False


def test_match_events_to_artists():
    followed = [
        {"name": "Accept"},
        {"name": "Linkin Park"},
        {"name": "Die KI-Putten"},
    ]

    events = [
        {
            "event_name": "ACCEPT - 50th Anniversary Tour 2026 + Support",
            "date": "2026-12-11",
            "venue": "Inselpark Arena",
            "city": "Hamburg",
            "attraction_names": ["Accept", "Dynazty"],
        },
        {
            "event_name": "A Tribute to Linkin Park by Hybrid Theory",
            "date": "2026-10-15",
            "venue": "Markthalle",
            "city": "Hamburg",
            "attraction_names": ["Hybrid Theory"],
        },
        {
            "event_name": "Blue - 25th Anniversary Tour",
            "date": "2026-11-07",
            "venue": "Sporthalle Hamburg",
            "city": "Hamburg",
            "attraction_names": ["Blue"],
        }
    ]

    matched = match_events_to_artists(followed, events)
    assert "Accept" in matched
    assert len(matched["Accept"]) == 1
    assert matched["Accept"][0]["venue"] == "Inselpark Arena"

    # Tribute show must not match Linkin Park!
    assert "Linkin Park" not in matched
    # Band not in events must not be present
    assert "Die KI-Putten" not in matched


def test_build_city_artists_dict():
    matched = {
        "Accept": [
            {
                "event_name": "ACCEPT 50th",
                "date": "2026-12-11",
                "venue": "Inselpark Arena",
                "city": "Hamburg",
            }
        ]
    }
    artists_dict = build_city_artists_dict(matched, default_city="Hamburg")
    assert "Accept" in artists_dict
    entry = artists_dict["Accept"]
    assert entry["dates"] == ["2026-12-11"]
    assert entry["venue"] == "Inselpark Arena"
    assert entry["venues"]["2026-12-11"] == "Inselpark Arena"
    assert entry["city"] == "Hamburg"
