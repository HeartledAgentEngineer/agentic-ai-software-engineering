import json
import pytest
from external.eventim_api_client import EventimApiClient, parse_eventim_product


def test_parse_eventim_product():
    raw_prod = {
        "name": "ACCEPT - 50th Anniversary Tour 2026",
        "link": "https://www.eventim.de/event/accept-12345/",
        "typeAttributes": {
            "liveEntertainment": {
                "startDate": "2026-12-11T18:45:00+01:00",
                "location": {
                    "name": "Inselpark Arena",
                    "city": "Hamburg",
                }
            }
        },
        "attractions": [{"name": "Accept"}]
    }

    parsed = parse_eventim_product(raw_prod)
    assert parsed is not None
    assert parsed["event_name"] == "ACCEPT - 50th Anniversary Tour 2026"
    assert parsed["date"] == "2026-12-11"
    assert parsed["venue"] == "Inselpark Arena"
    assert parsed["city"] == "Hamburg"
    assert parsed["url"] == "https://www.eventim.de/event/accept-12345/"
    assert "Accept" in parsed["attraction_names"]


def test_parse_eventim_product_missing_date():
    raw_prod = {
        "name": "Test Event Without Date",
        "typeAttributes": {}
    }
    parsed = parse_eventim_product(raw_prod)
    assert parsed is None


def test_eventim_api_client_mock_fetch(monkeypatch):
    client = EventimApiClient()

    mock_response_data = {
        "totalResults": 2,
        "totalPages": 1,
        "products": [
            {
                "name": "ACCEPT - 50th Anniversary Tour 2026",
                "link": "https://www.eventim.de/event/accept-12345/",
                "typeAttributes": {
                    "liveEntertainment": {
                        "startDate": "2026-12-11T18:45:00+01:00",
                        "location": {"name": "Inselpark Arena", "city": "Hamburg"}
                    }
                },
                "attractions": [{"name": "Accept"}]
            },
            {
                "name": "Blue - 25th Anniversary Tour",
                "link": "https://www.eventim.de/event/blue-67890/",
                "typeAttributes": {
                    "liveEntertainment": {
                        "startDate": "2026-11-07T20:00:00+01:00",
                        "location": {"name": "Sporthalle Hamburg", "city": "Hamburg"}
                    }
                },
                "attractions": [{"name": "Blue"}]
            }
        ]
    }

    def mock_fetch_page(city, page, top, search_term=None):
        return mock_response_data

    monkeypatch.setattr(client, "_fetch_page", mock_fetch_page)

    events = client.get_city_events("Hamburg", max_pages=1)
    assert len(events) == 2
    assert events[0]["venue"] == "Inselpark Arena"
    assert events[1]["date"] == "2026-11-07"

def test_search_artists_parallel(monkeypatch):
    client = EventimApiClient()

    def mock_fetch_page(city, page, top, search_term=None):
        if search_term == "Accept":
            return {
                "products": [
                    {
                        "name": "ACCEPT - 50th Anniversary Tour 2026",
                        "link": "https://www.eventim.de/event/accept/",
                        "typeAttributes": {
                            "liveEntertainment": {
                                "startDate": "2026-12-11T18:45:00+01:00",
                                "location": {"name": "Inselpark Arena", "city": "Hamburg"}
                            }
                        },
                        "attractions": [{"name": "Accept"}]
                    }
                ]
            }
        return {"products": []}

    monkeypatch.setattr(client, "_fetch_page", mock_fetch_page)

    results = client.search_artists([{"name": "Accept"}, {"name": "NonExistent"}], city="Hamburg")
    assert "Accept" in results
    assert len(results["Accept"]) == 1
    assert results["Accept"][0]["venue"] == "Inselpark Arena"
    assert "NonExistent" not in results
