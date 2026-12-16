import json
from pathlib import Path
import pytest
from concertify import app, BASE_DIR

@pytest.fixture
def client():
    app.config["TESTING"] = True
    with app.test_client() as c:
        yield c

def test_add_song_to_artist_persists_score_and_cache(client, monkeypatch, tmp_path):
    # Die Route schreibt nach BASE_DIR. Umbiegen auf tmp_path, damit echte Daten und Track-Cache unberührt bleiben.
    # app.import_name ist der Modulname der Hauptdatei und stimmt auch nach einer Umbenennung.
    echte_dateien = [BASE_DIR / "concert_data.json", BASE_DIR / ".track_cache.json"]
    vorher = {p: p.stat().st_mtime_ns if p.exists() else None for p in echte_dateien}
    monkeypatch.setattr(f"{app.import_name}.BASE_DIR", tmp_path)

    resp = client.post(
        "/add_song_to_artist",
        json={
            "artist": "Test Artist",
            "title": "New Track 123",
            "uri": "spotify:track:test12345",
            "type": "setlist",
        },
    )
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["ok"] is True

    cd = json.loads((tmp_path / "concert_data.json").read_text(encoding="utf-8"))
    entry = cd["setlist_data"]["Test Artist"]
    assert "New Track 123" in entry["setlist_titles"]
    assert entry["spotify_uris"]["New Track 123"] == "spotify:track:test12345"
    assert entry["scores"]["New Track 123"] == 1.0
    assert entry["badges"]["New Track 123"] == "manual"

    tc = json.loads((tmp_path / ".track_cache.json").read_text(encoding="utf-8"))
    assert tc.get("test artist::new track 123") == "spotify:track:test12345"

    nachher = {p: p.stat().st_mtime_ns if p.exists() else None for p in echte_dateien}
    assert nachher == vorher, "Test hat Dateien im Projektordner verändert"
