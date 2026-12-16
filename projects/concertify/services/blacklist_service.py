"""
Blacklist Service for permanently excluded artists.
"""

import json
from pathlib import Path
from matcher import normalise

_DEFAULT_FILE = Path(__file__).resolve().parent.parent / "excluded_artists.json"


def load_excluded_artists(path: Path | None = None) -> set[str]:
    """Loads normalised excluded artist names as a set."""
    file_path = path or _DEFAULT_FILE
    if not file_path.exists():
        return set()
    try:
        data = json.loads(file_path.read_text(encoding="utf-8"))
        if isinstance(data, list):
            return {normalise(item) for item in data if item}
    except Exception:
        pass
    return set()


def add_excluded_artist(name: str, path: Path | None = None) -> None:
    """Adds an artist to the persistent excluded artists file."""
    if not name or not name.strip():
        return
    file_path = path or _DEFAULT_FILE
    excluded = load_excluded_artists(file_path)
    norm = normalise(name)
    if norm in excluded:
        return
    excluded.add(norm)
    # Write back sorted list for determinism
    sorted_list = sorted(list(excluded))
    file_path.write_text(json.dumps(sorted_list, indent=2, ensure_ascii=False), encoding="utf-8")


def remove_excluded_artist(name: str, path: Path | None = None) -> None:
    """Removes an artist from the excluded artists file."""
    if not name or not name.strip():
        return
    file_path = path or _DEFAULT_FILE
    excluded = load_excluded_artists(file_path)
    norm = normalise(name)
    if norm not in excluded:
        return
    excluded.remove(norm)
    sorted_list = sorted(list(excluded))
    file_path.write_text(json.dumps(sorted_list, indent=2, ensure_ascii=False), encoding="utf-8")


def is_excluded(name: str, path: Path | None = None) -> bool:
    """Checks whether an artist name is excluded."""
    norm = normalise(name)
    return norm in load_excluded_artists(path)


def filter_excluded(artists: list[dict], path: Path | None = None) -> list[dict]:
    """Filters out any artist dict whose 'name' is in the excluded list."""
    excluded = load_excluded_artists(path)
    return [a for a in artists if normalise(a.get("name", "")) not in excluded]
