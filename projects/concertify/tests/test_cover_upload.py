"""
tests/test_cover_upload.py
==========================
Regression: Bild-Upload (Strg+V / Datei) und KI-Cover scheiterten komplett mit
"No module named 'PIL'", weil Pillow weder in requirements.txt stand noch im
venv installiert war (belegt 12.12.2026: drei Uploads kamen am Server an,
antworteten HTTP 200 — mit Fehlertext im JSON).

Getestet wird die reine Bild-Aufbereitung (ohne Spotify, ohne Netz):
640x640 JPEG, <= 250 KB, gueltiges base64.
"""

import base64
import io

import pytest

import concertify as app_module


def _png_bytes(width=1200, height=800, color=(200, 40, 40)):
    from PIL import Image
    img = Image.new("RGB", (width, height), color)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_prepare_cover_jpeg_liefert_quadrat_640():
    from PIL import Image
    b64, size = app_module._prepare_cover_jpeg(_png_bytes(1200, 800))
    raw = base64.b64decode(b64)
    img = Image.open(io.BytesIO(raw))
    assert img.format == "JPEG"
    assert img.size == (640, 640)
    assert size == len(raw)
    assert size <= 250_000


def test_prepare_cover_jpeg_kleines_bild_wird_hochskaliert():
    from PIL import Image
    b64, _size = app_module._prepare_cover_jpeg(_png_bytes(80, 40))
    img = Image.open(io.BytesIO(base64.b64decode(b64)))
    assert img.size == (640, 640)


def test_prepare_cover_jpeg_grosses_rauschbild_bleibt_unter_250kb():
    from PIL import Image
    import random
    img = Image.new("RGB", (1600, 1600))
    px = img.load()
    rnd = random.Random(7)
    for x in range(0, 1600, 4):
        for y in range(0, 1600, 4):
            c = (rnd.randint(0, 255), rnd.randint(0, 255), rnd.randint(0, 255))
            for dx in range(4):
                for dy in range(4):
                    px[x + dx, y + dy] = c
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    _b64, size = app_module._prepare_cover_jpeg(buf.getvalue())
    assert size <= 250_000


def test_prepare_cover_jpeg_ungueltige_daten_wirft():
    with pytest.raises(Exception):
        app_module._prepare_cover_jpeg(b"das ist kein bild")


def test_pillow_ist_installiert():
    """Ohne Pillow bricht jeder Cover-Weg ab — deshalb explizit pruefen."""
    import PIL  # noqa: F401
    from PIL import Image  # noqa: F401
