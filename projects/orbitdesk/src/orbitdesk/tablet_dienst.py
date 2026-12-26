"""Tablet-Zugang als Teil von OrbitDesk (#488): startet mit dem Webserver und lässt sich in den Einstellungen schalten.

Gerät und Umfang stehen in `einstellungen.json` (Feld `tablet`). Der Dienst läuft im selben Prozess wie der Webserver; nach einem
Update gilt deshalb für beide derselbe Stand. Gerät und Umfang liest er bei jeder Anfrage neu: „Aus“ sperrt sofort, auch bei offener Seite.
Schalten kann nur der PC (`tablet_zugang` lässt die Aktionen `tablet*` nicht durch).
"""
from __future__ import annotations

import threading
from typing import Any

from . import anzeige, tablet_zugang

UMFANG = {"aus": "aus", "ansehen": "nur ansehen", "bedienen": "ansehen und bedienen"}
ARTEN = ("tablet", "tablet_geraet", "tablet_schluessel")
_TAKT_S = 2.0


def lesen() -> dict[str, str]:
    """Gespeichertes Gerät und Umfang; alles Unlesbare heißt „aus“."""
    roh = anzeige._einstellungen_lesen().get("tablet")
    roh = roh if isinstance(roh, dict) else {}
    try:
        geraet = tablet_zugang.geraet_pruefen(str(roh.get("geraet") or ""))
    except ValueError:
        geraet = ""
    umfang = roh.get("umfang")
    return {"geraet": geraet, "umfang": umfang if geraet and isinstance(umfang, str) and umfang in UMFANG else "aus"}


def setzen(*, geraet: str | None = None, umfang: str | None = None) -> dict[str, str]:
    neu = lesen()
    if geraet is not None:
        neu["geraet"] = tablet_zugang.geraet_pruefen(geraet)
    if umfang is not None:
        if umfang not in UMFANG:
            raise ValueError("Tablet: aus, ansehen oder bedienen.")
        neu["umfang"] = umfang
    if neu["umfang"] != "aus" and not neu["geraet"]:
        raise ValueError("Trag zuerst die Tailscale-Adresse des Tablets ein.")
    anzeige._einstellung_setzen("tablet", neu)
    return neu


def stand() -> dict[str, Any]:
    return {**lesen(), "wahl": [{"wert": w, "text": t} for w, t in UMFANG.items()], "schluessel": tablet_zugang.schluessel_vorhanden()}


def beobachten(stop: threading.Event, port: int = tablet_zugang.STANDARD_PORT, *, ziel_port: int | None = None) -> None:
    """Hält den Dienst passend zur Einstellung am Laufen, bis `stop` gesetzt ist. Ein belegter Port wird erneut versucht."""
    dienst: tablet_zugang.TabletZugang | None = None
    mehr = {} if ziel_port is None else {"ziel_port": ziel_port}

    def beenden() -> None:
        if dienst is not None:
            dienst.shutdown()
            dienst.server_close()
    while True:
        try:
            soll = lesen()
            if dienst is not None and soll["umfang"] == "aus":
                beenden()
                dienst = None
            if dienst is None and soll["umfang"] != "aus":
                dienst = tablet_zugang.TabletZugang(soll["geraet"], port, umfang_fn=lambda: lesen()["umfang"],
                                                    geraet_fn=lambda: lesen()["geraet"], **mehr)
                threading.Thread(target=dienst.serve_forever, daemon=True, name="Tablet-Zugang").start()
        except (OSError, ValueError):
            pass
        if stop.wait(_TAKT_S):
            beenden()
            return
