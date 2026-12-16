"""Regression checks for tour cover search fallbacks."""

import concertify as app_module
import pytest
import json


class _Response:
    def __init__(self, status_code, payload):
        self.status_code = status_code
        self._payload = payload

    def json(self):
        return self._payload


@pytest.mark.parametrize("artist", ["Linkin Park", None])
def test_cover_search_uses_artist_image_when_image_services_have_no_credits(monkeypatch, artist):
    monkeypatch.setattr(app_module, "dotenv_values", lambda _: {
        "TICKETMASTER_API_KEY": "tm", "SERPER_API_KEY": "serper", "TAVILY_API_KEY": "tavily",
    })
    calls = []

    def fake_get(url, params, timeout):
        calls.append((url, params["keyword"]))
        if url.endswith("events.json"):
            return _Response(200, {"_embedded": {"events": []}})
        return _Response(200, {"_embedded": {"attractions": [{
            "name": "Linkin Park",
            "images": [{"url": "https://example.com/linkin-park.jpg", "width": 1024, "height": 576}],
        }]}})

    def fake_post(url, **kwargs):
        if "serper" in url:
            return _Response(400, {"message": "Not enough credits"})
        return _Response(432, {"detail": {"error": "usage limit"}})

    monkeypatch.setattr("requests.get", fake_get)
    monkeypatch.setattr("requests.post", fake_post)
    payload = {"query": "Linkin Park 2026 tour poster"}
    if artist:
        payload["artist"] = artist
    response = app_module.app.test_client().post("/search_cover_images", json=payload)
    result = response.get_json()

    assert response.status_code == 200
    assert result["images"] == ["https://example.com/linkin-park.jpg"]
    assert ("events.json", "Linkin Park") in [(u.rsplit("/", 1)[-1], q) for u, q in calls]
    assert any(u.endswith("attractions.json") for u, _ in calls)
    assert "Serper" in result["warning"]
    assert "Tavily" in result["warning"]


def test_playlist_cover_search_includes_saved_concert_tour(monkeypatch, tmp_path):
    class SpotifyStub:
        def current_user(self):
            return {"id": "me"}

        def current_user_playlists(self, limit, offset):
            return {"items": [{
                "id": "playlist-1", "name": "Accept — 50 Half a Century of Metal",
                "owner": {"id": "me"}, "items": {"total": 30}, "images": [],
            }], "next": None}

        def current_user_followed_artists(self, limit, after):
            return {"artists": {"items": [], "cursors": {"after": None}}}

    (tmp_path / "concert_data.json").write_text(json.dumps({"concert_history": [{
        "playlist_id": "playlist-1", "artists": {
            "Accept": {"source": "concert", "tour_name": "50 Half a Century of Metal"},
        },
    }]}), encoding="utf-8")
    monkeypatch.setattr(app_module, "BASE_DIR", tmp_path)
    monkeypatch.setattr(app_module, "dotenv_values", lambda _: {})
    monkeypatch.setattr(app_module, "_make_spotify_client", lambda _: SpotifyStub())

    response = app_module.app.test_client().get("/get_playlists")
    playlist = response.get_json()["playlists"][0]

    assert playlist["cover_artist"] == "Accept"
    assert playlist["cover_tour"] == "50 Half a Century of Metal"


def test_cover_search_deduplicates_ticketmaster_skips_placeholders_and_uses_deezer(monkeypatch):
    monkeypatch.setattr(app_module, "dotenv_values", lambda _: {
        "TICKETMASTER_API_KEY": "tm",
    })

    def fake_get(url, params, timeout):
        if url.endswith("events.json"):
            return _Response(200, {"_embedded": {"events": [{
                "images": [
                    {"url": "https://s1.ticketm.net/dam/c/e7c/86478562-7218-4e8f-b9d4-8080fe168e7c_105581_16_9.jpg", "width": 1024, "fallback": True},
                    {"url": "https://s1.ticketm.net/dam/a/192/81dffd67-bb8c-45fa-9d30-094aafe98192_SOURCE", "width": 1024},
                    {"url": "https://s1.ticketm.net/dam/a/192/81dffd67-bb8c-45fa-9d30-094aafe98192_RETINA_LANDSCAPE_16_9.jpg", "width": 1136},
                    {"url": "https://s1.ticketm.net/dam/a/192/81dffd67-bb8c-45fa-9d30-094aafe98192_TABLET_LANDSCAPE_3_2.jpg", "width": 1024},
                ]
            }]}})
        if url.endswith("attractions.json"):
            return _Response(200, {"_embedded": {"attractions": []}})
        if "api.deezer.com/search/artist" in url:
            return _Response(200, {"data": [{"name": "Papa Roach", "picture_xl": "https://cdn-images.dzcdn.net/artist-pr.jpg"}]})
        if "api.deezer.com/search/album" in url:
            return _Response(200, {"data": [{"artist": {"name": "Papa Roach"}, "cover_xl": "https://cdn-images.dzcdn.net/album-pr.jpg"}]})
        return _Response(200, {})

    monkeypatch.setattr("requests.get", fake_get)
    response = app_module.app.test_client().post("/search_cover_images", json={
        "query": "Papa Roach — Rise of the Roach Tour · 20.11.2026 tour poster",
    })
    result = response.get_json()

    assert response.status_code == 200
    assert result["images"] == [
        "https://s1.ticketm.net/dam/a/192/81dffd67-bb8c-45fa-9d30-094aafe98192_RETINA_LANDSCAPE_16_9.jpg",
        "https://cdn-images.dzcdn.net/artist-pr.jpg",
        "https://cdn-images.dzcdn.net/album-pr.jpg",
    ]


def test_make_spotify_oauth_uses_core_scope():
    oauth = app_module._make_spotify_oauth({
        "SPOTIFY_CLIENT_ID": "cid",
        "SPOTIFY_CLIENT_SECRET": "sec",
        "SPOTIFY_REDIRECT_URI": "http://127.0.0.1:8888/callback",
    })
    assert oauth.scope == app_module._SPOTIFY_CORE_SCOPE
    assert "ugc-image-upload" in oauth.scope
    assert "playlist-read-private" in oauth.scope


def test_abend_playlist_name_includes_tour_and_cover_auto_search():
    from pathlib import Path
    html = (Path(app_module.BASE_DIR) / "templates" / "index.html").read_text(encoding="utf-8")

    # _abendUpdateDescription nutzt _abendSelectedTour und baut Tour + Datum in den Namen
    assert "nameBase = `${_abendArtist} — ${tourClean} · ${dateFmt}`;" in html
    assert "searchCoverImages('abend');" in html
    # Keine Namenskollision mehr bei generateCover (Mix-Tab nutzt generateMixCover)
    assert html.count("function generateCover(") == 1
    assert "function generateMixCover()" in html


def test_cover_search_finds_barclays_arena_hamburg_poster_and_skips_meta_image(monkeypatch):
    class _HtmlResp:
        def __init__(self, html):
            self.status_code = 200
            self.text = html

        def json(self):
            return {}

    monkeypatch.setattr(app_module, "dotenv_values", lambda _: {})

    def fake_get(url, params, timeout):
        if "barclays-arena.de/events/papa-roach" in url:
            return _HtmlResp(
                '<html><head><meta property="og:image" content="https://www.barclays-arena.de/assets/img/papa-roach-rise-of-the-roach-tour-2026.jpg"></head>'
                '<body><h1>Papa Roach</h1></body></html>'
            )
        if "barclays-arena.de/events/generic-band" in url:
            return _HtmlResp(
                '<html><head><meta property="og:image" content="https://www.barclays-arena.de/assets/img/Barclays-Arena-meta_image_1920x1080.jpg"></head>'
                '<body><h1>Generic Band</h1></body></html>'
            )
        return _Response(200, {})

    monkeypatch.setattr("requests.get", fake_get)
    r1 = app_module.app.test_client().post("/search_cover_images", json={"query": "Papa Roach tour poster", "artist": "Papa Roach"}).get_json()
    assert r1["images"] == ["https://www.barclays-arena.de/assets/img/papa-roach-rise-of-the-roach-tour-2026.jpg"]

    r2 = app_module.app.test_client().post("/search_cover_images", json={"query": "Generic Band tour poster", "artist": "Generic Band"}).get_json()
    assert r2["images"] == []


def test_upload_cover_image_accepts_multipart_and_base64_and_resizes_to_640_square(monkeypatch):
    import base64
    import io

    try:
        from PIL import Image
        has_pil = True
    except ImportError:
        has_pil = False

    if has_pil:
        buf = io.BytesIO()
        Image.new("RGB", (800, 400), (180, 20, 30)).save(buf, format="PNG")
        png_bytes = buf.getvalue()
    else:
        png_bytes = b"\x89PNG\r\n\x1a\nfake-image-bytes"

    uploaded = []

    monkeypatch.setattr(app_module, "dotenv_values", lambda _: {
        "SPOTIFY_CLIENT_ID": "cid", "SPOTIFY_CLIENT_SECRET": "sec",
    })

    if has_pil:
        class FakeSpotify:
            def __init__(self, *args, **kwargs):
                pass

            def playlist_upload_cover_image(self, playlist_id, jpeg_b64):
                raw = base64.b64decode(jpeg_b64)
                img = Image.open(io.BytesIO(raw))
                uploaded.append((playlist_id, img.size, img.format, len(raw)))

        monkeypatch.setattr("spotipy.Spotify", FakeSpotify)
    else:
        def fake_encode_upload(env, playlist_id, image_bytes):
            uploaded.append((playlist_id, image_bytes))
            return "data:image/jpeg;base64,ZmFrZQ=="

        monkeypatch.setattr(app_module, "_encode_and_upload_cover", fake_encode_upload)

    # 1. Multipart-Upload (wie Strg+V / Datei-Upload aus dem Browser)
    r1 = app_module.app.test_client().post(
        "/upload_cover_image",
        data={"playlist_id": "pl-123", "file": (io.BytesIO(png_bytes), "paste.png")},
        content_type="multipart/form-data",
    )
    d1 = r1.get_json()
    assert r1.status_code == 200
    assert d1["ok"] is True
    assert d1["preview"].startswith("data:image/jpeg;base64,")

    # 2. JSON Data-URL Upload
    b64_uri = "data:image/png;base64," + base64.b64encode(png_bytes).decode()
    r2 = app_module.app.test_client().post(
        "/upload_cover_image",
        json={"playlist_id": "pl-456", "image_data": b64_uri},
    )
    d2 = r2.get_json()
    assert r2.status_code == 200
    assert d2["ok"] is True

    assert len(uploaded) == 2
    assert uploaded[0][0] == "pl-123"
    assert uploaded[1][0] == "pl-456"
    if has_pil:
        assert uploaded[0][1] == (640, 640)
        assert uploaded[0][2] == "JPEG"
        assert uploaded[0][3] <= 250_000
    else:
        assert uploaded[0][1] == png_bytes
        assert uploaded[1][1] == png_bytes


def test_cover_paste_zone_and_global_paste_listener_present():
    from pathlib import Path
    html = (Path(app_module.BASE_DIR) / "templates" / "index.html").read_text(encoding="utf-8")
    assert 'id="cover-paste-abend"' in html
    assert "document.addEventListener('paste'" in html
    assert "fetch('/upload_cover_image'" in html
    assert "openExternalCoverSearch(" in html
