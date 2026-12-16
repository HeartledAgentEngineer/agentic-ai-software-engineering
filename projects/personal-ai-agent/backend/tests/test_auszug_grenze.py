"""Grenze des Auszugs: was importierbar ist und was bewusst fehlt.

Aus dem Auszug; bewusst unvollständig, siehe README.
Dieser Test sichert die im Schaufenster zugesagte Grenze ab: Er belegt, welche
Module des Auszugs importierbar sind, dass ``app.main`` wegen fehlender privater
Anschlüsse nicht startet und dass beide READMEs diesen Auszug ehrlich als Auszug
kennzeichnen (keine Vollständigkeitsaussage, kein Marketing).
"""
import importlib
import os
import sys

import pytest

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BACKEND)

# Module, die im Auszug vollständig vorhanden und importierbar sind.
ENTHALTENE_MODULE = [
    "app",
    "app.config",
    "app.db",
    "app.db.chroma_client",
    "app.modelle_de",
    "app.modelle_use",
    "app.models",
    "app.router",
    "app.router.auth",
    "app.router.llm_models",
    "app.router.memory",
    "app.services",
    "app.services.chat_verlauf",
    "app.services.faehigkeiten",
    "app.services.kontext_service",
    "app.services.llm_service",
    "app.services.memory_service",
    "app.services.modell_router",
    "app.services.protokoll",
    "app.services.web_suche",
    "app.services.websuche_schutz",
    "app.services.werkzeuge",
    "app.sicherheit",
]


def test_enthaltene_module_importierbar():
    """Jedes im Auszug enthaltene Modul lässt sich importieren."""
    for name in ENTHALTENE_MODULE:
        importlib.import_module(name)


def test_app_main_startet_bewusst_nicht():
    """`app.main` startet nicht: der erste fehlende Anschluss ist archiv_service.

    Der Test belegt nur den aktuell **ersten** Startfehler von `app.main`
    (`app.services.archiv_service`, zuerst über `app.router.chat` gezogen).
    Er belegt NICHT, dass alle übrigen Anschlüsse fehlen, und auch nicht die
    Aufteilung in importierbare und scheiternde Module insgesamt.
    """
    with pytest.raises(ModuleNotFoundError, match="app.services.archiv_service"):
        importlib.import_module("app.main")


def test_readme_kennzeichnet_auszug():
    """Beide READMEs kennzeichnen den Auszug ehrlich (keine Vollständigkeitsaussage).

    Rotprobe: fällt, solange die READMEs noch „included in full“ bzw.
    „complete architectural core“ behaupten oder das Start-Kommando nicht als
    nur im vollständigen privaten Dienst lauffähig kennzeichnen.
    """
    backend_readme = os.path.join(BACKEND, "README.md")
    projekt_readme = os.path.join(BACKEND, "..", "README.md")

    with open(backend_readme, encoding="utf-8") as fh:
        backend_text = fh.read()
    with open(projekt_readme, encoding="utf-8") as fh:
        projekt_text = fh.read()

    # backend/README.md: keine Vollständigkeitsaussage, sondern eine Grenze.
    assert "included in full" not in backend_text
    assert "What is included / what is omitted" in backend_text

    # Der Absatz mit dem Start-Kommando kennzeichnet den Start als nur im
    # vollständigen privaten Dienst möglich.
    absaetze = [a for a in backend_text.split("\n\n") if "uvicorn app.main:app" in a]
    assert absaetze, "Kein Absatz mit dem Start-Kommando gefunden"
    assert any("not runnable in this excerpt" in a for a in absaetze)

    # projects/personal-ai-agent/README.md: kein Vollständigkeitsanspruch.
    assert "complete architectural core" not in projekt_text
