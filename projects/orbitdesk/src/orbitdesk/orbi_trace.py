"""AI-300 Observability: strukturiertes JSONL-Tracing für Orbi (`orbi_traces.jsonl`).

Speichert pro Sprach-Turn und proaktivem Event ausschließlich technische Metadaten:
`trace_id`, `zeit`, `quelle`, `prompt_version`, Latenzen (`stt_ms`, `brain_ms`, `tts_ttft_ms`),
`brain_provider`, `brain_modell`, `erkanntes_werkzeug`, `bestaetigung`, `ergebnis`, sowie Längen.
Rohtexte, Chat-Inhalte oder sensible Nutzdaten werden NEVER geschrieben.
"""
from __future__ import annotations

import json
import math
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import signale

ERLAUBTE_QUELLEN = ("voice", "proaktiv")


def trace_datei() -> Path:
    return signale.daten_ordner() / "orbi_traces.jsonl"


def _int_oder_none(wert: float | int | None) -> int | None:
    if wert is None or isinstance(wert, bool):
        return None
    try:
        return max(0, round(float(wert)))
    except (TypeError, ValueError):
        return None


def _p95(werte: list[int]) -> int | None:
    if not werte:
        return None
    sortiert = sorted(werte)
    idx = max(0, min(len(sortiert) - 1, math.ceil(0.95 * len(sortiert)) - 1))
    return sortiert[idx]


def schreiben(
    *,
    quelle: str,
    prompt_version: str = "",
    stt_ms: float | int | None = None,
    brain_provider: str = "",
    brain_modell: str = "",
    brain_ms: float | int | None = None,
    tts_ttft_ms: float | int | None = None,
    erkanntes_werkzeug: str = "",
    bestaetigung: str = "",
    ergebnis: str = "",
    zeichen_eingabe: int = 0,
    zeichen_ausgabe: int = 0,
    trace_id: str | None = None,
    pfad: Path | None = None,
) -> dict[str, Any]:
    """Hängt einen strukturierten AI-300-Span atomar/zeilenweise an `orbi_traces.jsonl` an."""
    eintrag: dict[str, Any] = {
        "trace_id": trace_id or uuid.uuid4().hex[:12],
        "zeit": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
        "quelle": quelle if quelle in ERLAUBTE_QUELLEN else "voice",
        "prompt_version": str(prompt_version or ""),
        "stt_ms": _int_oder_none(stt_ms),
        "brain_provider": str(brain_provider or ""),
        "brain_modell": str(brain_modell or ""),
        "brain_ms": _int_oder_none(brain_ms),
        "tts_ttft_ms": _int_oder_none(tts_ttft_ms),
        "erkanntes_werkzeug": str(erkanntes_werkzeug or ""),
        "bestaetigung": str(bestaetigung or ""),
        "ergebnis": str(ergebnis or ""),
        "zeichen_eingabe": max(0, int(zeichen_eingabe or 0)),
        "zeichen_ausgabe": max(0, int(zeichen_ausgabe or 0)),
    }
    ziel = pfad or trace_datei()
    try:
        ziel.parent.mkdir(parents=True, exist_ok=True)
        with ziel.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(eintrag, ensure_ascii=False) + "\n")
    except OSError:
        pass
    return eintrag


def lesen(*, letzte: int = 50, pfad: Path | None = None) -> list[dict[str, Any]]:
    """Liest die jüngsten `letzte` Trace-Einträge (fehlerhafte Zeilen werden übersprungen)."""
    ziel = pfad or trace_datei()
    if not ziel.is_file():
        return []
    try:
        zeilen = ziel.read_text(encoding="utf-8", errors="ignore").splitlines()
    except OSError:
        return []
    eintraege: list[dict[str, Any]] = []
    for raw in zeilen[-max(1, int(letzte)) :] if letzte > 0 else zeilen:
        raw = raw.strip()
        if not raw:
            continue
        try:
            obj = json.loads(raw)
        except ValueError:
            continue
        if isinstance(obj, dict):
            eintraege.append(obj)
    return eintraege


def zusammenfassung(letzte: int = 50, *, pfad: Path | None = None) -> dict[str, Any]:
    """Berechnet Latenz-, Provider-, Prompt-Versions- und Fehlerstatistiken über die letzten Spans."""
    eintraege = lesen(letzte=letzte, pfad=pfad)
    stt_werte = [v for e in eintraege if (v := _int_oder_none(e.get("stt_ms"))) is not None]
    brain_werte = [v for e in eintraege if (v := _int_oder_none(e.get("brain_ms"))) is not None]
    tts_werte = [v for e in eintraege if (v := _int_oder_none(e.get("tts_ttft_ms"))) is not None]

    provider_verteilung: dict[str, int] = {}
    prompt_versionen: dict[str, int] = {}
    fehler = 0
    erfolge = 0
    for e in eintraege:
        erg = str(e.get("ergebnis") or "").lower()
        if any(w in erg for w in ("fehler", "sperre", "abgelehnt", "timeout")):
            fehler += 1
        else:
            erfolge += 1
        prov = str(e.get("brain_provider") or "")
        if prov:
            provider_verteilung[prov] = provider_verteilung.get(prov, 0) + 1
        pv = str(e.get("prompt_version") or "")
        if pv:
            prompt_versionen[pv] = prompt_versionen.get(pv, 0) + 1

    return {
        "anzahl": len(eintraege),
        "erfolge": erfolge,
        "fehler": fehler,
        "stt_ms_avg": round(sum(stt_werte) / len(stt_werte)) if stt_werte else None,
        "stt_ms_p95": _p95(stt_werte),
        "brain_ms_avg": round(sum(brain_werte) / len(brain_werte)) if brain_werte else None,
        "brain_ms_p95": _p95(brain_werte),
        "tts_ttft_ms_avg": round(sum(tts_werte) / len(tts_werte)) if tts_werte else None,
        "tts_ttft_ms_p95": _p95(tts_werte),
        "provider": provider_verteilung,
        "prompt_versionen": prompt_versionen,
    }
