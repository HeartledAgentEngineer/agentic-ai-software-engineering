"""
tests/test_setlist_bestof_festival.py
=====================================
Sichert ab, dass
  - Best-of (__best_of__) wirklich UEBER DIE GANZE HISTORIE mischt (app.py reicht
    den Sentinel durch statt ihn zu leeren; get_setlist_ordered ignoriert das
    210-Tage-Fenster),
  - Festival ueber die letzten Jahre sammelt statt bei den 6 juengsten Gigs zu
    stoppen,
  - der Konzert-Modus (aktive Tour) wie bisher nur die letzten ~210 Tage nimmt.

Daten werden relativ zu date.today() erzeugt, damit die Tests datumsrobust sind.
Kein Netz: session.get wird durch eine seitenbasierte Attrappe ersetzt.
"""
from datetime import date, timedelta

import pytest

from setlist_client import SetlistClient, _BASE


# ── Setlist.fm-JSON-Attrappen ────────────────────────────────────────────────
def _d(days_ago: int) -> str:
    return (date.today() - timedelta(days=days_ago)).strftime("%d-%m-%Y")


def _setlist(days_ago, songs, venue="Mega Arena", tour=None):
    sl = {
        "eventDate": _d(days_ago),
        "artist": {"name": "Testband"},
        "venue": {"name": venue},
        "sets": {"set": [{"song": [{"name": s} for s in songs]}]},
    }
    if tour:
        sl["tour"] = {"name": tour}
    return sl


# 15 Songs -> gilt NICHT als Festival (>12). Festival: venue-Keyword + wenige Songs.
_CONCERT_SONGS = [f"Reg Song {i}" for i in range(1, 16)]


class _Resp:
    def __init__(self, payload):
        self._p = payload
        self.status_code = 200
        self.headers = {}

    def raise_for_status(self):
        pass

    def json(self):
        return self._p


class _PagedSession:
    """Beantwortet /search/artists und /artist/<mbid>/setlists seitenweise."""

    def __init__(self, pages: dict):
        self.pages = pages  # {seitenzahl: [setlist, ...]}
        self.headers = {}

    def get(self, url, params=None, timeout=None, **kw):
        if "/search/artists" in url:
            return _Resp({"artist": [{"mbid": "mbid-test", "name": "Testband",
                                      "disambiguation": ""}]})
        p = (params or {}).get("p", 1)
        return _Resp({"setlist": self.pages.get(p, [])})


def _client(pages: dict) -> SetlistClient:
    c = SetlistClient("dummy-key")
    c.session = _PagedSession(pages)
    c._get = c.session.get
    return c


def _song_names(result) -> set:
    return {s for s, *_ in result.get("ordered", [])}


# ── Festival: erreicht aeltere Gigs, nicht nur die 6 juengsten ───────────────
def test_festival_erreicht_aeltere_festival_gigs():
    # Seite 1: 7 ganz junge Festival-Gigs -> alter Code wuerde hier stoppen (>=6).
    page1 = [_setlist(10 + i, ["Aktueller Hit"], venue="Rock im Park") for i in range(7)]
    # Seite 2: ~1 Jahr alt
    page2 = [_setlist(400, ["Jahr-Alt-Song"], venue="Wacken Open Air")]
    # Seite 3: ~2,7 Jahre alt -> innerhalb 4-Jahre-Fenster, MUSS erreicht werden
    page3 = [_setlist(1000, ["Mittelalter Banger"], venue="Hurricane Festival")]
    # Seite 4: ~5 Jahre alt -> ausserhalb 4-Jahre-Fenster, darf NICHT zaehlen
    page4 = [_setlist(1850, ["Uralt Festival Song"], venue="Southside Festival")]
    c = _client({1: page1, 2: page2, 3: page3, 4: page4})

    res = c.get_setlist_ordered("Testband", mode="festival", num_concerts=100)
    names = _song_names(res)

    assert "Mittelalter Banger" in names        # alter Festival-Gig wird erreicht
    assert "Uralt Festival Song" not in names   # jenseits des 4-Jahre-Fensters


# ── Best-of: ganze Historie, kein 210-Tage-Fenster ──────────────────────────
def test_best_of_ignoriert_210_tage_fenster():
    # juengster Gig = aktiv -> tour_active True; dennoch muss der alte Song rein.
    page1 = [_setlist(10, _CONCERT_SONGS + ["Aktuell Only"])]
    page2 = [_setlist(900, _CONCERT_SONGS + ["Karriere Klassiker"])]  # ~2,5 Jahre
    c = _client({1: page1, 2: page2})

    res = c.get_setlist_ordered("Testband", mode="concert",
                                tour_name="__best_of__", num_concerts=100)
    names = _song_names(res)

    assert "Karriere Klassiker" in names   # alter Song trotz aktiver Tour dabei
    assert "Aktuell Only" in names


# ── Konzert (aktive Tour): bleibt auf ~210 Tage beschraenkt ─────────────────
def test_konzert_aktiv_nimmt_nur_juengste():
    page1 = [_setlist(10, _CONCERT_SONGS + ["Tour Aktuell"])]   # aktiv
    page2 = [_setlist(900, _CONCERT_SONGS + ["Alt Vergangen"])] # ausserhalb 210d
    c = _client({1: page1, 2: page2})

    res = c.get_setlist_ordered("Testband", mode="concert",
                                tour_name="", num_concerts=100)
    names = _song_names(res)

    assert "Tour Aktuell" in names
    assert "Alt Vergangen" not in names   # 210-Tage-Fenster greift weiterhin


# ── app.py reicht __best_of__ durch (leert es NICHT) ────────────────────────
def test_app_reicht_best_of_durch(monkeypatch, tmp_path):
    import concertify as app_module

    app_module._api_health.clear()
    monkeypatch.setattr(app_module, "BASE_DIR", tmp_path)
    monkeypatch.setattr(app_module, "dotenv_values",
                        lambda *a, **k: {"SETLISTFM_API_KEY": "dummy",
                                         "SPOTIFY_CLIENT_ID": "x",
                                         "SPOTIFY_CLIENT_SECRET": "y"})

    captured = {}

    class FakeSC:
        def __init__(self, *a, **k):
            pass

        def get_setlist_ordered(self, artist, mode="concert", num_concerts=20,
                                tour_name="", freq_threshold=0.0):
            captured["tour_name"] = tour_name
            captured["freq_threshold"] = freq_threshold
            return {"ordered": [("Song A", 1.0, False, 0.9)],
                    "positions": {"Song A": 1.0}, "is_encore": {},
                    "tour_active": False, "concerts_analyzed": 5,
                    "play_counts": {}, "positions_hist": {}}

    monkeypatch.setattr("setlist_client.SetlistClient", FakeSC)
    app_module.app.config["TESTING"] = True
    with app_module.app.test_client() as c:
        resp = c.post("/more_songs",
                      json={"artist": "Testband", "needed": 20,
                            "tour_name": "__best_of__", "force": True})

    assert resp.status_code == 200
    assert captured.get("tour_name") == "__best_of__"   # NICHT geleert
    assert captured.get("freq_threshold") == 0.25
    app_module._api_health.clear()


# ── Ungestartete Tour: 210-Tage-Vorhersage bevorzugt, sonst Best-of; Tour-Name bleibt ──
def test_unstarted_tour_uses_recent_210_days_prediction_and_keeps_tour_name():
    empty_future = {
        "eventDate": (date.today() + timedelta(days=1)).strftime("%d-%m-%Y"),
        "artist": {"name": "Testband"},
        "venue": {"name": "Cologne Club"},
        "tour": {"name": "Future Co-Headline Tour 2026"},
        "sets": {"set": []},
    }
    page1 = [
        empty_future,
        _setlist(20, ["Recent Hit A", "Recent Hit B"]),
        _setlist(30, ["Recent Hit A", "Recent Hit B"]),
        _setlist(400, ["Old History Song"]),
    ]
    c = _client({1: page1})

    res = c.get_setlist_ordered(
        "Testband", mode="concert", tour_name="Future Co-Headline Tour 2026", num_concerts=100
    )
    names = _song_names(res)

    assert res["tour_not_started"] is True
    assert res["mode_used"] == "recent_210_prediction"
    assert res["tour_name"] == "Future Co-Headline Tour 2026"
    assert res["concerts_analyzed"] == 2
    assert names == {"Recent Hit A", "Recent Hit B"}
    assert res["play_counts"]["Recent Hit A"] == 2


def test_unstarted_tour_falls_back_to_best_of_when_no_recent_210_shows():
    empty_future = {
        "eventDate": (date.today() + timedelta(days=1)).strftime("%d-%m-%Y"),
        "artist": {"name": "Testband"},
        "venue": {"name": "Cologne Club"},
        "tour": {"name": "Comeback Tour 2026"},
        "sets": {"set": []},
    }
    page1 = [
        empty_future,
        _setlist(400, ["Classic Hit", "Deep Cut"]),
        _setlist(420, ["Classic Hit"]),
        _setlist(450, ["Classic Hit"]),
        _setlist(480, ["Classic Hit"]),
        _setlist(500, ["Classic Hit"]),
    ]
    c = _client({1: page1})

    res = c.get_setlist_ordered(
        "Testband", mode="concert", tour_name="Comeback Tour 2026", num_concerts=100
    )
    names = _song_names(res)

    assert res["tour_not_started"] is True
    assert res["mode_used"] == "best_of_fallback"
    assert res["tour_name"] == "Comeback Tour 2026"
    assert res["concerts_analyzed"] == 5
    assert "Classic Hit" in names
    assert "Deep Cut" not in names  # 1/5 = 20% < 25% Best-of-Schwelle


def test_started_tour_uses_only_tour_songs_without_fallback():
    page1 = [
        _setlist(5, ["New Tour Song"], tour="Running Tour 2026"),
        _setlist(60, ["Old History Song"], tour="Old Tour 2025"),
    ]
    c = _client({1: page1})

    res = c.get_setlist_ordered(
        "Testband", mode="concert", tour_name="Running Tour 2026", num_concerts=100
    )
    names = _song_names(res)

    assert res["tour_not_started"] is False
    assert res["mode_used"] == "concert"
    assert names == {"New Tour Song"}


def test_more_songs_propagates_tour_not_started_and_keeps_setlist_badges(monkeypatch, tmp_path):
    import concertify as app_module

    app_module._api_health.clear()
    monkeypatch.setattr(app_module, "BASE_DIR", tmp_path)
    monkeypatch.setattr(app_module, "dotenv_values",
                        lambda *a, **k: {"SETLISTFM_API_KEY": "dummy",
                                         "SPOTIFY_CLIENT_ID": "x",
                                         "SPOTIFY_CLIENT_SECRET": "y"})

    class FakeSC:
        def __init__(self, *a, **k):
            pass

        def get_setlist_ordered(self, artist, mode="concert", num_concerts=20,
                                tour_name="", freq_threshold=0.0):
            return {
                "ordered": [("Live Hit A", 1.0, False, 0.9)],
                "positions": {"Live Hit A": 1.0},
                "is_encore": {"Live Hit A": False},
                "tour_active": True,
                "tour_name": tour_name,
                "tour_not_started": True,
                "mode_used": "recent_210_prediction",
                "concerts_analyzed": 8,
                "play_counts": {"Live Hit A": 7},
                "positions_hist": {"Live Hit A": {"1": 7}},
                "show_elements": [],
            }

    monkeypatch.setattr("setlist_client.SetlistClient", FakeSC)
    app_module.app.config["TESTING"] = True
    with app_module.app.test_client() as client:
        resp = client.post(
            "/more_songs",
            json={
                "artist": "Testband",
                "needed": 20,
                "mode": "concert",
                "tour_name": "Future Co-Headline Tour 2026",
                "force": True,
            },
        )
        data = resp.get_json()
        assert resp.status_code == 200
        assert data["tour_not_started"] is True
        assert data["mode_used"] == "recent_210_prediction"
        assert data["tour_name"] == "Future Co-Headline Tour 2026"
        assert data["badges"]["Live Hit A"] == "setlist"
        assert data["play_counts"]["Live Hit A"] == 7
    app_module._api_health.clear()


def test_best_of_freq_threshold_returns_empty_when_no_song_reaches_threshold():
    """Existing __best_of__ behavior: strict freq_threshold does not keep sub-threshold songs."""
    # 5 shows, each with a unique song -> frequency 0.20 < 0.25
    setlists = [
        _setlist(300 + i * 30, [f"OneOff {i}"])
        for i in range(5)
    ]
    client = _client({1: setlists})
    result = client.get_setlist_ordered(
        "Testband", mode="best_of", num_concerts=20, freq_threshold=0.25
    )
    assert result["ordered"] == []
    assert result["concerts_analyzed"] == 5


class _Http404PagedSession:
    """Simulates Setlist.fm returning HTTP 404 on pages past the artist's last page."""

    def __init__(self, pages: dict, total: int | None = None):
        self.pages = pages
        self.total = total
        self.requested_pages: list[int] = []
        self.headers = {}

    def get(self, url, params=None, timeout=None, **kw):
        if "/search/artists" in url:
            return _Resp({"artist": [{"mbid": "mbid-small", "name": "Testband",
                                      "disambiguation": ""}]})
        p = (params or {}).get("p", 1)
        self.requested_pages.append(p)
        if p not in self.pages:
            resp = _Resp({"code": 404, "message": "not found"})
            resp.status_code = 404

            def _boom():
                raise RuntimeError("404 Client Error: Not Found")

            resp.raise_for_status = _boom
            return resp
        payload = {"setlist": self.pages[p]}
        if self.total is not None:
            payload["total"] = self.total
        return _Resp(payload)


def test_best_of_keeps_earlier_pages_when_later_page_returns_404():
    """Issue #199: artists with < max_pages (e.g. 2 pages / 30 shows) get 404 on page 3.
    Pages 1-2 MUST be preserved instead of being discarded into an empty fallback."""
    page1 = [_setlist(20 + i * 5, ["Let It Die", "Breathe You In", "No New Friends"]) for i in range(6)]
    page2 = [_setlist(400 + i * 10, ["Let It Die", "Breathe You In"]) for i in range(5)]
    sess = _Http404PagedSession({1: page1, 2: page2})
    client = SetlistClient("dummy-key")
    client.session = sess
    client._get = sess.get

    result = client.get_setlist_ordered(
        "Testband", mode="concert", num_concerts=100,
        tour_name="__best_of__", freq_threshold=0.25,
    )
    names = _song_names(result)
    assert result["concerts_analyzed"] == 11
    assert {"Let It Die", "Breathe You In", "No New Friends"} <= names
    assert 3 in sess.requested_pages


def test_best_of_stops_when_total_reached_without_requesting_next_page():
    """Issue #199: when Setlist.fm reports total <= fetched items, stop without calling page 3."""
    page1 = [_setlist(20 + i * 5, ["Let It Die", "Breathe You In"]) for i in range(6)]
    page2 = [_setlist(400 + i * 10, ["Let It Die", "Breathe You In"]) for i in range(5)]
    sess = _Http404PagedSession({1: page1, 2: page2}, total=11)
    client = SetlistClient("dummy-key")
    client.session = sess
    client._get = sess.get

    result = client.get_setlist_ordered(
        "Testband", mode="concert", num_concerts=100,
        tour_name="__best_of__", freq_threshold=0.25,
    )
    assert result["concerts_analyzed"] == 11
    assert sess.requested_pages == [1, 2]


def test_get_tour_options_keeps_earlier_pages_when_later_page_returns_404(monkeypatch):
    """Issue #199: get_tour_options must still group tours from pages 1-2 if page 3 returns 404."""
    import time as _t
    monkeypatch.setattr(_t, "sleep", lambda *a, **k: None)
    page1 = [_setlist(10, ["Hit A"], tour="EU/UK Co-Headline Tour 2026")]
    page2 = [_setlist(400, ["Hit B"], tour="Older Tour 2025")]
    sess = _Http404PagedSession({1: page1, 2: page2})
    client = SetlistClient("dummy-key")
    client.session = sess
    client._get = sess.get

    opts = client.get_tour_options("Testband")
    assert opts["total_shows"] == 2
    assert opts["active_tour"] is not None
    assert opts["active_tour"]["name"] == "EU/UK Co-Headline Tour 2026"
    assert [t["name"] for t in opts["past_tours"]] == ["Older Tour 2025"]
