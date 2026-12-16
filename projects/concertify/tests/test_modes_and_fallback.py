import json
from pathlib import Path
import pytest
import concertify as app_module


@pytest.fixture
def client(tmp_path, monkeypatch):
    app_module._api_health.clear()
    monkeypatch.setattr(app_module, "BASE_DIR", tmp_path)
    monkeypatch.setattr(
        app_module,
        "dotenv_values",
        lambda *a, **k: {
            "SETLISTFM_API_KEY": "dummy_setlist",
            "SPOTIFY_CLIENT_ID": "dummy_id",
            "SPOTIFY_CLIENT_SECRET": "dummy_sec",
            "SPOTIFY_REDIRECT_URI": "http://127.0.0.1:8888/callback",
        },
    )
    app_module.app.config["TESTING"] = True
    with app_module.app.test_client() as c:
        yield c, tmp_path
    app_module._api_health.clear()


def test_concert_mode_blends_classics_and_recent_tracks(client, monkeypatch):
    c, tmp_path = client

    # Mock SetlistClient
    class FakeSetlistClient:
        def __init__(self, *args, **kwargs):
            pass

        def get_setlist_ordered(self, *args, **kwargs):
            return {
                "ordered": [(f"Classic Song {i}", i, False, 0.9) for i in range(1, 15)],
                "positions": {f"Classic Song {i}": i for i in range(1, 15)},
                "is_encore": {},
                "tour_active": False,
                "concerts_analyzed": 10,
                "play_counts": {},
                "positions_hist": {},
            }

    # Mock Spotify-Artist-Suche (Zwei-Keys-Kette) + Recent-Tracks
    monkeypatch.setattr(
        app_module,
        "_spotify_get_json",
        lambda env, path, params=None, timeout=8: {"artists": {"items": [{"id": "art_123"}]}},
    )

    class FakeSpotifyClient:
        def __init__(self, *args, **kwargs):
            pass

        def get_recent_tracks(self, artist_id):
            return [
                {"name": "Brand New Single 1", "uri": "spotify:track:new1"},
                {"name": "Brand New Single 2", "uri": "spotify:track:new2"},
            ]

    monkeypatch.setattr("setlist_client.SetlistClient", FakeSetlistClient)
    monkeypatch.setattr("spotify_client.SpotifyClient", FakeSpotifyClient)

    resp = c.post(
        "/more_songs",
        json={"artist": "Testband", "needed": 15, "tour_name": "__concert__", "force": True},
    )
    assert resp.status_code == 200
    data = resp.get_json()
    assert data is not None
    songs = data["songs"]

    # Should contain top live classics + the 2 recent singles
    assert "Classic Song 1" in songs
    assert "Brand New Single 1" in songs
    assert "Brand New Single 2" in songs
    assert data["badges"]["Brand New Single 1"] == "recent"
    assert data["uris"]["Brand New Single 1"] == "spotify:track:new1"


def test_ratelimit_without_cache_triggers_spotify_fallback(client, monkeypatch):
    c, tmp_path = client

    # Mock SetlistClient rate-limited
    class FakeSetlistClientRateLimited:
        def __init__(self, *args, **kwargs):
            pass

        def get_setlist_ordered(self, *args, **kwargs):
            raise RuntimeError("rate_limited:3600")

    monkeypatch.setattr("setlist_client.SetlistClient", FakeSetlistClientRateLimited)

    # Mock _spotify_fallback_songs helper
    monkeypatch.setattr(
        app_module,
        "_spotify_fallback_songs",
        lambda artist, env, already, base_dir: {
            "songs": ["Fallback Hit 1", "Fallback Hit 2"],
            "scores": {"Fallback Hit 1": 1.0, "Fallback Hit 2": 1.0},
            "badges": {"Fallback Hit 1": "spotify", "Fallback Hit 2": "spotify"},
            "uris": {"Fallback Hit 1": "spotify:track:fb1"},
            "sources": ["spotify_fallback"],
        },
    )

    resp = c.post(
        "/more_songs",
        json={"artist": "NewBand", "needed": 5, "mode": "concert", "force": True},
    )
    assert resp.status_code == 200
    data = resp.get_json()
    assert data is not None
    assert "Fallback Hit 1" in data["songs"]
    assert data["warning"] == "setlist_rate_limited"


def test_empty_setlist_triggers_spotify_fallback(client, monkeypatch):
    c, tmp_path = client

    # Mock SetlistClient returning 0 songs
    class FakeSetlistClientEmpty:
        def __init__(self, *args, **kwargs):
            pass

        def get_setlist_ordered(self, *args, **kwargs):
            return {
                "ordered": [],
                "positions": {},
                "is_encore": {},
                "tour_active": False,
                "concerts_analyzed": 0,
            }

    monkeypatch.setattr("setlist_client.SetlistClient", FakeSetlistClientEmpty)

    monkeypatch.setattr(
        app_module,
        "_spotify_fallback_songs",
        lambda artist, env, already, base_dir: {
            "songs": ["Indie Track 1"],
            "scores": {"Indie Track 1": 1.0},
            "badges": {"Indie Track 1": "spotify"},
            "uris": {"Indie Track 1": "spotify:track:indie1"},
            "sources": ["spotify_fallback"],
        },
    )

    resp = c.post(
        "/more_songs",
        json={"artist": "ObscureBand", "needed": 5, "mode": "concert", "force": True},
    )
    assert resp.status_code == 200
    data = resp.get_json()
    assert data is not None
    assert "Indie Track 1" in data["songs"]


def test_check_spotify_reads_cached_uris_and_persists_new_uris(client, monkeypatch):
    c, tmp_path = client

    # Pre-populate concert_data.json with 1 cached song
    cd = {
        "setlist_data": {
            "Testband": {
                "setlist_titles": ["Known Track", "Uncached Track"],
                "spotify_uris": {"Known Track": "spotify:track:known123"},
            }
        }
    }
    (tmp_path / "concert_data.json").write_text(json.dumps(cd), encoding="utf-8")

    # ClientCredentials-Token mocken (Suchkette fragt _get_cc_token je Client)
    monkeypatch.setattr(app_module, "_get_cc_token", lambda env, which=1: "valid_token")
    # Keine echten Wartezeiten im Test
    monkeypatch.setattr("time.sleep", lambda s: None)

    # Mock _req_cs.get for Spotify search to only be called for "Uncached Track"
    calls = []

    class FakeResp:
        status_code = 200

        def json(self):
            return {
                "tracks": {
                    "items": [
                        {
                            "name": "Uncached Track",
                            "uri": "spotify:track:uncached456",
                            "artists": [{"name": "Testband"}],
                        }
                    ]
                }
            }

    def fake_get(url, params=None, headers=None, timeout=5):
        calls.append(params.get("q"))
        return FakeResp()

    monkeypatch.setattr("requests.get", fake_get)

    resp = c.post(
        "/check_spotify",
        json={"artist": "Testband", "songs": ["Known Track", "Uncached Track"]},
    )
    assert resp.status_code == 200
    data = resp.get_json()
    results = data["results"]

    assert results["Known Track"] == "spotify:track:known123"
    assert results["Uncached Track"] == "spotify:track:uncached456"

    # Known Track was in cache -> requests.get was NOT called for Known Track
    assert not any("Known Track" in q for q in calls)
    assert any("Uncached Track" in q for q in calls)

    # Verify newly found URI was persisted to concert_data.json
    saved_cd = json.loads((tmp_path / "concert_data.json").read_text(encoding="utf-8"))
    saved_uris = saved_cd["setlist_data"]["Testband"]["spotify_uris"]
    assert saved_uris["Uncached Track"] == "spotify:track:uncached456"


def test_more_songs_spotify_top10_bypasses_cached_setlist(client, monkeypatch):
    c, tmp_path = client

    # Seed concert_data with cached setlist
    cd_data = {
        "hamburg_artists": {"CachedBand": {"dates": ["2026-11-20"]}},
        "setlist_data": {
            "CachedBand": {
                "setlist_titles": ["Cached Song A", "Cached Song B", "Cached Song C"],
                "scores": {"Cached Song A": 0.9, "Cached Song B": 0.8, "Cached Song C": 0.7},
                "badges": {},
                "spotify_uris": {},
            }
        },
    }
    (tmp_path / "concert_data.json").write_text(json.dumps(cd_data), encoding="utf-8")

    # Mock _spotify_fallback_songs helper
    monkeypatch.setattr(
        app_module,
        "_spotify_fallback_songs",
        lambda artist, env, already, base_dir: {
            "songs": ["Spotify Top Hit 1", "Spotify Top Hit 2"],
            "scores": {"Spotify Top Hit 1": 1.0, "Spotify Top Hit 2": 1.0},
            "badges": {"Spotify Top Hit 1": "spotify", "Spotify Top Hit 2": "spotify"},
            "uris": {"Spotify Top Hit 1": "spotify:track:top1", "Spotify Top Hit 2": "spotify:track:top2"},
            "sources": ["spotify_top10"],
            "fallback_used": True,
        },
    )

    # Calling with fallback="spotify_top10" must bypass the cached setlist titles
    resp = c.post(
        "/more_songs",
        json={"artist": "CachedBand", "needed": 10, "fallback": "spotify_top10"},
    )
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["songs"] == ["Spotify Top Hit 1", "Spotify Top Hit 2"]
    assert data["sources"] == ["spotify_top10"]

