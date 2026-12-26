"""Tests: Faktensatz haengt wirklich im Orbi-Chat (#201 Schritt 2)."""
from orbitdesk import orbi_sitzung


class _Stub:
    verlauf: list = []

    def _systemtext(self, themen):
        return "SYS"


def _nachrichten():
    return orbi_sitzung.Sitzung._nachrichten(_Stub(), "hallo", [], None)


def test_fakten_stehen_als_systemzeile_im_chat():
    orbi_sitzung.fakten_setzen(lambda: "Kontingente: codex: LIMIT")
    try:
        zeilen = _nachrichten()
    finally:
        orbi_sitzung.fakten_setzen(None)
    assert zeilen[0]["content"] == "SYS"
    assert zeilen[1]["role"] == "system"
    assert "Belegter Zustand" in zeilen[1]["content"]
    assert "codex: LIMIT" in zeilen[1]["content"]


def test_ohne_quelle_keine_zusatzzeile():
    orbi_sitzung.fakten_setzen(None)
    zeilen = _nachrichten()
    assert len(zeilen) == 2          # System + Frage
    assert zeilen[1] == {"role": "user", "content": "hallo"}


def test_kaputte_quelle_bricht_den_chat_nicht():
    def kaputt():
        raise RuntimeError("Board weg")

    orbi_sitzung.fakten_setzen(kaputt)
    try:
        zeilen = _nachrichten()
    finally:
        orbi_sitzung.fakten_setzen(None)
    assert zeilen[-1] == {"role": "user", "content": "hallo"}
