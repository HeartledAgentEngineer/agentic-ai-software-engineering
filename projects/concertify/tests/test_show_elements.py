import json

import pytest

import concertify as app_module
from domain.show_elements import is_show_element
from tests.test_setlist_bestof_festival import _client, _setlist


@pytest.mark.parametrize("title", [
    "Suicide Prevention video",
    "Public service annoucenment for suicide awareness",
    "Jacoby pre-recorded video for suicide awareness",
    "PSA (Suicide Prevention)",
    "Mental Health Awareness Video",
    "Pre-recorder video with intro",
])
def test_recognizes_show_elements(title):
    assert is_show_element(title)


@pytest.mark.parametrize("title", ["Wake Up Calling", "Scars", "Video Games"])
def test_keeps_real_songs(title):
    assert not is_show_element(title)


def test_tape_note_marks_show_element():
    assert is_show_element("Intro", "played from tape")


def test_template_filters_cached_show_elements_without_mutation():
    titles = ["Wake Up Calling", "Suicide Prevention video"]

    filtered = app_module.app.jinja_env.filters["real_songs"](titles)

    assert filtered == ["Wake Up Calling"]
    assert titles == ["Wake Up Calling", "Suicide Prevention video"]


def test_ordered_setlist_excludes_show_elements():
    setlist = _setlist(10, ["Wake Up Calling", "Suicide Prevention video"])
    client = _client({1: [setlist]})
    client._get = client.session.get

    result = client.get_setlist_ordered("Testband", mode="concert")

    assert [song for song, *_ in result["ordered"]] == ["Wake Up Calling"]
    assert result["show_elements"] == ["Suicide Prevention video"]


def test_unreleased_live_ignores_show_elements():
    from tests.test_setlist_bestof_festival import _Resp

    setlists = [
        _setlist(1, ["New Track", "Suicide Prevention video"]),
        _setlist(2, ["New Track"]),
        _setlist(30, ["Old Track"]),
    ]
    client = _client({})
    client._get = lambda *args, **kwargs: _Resp({"setlist": setlists})

    assert client._get_new_unreleased_live("mbid-test", {}) == ["New Track"]


def test_cached_show_elements_have_no_songs_or_spotify_previews(monkeypatch, tmp_path):
    data = {"setlist_data": {"Papa Roach": {
        "setlist_titles": ["Wake Up Calling", "Suicide Prevention video"],
        "scores": {"Wake Up Calling": 0.9},
        "spotify_uris": {
            "Wake Up Calling": "spotify:track:real",
            "Suicide Prevention video": "spotify:track:wrong",
        },
    }}}
    (tmp_path / "concert_data.json").write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.setattr(app_module, "BASE_DIR", tmp_path)
    monkeypatch.setattr(app_module, "dotenv_values", lambda _: {})

    with app_module.app.test_client() as client:
        songs = client.post("/more_songs", json={"artist": "Papa Roach", "needed": 2}).get_json()
        previews = client.post("/check_spotify", json={
            "artist": "Papa Roach", "songs": ["Suicide Prevention video"],
        }).get_json()

    assert songs["songs"] == ["Wake Up Calling"]
    assert songs["uris"] == {"Wake Up Calling": "spotify:track:real"}
    assert previews["results"] == {"Suicide Prevention video": None}
    assert json.loads((tmp_path / "concert_data.json").read_text(encoding="utf-8")) == data
