"""Entscheidungskarten-Speicher („Decision Deck“ / Tinder-Prinzip, Meilenstein M3).

Speichert offene und entschiedene Karten atomar in `<daten_ordner>/entscheidungen.json`
(rein lokales Benutzerprofil, außerhalb synchronisierter Workspaces) unter der OS-weiten
Prozesssperre `zustand.sperre()`.

Sicherheits- und Datenschutzgrenzen (fail-closed):
- Sensible Themen (`chat_inspektor.ist_sensibles_thema`) werden beim Lesen (`offene_lesen`, `finden`)
  standardmäßig ausgeschlossen (`inkl_sensibel=False`) und beim Einreichen standardmäßig abgelehnt
  (`erlaube_sensibel=False`) – unabhängig vom selbstdeklarierten Feld `absender_werkzeug`.
- In `entscheidungen.json` werden niemals Chat-Kennungen gespeichert; `antwort_zustellen` löst
  den Zielchat ausschließlich serverseitig über bestätigte Bindungen (`kaskade.ziel_chat_fuer`) auf.
- Jede Karte erhält beim Einreichen ein 256-Bit-`abruf_token` (`secrets.token_urlsafe(32)`), das
  nur einmalig zurückgegeben und in `entscheidungen.json` ausschließlich als SHA-256-Hash
  (`abruf_token_hash`) gespeichert wird; `als_oeffentliches_dict()` schließt den Hash strikt aus.
- `kontext_ref_ist_sicherer_link` erlaubt klickbare Links ausschließlich für `https` mit
  `hostname == "github.com"`.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import time
import uuid
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from . import chat_inspektor, chat_nachricht, kaskade, paare, signale, zustand

RISIKEN: tuple[str, ...] = ("Keins", "Gering", "Mittel", "Hoch")
KATEGORIEN: tuple[str, ...] = ("frage", "vorschlag", "pr_bereit", "uebergabe", "goal_vorschlag")
ENTSCHEIDUNGEN: tuple[str, ...] = ("ja", "nein", "anders")
ABSENDER_WERKZEUGE: tuple[str, ...] = ("claude", "codex", "agy", "hermes")

MAX_OFFEN_JE_THEMA = 20
MAX_OFFEN_GESAMT = 100
MAX_TEXT_KURZ = 400
MAX_TEXT_LANG = 1200
MAX_KONTEXT_REF = 300
MAX_FEEDBACK = 1000

_KONTROLLZEICHEN = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_SECRET_MUSTER: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bsk-[A-Za-z0-9]{20,}"),
    re.compile(r"\bghp_[A-Za-z0-9]{20,}"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"\bAIza[0-9A-Za-z\-_]{20,}"),
    re.compile(r"BEGIN\s+(?:[A-Z0-9 ]+\s+)?PRIVATE KEY"),
)


class EntscheidungFehler(Exception):
    """Ungültige Eingabe, Sperr- oder Datenschutzverstoß bei Entscheidungskarten."""


@dataclass(frozen=True)
class Entscheidungskarte:
    karte_id: str
    thema: str
    kategorie: str
    risiko: str
    was: str
    warum: str
    unveraendert: str
    vorschlag: str
    kontext_ref: str = ""
    absender_werkzeug: str | None = None
    status: str = "offen"                  # "offen" | "entschieden"
    entscheidung: str | None = None        # None | "ja" | "nein" | "anders"
    feedback: str = ""
    angelegt_zeit: str = ""
    entschieden_zeit: str = ""
    sortier_schluessel: str = ""           # ISO-Zeit; wird bei `spaeter` ans Ende geschoben
    abruf_token_hash: str = ""             # SHA-256-Hex; niemals in öffentlichen Ansichten!

    def als_speicher_dict(self) -> dict[str, Any]:
        return {
            "karte_id": self.karte_id,
            "thema": self.thema,
            "kategorie": self.kategorie,
            "risiko": self.risiko,
            "was": self.was,
            "warum": self.warum,
            "unveraendert": self.unveraendert,
            "vorschlag": self.vorschlag,
            "kontext_ref": self.kontext_ref,
            "absender_werkzeug": self.absender_werkzeug,
            "status": self.status,
            "entscheidung": self.entscheidung,
            "feedback": self.feedback,
            "angelegt_zeit": self.angelegt_zeit,
            "entschieden_zeit": self.entschieden_zeit,
            "sortier_schluessel": self.sortier_schluessel,
            "abruf_token_hash": self.abruf_token_hash,
        }

    def als_oeffentliches_dict(self) -> dict[str, Any]:
        """Serialisierung für UI, CLI und API – schließt `abruf_token_hash` strikt aus."""
        daten = self.als_speicher_dict()
        daten.pop("abruf_token_hash", None)
        return daten


def datei() -> Path:
    return signale.daten_ordner() / "entscheidungen.json"


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _iso_utc(jetzt: datetime | None) -> str:
    """Formatiert einen Zeitpunkt als UTC-ISO-String; naive datetime-Werte gelten als UTC."""
    wert = datetime.now(timezone.utc) if jetzt is None else jetzt
    if wert.tzinfo is None:
        wert = wert.replace(tzinfo=timezone.utc)
    else:
        wert = wert.astimezone(timezone.utc)
    return wert.isoformat()


def kontext_ref_ist_sicherer_link(ref: str) -> bool:
    """True nur für reine `https://github.com/...`-URLs ohne Backslash, Userinfo oder Port."""
    if not isinstance(ref, str):
        return False
    text = ref.strip()
    if not text or "\\" in text or any(ch.isspace() for ch in text) or _KONTROLLZEICHEN.search(text):
        return False
    try:
        parsed = urlparse(text)
    except ValueError:
        return False
    if parsed.scheme != "https":
        return False
    if parsed.username is not None or parsed.password is not None:
        return False
    if parsed.netloc.lower() != "github.com":
        return False
    return parsed.path.startswith("/") and len(parsed.path) > 1


def _text_pruefen(feld: str, wert: object, *, max_len: int, pflicht: bool = True) -> str:
    if not isinstance(wert, str):
        raise EntscheidungFehler(f"Feld '{feld}' muss ein Text sein.")
    sauber = wert.strip()
    if pflicht and not sauber:
        raise EntscheidungFehler(f"Feld '{feld}' darf nicht leer sein.")
    if len(sauber) > max_len:
        raise EntscheidungFehler(f"Feld '{feld}' überschreitet das Limit von {max_len} Zeichen.")
    if _KONTROLLZEICHEN.search(sauber):
        raise EntscheidungFehler(f"Feld '{feld}' enthält unzulässige Kontrollzeichen.")
    for muster in _SECRET_MUSTER:
        if muster.search(sauber):
            raise EntscheidungFehler(f"Feld '{feld}' enthält ein verdächtiges Schlüssel-/Secret-Muster (abgelehnt).")
    return sauber


def atomar_schreiben(pfad: Path, inhalt: str, *, versuche: int = 5) -> None:
    """Atomares Schreiben mit kurzem Retry-Backoff bei transientem Windows-`PermissionError`."""
    if versuche < 1:
        raise ValueError("versuche muss mindestens 1 sein.")
    pfad.parent.mkdir(parents=True, exist_ok=True)
    tmp = pfad.with_name(f".{pfad.name}.{os.getpid()}.{uuid.uuid4().hex[:8]}.tmp")
    try:
        with tmp.open("w", encoding="utf-8", newline="\n") as f:
            f.write(inhalt)
            f.flush()
            os.fsync(f.fileno())
        for i in range(versuche):
            try:
                os.replace(tmp, pfad)
                return
            except PermissionError:
                if i == versuche - 1:
                    raise
                time.sleep(0.03 * (i + 1))
    finally:
        try:
            if tmp.exists():
                tmp.unlink()
        except OSError:
            pass


def _karte_aus_dict(roh: object) -> Entscheidungskarte | None:
    if not isinstance(roh, dict):
        return None
    try:
        pflichtfelder = (
            roh["karte_id"],
            roh["thema"],
            roh["kategorie"],
            roh["risiko"],
            roh["was"],
            roh["warum"],
            roh["unveraendert"],
            roh["vorschlag"],
        )
    except KeyError:
        return None
    if not all(isinstance(v, str) for v in pflichtfelder):
        return None
    karte_id, thema, kategorie, risiko, was, warum, unveraendert, vorschlag = pflichtfelder
    if not karte_id or kategorie not in KATEGORIEN or risiko not in RISIKEN:
        return None
    absender = roh.get("absender_werkzeug")
    if not isinstance(absender, str) or absender not in ABSENDER_WERKZEUGE:
        absender = None
    status = roh.get("status", "offen")
    if not isinstance(status, str) or status not in ("offen", "entschieden"):
        status = "offen"
    entscheidung = roh.get("entscheidung")
    if not isinstance(entscheidung, str) or entscheidung not in ENTSCHEIDUNGEN:
        entscheidung = None
    if status == "entschieden" and entscheidung is None:
        status = "offen"

    def _opt_str(wert: object) -> str:
        return wert if isinstance(wert, str) else ""

    angelegt = _opt_str(roh.get("angelegt_zeit"))
    sortier = _opt_str(roh.get("sortier_schluessel")) or angelegt
    return Entscheidungskarte(
        karte_id=karte_id,
        thema=thema,
        kategorie=kategorie,
        risiko=risiko,
        was=was,
        warum=warum,
        unveraendert=unveraendert,
        vorschlag=vorschlag,
        kontext_ref=_opt_str(roh.get("kontext_ref")),
        absender_werkzeug=absender,
        status=status,
        entscheidung=entscheidung,
        feedback=_opt_str(roh.get("feedback")),
        angelegt_zeit=angelegt,
        entschieden_zeit=_opt_str(roh.get("entschieden_zeit")),
        sortier_schluessel=sortier,
        abruf_token_hash=_opt_str(roh.get("abruf_token_hash")),
    )


def _alle_lesen_roh(pfad: Path | None = None) -> list[Entscheidungskarte]:
    ziel = pfad or datei()
    try:
        roh = json.loads(ziel.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    eintraege = roh.get("karten") if isinstance(roh, dict) else None
    if not isinstance(eintraege, list):
        return []
    ergebnis: list[Entscheidungskarte] = []
    for item in eintraege:
        karte = _karte_aus_dict(item)
        if karte is not None:
            ergebnis.append(karte)
    return ergebnis


def _alle_schreiben_roh(karten: list[Entscheidungskarte], pfad: Path | None = None) -> None:
    ziel = pfad or datei()
    payload = {"version": 1, "karten": [k.als_speicher_dict() for k in karten]}
    atomar_schreiben(ziel, json.dumps(payload, ensure_ascii=False, indent=2))


def einreichen(
    *,
    thema: str,
    was: str,
    warum: str,
    unveraendert: str,
    risiko: str,
    vorschlag: str,
    kategorie: str = "frage",
    kontext_ref: str = "",
    absender_werkzeug: str | None = None,
    erlaube_sensibel: bool = False,
    jetzt: datetime | None = None,
    pfad: Path | None = None,
) -> tuple[Entscheidungskarte, str]:
    """Reicht eine neue Entscheidungskarte ein und gibt `(karte, abruf_token)` zurück.

    Sensible Themen werden bei `erlaube_sensibel=False` bedingungslos abgelehnt – unabhängig von
    `absender_werkzeug`. `abruf_token` wird einmalig zurückgegeben und nur als SHA-256-Hash gespeichert.
    """
    if not isinstance(thema, str):
        raise EntscheidungFehler("Feld 'thema' muss ein Text sein.")
    try:
        thema_sauber = paare.thema_pruefen(thema.strip().lower())
    except paare.PaarFehler as fehler:
        raise EntscheidungFehler(f"Ungültiges Thema: {fehler}") from fehler
    if chat_inspektor.ist_sensibles_thema(thema_sauber) and not erlaube_sensibel:
        raise EntscheidungFehler(f"Thema '{thema_sauber}' ist sensibel und über diesen Kanal gesperrt.")
    if kategorie not in KATEGORIEN:
        raise EntscheidungFehler(f"Unbekannte Kategorie: {kategorie!r}")
    if risiko not in RISIKEN:
        raise EntscheidungFehler(f"Unbekanntes Risiko: {risiko!r}")
    if absender_werkzeug is not None:
        aw = absender_werkzeug.strip().lower() if isinstance(absender_werkzeug, str) else ""
        if aw not in ABSENDER_WERKZEUGE:
            raise EntscheidungFehler(f"Unbekanntes Absender-Werkzeug: {absender_werkzeug!r}")
        absender_werkzeug = aw

    was_s = _text_pruefen("was", was, max_len=MAX_TEXT_KURZ)
    warum_s = _text_pruefen("warum", warum, max_len=MAX_TEXT_LANG)
    unv_s = _text_pruefen("unveraendert", unveraendert, max_len=MAX_TEXT_LANG)
    vor_s = _text_pruefen("vorschlag", vorschlag, max_len=MAX_TEXT_LANG)
    ref_s = _text_pruefen("kontext_ref", kontext_ref, max_len=MAX_KONTEXT_REF, pflicht=False)

    zeit_iso = _iso_utc(jetzt)
    abruf_token = secrets.token_urlsafe(32)
    karte = Entscheidungskarte(
        karte_id=uuid.uuid4().hex,
        thema=thema_sauber,
        kategorie=kategorie,
        risiko=risiko,
        was=was_s,
        warum=warum_s,
        unveraendert=unv_s,
        vorschlag=vor_s,
        kontext_ref=ref_s,
        absender_werkzeug=absender_werkzeug,
        status="offen",
        entscheidung=None,
        feedback="",
        angelegt_zeit=zeit_iso,
        entschieden_zeit="",
        sortier_schluessel=zeit_iso,
        abruf_token_hash=_token_hash(abruf_token),
    )

    with zustand.sperre():
        karten = _alle_lesen_roh(pfad)
        offene = [k for k in karten if k.status == "offen"]
        if len(offene) >= MAX_OFFEN_GESAMT:
            raise EntscheidungFehler(f"Limit erreicht: höchstens {MAX_OFFEN_GESAMT} offene Karten gesamt erlaubt.")
        offene_thema = sum(1 for k in offene if k.thema == thema_sauber)
        if offene_thema >= MAX_OFFEN_JE_THEMA:
            raise EntscheidungFehler(
                f"Limit erreicht: höchstens {MAX_OFFEN_JE_THEMA} offene Karten für '{thema_sauber}' erlaubt."
            )
        # Gleicher Zeitstempel (Uhr-Auflösung): streng größerer Schlüssel wie in spaeter(), sonst entschiede die
        # zufällige karte_id über die Stapelreihenfolge (#112).
        max_sort = max((k.sortier_schluessel for k in offene), default="")
        if karte.sortier_schluessel <= max_sort:
            karte = replace(karte, sortier_schluessel=max_sort + "~")
        karten.append(karte)
        _alle_schreiben_roh(karten, pfad)

    return karte, abruf_token


def offene_lesen(
    thema: str | None = None,
    *,
    inkl_sensibel: bool = False,
    pfad: Path | None = None,
) -> list[Entscheidungskarte]:
    """Liefert offene Karten in Stapelreihenfolge (`sortier_schluessel`); sensible Themen standardmäßig ausgeblendet."""
    thema_filter: str | None = None
    if thema is not None:
        if not isinstance(thema, str):
            raise EntscheidungFehler("Feld 'thema' muss ein Text sein.")
        thema_filter = thema.strip().lower()
    karten = _alle_lesen_roh(pfad)
    ergebnis = [
        k for k in karten
        if k.status == "offen"
        and (thema_filter is None or k.thema == thema_filter)
        and (inkl_sensibel or not chat_inspektor.ist_sensibles_thema(k.thema))
    ]
    ergebnis.sort(key=lambda k: (k.sortier_schluessel, k.angelegt_zeit, k.karte_id))
    return ergebnis


def finden(
    karte_id: str,
    *,
    inkl_sensibel: bool = False,
    pfad: Path | None = None,
) -> Entscheidungskarte | None:
    """Sucht eine Karte nach `karte_id`; sensible Themen sind bei `inkl_sensibel=False` unsichtbar."""
    for k in _alle_lesen_roh(pfad):
        if k.karte_id == karte_id:
            if not inkl_sensibel and chat_inspektor.ist_sensibles_thema(k.thema):
                return None
            return k
    return None


def status_mit_token(
    karte_id: str,
    abruf_token: str,
    *,
    pfad: Path | None = None,
) -> dict[str, Any] | None:
    """Prüft `abruf_token` konstantzeitig und gibt nur Status/Entscheidung/Feedback zurück (nie sensible Themen)."""
    if not isinstance(karte_id, str) or not karte_id or not isinstance(abruf_token, str) or not abruf_token:
        return None
    karte = finden(karte_id, inkl_sensibel=False, pfad=pfad)
    if karte is None or not karte.abruf_token_hash:
        return None
    erwartet = _token_hash(abruf_token)
    if not hmac.compare_digest(karte.abruf_token_hash, erwartet):
        return None
    return {
        "gefunden": True,
        "karte_id": karte.karte_id,
        "status": karte.status,
        "entscheidung": karte.entscheidung,
        "feedback": karte.feedback,
        "entschieden_zeit": karte.entschieden_zeit,
    }


def antworten(
    karte_id: str,
    entscheidung: str,
    *,
    feedback: str = "",
    inkl_sensibel: bool = False,
    jetzt: datetime | None = None,
    pfad: Path | None = None,
) -> Entscheidungskarte:
    """Entscheidet eine offene Karte (`ja` | `nein` | `anders`); bei `anders` ist `feedback` Pflicht."""
    if entscheidung not in ENTSCHEIDUNGEN:
        raise EntscheidungFehler(f"Ungültige Entscheidung: {entscheidung!r} (erlaubt: ja|nein|anders).")
    fb_s = _text_pruefen("feedback", feedback, max_len=MAX_FEEDBACK, pflicht=(entscheidung == "anders"))
    zeit_iso = _iso_utc(jetzt)

    with zustand.sperre():
        karten = _alle_lesen_roh(pfad)
        for idx, k in enumerate(karten):
            if k.karte_id != karte_id:
                continue
            if not inkl_sensibel and chat_inspektor.ist_sensibles_thema(k.thema):
                raise EntscheidungFehler("Karte nicht gefunden.")
            if k.status != "offen":
                raise EntscheidungFehler(f"Karte '{karte_id}' ist bereits entschieden ({k.entscheidung}).")
            neu = replace(
                k,
                status="entschieden",
                entscheidung=entscheidung,
                feedback=fb_s,
                entschieden_zeit=zeit_iso,
            )
            karten[idx] = neu
            _alle_schreiben_roh(karten, pfad)
            return neu
    raise EntscheidungFehler(f"Karte '{karte_id}' nicht gefunden.")


def spaeter(
    karte_id: str,
    *,
    inkl_sensibel: bool = False,
    jetzt: datetime | None = None,
    pfad: Path | None = None,
) -> Entscheidungskarte:
    """Schiebt eine offene Karte ans Stapelende; lässt `status='offen'` und `entscheidung=None`."""
    zeit_iso = _iso_utc(jetzt)
    with zustand.sperre():
        karten = _alle_lesen_roh(pfad)
        max_sort = max((k.sortier_schluessel for k in karten if k.status == "offen"), default="")
        neu_sort = zeit_iso if zeit_iso > max_sort else max_sort + "~"
        for idx, k in enumerate(karten):
            if k.karte_id != karte_id:
                continue
            if not inkl_sensibel and chat_inspektor.ist_sensibles_thema(k.thema):
                raise EntscheidungFehler("Karte nicht gefunden.")
            if k.status != "offen":
                raise EntscheidungFehler(f"Karte '{karte_id}' ist bereits entschieden.")
            neu = replace(k, status="offen", entscheidung=None, sortier_schluessel=neu_sort)
            karten[idx] = neu
            _alle_schreiben_roh(karten, pfad)
            return neu
    raise EntscheidungFehler(f"Karte '{karte_id}' nicht gefunden.")


def antwort_zustellen(
    karte: Entscheidungskarte,
    *,
    ziel_chat_fn=None,
    senden_fn=None,
) -> chat_nachricht.SendeErgebnis | None:
    """Weckt den wartenden Absender-Chat über die serverseitig bestätigte Themenbindung.

    Ist `karte.absender_werkzeug is None` oder existiert keine bestätigte Themenbindung für dieses
    Werkzeug, wird sauber `None` zurückgegeben (kein Versand, keine Exception).
    """
    if not karte.absender_werkzeug or karte.status != "entschieden" or not karte.entscheidung:
        return None
    ziel = (ziel_chat_fn or kaskade.ziel_chat_fuer)(karte.thema, karte.absender_werkzeug)
    if not ziel or not isinstance(ziel, dict) or not ziel.get("kennung"):
        return None
    werkzeug = str(ziel.get("werkzeug") or karte.absender_werkzeug)
    kennung = str(ziel["kennung"])
    zeilen = [
        f"OrbitDesk-Entscheidung zu '{karte.thema}' ({karte.kategorie}): {karte.entscheidung.upper()}",
        f"Thema/Frage: {karte.was}",
    ]
    if karte.feedback:
        zeilen.append(f"Feedback von Robin: {karte.feedback}")
    nachricht = "\n".join(zeilen)
    return (senden_fn or chat_nachricht.senden)(werkzeug, kennung, karte.thema, nachricht)
