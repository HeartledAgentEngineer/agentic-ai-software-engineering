"""Umgebungsvariablen von OrbitDesk: `ORBITDESK_<NAME>` gilt, der frühere Name `MASTER_SCHALTER_<NAME>` wirkt weiter (#212)."""
from __future__ import annotations

import os


def lesen(name: str) -> str | None:
    """Leer zählt als nicht gesetzt."""
    return os.environ.get("ORBITDESK_" + name) or os.environ.get("MASTER_SCHALTER_" + name) or None
