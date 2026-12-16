import json
import pytest
from concertify import app


@pytest.fixture
def client():
    app.config["TESTING"] = True
    with app.test_client() as c:
        yield c


def test_snapshots_create_fallback_with_titles(client, tmp_path, monkeypatch):
    # Die Route schreibt nach BASE_DIR; umbiegen, damit echte Daten unberührt bleiben (Modulname via app.import_name).
    monkeypatch.setattr(f"{app.import_name}.BASE_DIR", tmp_path)
    monkeypatch.setattr(f"{app.import_name}._snapshot_service_cache", None)  # sonst nutzt der Test eine früher geöffnete DB
    # Ensure artist is not in concert_data.json
    resp = client.post("/snapshots/create", json={
        "artist": "NonExistentArtistInConcertData",
        "name": "Auto-Sicherung (07.11.2026 22:00)",
        "titles": ["Song 1", "Song 2", "Song 3"]
    })
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["ok"] is True
    assert "id" in data


def test_snapshots_create_with_festival_and_stage_metadata(client, tmp_path, monkeypatch):
    monkeypatch.setattr(f"{app.import_name}.BASE_DIR", tmp_path)
    monkeypatch.setattr(f"{app.import_name}._snapshot_service_cache", None)  # sonst schreibt der Test in die echte concertify.db
    resp = client.post("/snapshots/create", json={
        "artist": "Bad Religion",
        "name": "Bad Religion — Rock im Park, Nürnberg · 05.06.2026 · Utopia Stage",
        "titles": ["American Jesus", "Generator", "Punk Rock Song"],
        "festival": "Rock im Park",
        "city": "Nürnberg",
        "venue": "Zeppelinfeld",
        "date": "2026-06-05",
        "stage": "Utopia Stage",
        "day": "Freitag",
    })
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["ok"] is True
    sid = data["id"]

    # List snapshots (all=1) and check metadata
    list_resp = client.get("/snapshots/list?all=1")
    assert list_resp.status_code == 200
    list_data = list_resp.get_json()
    assert list_data["ok"] is True
    found = next((s for s in list_data["snapshots"] if s["id"] == sid), None)
    assert found is not None
    assert found["artist"] == "Bad Religion"
    assert found["festival"] == "Rock im Park"
    assert found["stage"] == "Utopia Stage"
    assert found["date"] == "2026-06-05"
    assert found["songs_count"] == 3


def test_snapshots_export_playlist_missing_id(client):
    resp = client.post("/snapshots/export_playlist", json={})
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["ok"] is False
    assert data["error"] == "missing id"
