"""Vertrag und Verhalten der Snapshot-Routen."""

import concertify as app_module
import pytest


@pytest.fixture
def client():
    app_module.app.config["TESTING"] = True
    with app_module.app.test_client() as test_client:
        yield test_client


SNAPSHOT_ROUTES = {
    ("/snapshots/create", "POST"),
    ("/snapshots/list", "GET"),
    ("/snapshots/is_saved", "GET"),
    ("/snapshots/restore", "POST"),
    ("/snapshots/rename", "POST"),
    ("/snapshots/delete", "POST"),
    ("/snapshots/export_playlist", "POST"),
}


def test_snapshot_routes_are_registered_on_blueprint():
    routes = {
        (rule.rule, method)
        for rule in app_module.app.url_map.iter_rules()
        if rule.rule.startswith("/snapshots/")
        for method in rule.methods - {"HEAD", "OPTIONS"}
    }

    assert routes == SNAPSHOT_ROUTES
    endpoints = {
        rule.endpoint
        for rule in app_module.app.url_map.iter_rules()
        if rule.rule.startswith("/snapshots/")
    }
    assert len(endpoints) == 7
    assert all(endpoint.startswith("snapshots.") for endpoint in endpoints)


def test_snapshot_routes_create_check_rename_restore_and_delete(client, tmp_path, monkeypatch):
    monkeypatch.setattr(app_module, "BASE_DIR", tmp_path)
    monkeypatch.setattr(app_module, "_snapshot_service_cache", None)

    created = client.post("/snapshots/create", json={
        "artist": "Route Test Band",
        "name": "Original",
        "titles": ["First Song", "Second Song"],
        "venue": "Test Venue",
    }).get_json()
    assert created["ok"] is True
    assert isinstance(created["id"], int)
    snapshot_id = created["id"]

    listed = client.get("/snapshots/list?artist=Route%20Test%20Band").get_json()
    assert listed["ok"] is True
    assert len(listed["snapshots"]) == 1
    assert listed["snapshots"][0]["name"] == "Original"
    assert listed["snapshots"][0]["venue"] == "Test Venue"

    assert client.post("/snapshots/restore", json={"id": snapshot_id}).get_json() == {
        "ok": True,
        "artist": "Route Test Band",
    }
    assert client.get("/snapshots/is_saved?artist=Route%20Test%20Band").get_json() == {
        "ok": True,
        "saved": True,
    }
    assert (tmp_path / "concert_data.json").exists()

    assert client.post("/snapshots/rename", json={
        "id": snapshot_id,
        "name": "Renamed",
    }).get_json() == {"ok": True}
    assert client.get("/snapshots/list?artist=Route%20Test%20Band").get_json()["snapshots"][0]["name"] == "Renamed"
    assert client.post("/snapshots/delete", json={"id": snapshot_id}).get_json() == {"ok": True}
    assert client.get("/snapshots/list?artist=Route%20Test%20Band").get_json() == {
        "ok": True,
        "snapshots": [],
    }


def test_snapshot_export_errors_keep_existing_responses(client, tmp_path, monkeypatch):
    monkeypatch.setattr(app_module, "BASE_DIR", tmp_path)
    monkeypatch.setattr(app_module, "_snapshot_service_cache", None)

    assert client.post("/snapshots/export_playlist", json={"id": 999}).get_json() == {
        "ok": False,
        "error": "unknown snapshot",
    }
    created = client.post("/snapshots/create", json={
        "artist": "Empty Band",
        "name": "Empty",
        "titles": [],
    }).get_json()
    assert client.post("/snapshots/export_playlist", json={"id": created["id"]}).get_json() == {
        "ok": False,
        "error": "Keine Songs im Schnappschuss",
    }


def test_snapshot_export_creates_playlist_with_saved_track_uris(client, tmp_path, monkeypatch):
    monkeypatch.setattr(app_module, "BASE_DIR", tmp_path)
    monkeypatch.setattr(app_module, "_snapshot_service_cache", None)
    monkeypatch.setattr(app_module, "dotenv_values", lambda _path: {
        "SPOTIFY_CLIENT_ID": "client-id",
        "SPOTIFY_CLIENT_SECRET": "client-secret",
    })

    created = client.post("/snapshots/create", json={
        "artist": "Export Band",
        "name": "Festival Set",
        "titles": ["Saved Track"],
    }).get_json()
    monkeypatch.setattr(
        app_module,
        "_spotify_get_json",
        lambda _env, _endpoint, _params: {
            "tracks": {"items": [{"uri": "spotify:track:saved"}]}
        },
    )
    monkeypatch.setattr(app_module, "_resolve_uris_via_discography", lambda *_args: {})

    class FakeSpotifyClient:
        updates = []
        requested_names = []

        def __init__(self, **kwargs):
            self.kwargs = kwargs

        def get_or_create_playlist(self, name):
            self.requested_names.append(name)
            return "playlist-123", True

        def update_playlist(self, playlist_id, track_uris, description=""):
            self.updates.append((playlist_id, track_uris, description))

    import spotify_client
    monkeypatch.setattr(spotify_client, "SpotifyClient", FakeSpotifyClient)

    result = client.post("/snapshots/export_playlist", json={"id": created["id"]}).get_json()
    assert result == {
        "ok": True,
        "playlist_id": "playlist-123",
        "name": "Festival Set",
        "tracks_count": 1,
        "url": "https://open.spotify.com/playlist/playlist-123",
    }
    assert FakeSpotifyClient.requested_names[-1] == "Festival Set"
    assert FakeSpotifyClient.updates[-1][0:2] == ("playlist-123", ["spotify:track:saved"])
