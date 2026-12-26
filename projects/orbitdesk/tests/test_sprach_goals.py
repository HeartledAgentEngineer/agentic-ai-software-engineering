"""Tests für die symmetrische Sprachsteuerung von Zielen und Goals in OrbitDesk."""
import pytest
from orbitdesk import sprach_agent


def test_re_ziel_setzen_symmetrie_ziel_und_goal():
    # 1. 'ziel' und 'goal' werden erkannt
    saetze = [
        ("setze Goal für orbitdesk auf neuen Wächter bauen", "orbitdesk", "neuen Wächter bauen"),
        ("SETZE GOAL FÜR ORBITDESK AUF NEUEN WAECHTER", "orbitdesk", "NEUEN WAECHTER"),
        ("setze ziel von my-project: alles testen", "my-project", "alles testen"),
        ("neues goal bei test-thema ist fertigstellen", "test-thema", "fertigstellen"),
        ("neues ziel für typefree auf PDF-Export", "typefree", "PDF-Export"),
    ]
    for satz, thema_erwartet, text_erwartet in saetze:
        m = sprach_agent._RE_ZIEL_SETZEN.search(satz)
        assert m is not None, f"Muster verfehlt: {satz}"
        assert m.group(1).lower() == thema_erwartet
        assert m.group(2).strip() == text_erwartet

        # Auch über einzelschritt_erkennen verifizieren
        roh = sprach_agent.einzelschritt_erkennen(satz)
        assert roh is not None, f"Einzelschritt nicht erkannt für: {satz}"
        assert roh["werkzeug"] == "ziel_setzen"
        assert roh["args"]["thema"] == thema_erwartet
        assert roh["args"]["text"] == text_erwartet


def test_re_goal_loeschen_symmetrie_ziel_und_goal():
    saetze = [
        ("lösche Goal für orbitdesk", "orbitdesk"),
        ("lösche Ziel für orbitdesk", "orbitdesk"),
        ("entferne das goal für typefree", "typefree"),
        ("entferne das ziel für typefree", "typefree"),
        ("lösche ziel mein-thema", "mein-thema"),
        ("entferne goal mein-thema", "mein-thema"),
    ]
    for satz, thema_erwartet in saetze:
        m = sprach_agent._RE_GOAL_LOESCHEN.search(satz.lower())
        assert m is not None, f"Muster verfehlt: {satz}"
        assert m.group(1).strip() == thema_erwartet

        roh = sprach_agent.einzelschritt_erkennen(satz)
        assert roh is not None, f"Einzelschritt nicht erkannt für: {satz}"
        assert roh["werkzeug"] == "goal_loeschen"
        assert roh["args"]["thema"] == thema_erwartet


def test_re_naechster_schritt_mit_umlaut_und_ae_und_allen_gruppen():
    saetze = [
        ("nächster schritt für orbitdesk ist Tests schreiben", "für", "orbitdesk", "ist", "Tests schreiben"),
        ("naechster schritt für orbitdesk ist Tests schreiben", "für", "orbitdesk", "ist", "Tests schreiben"),
        ("NÄCHSTER SCHRITT VON MY-THEMA AUF DOKU", "VON", "MY-THEMA", "AUF", "DOKU"),
        ("naechster schritt bei test-thema auf Weiterbauen", "bei", "test-thema", "auf", "Weiterbauen"),
    ]
    for satz, g1, g2, g3, g4 in saetze:
        m = sprach_agent._RE_NAECHSTER_SCHRITT.search(satz)
        assert m is not None, f"Muster verfehlt: {satz}"
        assert m.group(1).lower() == g1.lower()
        assert m.group(2).lower() == g2.lower()
        assert m.group(3).lower() == g3.lower()
        assert m.group(4).strip() == g4

        roh = sprach_agent.einzelschritt_erkennen(satz)
        assert roh is not None, f"Einzelschritt nicht erkannt für: {satz}"
        assert roh["werkzeug"] == "goal_schritt_setzen"
        assert roh["args"]["thema"] == g2.lower()
        assert roh["args"]["text"] == g4


def test_leiste_wirklichkeit_takt_pruefen(monkeypatch):
    """Verifiziert, dass der Leisten-Takt Wirklichkeitsabweichungen im Log protokolliert (kein stiller Wechsel)."""
    pytest.importorskip("pystray", reason="Taskleiste nur unter Windows")
    from orbitdesk import leiste
    geloggt = []
    monkeypatch.setattr(leiste, "_protokoll", lambda text: geloggt.append(text))

    def fake_wirklichkeit():
        return [
            {"thema": "orbitdesk", "master": "claude", "wirklich": "codex", "wirklich_alter": 30.0, "chats": 1},
            {"thema": "typefree", "master": "codex", "wirklich": "codex", "wirklich_alter": 10.0, "chats": 1},
        ]
    monkeypatch.setattr(leiste.sprach_zentrale, "master_wirklichkeit", fake_wirklichkeit)

    inst = leiste.Leiste()
    inst._wirklichkeit_takt_pruefen()

    assert any("Thema orbitdesk hat Master claude, aber aktive Arbeit läuft bei codex" in eintrag for eintrag in geloggt)
    assert not any("Thema typefree" in eintrag for eintrag in geloggt)

