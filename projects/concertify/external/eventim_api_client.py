"""
Eventim Public Exploration API Client.
Fetches official concert events from Eventim's public search API.
"""

import json
import urllib.parse
import urllib.request
from typing import Any

_BASE_URL = "https://public-api.eventim.com/websearch/search/api/exploration/v1/products"
_DEFAULT_HEADERS = {
    "User-Agent": "curl/8.4.0",
    "Accept": "application/json",
}


def parse_eventim_product(prod: dict[str, Any]) -> dict[str, Any] | None:
    """Parses a single raw Eventim product item into a standardized event dict."""
    if not isinstance(prod, dict):
        return None

    name = prod.get("name", "").strip()
    if not name:
        return None

    attrs = prod.get("typeAttributes", {}).get("liveEntertainment", {})
    start_date_raw = attrs.get("startDate", "")
    if not start_date_raw:
        return None

    # Format date: "YYYY-MM-DD"
    date_str = start_date_raw[:10]
    location = attrs.get("location", {})
    venue = location.get("name", "") or "Hamburg"
    city = location.get("city", "") or "Hamburg"
    link = prod.get("link", "") or ""

    attractions = [a.get("name", "") for a in prod.get("attractions", []) if a.get("name")]

    return {
        "event_name": name,
        "date": date_str,
        "datetime": start_date_raw,
        "venue": venue,
        "city": city,
        "url": link,
        "attraction_names": attractions,
    }


class EventimApiClient:
    def __init__(self, headers: dict[str, str] | None = None, timeout: int = 10):
        self.headers = headers or dict(_DEFAULT_HEADERS)
        self.timeout = timeout

    def _fetch_page(
        self,
        city: str = "Hamburg",
        page: int = 1,
        top: int = 50,
        search_term: str | None = None,
    ) -> dict[str, Any] | None:
        """Fetches a single page of results from the Eventim public exploration API."""
        params = {
            "webId": "web__eventim-de",
            "language": "de",
            "retail_partner": "EVE",
            "city_names": city,
            "categories": "Konzerte",
            "in_stock": "true",
            "sort": "DateAsc",
            "top": top,
            "page": page,
        }
        if search_term:
            params["search_term"] = search_term

        query_string = urllib.parse.urlencode(params)
        full_url = f"{_BASE_URL}?{query_string}"

        req = urllib.request.Request(full_url, headers=self.headers)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                if resp.status == 200:
                    raw_data = resp.read().decode("utf-8")
                    return json.loads(raw_data)
        except Exception:
            return None
        return None

    def get_city_events(
        self,
        city: str = "Hamburg",
        max_pages: int = 10,
        top: int = 50,
    ) -> list[dict[str, Any]]:
        """
        Fetches all upcoming concerts for a given city across pages.
        Returns a flat list of parsed event dicts.
        """
        all_events: list[dict[str, Any]] = []
        for page in range(1, max_pages + 1):
            data = self._fetch_page(city=city, page=page, top=top)
            if not data or not isinstance(data, dict):
                break

            products = data.get("products", [])
            if not products:
                break

            for prod in products:
                parsed = parse_eventim_product(prod)
                if parsed:
                    all_events.append(parsed)

            total_pages = data.get("totalPages", 1)
            if page >= total_pages:
                break

        return all_events

    def search_artist(
        self,
        artist_name: str,
        city: str = "Hamburg",
    ) -> list[dict[str, Any]]:
        """Searches specifically for an artist in a city."""
        data = self._fetch_page(city=city, page=1, top=20, search_term=artist_name)
        if not data or not isinstance(data, dict):
            return []

        events: list[dict[str, Any]] = []
        for prod in data.get("products", []):
            parsed = parse_eventim_product(prod)
            if parsed:
                events.append(parsed)
        return events

    def search_artists(
        self,
        artists: list[dict[str, Any]],
        city: str = "Hamburg",
        max_workers: int = 10,
    ) -> dict[str, list[dict[str, Any]]]:
        """
        Searches Eventim for a list of followed artists in parallel.
        Returns a dict mapping artist_name -> list of parsed event dicts.
        """
        from concurrent.futures import ThreadPoolExecutor, as_completed
        from services.concert_ingest_service import is_tribute_or_cover

        matched_results: dict[str, list[dict[str, Any]]] = {}

        def _check_one(artist: dict[str, Any]) -> tuple[str, list[dict[str, Any]]]:
            name = artist.get("name", "").strip()
            if not name:
                return "", []
            evs = self.search_artist(name, city=city)
            valid = []
            name_low = name.lower()
            for e in evs:
                ename_low = e.get("event_name", "").lower()
                anames_low = [a.lower() for a in e.get("attraction_names", [])]
                if (name_low in ename_low or any(name_low in a for a in anames_low)) and not is_tribute_or_cover(e.get("event_name", "")):
                    valid.append(e)
            return name, valid

        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = [executor.submit(_check_one, a) for a in artists]
            for fut in as_completed(futures):
                try:
                    art_name, ev_list = fut.result()
                    if art_name and ev_list:
                        matched_results[art_name] = ev_list
                except Exception:
                    pass

        return matched_results
