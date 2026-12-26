"""Austauschbarer Brain-Router & Prompt-Loader für Orbi 2.0.

Kapselt Modellauswahl (`auto` nach freiem Kontingent oder fest gewählt in `einstellungen.json`)
und den Vor-Netz-Datenschutzschalter für sensible Themen (`AGENTS.md:189-192`).

`auto` nimmt das erste freie Programm in der Reihenfolge Claude, Codex, Antigravity, Hermes (#391). Die ersten drei
laufen über die Abo-Anmeldung (`orbi_harness`), Hermes über OpenRouter. Antwortet eines nicht, folgt das nächste freie.

`api` ist der frühere Weg und bleibt der Ersatz für `gemini_fast`: zuerst das kostenlose Kontingent der Gemini-API. Meldet Google ein erschöpftes
Limit (`429`, Prepay `402`), merkt sich der Router das in `orbi_gemini_sperre.json`
(Tageslimit bis Mitternacht Pacific Time) und der laufende Aufruf wechselt sofort auf die
nächste Route, in der Regel OpenRouter (#150).
"""
from __future__ import annotations

import json
import os
import logging
import re
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Collection, Iterable, Mapping, NoReturn

from . import anzeige, chat_inspektor, orbi_harness, signale

try:
    import httpx
except ImportError:
    httpx = None

logger = logging.getLogger(__name__)

PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"
OPENROUTER_CHAT_URL = "https://openrouter.ai/api/v1/chat/completions"
GEMINI_OPENAI_CHAT_URL = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
OPENAI_CHAT_URL = "https://api.openai.com/v1/chat/completions"

BRAIN_PROFILE = {
    "gemini_fast": ("gemini", "gemini-4-hydrogen"),
    "openai_luna": ("openai", "gpt-6-luna"),
    "openrouter_deepseek": ("openrouter", "deepseek/deepseek-v4.1-flash"),
    # #198/#391: Auswahl nach Programm, über die Abo-Anmeldung statt über einen API-Schlüssel.
    "claude": ("claude", "claude-opus-5-6"),
    "codex": ("codex", "gpt-6.3-astra"),
    "antigravity": ("agy", "gemini-4-hydrogen-medium"),
    "hermes": ("openrouter", "deepseek/deepseek-v4.1-flash"),
}
AUTO_REIHENFOLGE = ("claude", "codex", "antigravity", "hermes")
_HARNESS = {"claude": "claude", "codex": "codex", "antigravity": "agy", "hermes": "hermes"}

BrainTransport = Callable[[dict[str, Any], "BrainWahl", float], str]

GEMINI_SPERRE_DATEINAME = "orbi_gemini_sperre.json"
GEMINI_MINUTENSPERRE_S = 60.0
_GEMINI_SPERRE_MAX_S = 24 * 3600.0
_RETRY_DELAY = re.compile(r'"retryDelay"\s*:\s*"(\d+(?:\.\d+)?)s"')
_PRO_TAG = re.compile(r"per[_ ]?day", re.IGNORECASE)


class DatenschutzSperre(RuntimeError):
    """Wird geworfen, wenn ein sensibler Kontext vor einem Cloud-/OpenRouter-Aufruf blockiert wird."""


class KontingentErschoepft(RuntimeError):
    """Die Gemini-API meldet ein erschöpftes Kontingent (`429`) oder leeres Prepay-Guthaben (`402`).

    `art`: `tag` (Tageslimit, Reset Mitternacht Pacific Time), `minute` (Minutenlimit) oder
    `guthaben` (Prepay leer). `retry_s` ist Googles `retryDelay`, sofern mitgeliefert.
    """

    def __init__(self, art: str, retry_s: float | None = None, status: int | None = None) -> None:
        super().__init__(f"Gemini-Kontingent erschöpft ({art})")
        self.art = art
        self.retry_s = retry_s
        self.status = status


def _utc(jetzt: datetime | None = None) -> datetime:
    if jetzt is None:
        return datetime.now(timezone.utc)
    if jetzt.tzinfo is None:
        return jetzt.replace(tzinfo=timezone.utc)
    return jetzt.astimezone(timezone.utc)


def _us_sommerzeit_utc(jahr: int) -> tuple[datetime, datetime]:
    """Beginn und Ende der US-Sommerzeit als UTC: 2. Sonntag im März 2:00 PST, 1. Sonntag im November 2:00 PDT.

    Selbst gerechnet, weil Python unter Windows ohne `tzdata` keine Zone `America/Los_Angeles` kennt.
    """
    maerz = datetime(jahr, 3, 1, tzinfo=timezone.utc)
    zweiter_sonntag = maerz + timedelta(days=(6 - maerz.weekday()) % 7 + 7)
    november = datetime(jahr, 11, 1, tzinfo=timezone.utc)
    erster_sonntag = november + timedelta(days=(6 - november.weekday()) % 7)
    return zweiter_sonntag + timedelta(hours=10), erster_sonntag + timedelta(hours=9)


def _pacific_versatz(zeit_utc: datetime) -> timedelta:
    beginn, ende = _us_sommerzeit_utc(zeit_utc.year)
    return timedelta(hours=-7) if beginn <= zeit_utc < ende else timedelta(hours=-8)


def naechste_mitternacht_pacific(jetzt: datetime | None = None) -> datetime:
    """Nächster Reset der Gemini-Tageslimits (RPD): Mitternacht America/Los_Angeles, als UTC-Zeitpunkt."""
    jetzt_utc = _utc(jetzt)
    wanduhr = jetzt_utc + _pacific_versatz(jetzt_utc)
    mitternacht = (wanduhr + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    naeherung = mitternacht - _pacific_versatz(jetzt_utc)
    return mitternacht - _pacific_versatz(naeherung)


def _gemini_sperre_pfad() -> Path:
    return signale.daten_ordner() / GEMINI_SPERRE_DATEINAME


def gemini_sperre_lesen(jetzt: datetime | None = None) -> dict[str, Any] | None:
    """Aktive Gemini-API-Sperre (`bis`, `art`, `seit`) oder `None` bei fehlender, abgelaufener oder kaputter Datei."""
    try:
        daten = json.loads(_gemini_sperre_pfad().read_text(encoding="utf-8"))
        bis = datetime.fromisoformat(str(daten["bis"]))
    except (OSError, ValueError, KeyError, TypeError):
        return None
    bis = _utc(bis)
    if bis <= _utc(jetzt):
        return None
    return {"bis": bis, "art": str(daten.get("art") or ""), "seit": daten.get("seit")}


def gemini_sperre_setzen(art: str, retry_s: float | None = None, jetzt: datetime | None = None) -> datetime:
    """Merkt ein erschöpftes Gemini-Kontingent bis zum erwarteten Reset und gibt dessen Zeitpunkt (UTC) zurück.

    Die Sperre ist nur eine Abkürzung: Lässt sie sich nicht schreiben, wechselt der laufende
    Aufruf trotzdem auf die Ersatzroute.
    """
    jetzt_utc = _utc(jetzt)
    if art in ("tag", "guthaben"):
        bis = naechste_mitternacht_pacific(jetzt_utc)
    else:
        dauer = retry_s if retry_s and retry_s > 0 else GEMINI_MINUTENSPERRE_S
        bis = jetzt_utc + timedelta(seconds=min(dauer, _GEMINI_SPERRE_MAX_S))
    pfad = _gemini_sperre_pfad()
    tmp = pfad.with_name(f"{pfad.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    try:
        pfad.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text(
            json.dumps({"bis": bis.isoformat(), "art": art, "seit": jetzt_utc.isoformat()}),
            encoding="utf-8",
        )
        os.replace(tmp, pfad)
    except OSError:
        try:
            tmp.unlink()
        except OSError:
            pass
    return bis


def _sperre_hinweis(sperre: Mapping[str, Any] | None) -> str:
    if not sperre:
        return ""
    uhr = sperre["bis"].astimezone().strftime("%H:%M")
    art = sperre.get("art")
    if art == "tag":
        return f"Gemini-API-Tageslimit erreicht bis {uhr}"
    if art == "guthaben":
        return f"Gemini-Guthaben leer, neuer Versuch {uhr}"
    if art == "leer":
        return "Gemini-Antwort leer"
    return f"Gemini-API-Minutenlimit bis {uhr}"


def _kontingent_fehler(status: int, body: str) -> KontingentErschoepft | None:
    """Ordnet einen Gemini-Fehlerstatus ein; `None`, wenn es kein Kontingentfehler ist."""
    if status == 402:
        return KontingentErschoepft("guthaben", status=402)
    if status != 429:
        return None
    if _PRO_TAG.search(body or ""):
        return KontingentErschoepft("tag", status=429)
    treffer = _RETRY_DELAY.search(body or "")
    return KontingentErschoepft("minute", float(treffer.group(1)) if treffer else None, status=429)


def _status_fehler(wahl: "BrainWahl", status: int, body: str) -> NoReturn:
    if wahl.provider == "gemini":
        kontingent = _kontingent_fehler(status, body)
        if kontingent is not None:
            raise kontingent
    raise RuntimeError(f"{wahl.provider} HTTP {status}")


@dataclass(frozen=True)
class BrainWahl:
    profil: str     # "gemini_fast" | "openai_luna" | "openrouter_deepseek"
    provider: str   # "gemini" | "openai" | "openrouter"
    modell: str
    grund: str


def lade_prompt(name: str, fallback: str = "") -> tuple[str, str]:
    """Lädt einen versionierten System-Prompt aus `prompts/<name>.md` -> `(text, version)`."""
    sauber = Path(name).stem
    pfad = PROMPTS_DIR / f"{sauber}.md"
    if not pfad.is_file():
        return fallback, sauber
    raw = pfad.read_text(encoding="utf-8")
    version = sauber
    body = raw
    if raw.startswith("---"):
        teile = raw.split("---", 2)
        if len(teile) == 3:
            kopf, body = teile[1], teile[2].lstrip("\r\n")
            for zeile in kopf.splitlines():
                k, _, v = zeile.partition(":")
                if k.strip().lower() == "version" and v.strip():
                    version = v.strip()
                    break
    return body.strip(), version


def _limit_wert(limits: Iterable[Any], titel_sub: str, fenster_name: str) -> float | None:
    ziel = titel_sub.lower()
    fname_low = fenster_name.lower()
    for lim in limits:
        label = (getattr(lim, "titel", None) or getattr(lim, "anbieter", None) or getattr(lim, "master", None) or "").lower()
        if ziel not in label:
            continue
        fenster = getattr(lim, "fenster", ()) or ()
        treffer = next((f for f in fenster if getattr(f, "name", "") == fenster_name), None)
        if treffer is None:
            treffer = next((f for f in fenster if fname_low in getattr(f, "name", "").lower()), None)
        if treffer is not None and getattr(treffer, "prozent", None) is not None:
            return float(treffer.prozent)
    return None


def _route_verfuegbar(profil: str, umgebung: Mapping[str, str] | None) -> bool:
    if umgebung is None:
        return True
    if profil == "gemini_fast":
        return bool(umgebung.get("GEMINI_API_KEY") or umgebung.get("GOOGLE_API_KEY"))
    if profil == "openai_luna":
        return bool(umgebung.get("OPENAI_API_KEY") or (umgebung.get("AZURE_OPENAI_API_KEY") and umgebung.get("AZURE_OPENAI_ENDPOINT")))
    if profil in ("claude", "codex", "antigravity"):
        return orbi_harness.verfuegbar(_HARNESS[profil])
    if profil in ("openrouter_deepseek", "hermes"):
        return bool(umgebung.get("OPENROUTER_API_KEY") or umgebung.get("OPENROUTER_TTS_KEY"))
    return False


def _staende() -> dict[str, str]:
    """Zustand je Programm (`frei`, `limit`, `unbekannt`) aus den vorhandenen Messungen."""
    from . import kaskade   # spät: zieht die ganze Übergabelogik nach
    ergebnis = {}
    for profil, harness in _HARNESS.items():
        try:
            # Für Gespräche zählt die Kommandozeile, nicht die Verbindung zur Antigravity-App.
            zusatz = {"agy_konfiguriert": True} if harness == "agy" else {}
            ergebnis[profil] = kaskade.harness_verfuegbarkeit(harness, **zusatz).zustand
        except Exception:  # noqa: BLE001 - eine kaputte Messung heißt unbekannt
            ergebnis[profil] = "unbekannt"
    return ergebnis


def _auto_wahl(umgebung: Mapping[str, str] | None, staende: Mapping[str, str] | None,
               ohne: Collection[str]) -> BrainWahl:
    """Erstes freies Programm; ungemessene kommen danach, Hermes (kostet wenige Cent) zuletzt."""
    stand = dict(_staende() if staende is None else staende)
    offen = [p for p in AUTO_REIHENFOLGE if p not in ohne and _route_verfuegbar(p, umgebung)]
    abo = [p for p in offen if p != "hermes"]
    reihe = [p for p in abo if stand.get(p) == "frei"] + [p for p in abo if stand.get(p) not in ("frei", "limit")]
    profil = (reihe + ["hermes"])[0]
    belegt = [orbi_harness.NAMEN[_HARNESS[p]] for p in AUTO_REIHENFOLGE if stand.get(p) == "limit"]
    grund = "Automatik: " + orbi_harness.NAMEN[_HARNESS[profil]] + (f" (im Limit: {', '.join(belegt)})" if belegt else "")
    return BrainWahl(profil, *BRAIN_PROFILE[profil], grund)


def waehle_brain(
    modus: str | None = None,
    *,
    limits: Iterable[Any] | None = None,
    umgebung: Mapping[str, str] | None = None,
    gemini_sperre: Mapping[str, Any] | None = None,
    staende: Mapping[str, str] | None = None,
    ohne: Collection[str] = (),
) -> BrainWahl:
    """Bestimmt Provider + Modell für Orbis Brain (`auto` nach Kontingent oder fest gewählt).

    `api`: Gemini-API zuerst, solange keine API-Sperre (`gemini_sperre_lesen`) besteht.
    Die Antigravity-Abo-Anzeige ist ein anderes Kontingent und entscheidet hier nicht mehr (#150).
    """
    effektiv = (modus or anzeige.brain_modus_lesen() or anzeige.STANDARD_BRAIN_MODUS).strip().lower()
    if effektiv in BRAIN_PROFILE:
        provider, modell = BRAIN_PROFILE[effektiv]
        return BrainWahl(effektiv, provider, modell, f"Fest gewählt: {effektiv}")
    if effektiv != "api":
        return _auto_wahl(umgebung, staende, ohne)

    sperre = gemini_sperre if gemini_sperre is not None else gemini_sperre_lesen()
    if sperre is None and _route_verfuegbar("gemini_fast", umgebung):
        prov, mod = BRAIN_PROFILE["gemini_fast"]
        return BrainWahl("gemini_fast", prov, mod, "Auto: Gemini-API (Free Tier) zuerst")
    hinweis = _sperre_hinweis(sperre) or "Gemini-API ohne Schlüssel"

    lim_liste = list(limits) if limits is not None else signale.alle_limits_lesen()
    codex_5h = _limit_wert(lim_liste, "codex", "5h")
    codex_wo = _limit_wert(lim_liste, "codex", "Woche")
    codex_frei = (codex_5h is None or codex_5h < 95.0) and (codex_wo is None or codex_wo < 98.0)

    if codex_frei and _route_verfuegbar("openai_luna", umgebung):
        prov, mod = BRAIN_PROFILE["openai_luna"]
        return BrainWahl("openai_luna", prov, mod, f"Auto: {hinweis} → Codex-Kontingent frei")
    prov, mod = BRAIN_PROFILE["openrouter_deepseek"]
    return BrainWahl("openrouter_deepseek", prov, mod, f"Auto: {hinweis} → OpenRouter")


OFFENER_PLAN = "Ausstehender Plan, noch nicht bestätigt: "


def antwort_grenze(messages: list[dict[str, str]]) -> int:
    """#449: Der Planer schreibt eine Nachricht wörtlich in den Plan. Lange Aufträge brauchen deshalb eine längere Antwort."""
    letzte = messages[-1:]
    if len(messages) > 1 and str(messages[-2].get("content") or "").startswith(OFFENER_PLAN):
        letzte = messages[-2:]
    zeichen = sum(len(str(m.get("content") or "")) for m in letzte)
    return max(400, min(1600, 300 + zeichen // 2)) if zeichen > 400 else 400


def _payload_bauen(messages: list[dict[str, str]], wahl: BrainWahl, json_mode: bool) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "model": wahl.modell,
        "messages": messages,
        "stream": False,
        "temperature": 0 if json_mode else 0.4,
        "max_tokens": antwort_grenze(messages) if json_mode else 400,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    if wahl.provider == "openrouter":
        payload["reasoning"] = {"enabled": False, "max_tokens": 0}
        payload["provider"] = {"data_collection": "deny"}
    return payload


def _http_aufrufen(payload: dict[str, Any], wahl: BrainWahl, timeout: float, env: Mapping[str, str]) -> str:
    if wahl.provider == "gemini":
        url = GEMINI_OPENAI_CHAT_URL
        key = env.get("GEMINI_API_KEY") or env.get("GOOGLE_API_KEY")
    elif wahl.provider == "openai":
        url = OPENAI_CHAT_URL
        key = env.get("OPENAI_API_KEY")
    else:
        url = OPENROUTER_CHAT_URL
        key = env.get("OPENROUTER_API_KEY") or env.get("OPENROUTER_TTS_KEY")

    if not key:
        raise RuntimeError(f"Kein API-Schlüssel für Provider {wahl.provider}")

    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    if httpx:
        with httpx.Client(timeout=timeout) as client:
            resp = client.post(url, headers=headers, json=payload)
            if resp.status_code != 200:
                _status_fehler(wahl, resp.status_code, resp.text or "")
            daten = resp.json()
    else:
        req = urllib.request.Request(
            url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST"
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                daten = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as fehler:
            try:
                body = fehler.read().decode("utf-8", "replace")
            except Exception:  # noqa: BLE001 - Fehlerkörper ist nur Zusatzinformation
                body = ""
            _status_fehler(wahl, fehler.code, body)
    choices = daten.get("choices") if isinstance(daten, dict) else None
    erste = (choices or [{}])[0]
    nachricht = erste.get("message") if isinstance(erste, dict) else None
    inhalt = nachricht.get("content") if isinstance(nachricht, dict) else None
    if not inhalt:
        grund = erste.get("finish_reason") if isinstance(erste, dict) else None
        logger.warning("Orbi-Brain %s: leere Antwort (finish_reason=%s)", wahl.modell, grund)
    return str(inhalt or "")


def vorwaermen() -> None:
    """Beim Abheben: das Programm starten, das voraussichtlich antwortet. Stellt keine Frage."""
    try:
        wahl = waehle_brain(umgebung=os.environ)
        if wahl.provider in orbi_harness.HARNESSE and not anzeige.sensibel_modus_lesen():
            orbi_harness.vorwaermen(wahl.provider, wahl.modell)
    except Exception as fehler:  # noqa: BLE001 - nur Beschleunigung, nie ein Grund zum Abbruch
        logger.debug("Orbi vorwärmen: %s", type(fehler).__name__)


def aufrufen(
    messages: list[dict[str, str]],
    *,
    modus: str | None = None,
    json_mode: bool = False,
    timeout: float = 8.0,
    transport: BrainTransport | None = None,
    thema: str | None = None,
    sensibel_aktiv: bool | None = None,
    limits: Iterable[Any] | None = None,
    umgebung: Mapping[str, str] | None = None,
    prompt_version: str = "orbi_brain_v1",
    staende: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Ruft das konfigurierte Orbi-Brain für nicht-sensible technische Themen auf."""
    sens_flag = anzeige.sensibel_modus_lesen() if sensibel_aktiv is None else bool(sensibel_aktiv)
    if sens_flag or (thema and chat_inspektor.ist_sensibles_thema(thema)):
        raise DatenschutzSperre(
            "Sensibles Thema oder Sensibel-Modus aktiv: Inhalte bleiben bei Hermes (Zero-Retention)."
        )
    try:
        from . import sprach_agent
        for msg in messages:
            if isinstance(msg, Mapping) and str(msg.get("role") or "").lower() == "user":
                treffer = sprach_agent._thema_sensibel_im_text(str(msg.get("content") or ""))
                if treffer:
                    raise DatenschutzSperre(
                        f"Sensibles Thema ({treffer}) im Nachrichtenverlauf: "
                        "Inhalte bleiben bei Hermes (Zero-Retention)."
                    )
    except DatenschutzSperre:
        raise
    except Exception as fehler:  # noqa: BLE001 - fail-closed: ohne Prüfergebnis kein Netzaufruf
        raise DatenschutzSperre(
            "Sensibilitätsprüfung fehlgeschlagen: Inhalte bleiben vorsichtshalber lokal."
        ) from fehler

    env = umgebung if umgebung is not None else os.environ
    route_env = None if transport is not None else env
    lim_liste = list(limits) if limits is not None else None
    automatik = (modus or anzeige.brain_modus_lesen()).strip().lower() == "auto"
    wahl = waehle_brain(modus, limits=lim_liste, umgebung=route_env, staende=staende)

    def _senden(ziel: BrainWahl) -> str:
        if transport is None and ziel.provider in orbi_harness.HARNESSE:
            return orbi_harness.frage(ziel.provider, ziel.modell, messages, json_mode=json_mode)
        payload = _payload_bauen(messages, ziel, json_mode)
        if transport is not None:
            return transport(payload, ziel, timeout)
        return _http_aufrufen(payload, ziel, timeout, env)

    ersatz_grund = ""
    t0 = time.monotonic()
    ersatz_fuer = "gemini"
    try:
        gescheitert: list[str] = []
        while True:
            try:
                text = _senden(wahl)
                break
            except orbi_harness.HarnessFehler as fehler:
                # #391: Nur die Automatik wechselt. Wer fest gewählt hat, erfährt den Grund statt eines stillen Ersatzes.
                if not automatik:
                    raise
                logger.info("Orbi: %s", fehler)
                gescheitert.append(wahl.profil)
                ersatz_fuer = gescheitert[0]
                wahl = waehle_brain("auto", umgebung=route_env, staende=staende, ohne=gescheitert)
                ersatz_grund = f"{fehler} → {orbi_harness.NAMEN[_HARNESS[wahl.profil]]}"
    except KontingentErschoepft as fehler:
        if wahl.provider != "gemini":
            raise
        bis = gemini_sperre_setzen(fehler.art, fehler.retry_s)
        # In-Memory-Sperre mitgeben: selbst wenn die Datei nicht schreibbar war, greift die
        # reguläre Ersatzreihenfolge (openai_luna vor openrouter_deepseek) ohne zweiten Gemini-Versuch.
        ersatz = waehle_brain(
            "api",
            limits=lim_liste,
            umgebung=route_env,
            gemini_sperre={"bis": bis, "art": fehler.art},
        )
        if route_env is not None and not _route_verfuegbar(ersatz.profil, route_env):
            raise
        wahl, ersatz_grund = ersatz, ersatz.grund
        text = _senden(wahl)
    if wahl.provider == "gemini" and not text.strip():
        # #387: Eine leere Gemini-Antwort ließ Orbi verstummen. Im selben Zug die nächste Route nehmen,
        # ohne Kontingent-Sperre (leer ist kein Limit); nur einmal, wie beim 429-Wechsel.
        ersatz = waehle_brain(
            "api",
            limits=lim_liste,
            umgebung=route_env,
            gemini_sperre={"bis": datetime.now(timezone.utc), "art": "leer"},
        )
        if ersatz.provider != "gemini" and (route_env is None or _route_verfuegbar(ersatz.profil, route_env)):
            wahl, ersatz_grund = ersatz, ersatz.grund
            text = _senden(wahl)
    brain_ms = round((time.monotonic() - t0) * 1000)

    ergebnis: dict[str, Any] = {
        "text": text,
        "provider": wahl.provider,
        "profil": wahl.profil,
        "modell": wahl.modell,
        "brain_ms": brain_ms,
        "prompt_version": prompt_version,
    }
    if ersatz_grund:
        ergebnis["ersatz_fuer"] = ersatz_fuer
        ergebnis["ersatz_grund"] = ersatz_grund
    return ergebnis
