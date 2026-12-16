import json
import pytest
from concertify import app
from services.blacklist_service import load_excluded_artists, remove_excluded_artist


@pytest.fixture
def client():
    app.config["TESTING"] = True
    with app.test_client() as c:
        yield c


def test_remove_artist_adds_to_blacklist(client, tmp_path, monkeypatch):
    # Die Route schreibt nach BASE_DIR; umbiegen, damit echte Daten unberührt bleiben (Modulname via app.import_name).
    monkeypatch.setattr(f"{app.import_name}.BASE_DIR", tmp_path)
    test_bl_file = tmp_path / "excluded_artists.json"
    monkeypatch.setattr("services.blacklist_service._DEFAULT_FILE", test_bl_file)

    resp = client.post("/remove_artist", json={"artist": "Die KI-Putten"})
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["ok"] is True

    excluded = load_excluded_artists(test_bl_file)
    assert "die ki putten" in excluded

    # Test /excluded_artists GET
    resp2 = client.get("/excluded_artists")
    assert resp2.status_code == 200
    assert "die ki putten" in resp2.get_json()["excluded_artists"]

    # Test /unexclude_artist POST
    resp3 = client.post("/unexclude_artist", json={"artist": "Die KI-Putten"})
    assert resp3.status_code == 200
    assert resp3.get_json()["ok"] is True

    excluded_after = load_excluded_artists(test_bl_file)
    assert "die ki putten" not in excluded_after
