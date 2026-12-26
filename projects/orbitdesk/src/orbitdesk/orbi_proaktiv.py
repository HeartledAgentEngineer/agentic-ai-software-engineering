"""Orbi meldet sich proaktiv (W6, Issue #421, Teil von #383; Vorbild Claude Duet).

`hinweise()` sammelt, was Robin wissen sollte, ohne dass er fragt:

* Harness im Limit, nahe der Kaskadenschwelle oder ohne frische Messung (dann übergibt die Kaskade nicht),
* gebundene Chats, die fertig sind oder auf eine Rückfrage warten (sensible Themen nur als „wartet auf dich“),
* offene Pull Requests, die keine Entwürfe sind.

Jeder Hinweis hat eine stabile `kennung`, damit Leitwarte und Handy nur Neues hervorheben. Eine Quelle, die
scheitert, fällt still weg und steht in `fehler`; es wird nichts ausgeführt.
"""
from __future__ import annotations

import hashlib
from datetime import datetime
from typing import Any, Callable, Mapping

ANZEIGE = {"claude": "Claude", "codex": "Codex", "agy": "Antigravity", "hermes": "Hermes"}
NAHE_PUNKTE = 15          # „nahe am Limit“: so viele Prozentpunkte unter der Kaskadenschwelle
MAX_HINWEISE = 20


def _kennung(*teile: Any) -> str:
    return hashlib.sha1("|".join(str(t) for t in teile).encode("utf-8")).hexdigest()[:12]


def _uhr(reset: datetime | None) -> str:
    return f", wieder frei ab {reset.astimezone().strftime('%H:%M')}" if reset else ""


def harness_hinweise(staende: Mapping[str, Any], schwelle: float) -> list[dict[str, Any]]:
    aus: list[dict[str, Any]] = []
    for h, st in staende.items():
        name = ANZEIGE.get(h, h)
        prozent = st.max_prozent
        if st.zustand == "limit":
            text = f"{name} ist im Limit" + (f" ({prozent:.0f} %)" if prozent is not None else "") + _uhr(st.reset) + "."
            aus.append({"art": "limit", "stufe": 2, "text": text, "kennung": _kennung("limit", h, st.reset)})
        elif st.zustand == "frei" and prozent is not None and prozent >= schwelle - NAHE_PUNKTE:
            aus.append({"art": "limit_nah", "stufe": 1, "kennung": _kennung("nah", h, int(prozent // 5)),
                        "text": f"{name} steht bei {prozent:.0f} % – ab {schwelle:.0f} % übergibt die Kaskade."})
        elif st.zustand == "unbekannt" and h == "claude":
            aus.append({"art": "messung", "stufe": 2, "kennung": _kennung("messung", h, st.grund),
                        "text": f"Claude wird nicht gemessen ({st.grund}) – so übergibt die Kaskade nicht automatisch."})
    return aus


def chat_hinweise(wartende: list[str]) -> list[dict[str, Any]]:
    """Rückfragen und „wartet auf dich“ (Stufe 1) vor reinen Fertig-Meldungen (Stufe 0)."""
    return [{"art": "chat", "stufe": 1 if ("Rückfrage" in w or "wartet auf dich" in w) else 0, "text": w,
             "kennung": _kennung("chat", w)} for w in wartende]


def _github_link(wert: Any) -> str:
    """Nur echte GitHub-Links durchreichen (die Leitwarte setzt sie als `href`)."""
    url = str(wert or "")
    return url if url.startswith("https://github.com/") else ""


def pr_hinweise(prs: list[dict[str, Any]], landungen: Mapping[str, Any] | None = None) -> list[dict[str, Any]]:
    """Je Pull Request, Commit und Zustand genau ein Hinweis (#432). Laufende Prüfungen und Entwürfe melden nichts."""
    from . import landung, leitwarte_daten
    liste = []
    for p in prs:
        zustand, wache = leitwarte_daten.landezustand(p), (landungen or {}).get(str(p.get("nummer"))) or {}
        if zustand not in landung.ANZEIGE or zustand == "entwurf":
            continue
        klemmt = wache.get("phase") in ("schweigt", "ungeklaert")
        lage = wache["text"] if klemmt else landung.ANZEIGE[zustand]
        liste.append({"art": "pr", "stufe": 2 if klemmt else 1, "text": f"PR #{p.get('nummer')}: {lage}. {p.get('titel', '')}",
                      "link": _github_link(p.get("url")),
                      "kennung": _kennung("pr", p.get("nummer"), p.get("oid"), zustand, wache.get("phase") if klemmt else "")})
    return liste


def _standard_landungen() -> dict[str, Any]:
    from . import landung
    try:
        return landung.status()
    except (OSError, landung.projekt_folge.sqlite3.Error):
        return {}


def _standard_staende() -> tuple[Mapping[str, Any], float]:
    from . import anzeige, kaskade
    return kaskade.alle_verfuegbarkeiten(), float(anzeige.schwelle())


def _standard_wartende() -> list[str]:
    from . import sprach_zentrale
    return sprach_zentrale.wartende_chats()


def _standard_prs() -> list[dict[str, Any]]:
    from . import leitwarte_daten
    return leitwarte_daten.prs_lesen(leitwarte_daten.repo_wurzel())


def hinweise(
    *,
    staende_fn: Callable[[], tuple[Mapping[str, Any], float]] = _standard_staende,
    wartende_fn: Callable[[], list[str]] = _standard_wartende,
    prs_fn: Callable[[], list[dict[str, Any]]] = _standard_prs,
    landungen_fn: Callable[[], Mapping[str, Any]] = _standard_landungen,
) -> dict[str, Any]:
    """Alle Hinweise, wichtigste zuerst (`stufe` 2 vor 1), höchstens `MAX_HINWEISE`."""
    liste: list[dict[str, Any]] = []
    fehler: dict[str, str] = {}
    quellen: list[tuple[str, Callable[[], list[dict[str, Any]]]]] = [
        ("harness", lambda: harness_hinweise(*staende_fn())),
        ("chats", lambda: chat_hinweise(wartende_fn())),
        ("prs", lambda: pr_hinweise(prs_fn(), landungen_fn())),
    ]
    for name, fn in quellen:
        try:
            liste.extend(fn())
        except Exception as fehler_obj:  # noqa: BLE001 - eine Quelle darf die anderen nicht verdecken
            fehler[name] = type(fehler_obj).__name__
    liste.sort(key=lambda h: -int(h.get("stufe", 1)))
    return {"hinweise": liste[:MAX_HINWEISE], "fehler": fehler}
