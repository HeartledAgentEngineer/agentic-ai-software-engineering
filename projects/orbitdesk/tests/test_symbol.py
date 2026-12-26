"""Tests für das Taskleisten-Bild (drei Balken: Claude, Codex, Gemini) und die Oder-Anzeige je Abo."""
import pytest

from orbitdesk import symbol


def _gefuellt(bild, x):
    """Anzahl Pixel einer Spalte, die die Füllfarbe eines Balkens haben (nicht transparent, nicht Rahmen)."""
    hoehe = bild.size[1]
    return sum(1 for y in range(hoehe) if bild.getpixel((x, y))[3] == 255 and bild.getpixel((x, y))[:3] != symbol.RAHMEN)


def test_bildgroesse_und_modus():
    bild = symbol.bild(50, 50, 50, 97)
    assert bild.size == (64, 64)
    assert bild.mode == "RGBA"


def test_drei_balken_nebeneinander_ohne_ueberlappung():
    assert len(symbol.BALKEN) == 3
    rechte_kanten = [b[2] for b in symbol.BALKEN]
    linke_kanten = [b[0] for b in symbol.BALKEN]
    assert all(rechts < links for rechts, links in zip(rechte_kanten, linke_kanten[1:]))
    assert min(linke_kanten) >= 0 and max(rechte_kanten) < symbol.GROESSE


def test_fuellhoehe_folgt_prozent_je_balken():
    bild = symbol.bild(100, 10, 50, 101)
    links, mitte, rechts = symbol.balken_mitte()
    assert _gefuellt(bild, links) > _gefuellt(bild, mitte) * 5
    assert _gefuellt(bild, links) > _gefuellt(bild, rechts) > _gefuellt(bild, mitte)


def test_grundfarben_der_drei_abos():
    bild = symbol.bild(50, 50, 50, 97)
    unten = symbol.BALKEN[0][3] - 3
    farben = [bild.getpixel((x, unten))[:3] for x in symbol.balken_mitte()]
    assert farben == [symbol.CLAUDE, symbol.CODEX, symbol.GEMINI]


def test_farbe_ab_schwelle_rot():
    bild = symbol.bild(98, 20, 20, 97)
    links, _, _ = symbol.balken_mitte()
    assert bild.getpixel((links, 55))[:3] == symbol.ROT


def test_unbekannt_zeigt_leeren_balken():
    bild = symbol.bild(None, None, None, 97)
    assert all(_gefuellt(bild, x) == 0 for x in symbol.balken_mitte())


def test_symbol_kennt_keinen_master_punkt_mehr():
    import inspect

    assert "master" not in inspect.signature(symbol.bild).parameters
    assert not any(name in vars(symbol) for name in ("WEISS", "PUNKT_Y", "PUNKT_RADIUS", "MASTER_BALKEN"))


def test_oberhalb_der_balken_bleibt_alles_transparent():
    """Ohne Punkt: über den Balken ist kein einziges Pixel gezeichnet."""
    bild = symbol.bild(50, 50, 50, 97)
    obere_kante = min(b[1] for b in symbol.BALKEN)
    assert all(bild.getpixel((x, y))[3] == 0 for y in range(obere_kante) for x in range(symbol.GROESSE))


def test_statusfarbe_grundfarbe_gelb_rot():
    assert symbol.farbe(10, symbol.CLAUDE, 97) == symbol.CLAUDE
    assert symbol.farbe(79.9, symbol.CODEX, 97) == symbol.CODEX
    assert symbol.farbe(80, symbol.CLAUDE, 97) == symbol.GELB
    assert symbol.farbe(96, symbol.CLAUDE, 97) == symbol.GELB
    assert symbol.farbe(97, symbol.CLAUDE, 97) == symbol.ROT


# --- Oder-Anzeige: Wochenlimit erreicht → voller roter Balken, sonst der 5-Stunden-Verbrauch -------------------

@pytest.mark.parametrize(("fuenf", "woche", "erwartet"), [
    (40.0, 50.0, 40.0),     # Woche frei → 5-Stunden-Verbrauch
    (40.0, None, 40.0),     # Woche unbekannt → 5-Stunden-Verbrauch
    (40.0, 97.0, 100.0),    # Woche an der Schwelle → erreicht
    (5.0, 100.0, 100.0),    # Woche voll, 5 Stunden fast frei → trotzdem erreicht
    (None, 99.0, 100.0),    # 5 Stunden unbekannt, Woche erreicht
    (None, None, None),     # nichts bekannt → leer
    (None, 20.0, None),     # nur die freie Woche bekannt → leer (kein Ersatzwert)
    (98.0, 10.0, 98.0),     # 5 Stunden erreicht → bleibt, wird über die Farbe rot
])
def test_anzeige_wert_oder_regel(fuenf, woche, erwartet):
    assert symbol.anzeige_wert(fuenf, woche, 97) == erwartet


def test_wochenlimit_erreicht_macht_den_balken_voll_rot():
    wert = symbol.anzeige_wert(5.0, 100.0, 97)
    bild = symbol.bild(10, 10, wert, 97)
    _, _, rechts = symbol.balken_mitte()
    oben, unten = symbol.BALKEN[2][1] + 2, symbol.BALKEN[2][3] - 2
    assert all(bild.getpixel((rechts, y))[:3] == symbol.ROT for y in range(oben, unten + 1))
