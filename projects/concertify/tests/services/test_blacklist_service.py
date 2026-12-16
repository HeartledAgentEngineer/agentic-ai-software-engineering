import json
from pathlib import Path
from services.blacklist_service import (
    load_excluded_artists,
    add_excluded_artist,
    remove_excluded_artist,
    is_excluded,
    filter_excluded,
)


def test_load_empty_if_file_missing(tmp_path: Path):
    missing_file = tmp_path / "excluded_artists.json"
    result = load_excluded_artists(missing_file)
    assert result == set()


def test_add_and_load_excluded_artists(tmp_path: Path):
    file_path = tmp_path / "excluded_artists.json"
    add_excluded_artist("Die KI-Putten", file_path)
    add_excluded_artist("Motörhead", file_path)

    excluded = load_excluded_artists(file_path)
    assert "die ki putten" in excluded
    assert "motörhead" in excluded

    assert is_excluded("Die KI-Putten", file_path) is True
    assert is_excluded("DIE KI PUTTEN", file_path) is True
    assert is_excluded("Linkin Park", file_path) is False


def test_remove_excluded_artist(tmp_path: Path):
    file_path = tmp_path / "excluded_artists.json"
    add_excluded_artist("Die KI-Putten", file_path)
    assert is_excluded("Die KI-Putten", file_path) is True

    remove_excluded_artist("Die KI-Putten", file_path)
    assert is_excluded("Die KI-Putten", file_path) is False


def test_filter_excluded_list_of_artists(tmp_path: Path):
    file_path = tmp_path / "excluded_artists.json"
    add_excluded_artist("Die KI-Putten", file_path)

    followed = [
        {"name": "Linkin Park", "id": "1"},
        {"name": "Die KI-Putten", "id": "2"},
        {"name": "Accept", "id": "3"},
    ]

    filtered = filter_excluded(followed, file_path)
    assert len(filtered) == 2
    assert [a["name"] for a in filtered] == ["Linkin Park", "Accept"]
