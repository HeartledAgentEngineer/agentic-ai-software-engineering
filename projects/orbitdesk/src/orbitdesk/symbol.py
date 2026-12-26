"""Das Bild des Taskleisten-Symbols: drei senkrechte Balken (links Claude, Mitte Codex, rechts Gemini/Antigravity).

Jeder Balken ist eine Oder-Anzeige seines Abos (`anzeige_wert`): Ist das Wochenlimit erreicht, steht der Balken
voll und rot; sonst zeigt er den 5-Stunden-Verbrauch. Einen globalen Master gibt es im Symbol nicht mehr."""
from __future__ import annotations

from PIL import Image, ImageDraw

GROESSE = 64
CLAUDE = (217, 119, 87)
CODEX = (16, 163, 127)
GEMINI = (66, 133, 244)
GELB = (234, 179, 8)
ROT = (220, 38, 38)
RAHMEN = (229, 231, 235)
WARN_AB = 80

# (links, oben, rechts, unten) je Balken: Claude, Codex, Gemini
BALKEN = ((3, 12, 20, 61), (23, 12, 40, 61), (43, 12, 60, 61))
GRUNDFARBEN = (CLAUDE, CODEX, GEMINI)


def balken_mitte() -> tuple[int, int, int]:
    return tuple((l + r) // 2 for l, _, r, _ in BALKEN)  # type: ignore[return-value]


def farbe(prozent: float, grundfarbe: tuple[int, int, int], schwelle: int) -> tuple[int, int, int]:
    """Statusfarbe eines Verbrauchs: Grundfarbe, gelb ab 80 %, rot ab Schwelle (auch für die Übersicht)."""
    if prozent >= schwelle:
        return ROT
    return GELB if prozent >= WARN_AB else grundfarbe


def anzeige_wert(fuenf: float | None, woche: float | None, schwelle: int) -> float | None:
    """Oder-Anzeige eines Abos: Wochenlimit erreicht (ab Schwelle) → 100, sonst der 5-Stunden-Verbrauch.

    Ein erreichtes 5-Stunden-Limit bleibt sein eigener Wert und wird über `farbe` rot. Unbekannt bleibt `None`."""
    if woche is not None and woche >= schwelle:
        return 100.0
    return fuenf


def bild(claude: float | None, codex: float | None, gemini: float | None, schwelle: int) -> Image.Image:
    """Füllhöhe = Wert aus `anzeige_wert`; gelb ab 80 %, rot ab Schwelle; leer = unbekannt."""
    b = Image.new("RGBA", (GROESSE, GROESSE), (0, 0, 0, 0))
    zeichnen = ImageDraw.Draw(b)
    for (links, oben, rechts, unten), prozent, grundfarbe in zip(BALKEN, (claude, codex, gemini), GRUNDFARBEN):
        zeichnen.rectangle((links, oben, rechts, unten), outline=RAHMEN, width=2)
        if prozent is None or prozent <= 0:
            continue
        innen_oben, innen_unten = oben + 2, unten - 2
        hoehe = round((innen_unten - innen_oben) * min(prozent, 100) / 100)
        if hoehe <= 0:
            continue
        zeichnen.rectangle((links + 2, innen_unten - hoehe, rechts - 2, innen_unten),
                           fill=farbe(prozent, grundfarbe, schwelle))
    return b
