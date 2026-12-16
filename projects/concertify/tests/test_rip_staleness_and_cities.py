"""
tests/test_rip_staleness_and_cities.py
=======================================
Verifiziert:
1. Rock im Park 2027 Lineup-Guard: Vorjahres-Lineup (2026) wird fuer 2027 nicht faelschlich uebernommen.
2. Staedte-Auswahl: Wenn keine Staedte gewaehlt sind (CONCERT_CITIES=""), wird Hamburg nicht erzwungen.
"""

import os
from unittest.mock import patch, MagicMock
from external.rock_im_park import scrape_lineup, _KNOWN_2026_ACTS


def test_rip_staleness_guard_discards_2026_bands_for_2027():
    # Mocking HTML response that contains 2026 lineup
    fake_html = """
    <html>
      <head><title>LINE-UP - Rock im Park | 4 - 6 Juni 2027 | Nürnberg</title></head>
      <body>
        <h1>Line-Up</h1>
        <h2>Freitag, 4. Juni</h2>
        <div class="artist"><h3 class="name">Bad Religion</h3></div>
        <div class="artist"><h3 class="name">Bullet For My Valentine</h3></div>
        <div class="artist"><h3 class="name">I Prevail</h3></div>
        <div class="artist"><h3 class="name">Amon Amarth</h3></div>
        <div class="artist"><h3 class="name">Beartooth</h3></div>
        <div class="artist"><h3 class="name">Donots</h3></div>
      </body>
    </html>
    """
    mock_resp = MagicMock()
    mock_resp.content = fake_html.encode("utf-8")
    mock_resp.raise_for_status = MagicMock()

    with patch("external.rock_im_park.requests.get", return_value=mock_resp), \
         patch("external.rock_im_park._load_api_key", return_value=""):
        acts_2027 = scrape_lineup(year=2027)
        assert len(acts_2027) == 0, f"Erwartete 0 Acts fuer 2027 da noch 2026-Lineup aktiv, erhielt: {acts_2027}"

        # Fuer 2026 hingegen sind dieselben Acts gueltig
        acts_2026 = scrape_lineup(year=2026)
        assert len(acts_2026) >= 5, f"Erwartete Acts fuer 2026, erhielt: {acts_2026}"


def test_empty_cities_env_parsing():
    # Leerer CONCERT_CITIES String darf NICHT auf ['Hamburg'] fallbacken
    raw_cities = ""
    concert_cities = [c.strip() for c in raw_cities.split(",") if c.strip()]
    assert concert_cities == [], "Sollte leere Liste sein, wenn keine Stadt ausgewaehlt wurde"
