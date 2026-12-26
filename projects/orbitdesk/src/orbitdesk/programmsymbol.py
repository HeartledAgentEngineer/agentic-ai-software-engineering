"""Programmsymbol von OrbitDesk (#372): Planet mit Umlaufbahn und kleinem Raumfahrzeug, eigener Entwurf.

Fenster, Taskleiste und Desktop-Verknüpfung brauchen dasselbe Bild in vielen Größen. Jede Größe wird für sich
achtfach überabgetastet gezeichnet; kleine Größen bekommen dickere Linien und bleiben dadurch lesbar.
`python -m orbitdesk.programmsymbol` schreibt die ausgelieferte `vendor/orbitdesk.ico` neu.
"""
from __future__ import annotations

from pathlib import Path

GROESSEN = (16, 20, 24, 32, 40, 48, 64, 128, 256)
DATEI = Path(__file__).parent / "vendor" / "orbitdesk.ico"


def zeichnen(groesse: int):  # noqa: ANN201 - PIL erst beim Zeichnen laden
    from PIL import Image, ImageDraw
    s = groesse * 8
    dick = max(s * 0.045, 8 * 1.25)                     # mindestens gut ein Bildpunkt im fertigen Symbol
    grund = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    ImageDraw.Draw(grund).rounded_rectangle((0, 0, s - 1, s - 1), radius=s * 0.22, fill=(9, 26, 48, 255))

    def bahn(teil: tuple[int, int]):
        ebene = Image.new("RGBA", (s, s), (0, 0, 0, 0))
        ImageDraw.Draw(ebene).arc((s * 0.06, s * 0.34, s * 0.94, s * 0.66), *teil, fill=(242, 166, 90, 255), width=round(dick))
        return ebene.rotate(24, resample=Image.Resampling.BICUBIC, center=(s / 2, s / 2))

    grund.alpha_composite(bahn((180, 360)))             # hinter dem Planeten
    planet = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    z = ImageDraw.Draw(planet)
    r = s * 0.27
    z.ellipse((s / 2 - r, s / 2 - r, s / 2 + r, s / 2 + r), fill=(95, 176, 255, 255))
    grund.alpha_composite(planet)
    grund.alpha_composite(bahn((0, 180)))               # davor
    k = max(s * 0.075, 8 * 1.6)
    ImageDraw.Draw(grund).ellipse((s * 0.80 - k, s * 0.27 - k, s * 0.80 + k, s * 0.27 + k), fill=(255, 255, 255, 255))
    return grund.resize((groesse, groesse), Image.Resampling.LANCZOS)


def schreiben(ziel: Path = DATEI) -> Path:
    bilder = [zeichnen(g) for g in GROESSEN]
    bilder[-1].save(ziel, format="ICO", sizes=[(g, g) for g in GROESSEN], append_images=bilder[:-1])
    return ziel


def ico_bytes() -> bytes | None:
    try:
        return DATEI.read_bytes()
    except OSError:
        return None


if __name__ == "__main__":
    print(schreiben())
