"""
tests/test_spotify_fallback.py
==============================
Regression: Der Spotify-URL-Abgleich muss bei einer Sperre von Client1 auf den
zweiten Key (Client2) umschalten und — wenn beide Suchkunden gesperrt sind —
fehlende Titel ueber die Alben-Diskografie des Kuenstlers aufloesen
(kein /search noetig).

Deckt ab:
- Suchkette Client1 → Client2: 429 auf Client1 → Ergebnis via Client2,
  beide Health-States getrennt gepflegt.
- Diskografie-Matching-Varianten (Gross/Klein, "(Live)", " - Remastered").
- /check_spotify nutzt den Alben-Pfad, wenn beide Suchclients gesperrt sind.
"""

import json
import time

import pytest

import concertify as app_module


@pytest.fixture(autouse=True)
def _clean_health():
    app_module._api_health.clear()
    yield
    app_module._api_health.clear()


class _Resp:
    def __init__(self, status, payload=None, headers=None):
        self.status_code = status
        self._payload = payload or {}
        self.headers = headers or {}

    def json(self):
        return self._payload


def test_search_chain_falls_back_to_client2():
    """Client1 liefert 429 → Client2 wird gefragt und findet den Song."""
    seen_tokens = []

    def fake_token_for(which):
        seen_tokens.append(which)
        return f"tok{which}"

    def fake_get(url, params=None, headers=None, timeout=5):
        q = (params or {}).get("q", "")
        if (headers or {}).get("Authorization") == "Bearer tok1":
            return _Resp(429, headers={"Retry-After": "30"})
        if "track:" in q and "Uncached Track" in q:
            return _Resp(200, {"tracks": {"items": [
                {"name": "Uncached Track", "uri": "spotify:track:c2hit",
                 "artists": [{"name": "Testband"}]}]}})
        return _Resp(200, {"tracks": {"items": []}})

    found, retry, banned = app_module._search_songs_two_clients(
        {"SPOTIFY_CLIENT_ID": "a", "SPOTIFY_CLIENT_SECRET": "b",
         "SPOTIFY_CLIENT2_ID": "c", "SPOTIFY_CLIENT2_SECRET": "d"},
        "Testband",
        ["Uncached Track"],
        http_get=fake_get,
        token_for=fake_token_for,
        sleep=lambda s: None,
    )

    assert found.get("Uncached Track") == "spotify:track:c2hit"
    assert banned is True
    assert retry == 30
    assert 2 in seen_tokens  # Client2 wurde wirklich gefragt
    # Health getrennt je Client: Client1 gesperrt, Client2 gesund
    assert app_module._api_health["spotify_cc_search"]["ok"] is False
    assert app_module._api_health["spotify_cc2_search"]["ok"] is True


def test_search_chain_respects_client1_ban_window():
    """Ist Client1 als gesperrt vermerkt, geht die Suche DIREKT an Client2."""
    asked = {"tokens": []}

    def fake_token_for(which):
        asked["tokens"].append(which)
        return f"tok{which}"

    def fake_get(url, params=None, headers=None, timeout=5):
        assert (headers or {}).get("Authorization") == "Bearer tok2", "Client1 trotz Sperre gefragt"
        return _Resp(200, {"tracks": {"items": [
            {"name": "Song A", "uri": "spotify:track:a",
             "artists": [{"name": "Testband"}]}]}})

    app_module._api_health["spotify_cc_search"] = {
        "ok": False, "checked": int(time.time()), "retry_after": 3600, "error": "rate_limited",
    }

    found, _retry, _banned = app_module._search_songs_two_clients(
        {"SPOTIFY_CLIENT_ID": "a", "SPOTIFY_CLIENT_SECRET": "b",
         "SPOTIFY_CLIENT2_ID": "c", "SPOTIFY_CLIENT2_SECRET": "d"},
        "Testband",
        ["Song A"],
        http_get=fake_get,
        token_for=fake_token_for,
        sleep=lambda s: None,
    )
    assert found.get("Song A") == "spotify:track:a"
    assert asked["tokens"] == [2]  # nur Client2 gefragt


def test_match_songs_to_discography_variants():
    tracks = [
        {"name": "Wannsee", "uri": "spotify:track:w1"},
        {"name": "Hier kommt Alex", "uri": "spotify:track:a1"},
        {"name": "Song - Remastered 2011", "uri": "spotify:track:s1"},
        {"name": "Schöne Neue Welt (Live)", "uri": "spotify:track:s2"},
    ]
    songs = ["Wannsee", "Hier Kommt Alex", "Song", "Schöne Neue Welt", "Voellig Unbekannt"]
    matched = app_module._match_songs_to_discography(songs, tracks)

    assert matched["Wannsee"] == "spotify:track:w1"
    assert matched["Hier Kommt Alex"] == "spotify:track:a1"      # Gross-/Kleinschreibung
    assert matched["Song"] == "spotify:track:s1"                 # " - Remastered"-Variante
    assert matched["Schöne Neue Welt"] == "spotify:track:s2"     # "(Live)"-Variante
    assert "Voellig Unbekannt" not in matched


def test_artist_id_lookup_uses_follow_cache(tmp_path, monkeypatch):
    """Artist-ID kommt aus dem Wochen-Cache (kein /search, kein Netz)."""
    monkeypatch.setattr(app_module, "BASE_DIR", tmp_path)
    (tmp_path / ".artist_id_cache.json").write_text(
        json.dumps({
            "fetched_at": time.time(),
            "artists": {"testband": {"id": "AID123", "name": "Testband"}},
        }),
        encoding="utf-8",
    )
    assert app_module._artist_id_for({}, "Testband") == "AID123"
    assert app_module._artist_id_for({}, "Test Band!") == "AID123"  # normalisiert
    assert app_module._artist_id_for({}, "Andere Band") is None


def test_check_spotify_uses_discography_when_search_banned(tmp_path, monkeypatch):
    """Beide Suchclients gesperrt → Alben-Pfad liefert die URI, kein rate_limited."""
    cd = {"setlist_data": {"Testband": {"setlist_titles": ["Wannsee"], "spotify_uris": {}}}}
    (tmp_path / "concert_data.json").write_text(json.dumps(cd), encoding="utf-8")
    monkeypatch.setattr(app_module, "BASE_DIR", tmp_path)
    monkeypatch.setattr(
        app_module, "dotenv_values",
        lambda *a, **k: {"SPOTIFY_CLIENT_ID": "a", "SPOTIFY_CLIENT_SECRET": "b"},
    )
    app_module._api_health.update({
        "spotify_cc_search":  {"ok": False, "checked": int(time.time()), "retry_after": 3600},
        "spotify_cc2_search": {"ok": False, "checked": int(time.time()), "retry_after": 3600},
    })

    called = {}

    def fake_disc(env, artist_name, songs):
        called["artist"] = artist_name
        called["songs"] = list(songs)
        return {"Wannsee": "spotify:track:w1"}

    monkeypatch.setattr(app_module, "_resolve_uris_via_discography", fake_disc)
    # Suchkette darf NICHT laufen (beide gesperrt)
    monkeypatch.setattr(
        app_module, "_search_songs_two_clients",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("Suchkette trotz Sperre gerufen")),
    )

    c = app_module.app.test_client()
    resp = c.post("/check_spotify", json={"artist": "Testband", "songs": ["Wannsee"]})
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["results"]["Wannsee"] == "spotify:track:w1"
    assert not data.get("rate_limited")
    assert called["artist"] == "Testband"
    assert called["songs"] == ["Wannsee"]

    # URI wurde persistiert
    saved = json.loads((tmp_path / "concert_data.json").read_text(encoding="utf-8"))
    assert saved["setlist_data"]["Testband"]["spotify_uris"]["Wannsee"] == "spotify:track:w1"


def test_discography_fetch_is_cached(tmp_path, monkeypatch):
    """Zweiter Aufruf nutzt den Diskografie-Cache statt erneut zu laden."""
    monkeypatch.setattr(app_module, "BASE_DIR", tmp_path)
    calls = {"n": 0}

    def fake_get_json(env, path, params=None, timeout=8):
        calls["n"] += 1
        if path.startswith("artists/"):
            return {"items": [{"id": "AL1", "album_type": "album", "release_date": "2020-01-01"}],
                    "next": None}
        if path.startswith("albums/"):
            return {"items": [{"id": "T1", "name": "Wannsee", "uri": "spotify:track:w1"}]}
        return None

    monkeypatch.setattr(app_module, "_spotify_get_json", fake_get_json)
    monkeypatch.setattr(app_module, "_time", type("T", (), {"sleep": staticmethod(lambda s: None), "time": time.time}))

    tracks1, complete1 = app_module._fetch_discography_tracks({"X": "1"}, "AID1")
    assert complete1 is True and tracks1[0]["uri"] == "spotify:track:w1"
    first_calls = calls["n"]

    tracks2, complete2 = app_module._fetch_discography_tracks({"X": "1"}, "AID1")
    assert complete2 is True and tracks2 == tracks1
    assert calls["n"] == first_calls, "Cache wurde nicht genutzt"


def test_burst_429_retry_in_setlist_client(monkeypatch):
    """Transiente 429er (ohne Retry-After) werden begrenzt wiederholt."""
    import setlist_client as slc

    monkeypatch.setattr(slc, "_sleep", lambda s: None)
    monkeypatch.setattr(slc, "_LAST_REQUEST_TIME", 0.0)

    class _Session:
        def __init__(self, responses):
            self.responses = list(responses)
            self.calls = 0

        def get(self, url, **kwargs):
            self.calls += 1
            return self.responses.pop(0)

    class _Quota:
        def can_make_request(self):
            return True

        def record_request(self):
            pass

    session = _Session([_Resp(429), _Resp(200)])
    c = slc.SetlistClient.__new__(slc.SetlistClient)
    c.session = session
    c._quota = _Quota()

    resp = c._get("https://api.setlist.fm/rest/1.0/x")
    assert resp.status_code == 200
    assert session.calls == 2


def test_large_retry_after_is_not_short_retried(monkeypatch):
    """Explizit grosse Sperren (Retry-After 3600) gehen direkt an die Aufrufer."""
    import setlist_client as slc

    monkeypatch.setattr(slc, "_sleep", lambda s: None)
    monkeypatch.setattr(slc, "_LAST_REQUEST_TIME", 0.0)

    class _Session:
        def __init__(self, responses):
            self.responses = list(responses)
            self.calls = 0

        def get(self, url, **kwargs):
            self.calls += 1
            return self.responses.pop(0)

    class _Quota:
        def can_make_request(self):
            return True

        def record_request(self):
            pass

    session = _Session([_Resp(429, headers={"Retry-After": "3600"})])
    c = slc.SetlistClient.__new__(slc.SetlistClient)
    c.session = session
    c._quota = _Quota()

    resp = c._get("https://api.setlist.fm/rest/1.0/x")
    assert resp.status_code == 429
    assert session.calls == 1


def test_search_matches_titles_with_feat_suffix():
    """Spotify-Titel mit Klammer-Zusatz müssen zum Setlist-Titel passen.

    Belegt 08.12.2026: 'White Christ' (Insomnium) existiert nur als
    'White Christ (feat. Sakis Tolis)' — der Abgleich fand ihn nicht.
    """
    def fake_token_for(which):
        return f"tok{which}"

    def fake_get(url, params=None, headers=None, timeout=5):
        q = (params or {}).get("q", "")
        if "White Christ" in q:
            return _Resp(200, {"tracks": {"items": [
                {"name": "White Christ (feat. Sakis Tolis)", "uri": "spotify:track:wc",
                 "artists": [{"name": "Insomnium"}, {"name": "Sakis Tolis"}]}]}})
        return _Resp(200, {"tracks": {"items": []}})

    found, _retry, _banned = app_module._search_songs_two_clients(
        {"SPOTIFY_CLIENT_ID": "a", "SPOTIFY_CLIENT_SECRET": "b",
         "SPOTIFY_CLIENT2_ID": "c", "SPOTIFY_CLIENT2_SECRET": "d"},
        "Insomnium",
        ["White Christ"],
        http_get=fake_get,
        token_for=fake_token_for,
        sleep=lambda s: None,
    )
    assert found.get("White Christ") == "spotify:track:wc"


def test_search_keeps_artist_check_with_suffix_titles():
    """Klammer-Toleranz darf nicht den Künstler-Check aushebeln."""
    def fake_get(url, params=None, headers=None, timeout=5):
        return _Resp(200, {"tracks": {"items": [
            {"name": "White Christ (feat. Sakis Tolis)", "uri": "spotify:track:wrong",
             "artists": [{"name": "Voellig Andere Band"}]}]}})

    found, _retry, _banned = app_module._search_songs_two_clients(
        {"SPOTIFY_CLIENT_ID": "a", "SPOTIFY_CLIENT_SECRET": "b"},
        "Insomnium",
        ["White Christ"],
        http_get=fake_get,
        token_for=lambda w: f"tok{w}",
        sleep=lambda s: None,
    )
    assert found == {}


def test_fallback_caps_at_20_songs(tmp_path, monkeypatch):
    """Der Spotify-Fallback deckelt die Songliste auf 20 (Karte nicht fluten)."""
    monkeypatch.setattr(app_module, "BASE_DIR", tmp_path)
    monkeypatch.setattr("time.sleep", lambda s: None)

    tracks = [
        {"id": f"T{i}", "name": f"Song {i}", "uri": f"spotify:track:t{i}"}
        for i in range(30)
    ]

    def fake_json(env, path, params=None, timeout=8):
        if path == "search":
            return {"artists": {"items": [{"id": "AID"}]}}
        if path.startswith("artists/"):
            return {"items": [{"id": "AL1", "album_type": "album", "release_date": "2025-01-01"}]}
        if path.startswith("albums/"):
            return {"items": tracks}
        return None

    monkeypatch.setattr(app_module, "_spotify_get_json", fake_json)
    res = app_module._spotify_fallback_songs(
        "Testband",
        {"SPOTIFY_CLIENT_ID": "a", "SPOTIFY_CLIENT_SECRET": "b"},
        set(),
        tmp_path,
    )
    assert len(res["songs"]) == 20
    assert len(res["uris"]) == 20


def test_search_artists_uses_search_chain_and_search_label(monkeypatch, tmp_path):
    """Künstler-Autocomplete laeuft ueber die Zwei-Keys-Suche; das Daten-Label
    (spotify_cc) bleibt unberuehrt — eine Suchsperre darf den Alben-Pfad nicht sperren."""
    monkeypatch.setattr(app_module, "BASE_DIR", tmp_path)
    monkeypatch.setattr(
        app_module, "dotenv_values",
        lambda *a, **k: {"SPOTIFY_CLIENT_ID": "a", "SPOTIFY_CLIENT_SECRET": "b"},
    )
    calls = {}

    def fake_json(env, path, params=None, timeout=8):
        calls["path"] = path
        return {"artists": {"items": [{"name": "AC/DC", "genres": ["Rock"], "images": []}]}}

    monkeypatch.setattr(app_module, "_spotify_get_json", fake_json)
    c = app_module.app.test_client()
    resp = c.get("/search_artists?q=AC")
    assert resp.status_code == 200
    assert resp.get_json() == [{"name": "AC/DC", "genres": ["Rock"], "image": None}]
    assert calls["path"] == "search"
    assert "spotify_cc" not in app_module._api_health, "Daten-Label wurde vom Autocomplete beruehrt"


def test_data_endpoints_ignore_search_ban(monkeypatch):
    """Eine /search-Sperre darf die Daten-Endpunkte (Alben) NICHT blockieren.

    Regression: anfangs teilten sich beide Gruppen dieselben Health-Labels,
    wodurch die Suchsperre den Alben-Fallback mit abschaltete.
    """
    app_module._api_health.update({
        "spotify_cc_search":  {"ok": False, "checked": int(time.time()), "retry_after": 3600},
        "spotify_cc2_search": {"ok": False, "checked": int(time.time()), "retry_after": 3600},
    })
    monkeypatch.setattr(app_module, "_get_cc_token", lambda env, which=1: f"tok{which}")
    seen = {}

    def fake_get(url, params=None, headers=None, timeout=5):
        seen["header"] = (headers or {}).get("Authorization", "")
        return _Resp(200, {"items": [{"id": "AL1"}], "next": None})

    monkeypatch.setattr("requests.get", fake_get)
    data = app_module._spotify_get_json(
        {"SPOTIFY_CLIENT_ID": "a", "SPOTIFY_CLIENT_SECRET": "b"},
        "artists/AID123/albums",
        {"limit": 10},
    )
    assert data is not None, "Daten-Endpunkt trotz reiner Suchsperre gesperrt"
    assert seen["header"] == "Bearer tok1"  # Client1 ist fuer Daten frei
    assert app_module._api_health["spotify_cc"]["ok"] is True
