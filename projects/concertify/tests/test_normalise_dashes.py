"""
tests/test_normalise_dashes.py
==============================
Sichert ab, dass normalise() Unicode-Striche genauso behandelt wie den
ASCII-Bindestrich (-> Leerzeichen), OHNE dabei Buchstaben zu verschlucken.

Hintergrund: setlist.fm liefert z. B. "blink-182" mit einem HYPHEN U+2010,
nicht dem ASCII "-" (U+002D). Fiel der durch, ergab die Kuenstlersuche keinen
Treffer -> Spotify-Notnagel statt echter Setlist. Ein erster Reparaturversuch
baute versehentlich einen Zeichenbereich (_..U+00AD) und loeschte a-z; daher
pruefen wir hier KONKRETE Zielwerte, nicht nur Gleichheit zweier Ergebnisse.
"""
from matcher import normalise


def test_unicode_hyphen_wird_zu_leerzeichen_wie_ascii():
    # Zielwert explizit: U+2010 (setlist.fm) muss wie ASCII "-" ein Space werden.
    assert normalise("blink‐182") == "blink 182"
    assert normalise("blink-182") == "blink 182"


def test_alle_gaengigen_unicode_striche_ergeben_a_space_b():
    for strich in ["-", "­", "‐", "‑", "‒",
                   "–", "—", "―", "−"]:
        assert normalise(f"a{strich}b") == "a b", f"Strich {strich!r} falsch"


def test_buchstaben_bleiben_erhalten_regressionswache():
    # Fruehere Regex-Bereich-Panne loeschte a-z. Diese Faelle MUESSEN Buchstaben
    # behalten (sonst fallen Sperrliste und Ingest-Matching aus).
    assert normalise("Die KI-Putten") == "die ki putten"
    assert normalise("Accept") == "accept"
    assert normalise("Linkin Park") == "linkin park"
    assert normalise("AC/DC") == "ac dc"
