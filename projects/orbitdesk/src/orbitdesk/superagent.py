"""Superagent-Router (W5, Issue #420, Teil von #383): Orbi gibt einen Auftrag an den Harness mit Kapazität.

Reihenfolge: zuerst der Master des Themas (sofern ein Harness fest gesetzt ist), danach die Kaskadenkette aus der
Matrix (Standard `claude -> codex -> agy -> hermes`). Gewählt wird der erste Harness mit Zustand `frei` (frische
Messung, fail-closed wie die Kaskade) **und** einem an das Thema gebundenen Chat. Sensible Themen bleiben exklusiv
bei Hermes: Hier delegiert Orbi nie. Das Modul wählt nur aus; gesendet wird im Orbi-Planer erst nach „ja“.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Mapping

from . import chat_inspektor, kaskade, matrix_konfiguration, modi

HARNESSES = ("claude", "codex", "agy", "hermes")
ANZEIGE = {"claude": "Claude", "codex": "Codex", "agy": "Antigravity", "hermes": "Hermes"}


@dataclass(frozen=True)
class Wahl:
    harness: str | None            # gewählter Harness oder None (dann nichts senden)
    sitzung: str | None
    grund: str
    lage: dict[str, str] = field(default_factory=dict)   # Harness -> Zustand (frei | limit | unbekannt)


def reihenfolge(thema: str, *, master: str | None = None, kette: tuple[str, ...] | list[str] | None = None) -> list[str]:
    """Master zuerst (wenn fest gesetzt), dann die Kaskadenkette ohne Doppelungen."""
    master = modi.profil(thema).master if master is None else master
    kette = matrix_konfiguration.kaskade_reihenfolge(thema) if kette is None else kette
    erst = [master] if master in HARNESSES else []
    return erst + [h for h in kette if h in HARNESSES and h not in erst]


def _lage_text(staende: Mapping[str, kaskade.HarnessStand], namen: list[str]) -> str:
    teile = []
    for h in namen:
        st = staende.get(h)
        if st is None:
            continue
        prozent = f" ({st.max_prozent:.0f} % verbraucht)" if st.max_prozent is not None else ""
        teile.append(f"{ANZEIGE.get(h, h)} {st.zustand}{prozent}")
    return ", ".join(teile)


def ziel_waehlen(
    thema: str,
    *,
    staende: Mapping[str, kaskade.HarnessStand] | None = None,
    master: str | None = None,
    kette: tuple[str, ...] | list[str] | None = None,
    bindung: Callable[[str], tuple[str, str] | None] | None = None,
) -> Wahl:
    """Wählt den Harness für einen Auftrag zu `thema` (siehe Moduldoku). Wirft nicht bei fehlenden Chats."""
    if chat_inspektor.ist_sensibles_thema(thema):
        return Wahl(None, None, f"{thema} ist sensibel – Aufträge bleiben exklusiv bei Hermes, Orbi delegiert hier nicht")
    master = modi.profil(thema).master if master is None else master
    namen = reihenfolge(thema, master=master, kette=kette)
    staende = kaskade.alle_verfuegbarkeiten(thema=thema) if staende is None else staende
    bindung = bindung or (lambda h: chat_inspektor.gebundene_sitzung(thema, harness=h))
    lage = {h: staende[h].zustand for h in namen if h in staende}
    ohne_chat: list[str] = []
    for h in namen:
        st = staende.get(h)
        if st is None or st.zustand != kaskade.FREI:
            continue
        gebunden = bindung(h)
        if gebunden is None:
            ohne_chat.append(ANZEIGE.get(h, h))
            continue
        vorrang = "Master" if h == master else "nächster freier Harness"
        return Wahl(gebunden[0], gebunden[1], f"{ANZEIGE.get(h, h)} ({vorrang}); Lage: {_lage_text(staende, namen)}", lage)
    grund = "kein Harness mit freier Kapazität und gebundenem Chat"
    if ohne_chat:
        grund += f" (frei, aber ohne Chat zu {thema}: {', '.join(ohne_chat)})"
    return Wahl(None, None, f"{grund}; Lage: {_lage_text(staende, namen)}", lage)

