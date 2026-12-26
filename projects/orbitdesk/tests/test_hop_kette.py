"""Tests für einheitliches Herkunfts-Präfix, Hop-Kette und `--as-user`-Fallback (Issue #324)."""
from __future__ import annotations

from pathlib import Path

from orbitdesk import agy_senden, chat_nachricht


def test_herkunft_kopfzeile_praefix_und_mehrfach_hops() -> None:
    # 1. Start von ExamTrainer -> Codex
    n1 = chat_nachricht.nachricht_mit_herkunft(
        "Bitte Fallstudie #263 prüfen.",
        praefix="ExamTrainer",
        quelle_harness="ExamTrainer",
        ziel_harness="codex",
        ziel_thema="weiterbildung",
        zeit="2026-12-09T18:00:00+00:00",
    )
    assert n1.startswith(":ExamTrainer | Von: ExamTrainer | An: Codex (weiterbildung) | Zeit: 2026-12-09T18:00:00+00:00")
    assert "Kette: ExamTrainer → Codex" in n1
    assert "sichtbar in der Kopfzeile deiner Antwort" in n1

    # 2. Weiterdelegation Codex -> Antigravity übernimmt bestehende Hops automatisch!
    n2 = chat_nachricht.nachricht_mit_herkunft(
        n1,
        praefix="OrbitDesk",
        quelle_harness="codex",
        quelle_kennung="3f8a9911-2222-3333-4444-555566667777",
        ziel_harness="agy",
        ziel_thema="weiterbildung",
        zeit="2026-12-09T18:05:00+00:00",
    )
    assert n2.startswith(":OrbitDesk | Von: Codex (3f8a…) | An: Antigravity (weiterbildung)")
    assert "Kette: ExamTrainer → Codex → Antigravity" in n2
    # Volle Chat-ID darf niemals im Text auftauchen!
    assert "3f8a9911-2222-3333-4444-555566667777" not in n2

    # 3. Weiterdelegation Antigravity -> Claude erweitert die Kette lückenlos
    n3 = chat_nachricht.nachricht_mit_herkunft(
        n2,
        praefix=":Übergabe",
        quelle_harness="agy",
        quelle_kennung="abcd1234-ef56-7890-abcd-ef1234567890",
        ziel_harness="claude",
        ziel_thema="weiterbildung",
    )
    assert n3.startswith(":Übergabe | Von: Antigravity (abcd…) | An: Claude (weiterbildung)")
    assert "Kette: ExamTrainer → Codex → Antigravity → Claude" in n3


def test_chat_nachricht_senden_mit_herkunft_alle_harnesses(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr("orbitdesk.signale.daten_ordner", lambda: tmp_path)
    gesendet_agy: list[tuple[str, str, str, bool]] = []

    def fake_agy(sid: str, txt: str, *, titel: str = "", als_user: bool = False) -> str:
        gesendet_agy.append((sid, txt, titel, als_user))
        return "ok"

    erg = chat_nachricht.senden(
        "agy",
        "11111111-2222-3333-4444-555566667777",
        "weiterbildung",
        "Aufgabe aus ExamTrainer",
        agy_fn=fake_agy,
        praefix="ExamTrainer",
        quelle_harness="codex",
        quelle_kennung="3f8a9999",
        hops=("ExamTrainer",),
        als_user=True,
    )
    assert erg.ok is True
    assert len(gesendet_agy) == 1
    assert gesendet_agy[0][3] is True
    assert gesendet_agy[0][1].startswith(":ExamTrainer | Von: Codex (3f8a…) | An: Antigravity (weiterbildung)")
    assert "Kette: ExamTrainer → Codex → Antigravity" in gesendet_agy[0][1]

    # Claude-Pfad schreibt Herkunfts-Kopfzeile ebenfalls in die Rückmeldungsdatei
    erg_cl = chat_nachricht.senden(
        "claude",
        "22222222-2222-3333-4444-555566667777",
        "orbitdesk",
        "Bitte übernehmen.",
        praefix="Übergabe",
        quelle_harness="agy",
        quelle_kennung="9abc0000",
        hops=("Claude", "Codex"),
    )
    assert erg_cl.ok is True
    dateien = list((tmp_path / "chat_nachrichten" / "claude" / "22222222-2222-3333-4444-555566667777").glob("msg-*.json"))
    assert len(dateien) == 1
    roh = dateien[0].read_text(encoding="utf-8")
    assert ":Übergabe" in roh
    assert "Claude → Codex → Antigravity → Claude" in roh


def test_agy_senden_als_user_und_fallback() -> None:
    aufrufe: list[list[str]] = []

    def fake_lauf(befehl: list[str], _env: dict[str, str], _timeout: int) -> tuple[int, str]:
        aufrufe.append(list(befehl))
        # Erster Aufruf mit --as-user schlägt fehl (z. B. kein Sidecar) -> Fallback ohne --as-user klappt!
        if "--as-user" in befehl:
            return 1, "only available to sidecars"
        return 0, "ok"

    erg = agy_senden.nachricht_senden(
        "11111111-2222-3333-4444-555566667777",
        ":OrbitDesk Test",
        titel="orbitdesk",
        lauf=fake_lauf,
        umgebung={"ANTIGRAVITY_LS_ADDRESS": "127.0.0.1:9999", "ANTIGRAVITY_CSRF_TOKEN": "tok"},
        als_user=True,
        modell="pro",
    )
    assert erg == "ok"
    assert len(aufrufe) == 2
    assert "--as-user" in aufrufe[0] and "--model" in aufrufe[0]
    assert "--as-user" not in aufrufe[1]
