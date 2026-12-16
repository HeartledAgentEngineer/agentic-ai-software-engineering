"""
Artist name matching utilities.

Normalises names before comparison to handle minor differences:
  "AC/DC"  ↔  "AC DC"
  "Motörhead"  ↔  "Motörhead"  (unicode-safe)
  "The 1975"  ↔  "1975, The"   (not handled — exact + normalised only)
"""

import re
import unicodedata

# Trenner, die wie ein Leerzeichen behandelt werden: ASCII-Bindestrich,
# Soft-Hyphen und Unicode-Striche (U+2010 HYPHEN u. a.). setlist.fm liefert
# z. B. "blink-182" mit U+2010 statt dem ASCII "-" (U+002D). re.escape haelt
# jedes Zeichen literal, damit kein "-" versehentlich einen Bereich bildet.
_SEPARATOR_CHARS = "/\\|_" + "".join(
    chr(c) for c in (0x2D, 0xAD, 0x2010, 0x2011, 0x2012, 0x2013, 0x2014, 0x2015, 0x2212)
)
_SEPARATOR_RE = re.compile("[" + re.escape(_SEPARATOR_CHARS) + "]")


def normalise(name: str) -> str:
    """Lowercase, strip punctuation/extra whitespace, collapse spaces."""
    # Unicode normalise (NFC) so ö == ö regardless of encoding
    name = unicodedata.normalize("NFC", name)
    name = name.lower()
    # Replace common separators with space.
    # Deckt ASCII-Bindestrich UND Unicode-Striche ab (U+2010 HYPHEN u. a.),
    # denn setlist.fm liefert Namen wie "blink-182" mit U+2010 statt U+002D —
    # sonst scheitert die Kuenstlersuche und faellt auf Spotify-Top zurueck.
    name = _SEPARATOR_RE.sub(" ", name)
    # Remove all remaining punctuation except letters, digits, spaces
    name = re.sub(r"[^\w\s]", "", name, flags=re.UNICODE)
    name = re.sub(r"\s+", " ", name).strip()
    return name


def match_artists(
    followed: list[dict],
    festival_names: list[str],
) -> dict[str, str]:
    """
    Returns a mapping of {followed_artist_name: festival_artist_name}
    for every followed artist that appears in the festival lineup.

    Matching is case-insensitive and punctuation-normalised.
    """
    # Build lookup: normalised_festival_name >> original_festival_name
    festival_lookup: dict[str, str] = {}
    for fn in festival_names:
        festival_lookup[normalise(fn)] = fn

    matches: dict[str, str] = {}
    for artist in followed:
        name = artist.get("name", "")
        norm = normalise(name)
        if norm in festival_lookup:
            matches[name] = festival_lookup[norm]

    return matches
