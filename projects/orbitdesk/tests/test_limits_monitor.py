"""Tests für Multi-Plattform Limits & Verbräuche (Gemini, ChatGPT, Claude, OpenRouter)."""
from orbitdesk import signale


def test_alle_limits_lesen_enthaelt_alle_vier_anbieter():
    limits = signale.alle_limits_lesen()
    anbieter = [l.anbieter for l in limits]
    assert "Claude" in anbieter
    assert "Codex" in anbieter
    assert "Gemini" in anbieter
    assert "OpenRouter" in anbieter

    gemini = next(l for l in limits if l.anbieter == "Gemini")
    assert "Gemini-Wochenlimit" in gemini.details
    assert "Gemini-Kontingent" in gemini.details
    assert "GPT/Claude-Wochenlimit" in gemini.details
    assert not [k for k in gemini.details if "Argon" in k]
    assert "GPT/Claude-Kontingent" in gemini.details


def test_offline_und_unbekannte_wochenfenster_im_sprachbericht(monkeypatch):
    """R123: Offline-Fehler unterdrückt alte Werte im Sprachbericht; ein zurückgesetztes Fenster zeigt `neu, nicht gemessen` statt `0 %`."""
    from orbitdesk import sprach_agent

    gem_offline = signale.AnbieterLimit(
        anbieter="Gemini",
        titel="Google Antigravity & Gemini",
        fenster=(),
        details={"Plattform": "Google Antigravity (lokaler Language-Server)", "Gemini-Wochenlimit": "unbekannt (Antigravity nicht aktiv)"},
        fehler="Antigravity nicht aktiv – letzter Messwert 26.11. 21:23: Gemini 83 %",
    )
    gem_live_mit_none = signale.AnbieterLimit(
        anbieter="Gemini",
        titel="Google Antigravity & Gemini",
        fenster=(
            signale.Fenster("Gemini 5h", 19.0, None),
            signale.Fenster("Gemini Woche", None, None),
        ),
        details={"Gemini-Wochenlimit": "19 % verbraucht (verfuegbar)"},
        fehler=None,
    )

    # 1. Offline: Sprachbericht meldet Offline-Status statt alte Verbräuche
    monkeypatch.setattr(signale, "alle_limits_lesen", lambda *a, **k: [gem_offline])
    bericht = sprach_agent.kontingente_bericht()
    assert "Antigravity nicht aktiv" in bericht and "letzter Messwert" in bericht
    assert "Argon" not in bericht

    # 2. Live mit `Gemini Woche` = None und `zurueckgesetzt=True` im Sprachbericht (R123/R129)
    gem_live_mit_none = signale.AnbieterLimit(
        anbieter="Gemini",
        titel="Google Antigravity & Gemini",
        fenster=(
            signale.Fenster("Gemini 5h", 19.0, None),
            signale.Fenster("GPT/Claude Woche", None, None),
            signale.Fenster("Gemini Woche", 0.0, None, zurueckgesetzt=True),
        ),
        details={"Gemini-Wochenlimit": "neu, nicht gemessen"},
        fehler=None,
    )
    monkeypatch.setattr(signale, "alle_limits_lesen", lambda *a, **k: [gem_live_mit_none])
    bericht_live = sprach_agent.kontingente_bericht()
    assert "Gemini Woche: neu, nicht gemessen" in bericht_live
    assert "Gemini Woche: 0 %" not in bericht_live


def test_alle_limits_lesen_offline_reicht_keine_alten_fenster_weiter(tmp_path, monkeypatch):
    """R123: `alle_limits_lesen()` leert `fenster` bei Offline-Fehler und übernimmt keine alten Daten."""
    from datetime import datetime, timezone

    monkeypatch.setenv("ORBITDESK_DATEN", str(tmp_path))
    jetzt = datetime(2026, 11, 26, 20, 0, tzinfo=timezone.utc)
    signale.gemini_schreiben(
        {
            "Gemini 5h": {"used_percent": 83.3, "resets_at": None},
            "Gemini Woche": {"used_percent": 83.3, "resets_at": None, "status": "verfuegbar"},
            "argon": {"used_percent": 83.3, "status": "verfuegbar"},
        },
        jetzt=jetzt,
    )
    # 10 Minuten später ohne erreichbaren Server -> Offline-Fehler, keine alten Balken
    spaeter = datetime(2026, 11, 26, 20, 10, tzinfo=timezone.utc)
    limits = signale.alle_limits_lesen(jetzt=spaeter)
    gem = next(l for l in limits if l.anbieter == "Gemini")
    assert gem.fehler is not None and "letzter Messwert" in gem.fehler
    assert gem.fenster == ()
    assert gem.details["Gemini-Wochenlimit"] == "unbekannt (Antigravity nicht aktiv)"
    assert gem.details["Status"] == gem.fehler


def test_r124_chat_discovery_none_fenster_streng_lesend_und_fehlende_wochenquote(tmp_path, monkeypatch):
    """R124: `neue_themen_vorschlaege` crasht nicht bei `None`-Fenstern, schreibt nicht und fehlende Wochenquote zeigt ehrlich unbekannt."""
    from datetime import datetime, timezone
    from orbitdesk import chat_discovery

    monkeypatch.setenv("ORBITDESK_DATEN", str(tmp_path))
    jetzt = datetime.now(timezone.utc)
    # Echte Messung mit Gemini-Quote, aber OHNE Wochenquote und mit None-Wochenfenster
    signale.gemini_schreiben(
        {
            "Gemini 5h": {"used_percent": 20.0, "resets_at": None},
            "Gemini Woche": {"used_percent": None, "resets_at": None},
            "GPT/Claude 5h": {"used_percent": None, "resets_at": None},
            "GPT/Claude Woche": {"used_percent": None, "resets_at": None},
        },
        jetzt=jetzt,
    )
    messen_aufrufe: list[int] = []
    monkeypatch.setattr(signale, "gemini_messen", lambda *a, **k: messen_aufrufe.append(1) or signale.Kontingent("Gemini", fehler="darf nicht laufen"))

    # 1. Chat-Suche läuft fehlerfrei trotz `None`-Wochenfenster und ruft `gemini_messen` nie auf
    vorschlaege = chat_discovery.neue_themen_vorschlaege(
        set(), db_datei=tmp_path / "fehlt.db", codex_ordner=tmp_path / "fehlt_c",
        status_ordner=tmp_path / "fehlt_cl", hermes_db=tmp_path / "fehlt_h.db",
    )
    assert isinstance(vorschlaege, list)
    assert messen_aufrufe == []

    # 2. Fehlende Wochenquote bei aktiver Gemini-Messung behauptet NICHT „Antigravity nicht aktiv“
    limits = signale.alle_limits_lesen(jetzt=jetzt)
    gem = next(l for l in limits if l.anbieter == "Gemini")
    assert gem.fehler is None
    assert gem.details["Gemini-Wochenlimit"] == "unbekannt (keine Wochenquote gemeldet)"
    assert gem.details["Gemini-Kontingent"] == "20 % verbraucht"
    assert gem.details["GPT/Claude-Wochenlimit"] == "unbekannt"
