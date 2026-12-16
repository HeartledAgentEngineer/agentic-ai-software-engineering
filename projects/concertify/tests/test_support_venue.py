import pytest

import concertify as app_module


ARENA_HTML = """
<html><body>
<h1>Papa Roach</h1>
<p>Rise of the Roach Tour am 20.11.2026 in der Barclays Arena Hamburg.</p>
<p><strong>Line-up: Starke Support-Acts live in der Barclays Arena</strong></p>
<ul>
  <li>LANDMVRKS: Die franzoesische Metalcore-Band.</li>
  <li>SLEEP THEORY: Die US-Band.</li>
</ul>
</body></html>
"""


@pytest.mark.parametrize("date, expected", [
    ("2026-11-20", ["LANDMVRKS", "SLEEP THEORY"]),
    ("2026-11-21", []),
])
def test_barclays_arena_supports_require_matching_event_date(monkeypatch, date, expected):
    class Response:
        status_code = 200
        text = ARENA_HTML

        def raise_for_status(self):
            pass

    urls = []

    def fake_get(url, **kwargs):
        urls.append(url)
        return Response()

    monkeypatch.setattr(app_module, "dotenv_values", lambda _: {})
    monkeypatch.setattr("requests.get", fake_get)
    response = app_module.app.test_client().post("/search_support_acts", json={
        "artist": "Papa Roach", "date": date, "venue": "Barclays Arena",
    })

    assert response.status_code == 200
    assert response.get_json()["acts"] == expected
    assert urls == ["https://www.barclays-arena.de/events/papa-roach"]
