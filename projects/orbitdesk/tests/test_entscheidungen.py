"""Tests für Entscheidungskarten-Speicher (`entscheidungen.py`) und sichere CLI (M3a)."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest import mock

import pytest

from orbitdesk import chat_nachricht, cli, entscheidungen, kaskade


@pytest.fixture()
def daten_ordner(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    ordner = tmp_path / "daten"
    ordner.mkdir()
    monkeypatch.setattr("orbitdesk.signale.daten_ordner", lambda: ordner)
    return ordner


def _standard_karte(**overrides):
    daten = dict(
        thema="orbitdesk",
        was="Neues Decision Deck aktivieren.",
        warum="Schnellere Freigaben ohne Chat-Wechsel.",
        unveraendert="Bestehende Tabs und Daten bleiben unangetastet.",
        risiko="Gering",
        vorschlag="Ja, aktivieren.",
        kategorie="vorschlag",
        kontext_ref="https://github.com/HeartledAgentEngineer/agentic-engineering-playground/pull/302",
        absender_werkzeug="codex",
    )
    daten.update(overrides)
    return entscheidungen.einreichen(**daten)


def test_einreichen_lesen_oeffentliches_dict_ohne_token_hash(daten_ordner: Path) -> None:
    karte, token = _standard_karte()
    assert len(karte.karte_id) == 32
    assert len(token) >= 32
    assert karte.status == "offen"
    assert karte.entscheidung is None
    assert karte.abruf_token_hash != ""
    assert karte.abruf_token_hash != token

    oeffentlich = karte.als_oeffentliches_dict()
    assert "abruf_token_hash" not in oeffentlich
    assert oeffentlich["karte_id"] == karte.karte_id

    # In der Datei liegt nur der Hash, niemals der Klartext-Token
    roh = (daten_ordner / "entscheidungen.json").read_text(encoding="utf-8")
    assert token not in roh
    assert karte.abruf_token_hash in roh

    offene = entscheidungen.offene_lesen()
    assert [k.karte_id for k in offene] == [karte.karte_id]
    assert entscheidungen.offene_lesen(thema="orbitdesk") == offene
    assert entscheidungen.offene_lesen(thema="concertify") == []


def test_status_mit_token_validierung(daten_ordner: Path) -> None:
    karte, token = _standard_karte()

    # Korrektes Token liefert Status
    st = entscheidungen.status_mit_token(karte.karte_id, token)
    assert st is not None
    assert st["gefunden"] is True
    assert st["status"] == "offen"
    assert st["entscheidung"] is None
    assert "abruf_token_hash" not in st

    # Falsches Token liefert None (fail-closed)
    assert entscheidungen.status_mit_token(karte.karte_id, "falsch") is None
    assert entscheidungen.status_mit_token(karte.karte_id, "") is None
    assert entscheidungen.status_mit_token("ent-unbekannt", token) is None


def test_antworten_ja_nein_anders_und_doppelt_abgelehnt(daten_ordner: Path) -> None:
    k1, tok1 = _standard_karte(was="Erste Frage")
    entschieden = entscheidungen.antworten(k1.karte_id, "ja")
    assert entschieden.status == "entschieden"
    assert entschieden.entscheidung == "ja"
    assert entschieden.entschieden_zeit != ""

    st = entscheidungen.status_mit_token(k1.karte_id, tok1)
    assert st is not None
    assert st["status"] == "entschieden"
    assert st["entscheidung"] == "ja"

    # Bereits entschiedene Karte darf nicht erneut beantwortet werden
    with pytest.raises(entscheidungen.EntscheidungFehler, match="bereits entschieden"):
        entscheidungen.antworten(k1.karte_id, "nein")

    # 'anders' verlangt zwingend Feedback
    k2, _ = _standard_karte(was="Zweite Frage")
    with pytest.raises(entscheidungen.EntscheidungFehler, match="feedback"):
        entscheidungen.antworten(k2.karte_id, "anders", feedback="   ")

    k2_fertig = entscheidungen.antworten(k2.karte_id, "anders", feedback="Bitte erst kleiner schneiden.")
    assert k2_fertig.entscheidung == "anders"
    assert k2_fertig.feedback == "Bitte erst kleiner schneiden."


def test_spaeter_schiebt_ans_ende_und_bleibt_offen(daten_ordner: Path) -> None:
    k1, _ = _standard_karte(was="Karte 1")
    k2, _ = _standard_karte(was="Karte 2")
    assert [k.karte_id for k in entscheidungen.offene_lesen()] == [k1.karte_id, k2.karte_id]

    verschoben = entscheidungen.spaeter(k1.karte_id)
    assert verschoben.status == "offen"
    assert verschoben.entscheidung is None
    assert [k.karte_id for k in entscheidungen.offene_lesen()] == [k2.karte_id, k1.karte_id]


def test_kontext_ref_ist_sicherer_link_streng() -> None:
    assert entscheidungen.kontext_ref_ist_sicherer_link(
        "https://github.com/HeartledAgentEngineer/agentic-engineering-playground/pull/302"
    )
    assert not entscheidungen.kontext_ref_ist_sicherer_link("https://github.com@evil.com/x")  # pii-schranke: erlaubt
    assert not entscheidungen.kontext_ref_ist_sicherer_link(r"https://evil.com\@github.com/a/b")
    assert not entscheidungen.kontext_ref_ist_sicherer_link("https://github.com:8443/a/b")
    assert not entscheidungen.kontext_ref_ist_sicherer_link("http://github.com/a/b")
    assert not entscheidungen.kontext_ref_ist_sicherer_link("javascript:alert(1)")
    assert not entscheidungen.kontext_ref_ist_sicherer_link("file:///C:/Windows/win.ini")
    assert not entscheidungen.kontext_ref_ist_sicherer_link("PR #302")
    assert not entscheidungen.kontext_ref_ist_sicherer_link("")


def test_validierung_secrets_laenge_kontrollzeichen_und_limits(daten_ordner: Path) -> None:
    # OpenAI-artiger Schlüssel abgelehnt, aber harmloses "task-123" erlaubt!
    k_ok, _ = _standard_karte(was="Bearbeite task-1234567890123456789012345 sauber.")
    assert "task-123" in k_ok.was

    with pytest.raises(entscheidungen.EntscheidungFehler, match="Secret-Muster"):
        _standard_karte(was="Nutze sk-1234567890abcdefghij123456 im Code.")  # pii-schranke: erlaubt
    with pytest.raises(entscheidungen.EntscheidungFehler, match="Secret-Muster"):
        _standard_karte(warum="Token ghp_abcdefghijklmnopqrstuvwxyz12345")  # pii-schranke: erlaubt
    with pytest.raises(entscheidungen.EntscheidungFehler, match="Kontrollzeichen"):
        _standard_karte(was="Hallo\x00Welt")
    with pytest.raises(entscheidungen.EntscheidungFehler, match="Limit"):
        _standard_karte(was="x" * (entscheidungen.MAX_TEXT_KURZ + 1))
    with pytest.raises(entscheidungen.EntscheidungFehler, match="Risiko"):
        _standard_karte(risiko="Extrem")
    with pytest.raises(entscheidungen.EntscheidungFehler, match="Kategorie"):
        _standard_karte(kategorie="unbekannt")
    with pytest.raises(entscheidungen.EntscheidungFehler, match="Absender"):
        _standard_karte(absender_werkzeug="fremd")

    # Max 20 offene Karten je Thema (1 ist schon offen -> 19 weitere erlaubt, 21. scheitert)
    for i in range(entscheidungen.MAX_OFFEN_JE_THEMA - 1):
        _standard_karte(was=f"Karte {i}")
    with pytest.raises(entscheidungen.EntscheidungFehler, match="Limit"):
        _standard_karte(was="Zu viel")


def test_sensible_themen_sperre_fail_closed(daten_ordner: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Selbst mit absender_werkzeug='hermes' lehnt Standard erlaube_sensibel=False ab!
    with pytest.raises(entscheidungen.EntscheidungFehler, match="sensibel"):
        _standard_karte(thema="personal-ai-agent", absender_werkzeug="hermes")

    monkeypatch.setattr("orbitdesk.anzeige.sensible_themen_lesen", lambda: ("bewerbung", "personal-ai-agent"))
    with pytest.raises(entscheidungen.EntscheidungFehler, match="sensibel"):
        _standard_karte(thema="bewerbung", absender_werkzeug="hermes")

    # Expliziter interner Hermes-Pfad darf anlegen, aber normale Leser sehen die Karte NICHT
    k_sens, tok_sens = _standard_karte(
        thema="personal-ai-agent",
        absender_werkzeug="hermes",
        erlaube_sensibel=True,
    )
    assert entscheidungen.offene_lesen(inkl_sensibel=False) == []
    assert entscheidungen.finden(k_sens.karte_id, inkl_sensibel=False) is None
    assert entscheidungen.status_mit_token(k_sens.karte_id, tok_sens) is None
    with pytest.raises(entscheidungen.EntscheidungFehler, match="nicht gefunden"):
        entscheidungen.antworten(k_sens.karte_id, "ja", inkl_sensibel=False)
    with pytest.raises(entscheidungen.EntscheidungFehler, match="nicht gefunden"):
        entscheidungen.spaeter(k_sens.karte_id, inkl_sensibel=False)

    # Nur mit inkl_sensibel=True sichtbar (status_mit_token bleibt für sensible Themen immer zu)
    assert [k.karte_id for k in entscheidungen.offene_lesen(inkl_sensibel=True)] == [k_sens.karte_id]
    assert entscheidungen.finden(k_sens.karte_id, inkl_sensibel=True) is not None


def test_antwort_zustellen_ohne_und_mit_bindung(daten_ordner: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Ohne absender_werkzeug -> sauber None
    k_ohne, _ = _standard_karte(absender_werkzeug=None)
    k_ohne_fertig = entscheidungen.antworten(k_ohne.karte_id, "ja")
    assert entscheidungen.antwort_zustellen(k_ohne_fertig) is None

    # Mit absender_werkzeug, aber ohne bestätigte Bindung -> sauber None
    k_mit, _ = _standard_karte(absender_werkzeug="codex")
    k_mit_fertig = entscheidungen.antworten(k_mit.karte_id, "anders", feedback="Erst Tests ergänzen.")
    monkeypatch.setattr(kaskade, "ziel_chat_fuer", lambda thema, ziel: None)
    assert entscheidungen.antwort_zustellen(k_mit_fertig) is None

    # Mit bestätigter Bindung -> ruft chat_nachricht.senden mit sauberer Nachricht auf
    gesendet: list[tuple[str, str, str, str]] = []

    def fake_senden(werkzeug: str, kennung: str, thema: str, nachricht: str, **_kwargs):
        gesendet.append((werkzeug, kennung, thema, nachricht))
        return chat_nachricht.SendeErgebnis(
            ok=True,
            status="zugestellt",
            harness=werkzeug,
            sitzung_id=kennung,
            meldung="ok",
        )

    monkeypatch.setattr(
        kaskade,
        "ziel_chat_fuer",
        lambda thema, ziel: {"werkzeug": "codex", "kennung": "thread-xyz-123"},
    )
    monkeypatch.setattr(chat_nachricht, "senden", fake_senden)

    erg = entscheidungen.antwort_zustellen(k_mit_fertig)
    assert erg is not None and erg.ok is True
    assert len(gesendet) == 1
    assert gesendet[0][0] == "codex"
    assert gesendet[0][1] == "thread-xyz-123"
    assert gesendet[0][2] == "orbitdesk"
    assert "ANDERS" in gesendet[0][3]
    assert "Erst Tests ergänzen." in gesendet[0][3]
    assert "thread-xyz-123" not in gesendet[0][3]


def test_cli_einreichen_liste_und_tty_schutz(
    daten_ordner: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Einreichen per CLI (ohne --sensibel-Flag!)
    rc = cli.main([
        "entscheidung", "einreichen",
        "--thema", "orbitdesk",
        "--was", "PR #302 mergen?",
        "--warum", "CI ist grün.",
        "--unveraendert", "Main-Branch bis zum Merge.",
        "--risiko", "Gering",
        "--vorschlag", "Ja, squash-mergen.",
        "--json",
    ])
    assert rc == 0
    ausgabe = json.loads(capsys.readouterr().out)
    karte_id = ausgabe["karte_id"]
    assert ausgabe["abruf_token"]
    assert "abruf_token_hash" not in ausgabe

    # Sensibles Thema per CLI wird immer abgelehnt (Exit 1)
    rc_sens = cli.main([
        "entscheidung", "einreichen",
        "--thema", "personal-ai-agent",
        "--was", "Test",
        "--warum", "Test",
        "--unveraendert", "Nichts",
        "--risiko", "Keins",
        "--vorschlag", "Ja",
        "--absender", "hermes",
    ])
    assert rc_sens == 1
    capsys.readouterr()

    # Liste --json enthält keinen Token-Hash
    rc_liste = cli.main(["entscheidung", "liste", "--json"])
    assert rc_liste == 0
    liste = json.loads(capsys.readouterr().out)
    assert len(liste) == 1
    assert liste[0]["karte_id"] == karte_id
    assert "abruf_token_hash" not in liste[0]

    # Non-TTY: antworten und spaeter MÜSSEN mit Exit 1 abbrechen!
    monkeypatch.setattr(cli, "_ist_interaktives_terminal", lambda: False)
    assert cli.main(["entscheidung", "antworten", karte_id, "ja"]) == 1
    assert "TTY" in capsys.readouterr().err
    assert cli.main(["entscheidung", "spaeter", karte_id]) == 1
    assert "TTY" in capsys.readouterr().err

    # Interaktives TTY, aber Bestätigung abgelehnt ("n") -> Exit 1, Karte bleibt offen
    monkeypatch.setattr(cli, "_ist_interaktives_terminal", lambda: True)
    with mock.patch("builtins.input", return_value="n"):
        assert cli.main(["entscheidung", "antworten", karte_id, "ja"]) == 1
    capsys.readouterr()
    assert entscheidungen.finden(karte_id).status == "offen"

    # Interaktives TTY mit "j" -> spaeter klappt
    with mock.patch("builtins.input", return_value="j"):
        assert cli.main(["entscheidung", "spaeter", karte_id]) == 0
    capsys.readouterr()
    assert entscheidungen.finden(karte_id).status == "offen"

    # Interaktives TTY mit "ja" -> antworten klappt
    with mock.patch("builtins.input", return_value="ja"):
        assert cli.main(["entscheidung", "antworten", karte_id, "ja"]) == 0
    capsys.readouterr()
    assert entscheidungen.finden(karte_id).status == "entschieden"
    assert entscheidungen.finden(karte_id).entscheidung == "ja"


def test_gleicher_zeitstempel_behaelt_einreichungsreihenfolge(daten_ordner: Path) -> None:
    # #112: zwei Karten in derselben Uhr-Auflösung – Reihenfolge darf nicht von der zufälligen karte_id abhängen
    from datetime import datetime, timezone
    gleich = datetime(2026, 12, 16, 12, 0, 0, tzinfo=timezone.utc)
    ids = [_standard_karte(was=f"Karte {i}", jetzt=gleich)[0].karte_id for i in range(6)]
    assert [k.karte_id for k in entscheidungen.offene_lesen()] == ids
