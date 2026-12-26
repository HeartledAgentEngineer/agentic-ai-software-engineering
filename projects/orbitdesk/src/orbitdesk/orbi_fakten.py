"""Faktensatz fuer Orbi (#201, v0.9.20).

Orbi soll den Zustand nicht frei formulieren, sondern aus einem verbindlichen Satz
belegter Fakten antworten. Was hier nicht steht, ist "unbekannt" - insbesondere
werden Lock-Dateien nur genannt, wenn sie live gezaehlt wurden.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

ANWEISUNG = (
    "Antworte ausschliesslich mit diesen Fakten. Was hier nicht steht, ist unbekannt - "
    "erfinde keine Zahlen, keine Lock-Dateien und keine Ausfaelle."
)


def _alter_text(sekunden: Any) -> str:
    try:
        s = float(sekunden)
    except (TypeError, ValueError):
        return "Alter unbekannt"
    if s < 120:
        return "gerade gemessen"
    if s < 3600:
        return f"vor {int(s // 60)} min"
    if s < 86400:
        return f"vor {int(s // 3600)} h"
    return f"vor {int(s // 86400)} Tagen"


def fakten_text(daten: dict[str, Any], jetzt: datetime | None = None,
                locks: list[str] | None = None) -> str:
    """Baut den verbindlichen Faktensatz aus den Board-Daten."""
    zeilen: list[str] = []
    kontingente = daten.get("kontingente") or []
    if kontingente:
        teile = []
        for k in kontingente:
            name = str(k.get("harness") or k.get("name") or "?")
            zustand = str(k.get("zustand") or "UNBEKANNT")
            alter = _alter_text(k.get("stand_alter_s"))
            teile.append(f"{name}: {zustand} ({alter})")
        zeilen.append("Kontingente: " + "; ".join(teile))
    else:
        zeilen.append("Kontingente: keine Messung vorhanden")

    from .leitwarte_bindung import issue_stand
    stand = issue_stand(daten)
    if "issues" in daten:
        if stand["verfuegbar"]:
            gruppen = [f"{p}: {n}" for p, n in sorted(stand["projekte"].items())]
            gruppen.append(f"ohne eindeutiges Projekt: {stand['ohne']}")
            zeilen.append("Offene Issues je Projekt: " + ", ".join(gruppen))
        else:
            zeilen.append("Offene Issues: unbekannt")
    zahlen = []
    for feld, name in (("worktrees", "Worktrees"), ("prs", "offene PRs"),
                       ("issues", "offene Issues"), ("gelandet", "gemergte PRs")):
        if feld == "issues" and not stand["verfuegbar"]:
            continue
        wert = daten.get(feld)
        if isinstance(wert, list):
            zahlen.append(f"{len(wert)} {name}")
    if zahlen:
        zeilen.append("Stand: " + ", ".join(zahlen))

    landereihe = daten.get("landereihe") or []
    if landereihe:
        erster = landereihe[0] if isinstance(landereihe[0], dict) else {}
        nummer = erster.get("nummer") or erster.get("number")
        if nummer:
            zeilen.append(f"Vorn in der Landereihe: PR #{nummer}, {erster.get('hinweis') or 'Freigabe unbekannt'}")

    offen = [p for p in daten.get("prs") or [] if isinstance(p, dict) and p.get("landung") and not p["landung"].get("frei")]
    for p in offen[:6]:
        zeilen.append(f"Nicht landebereit: PR #{p.get('nummer')}, {', '.join(p['landung']['stand'])}. Nächster Schritt: {p['landung']['schritt']}")
    if len(offen) > 6:
        zeilen.append(f"Weitere nicht landebereite Pull Requests: {len(offen) - 6}")

    gemergt = [str(p.get("titel")) for p in daten.get("gelandet") or [] if isinstance(p, dict) and p.get("titel")][:3]
    if gemergt:
        zeilen.append("Zuletzt gemergt: " + "; ".join(gemergt))
    hermes = (daten.get("kosten") or {}).get("hermes")
    if hermes:
        zeilen.append(f"Hermes-Kosten geschätzt: heute {hermes['heute']['usd']:.2f} USD, 7 Tage {hermes['woche']['usd']:.2f} USD")

    fehler = daten.get("fehler") or []
    if fehler:
        zeilen.append("Nicht lesbar: " + ", ".join(str(f) for f in fehler))

    if locks:
        zeilen.append("Lock-Dateien (live gezaehlt): " + ", ".join(locks))
    else:
        zeilen.append("Lock-Dateien: nicht gezaehlt (keine Aussage dazu)")

    zeilen.append(ANWEISUNG)
    return "\n".join(zeilen)
