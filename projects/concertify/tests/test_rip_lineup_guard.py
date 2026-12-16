"""
tests/test_rip_lineup_guard.py
==============================
Sichert die Rock-im-Park-Schutzregel ab, die ein VERALTETES Vorjahres-Lineup
erkennen soll (Seite zeigt noch das alte Jahr), ohne ein ECHTES neues Lineup
wegzuwerfen.

Hintergrund (belegt am 10.11.2026): Das 2027-Lineup enthaelt ~41 Bands, die
auch 2026 dabei waren, PLUS neue Headliner (blink-182, Die Toten Hosen,
Evanescence, Turnstile ...). Die alte Regel verwarf allein wegen der hohen
Ueberschneidung das komplette echte 2027-Lineup. Festivals buchen viele Bands
erneut — Ueberschneidung allein heisst NICHT "altes Lineup".
"""
from rock_im_park import ist_veraltetes_vorjahres_lineup, _KNOWN_2026_ACTS


# Das echte, am 10.11.2026 auf rock-im-park.com sichtbare 2027-Lineup.
_RIP_2027 = [
    "Alexander Marcus", "Amon Amarth", "Arch Enemy", "As December Falls",
    "Bad Religion", "Beartooth", "Betontod", "Billy Talent", "blink-182",
    "Bring Me The Horizon", "Bullet For My Valentine", "Cenobia", "Clutch",
    "Currents", "Die Toten Hosen", "Donots", "Evanescence", "Faith No More",
    "Falling In Reverse", "From Ashes to New", "Guilt Trip", "Haywire",
    "Highly Suspect", "Holding Absence", "Imminence", "I Prevail", "Jinjer",
    "Killswitch Engage", "Lorna Shore", "Mittel Alta", "Motionless In White",
    "Nothing But Thieves", "Novelists", "Orbit Culture", "Parkway Drive",
    "Pendulum", "Poppy", "Showing Teeth", "Silverstein", "Simple Plan",
    "Ski Aggu", "Sleeping With Sirens", "SPEED", "TBS", "The Amity Affliction",
    "The Devil Wears Prada", "The Pretty Wild", "The Prodigy", "Trailerpark",
    "Turnstile",
]


def test_echtes_2027_lineup_wird_behalten():
    # DER Bug-Fall: viele Wiederholungs-Bands, aber auch neue Acts -> BEHALTEN.
    assert ist_veraltetes_vorjahres_lineup(_RIP_2027, 2027) is False


def test_identisches_vorjahres_lineup_wird_verworfen():
    # Seite zeigt exakt das Vorjahr (keine neuen Acts) -> als veraltet verwerfen.
    nur_vorjahr = [a.title() for a in _KNOWN_2026_ACTS]
    assert ist_veraltetes_vorjahres_lineup(nur_vorjahr, 2027) is True


def test_eine_einzige_neue_band_reicht_nicht():
    # Praktisch identisch + 1 Streu-Treffer -> weiter als veraltet behandeln.
    fast_vorjahr = [a.title() for a in _KNOWN_2026_ACTS] + ["Irgendeine Neue Band"]
    assert ist_veraltetes_vorjahres_lineup(fast_vorjahr, 2027) is True


def test_zwei_neue_bands_gelten_als_aktuell():
    # Ab zwei neuen Acts ist die Seite erkennbar aufs neue Jahr aktualisiert.
    aktualisiert = [a.title() for a in _KNOWN_2026_ACTS] + ["Neue Band A", "Neue Band B"]
    assert ist_veraltetes_vorjahres_lineup(aktualisiert, 2027) is False


def test_aktuelles_oder_vergangenes_jahr_nie_verworfen():
    # Fuer <= 2026 greift die Regel gar nicht (kein Vorjahres-Vergleich noetig).
    assert ist_veraltetes_vorjahres_lineup(_RIP_2027, 2026) is False
    assert ist_veraltetes_vorjahres_lineup(list(_KNOWN_2026_ACTS), 2025) is False


def test_leerer_scrape_ist_nie_veraltet():
    assert ist_veraltetes_vorjahres_lineup([], 2027) is False
