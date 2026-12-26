"""Orbi Sprach-Sortierer & Multi-Harness-Verteiler (Meilenstein M5a).

Zerlegt eine freie Sprachansage (~30 Sekunden mit mehreren gemischten Projektwünschen,
neuen Goals oder Rückmeldungen) in einzelne, streng validierte Vorschläge:
- `goal_setzen`: neues oder aktualisiertes Goal (`ziele.py`)
- `auftrag_an_chat`: gezielter Auftrag an den aktiven/freien Harness-Chat (`chat_nachricht.senden`)
- `unklar`: kein eindeutiges bekanntes Thema gefunden → Rückfrage statt Raten

Sicherheits- und Datenschutzgrenzen (fail-closed, Plan M5 Fassung 2):
- Harte Grenzen: max. 4000 Zeichen pro Ansage, max. 10 Vorschläge pro Lauf, Kontrollzeichen- und
  Secret-Filter über `entscheidungen._text_pruefen`.
- Sensible Themen/Kontexte (`chat_inspektor.ist_sensibles_thema` / `_ist_sensibler_kontext`) werden
  bei `erlaube_sensibel=False` (Standard für externe/MCP/HTTP-Kanäle) sofort abgelehnt; selbst bei
  `erlaube_sensibel=True` (nur lokal bei Hermes) ist das Ziel-Harness hart auf `"hermes"` gepinnt.
- Optionale LLM-Vorsortierung (`zerlegen_fn`) wird streng als unvertrauenswürdiger Vorschlag behandelt
  und durchläuft exakt dieselbe Allowlist- und Schema-Prüfung.
- `vorschlag_ausfuehren(..., bestaetigt=False)` bricht immer fail-closed ab – ohne ausdrückliche
  menschliche Bestätigung wird weder ein Goal geschrieben noch ein Chat geweckt.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable

from . import chat_inspektor, chat_nachricht, entscheidungen, kaskade, modi, orbi_planer, paare, ziele

MAX_ANSAGE_ZEICHEN = 4000
MAX_ELEMENTE = 10
ERLAUBTE_TYPEN: tuple[str, ...] = ("goal_setzen", "auftrag_an_chat", "unklar")

_SATZ_TRENNER = re.compile(r"(?:[.!?;]+|\n+|\b(?:außerdem|und dann|als nächstes|zweitens|drittens)\b)", re.IGNORECASE)
_GOAL_SIGNAL = re.compile(r"\b(goal|ziel|meilenstein|diese woche|fertigstellen)\b", re.IGNORECASE)


class SortierFehler(Exception):
    """Validierungs-, Quoten- oder Datenschutzfehler im Orbi-Sprachsortierer."""


@dataclass(frozen=True)
class SortierVorschlag:
    typ: str                           # "goal_setzen" | "auftrag_an_chat" | "unklar"
    thema: str | None
    ziel_harness: str | None
    titel: str
    inhalt: str
    original_satz: str
    risiko: str = "Gering"

    def als_dict(self) -> dict[str, Any]:
        return {
            "typ": self.typ,
            "thema": self.thema,
            "ziel_harness": self.ziel_harness,
            "titel": self.titel,
            "inhalt": self.inhalt,
            "risiko": self.risiko,
        }


def _normalisiere(text: str) -> str:
    sauber = text.strip().lower().replace("_", "-").replace(" ", "-")
    return re.sub(r"-+", "-", sauber)


def _bekannte_themen_laden(bekannte_themen: Iterable[str] | None = None) -> set[str]:
    if bekannte_themen is not None:
        if isinstance(bekannte_themen, str):
            return {_normalisiere(bekannte_themen)} if bekannte_themen.strip() else set()
        return {_normalisiere(t) for t in bekannte_themen if isinstance(t, str) and t.strip()}
    namen: set[str] = set()
    try:
        for p in paare.lesen():
            namen.add(_normalisiere(p.thema))
    except Exception:  # noqa: BLE001
        pass
    try:
        for t in modi.lesen():
            namen.add(_normalisiere(t))
    except Exception:  # noqa: BLE001
        pass
    return namen


def _thema_im_satz_finden(satz: str, bekannte: set[str]) -> str | None:
    """Löst ein Thema deterministisch gegen bekannte Themen und feste Aliasse auf (niemals Raten)."""
    klein = satz.lower()
    treffer: set[str] = set()
    for alias, ziel in orbi_planer.THEMA_ALIASSE.items():
        if ziel not in bekannte:
            continue
        muster = re.escape(alias).replace(r"\-", r"[\s\-_]*")
        if re.search(rf"(?<![a-z0-9]){muster}(?![a-z0-9])", klein):
            treffer.add(ziel)
    for thema in sorted(bekannte):
        muster = re.escape(thema).replace(r"\-", r"[\s\-_]*")
        if re.search(rf"(?<![a-z0-9]){muster}(?![a-z0-9])", klein):
            treffer.add(thema)
    if len(treffer) == 1:
        return next(iter(treffer))
    return None


def _ziel_harness_waehlen(
    thema: str,
    *,
    verfuegbarkeit_fn: Callable[[], dict[str, Any]] | None = None,
) -> str | None:
    """Wählt das Ziel-Harness; sensible Themen sind hart auf `hermes` gepinnt."""
    if chat_inspektor.ist_sensibles_thema(thema):
        return "hermes"
    try:
        prof = modi.profil(thema)
        if prof.master in ("claude", "codex", "agy", "hermes"):
            return prof.master
    except Exception:  # noqa: BLE001
        pass
    try:
        verf = (verfuegbarkeit_fn or kaskade.alle_verfuegbarkeiten)()
        for h in ("claude", "codex", "agy", "hermes"):
            st = verf.get(h)
            status_wert = getattr(st, "status", None) if st is not None else None
            if status_wert == kaskade.FREI or st == "frei":
                return h
    except Exception:  # noqa: BLE001
        pass
    return "agy"


def _roh_element_validieren(
    roh: object,
    bekannte: set[str],
    *,
    erlaube_sensibel: bool,
    verfuegbarkeit_fn: Callable[[], dict[str, Any]] | None,
) -> SortierVorschlag:
    if not isinstance(roh, dict):
        raise SortierFehler("Vorsortiertes Element muss ein Objekt sein.")
    typ = roh.get("typ")
    if typ not in ERLAUBTE_TYPEN:
        raise SortierFehler(f"Unbekannter Vorschlagstyp: {typ!r}")
    try:
        inhalt = entscheidungen._text_pruefen("inhalt", roh.get("inhalt", ""), max_len=entscheidungen.MAX_TEXT_LANG)
        orig_roh = roh.get("original_satz")
        original = entscheidungen._text_pruefen(
            "original_satz", inhalt if orig_roh is None else orig_roh, max_len=entscheidungen.MAX_TEXT_LANG
        )
        titel_roh = roh.get("titel")
        titel = entscheidungen._text_pruefen(
            "titel", inhalt[:80] if titel_roh is None else titel_roh, max_len=entscheidungen.MAX_TEXT_KURZ
        )
    except entscheidungen.EntscheidungFehler as fehler:
        raise SortierFehler(str(fehler)) from fehler

    if not erlaube_sensibel and (
        chat_inspektor._ist_sensibler_kontext(inhalt) or chat_inspektor._ist_sensibler_kontext(original)
    ):
        raise SortierFehler("Sensibler Kontext im Vorschlagsinhalt erkannt – über diesen Kanal gesperrt.")

    thema_roh = roh.get("thema")
    thema: str | None = None
    if isinstance(thema_roh, str) and thema_roh.strip():
        norm = _normalisiere(thema_roh)
        norm = orbi_planer.THEMA_ALIASSE.get(norm, norm)
        if norm in bekannte:
            thema = norm
    if thema is None:
        thema = _thema_im_satz_finden(original, bekannte)

    if thema is not None and chat_inspektor.ist_sensibles_thema(thema) and not erlaube_sensibel:
        raise SortierFehler(f"Sensibles Thema '{thema}' ist über diesen Kanal gesperrt (nur lokal bei Hermes).")

    if thema is None:
        return SortierVorschlag(
            typ="unklar",
            thema=None,
            ziel_harness=None,
            titel="Thema unklar – Rückfrage nötig",
            inhalt=inhalt,
            original_satz=original,
            risiko="Keins",
        )
    ziel = _ziel_harness_waehlen(thema, verfuegbarkeit_fn=verfuegbarkeit_fn)
    risiko = "Mittel" if typ == "goal_setzen" else "Gering"
    return SortierVorschlag(
        typ=typ,
        thema=thema,
        ziel_harness=ziel,
        titel=titel,
        inhalt=inhalt,
        original_satz=original,
        risiko=risiko,
    )


def sortieren(
    text: str,
    *,
    bekannte_themen: Iterable[str] | None = None,
    zerlegen_fn: Callable[[str], list[dict[str, Any]]] | None = None,
    verfuegbarkeit_fn: Callable[[], dict[str, Any]] | None = None,
    erlaube_sensibel: bool = False,
) -> list[SortierVorschlag]:
    """Zerlegt eine gemischte Sprachansage in bis zu `MAX_ELEMENTE` validierte Vorschläge."""
    try:
        sauber = entscheidungen._text_pruefen("ansage", text, max_len=MAX_ANSAGE_ZEICHEN)
    except entscheidungen.EntscheidungFehler as fehler:
        raise SortierFehler(str(fehler)) from fehler

    if not erlaube_sensibel and chat_inspektor._ist_sensibler_kontext(sauber):
        raise SortierFehler("Sensibler Kontext erkannt – über diesen Kanal gesperrt (nur lokal bei Hermes).")

    bekannte = _bekannte_themen_laden(bekannte_themen)
    roh_liste: list[dict[str, Any]] = []
    if zerlegen_fn is not None:
        try:
            ergebnis = zerlegen_fn(sauber)
        except Exception as fehler:  # noqa: BLE001 - unvertrauenswürdige LLM-Funktion kapseln
            raise SortierFehler(f"Vorsortierung fehlgeschlagen ({type(fehler).__name__}).") from fehler
        if not isinstance(ergebnis, list):
            raise SortierFehler("zerlegen_fn muss eine Liste liefern.")
        roh_liste = ergebnis
    else:
        for teil in _SATZ_TRENNER.split(sauber):
            satz = teil.strip(" ,:-")
            if len(satz) < 4:
                continue
            typ = "goal_setzen" if _GOAL_SIGNAL.search(satz) else "auftrag_an_chat"
            roh_liste.append({"typ": typ, "inhalt": satz, "original_satz": satz})

    if not roh_liste:
        raise SortierFehler("Keine verwertbaren Aufgaben in der Sprachansage gefunden.")
    if len(roh_liste) > MAX_ELEMENTE:
        raise SortierFehler(f"Höchstens {MAX_ELEMENTE} Vorschläge pro Sprachansage erlaubt.")

    return [
        _roh_element_validieren(
            eintrag,
            bekannte,
            erlaube_sensibel=erlaube_sensibel,
            verfuegbarkeit_fn=verfuegbarkeit_fn,
        )
        for eintrag in roh_liste
    ]


def als_entscheidungskarten(
    vorschlaege: Iterable[SortierVorschlag],
    *,
    erlaube_sensibel: bool = False,
    pfad: Path | None = None,
) -> dict[str, Any]:
    """Legt sortierte Vorschläge als geprüfte Karten im Decision Deck ab (führt nichts aus!)."""
    angelegt: list[dict[str, Any]] = []
    unklar: list[dict[str, Any]] = []
    for v in vorschlaege:
        if v.typ == "unklar" or not v.thema:
            unklar.append(v.als_dict())
            continue
        kategorie = "goal_vorschlag" if v.typ == "goal_setzen" else "vorschlag"
        was_text = f"[{v.typ}] {v.titel}"
        warum_text = f"Aus Sprachansage sortiert für Thema '{v.thema}' (Ziel-Harness: {v.ziel_harness or 'offen'})."
        unv_text = "Bis zu deiner Freigabe im Decision Deck wird weder ein Goal geändert noch ein Chat geweckt."
        karte, token = entscheidungen.einreichen(
            thema=v.thema,
            was=was_text[: entscheidungen.MAX_TEXT_KURZ],
            warum=warum_text,
            unveraendert=unv_text,
            risiko=v.risiko if v.risiko in entscheidungen.RISIKEN else "Gering",
            vorschlag=v.inhalt[: entscheidungen.MAX_TEXT_LANG],
            kategorie=kategorie,
            absender_werkzeug=v.ziel_harness if v.ziel_harness in entscheidungen.ABSENDER_WERKZEUGE else None,
            erlaube_sensibel=erlaube_sensibel,
            pfad=pfad,
        )
        angelegt.append({
            "karte_id": karte.karte_id,
            "thema": karte.thema,
            "typ": v.typ,
            "ziel_harness": v.ziel_harness,
            "abruf_token": token,
        })
    return {"karten": angelegt, "unklar": unklar}


def vorschlag_ausfuehren(
    vorschlag: SortierVorschlag,
    *,
    bestaetigt: bool = False,
    ziel_chat_fn=None,
    senden_fn=None,
) -> dict[str, Any]:
    """Führt genau einen lokal bestätigten Vorschlag aus (ohne `bestaetigt=True` immer fail-closed)."""
    if not bestaetigt:
        raise SortierFehler("Ausführung ohne ausdrückliche Freigabe von Robin gesperrt.")
    if vorschlag.typ == "unklar" or not vorschlag.thema:
        return {"ok": False, "status": "unklar", "meldung": "Thema ist unklar – keine Aktion ausgeführt."}

    thema = vorschlag.thema
    inhalt = entscheidungen._text_pruefen("inhalt", vorschlag.inhalt, max_len=entscheidungen.MAX_TEXT_LANG)

    if vorschlag.typ == "goal_setzen":
        alt = ziele.goal_lesen(thema)
        neu = ziele.goal_anlegen_oder_aktualisieren(
            thema,
            titel=vorschlag.titel[:120],
            zieltext=inhalt,
            naechster_schritt=inhalt[:200],
            status=alt.status if alt else ziele.STATUS_IN_ARBEIT,
        )
        return {"ok": True, "status": "goal_gespeichert", "thema": thema, "revision": neu.revision}

    # auftrag_an_chat: sensible Themen strikt auf hermes festnageln!
    ziel_harness = "hermes" if chat_inspektor.ist_sensibles_thema(thema) else (vorschlag.ziel_harness or "agy")
    try:
        ziel = (ziel_chat_fn or kaskade.ziel_chat_fuer)(thema, ziel_harness)
    except Exception as fehler:  # noqa: BLE001 - sauberes Fehlerergebnis
        return {
            "ok": False,
            "status": "fehler",
            "thema": thema,
            "ziel_harness": ziel_harness,
            "meldung": f"Zielchat konnte nicht aufgelöst werden ({type(fehler).__name__}).",
        }
    if not ziel or not isinstance(ziel, dict) or not ziel.get("kennung"):
        return {
            "ok": False,
            "status": "kein_zielchat",
            "thema": thema,
            "ziel_harness": ziel_harness,
            "meldung": f"Kein bestätigter {ziel_harness}-Zielchat für '{thema}' gebunden.",
        }
    try:
        erg = (senden_fn or chat_nachricht.senden)(
            str(ziel.get("werkzeug") or ziel_harness),
            str(ziel["kennung"]),
            thema,
            f"Orbi-Delegation ({thema}): {inhalt}",
        )
    except Exception as fehler:  # noqa: BLE001 - sauberes Fehlerergebnis
        return {
            "ok": False,
            "status": "fehler",
            "thema": thema,
            "ziel_harness": ziel_harness,
            "meldung": f"Versand fehlgeschlagen ({type(fehler).__name__}).",
        }
    if isinstance(erg, dict):
        return {
            "ok": bool(erg.get("ok", False)),
            "status": str(erg.get("status", "unbekannt")),
            "thema": thema,
            "ziel_harness": ziel_harness,
            "meldung": str(erg.get("meldung", "")),
        }
    return {
        "ok": bool(getattr(erg, "ok", False)),
        "status": str(getattr(erg, "status", "unbekannt")),
        "thema": thema,
        "ziel_harness": ziel_harness,
        "meldung": str(getattr(erg, "meldung", "")),
    }
