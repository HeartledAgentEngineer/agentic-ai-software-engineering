"""
tests/test_rip_logo_links.py
============================
Sichert ab, dass Headliner, die auf rock-im-park.com als Logo-BILDER (ohne
Textinhalt) dargestellt werden, ueber die /line-up/<slug>-Links eingelesen
werden. Ohne das fehlten genau die neuen Acts (blink-182, Die Toten Hosen ...),
und der Vorjahres-Guard verwarf das echte Lineup (belegt 10.11.2026).
"""
from bs4 import BeautifulSoup
from rock_im_park import _logo_artists_aus_links

_HTML = """
<html><body>
  <a href="/line-up/die-toten-hosen"><img class="artist-label-logo-die-toten-hosen"></a>
  <a href="/line-up/blink-182"><img></a>
  <a href="/line-up/turnstile">x</a>
  <a href="/line-up/bring-me-the-horizon"><img></a>
  <a href="/line-up/all">Alle Acts</a>
  <a href="/tickets">Tickets</a>
  <a href="https://fremd.example/line-up/foo">externer Link</a>
  <div class="artist"><span class="name">Bad Religion</span></div>
</body></html>
"""


def _namen_lower(html=_HTML):
    soup = BeautifulSoup(html, "lxml")
    return {n.lower() for n in _logo_artists_aus_links(soup)}


def test_liest_headliner_aus_lineup_links():
    low = _namen_lower()
    assert "die toten hosen" in low
    assert "blink 182" in low          # Slug-Bindestrich -> Leerzeichen (matchfest)
    assert "turnstile" in low
    assert "bring me the horizon" in low


def test_ignoriert_all_tickets_und_externe_links():
    low = _namen_lower()
    assert "all" not in low            # /line-up/all ist kein Kuenstler
    assert "tickets" not in low        # anderer Pfad
    assert "foo" not in low            # absolute Fremd-URL, kein relativer Link


def test_keine_duplikate():
    html = """
    <a href="/line-up/blink-182"><img></a>
    <a href="/line-up/blink-182">blink-182</a>
    """
    soup = BeautifulSoup(html, "lxml")
    namen = _logo_artists_aus_links(soup)
    assert namen.count("Blink 182") == 1
