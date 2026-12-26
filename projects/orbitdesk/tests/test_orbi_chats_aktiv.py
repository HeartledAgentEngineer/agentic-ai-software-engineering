"""Issue #327: Orbi beantwortet „Welche Chats arbeiten gerade?“ richtig (Thema, Harness-Name, Weg-Log, Kontext).

Nur Attrappen und Monkeypatch: keine echten Chats, Statusdateien oder Netzaufrufe.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from orbitdesk import (chat_discovery, chat_inspektor, chat_zuordnung, modi, orbi_log, orbi_sitzung, paare,
                             sprach_agent, sprach_zentrale)

UUID = "7c7e8fa2-e9c4-4289-935a-008d7c2a5f0a"
GEHEIMTITEL = "GEHEIMTITEL-XYZ"


def _vorschlag(quelle: str, sid: str, thema: str, titel: str = GEHEIMTITEL, zeit: str = "") -> chat_discovery.ChatVorschlag:
    return chat_discovery.ChatVorschlag(thema=thema, titel=titel, quelle=quelle, sitzung_id=sid, zeit=zeit)


def _rechnen_lassen(monkeypatch, chats: list) -> None:
    monkeypatch.setattr(chat_inspektor, "aktive_chats_aller_harnesse", lambda limit=5: chats)
    monkeypatch.setattr(chat_inspektor, "agent_ausfuehrungs_status", lambda *a, **k: {
        "aktiv": True, "status": "rechnet", "detail": "aktiv", "zeit": "2026-12-09T10:00:00"})


# --- (a) Thema statt Sitzungskennung -----------------------------------------------------------------------

def test_wer_rechnet_gerade_nimmt_thema_aus_zuordnung_nicht_die_kennung(monkeypatch):
    _rechnen_lassen(monkeypatch, [_vorschlag("Claude", UUID, UUID)])
    monkeypatch.setattr(chat_zuordnung, "zuordnung_lesen", lambda: {f"claude:{UUID}": "typefree"})
    monkeypatch.setattr(paare, "lesen", lambda *a, **k: [])
    (r,) = chat_inspektor.wer_rechnet_gerade()
    assert r["thema"] == "typefree"
    assert r["harness"] == "Claude"


def test_wer_rechnet_gerade_codex_thema_aus_paar(monkeypatch):
    thread = "11111111-2222-3333-4444-555555555555"
    _rechnen_lassen(monkeypatch, [_vorschlag("Codex", thread, "codex-sitzung-xyz")])
    monkeypatch.setattr(chat_zuordnung, "zuordnung_lesen", lambda: {})
    monkeypatch.setattr(paare, "lesen", lambda *a, **k: [paare.Paar("master-schalter", thread, "x.md")])
    (r,) = chat_inspektor.wer_rechnet_gerade()
    assert r["thema"] == "master-schalter"


def test_wer_rechnet_gerade_ohne_zuordnung_liefert_leeres_thema_nie_die_kennung(monkeypatch):
    _rechnen_lassen(monkeypatch, [_vorschlag("Claude", UUID, UUID), _vorschlag("Hermes", "h1", "titel-slug-aus-chat")])
    monkeypatch.setattr(chat_zuordnung, "zuordnung_lesen", lambda: {})
    monkeypatch.setattr(paare, "lesen", lambda *a, **k: [])
    rechnende = chat_inspektor.wer_rechnet_gerade()
    assert [r["thema"] for r in rechnende] == ["", ""]
    assert UUID not in repr([r["thema"] for r in rechnende])


def test_wer_rechnet_gerade_registriertes_thema_im_vorschlag_bleibt_erhalten(monkeypatch):
    _rechnen_lassen(monkeypatch, [_vorschlag("Hermes", "h1", "personal-ai-agent")])
    monkeypatch.setattr(chat_zuordnung, "zuordnung_lesen", lambda: {})
    monkeypatch.setattr(paare, "lesen", lambda *a, **k: [paare.Paar("personal-ai-agent", "0" * 36, "x.md")])
    (r,) = chat_inspektor.wer_rechnet_gerade()
    assert r["thema"] == "personal-ai-agent"


def test_bericht_nennt_claude_code_ohne_zugeordnetes_thema_statt_uuid(monkeypatch):
    rechnend = [{"thema": "", "harness": "Claude", "session_id": UUID, "status": "rechnet", "detail": "aktiv"}]
    monkeypatch.setattr(chat_inspektor, "wer_rechnet_gerade", lambda *a, **k: rechnend)
    monkeypatch.setattr(chat_inspektor, "aktive_chats_aller_harnesse", lambda limit=5: [])
    text = sprach_zentrale.welche_chats_arbeiten_bericht()
    assert "Claude Code ohne zugeordnetes Thema" in text
    assert UUID not in text and "im Thema ;" not in text and "im Thema ." not in text


def test_bericht_mit_thema_und_andere_berichte_nutzen_claude_code(monkeypatch):
    rechnend = [{"thema": "typefree", "harness": "Claude", "session_id": UUID, "status": "rechnet", "detail": "aktiv"},
                {"thema": "", "harness": "Codex", "session_id": "c1", "status": "rechnet", "detail": "aktiv"}]
    monkeypatch.setattr(chat_inspektor, "wer_rechnet_gerade", lambda *a, **k: rechnend)
    monkeypatch.setattr(chat_inspektor, "aktive_chats_aller_harnesse", lambda limit=5: [])
    assert "Claude Code im Thema typefree" in sprach_zentrale.welche_chats_arbeiten_bericht()
    assert "Claude Code im Thema typefree" in sprach_zentrale.wer_arbeitet_gerade_bericht()
    assert "Codex ohne zugeordnetes Thema" in sprach_zentrale.wer_arbeitet_gerade_bericht()
    assert "Claude Code im Thema typefree" in sprach_zentrale.lage_bericht()


# --- (b) Harness-Name „Claude Code“ in der Chat-Liste -------------------------------------------------------

def test_chatliste_je_harness_sagt_claude_code(monkeypatch):
    jetzt = datetime.now(timezone.utc)
    frisch = (jetzt - timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%S")
    monkeypatch.setattr(chat_inspektor, "wer_rechnet_gerade", lambda *a, **k: [])
    monkeypatch.setattr(chat_inspektor, "aktive_chats_aller_harnesse",
                        lambda limit=5: [_vorschlag("Claude", UUID, UUID, titel="Claude-Session 7c7e8fa2", zeit=frisch)])
    text = sprach_zentrale.welche_chats_arbeiten_bericht()
    assert "Claude Code" in text and "Antigravity" in text
    assert "Claude:" not in text and "Bei Hermes, Claude," not in text
    assert UUID not in text


# --- (c) Ereignis „weg“ in orbi.log ------------------------------------------------------------------------

def test_lesebefehl_name_passt_zu_ist_lokaler_lesebefehl():
    treffer = {
        "Welche Chats arbeiten gerade?": "aktive_chats",
        "Wie ist die genaue Lage bei dir?": "lage",
        "Wann ist das Limit wieder frei?": "wann_frei",
        "Welche Themen habe ich": "themen",
        "Lies mir die Gedanken von typefree vor": "gedanken",
        "Was fragt der Chat von typefree": "chat_detail",
    }
    for satz, name in treffer.items():
        assert sprach_agent.ist_lokaler_lesebefehl(satz), satz
        assert sprach_agent.lesebefehl_name(satz) == name, satz
    for satz in ("Wie schätzt du das ein?", "Hallo Orbi", ""):
        assert not sprach_agent.ist_lokaler_lesebefehl(satz)
        assert sprach_agent.lesebefehl_name(satz) == "-"


def test_antworten_schreibt_ein_weg_ereignis_lokal_ohne_wortlaut(monkeypatch):
    erfasst: list[tuple[str, dict]] = []
    monkeypatch.setattr(orbi_log, "ereignis", lambda name, /, **f: erfasst.append((name, f)))
    orbi_sitzung.zuruecksetzen()
    monkeypatch.setattr(sprach_zentrale, "aktive_chats_bericht", lambda: "Vorgelesen.")
    satz = "Welche Chats arbeiten gerade?"
    orbi_sitzung.antworten(satz, lambda s: None)
    weg = [e for e in erfasst if e[0] == "weg"]
    assert len(weg) == 1
    assert weg[0][1] == {"art": "lokal", "intent": "aktive_chats", "zeichen": len(satz)}
    assert satz not in repr(erfasst)


def test_antworten_weg_art_sperre_und_llm(monkeypatch):
    erfasst: list[tuple[str, dict]] = []
    monkeypatch.setattr(orbi_log, "ereignis", lambda name, /, **f: erfasst.append((name, f)))
    orbi_sitzung.zuruecksetzen()
    monkeypatch.setattr(sprach_agent, "stt_blockiert_grund", lambda **k: "sensibel")
    orbi_sitzung.antworten("Erzähl mir etwas Nettes", lambda s: None)
    assert erfasst[-1] == ("weg", {"art": "sperre", "intent": "-", "zeichen": len("Erzähl mir etwas Nettes")})


def test_leere_anfrage_schreibt_kein_weg_ereignis(monkeypatch):
    erfasst: list = []
    monkeypatch.setattr(orbi_log, "ereignis", lambda name, /, **f: erfasst.append(name))
    orbi_sitzung.zuruecksetzen()
    assert orbi_sitzung.antworten("   ", lambda s: None) == ""
    assert erfasst == []


def test_weg_ereignis_landet_in_der_logdatei_ohne_wortlaut(monkeypatch):
    orbi_sitzung.zuruecksetzen()
    monkeypatch.setattr(sprach_zentrale, "aktive_chats_bericht", lambda: "Vorgelesen.")
    orbi_sitzung.antworten("Welche Chats arbeiten gerade?", lambda s: None)
    orbi_log.schliessen()
    inhalt = orbi_log.pfad().read_text(encoding="utf-8")
    zeile = next(z for z in inhalt.splitlines() if " weg " in z)
    assert "art=lokal" in zeile and "intent=aktive_chats" in zeile and "zeichen=29" in zeile
    assert "Welche" not in zeile


# --- (d) Kontext: kompakte Chat-Zeilen ---------------------------------------------------------------------

def _kontext_still(monkeypatch, chats, rechnend, themen=()):
    monkeypatch.setattr(sprach_zentrale, "was_laeuft_wo", lambda: "")
    monkeypatch.setattr(sprach_zentrale, "offene_pruefungen_und_blocker", lambda: "")
    monkeypatch.setattr(sprach_zentrale, "haengende_arbeiten_bericht", lambda: "Nichts hängt")
    monkeypatch.setattr(chat_inspektor, "aktive_chats_aller_harnesse", lambda limit=5: chats)
    monkeypatch.setattr(chat_inspektor, "wer_rechnet_gerade", lambda *a, **k: rechnend)
    monkeypatch.setattr(chat_zuordnung, "zuordnung_lesen", lambda: {})
    monkeypatch.setattr(paare, "lesen", lambda *a, **k: [SimpleNamespace(thema=t, codex_thread="") for t in themen])
    monkeypatch.setattr(sprach_agent.signale, "alle_limits_lesen", lambda: [])


def test_kontext_enthaelt_chatzeilen_ohne_titel_und_kennung(monkeypatch):
    frisch = (datetime.now(timezone.utc) - timedelta(minutes=7)).strftime("%Y-%m-%dT%H:%M:%S")
    chats = [_vorschlag("Hermes", "h-geheim-1", "personal-ai-agent", zeit=frisch),
             _vorschlag("Claude", UUID, UUID, zeit=frisch)]
    rechnend = [{"thema": "typefree", "harness": "Claude", "session_id": "r-geheim-2", "status": "rechnet",
                 "detail": "aktiv", "zeit": frisch}]
    _kontext_still(monkeypatch, chats, rechnend, themen=("typefree", "personal-ai-agent"))
    monkeypatch.setattr(modi, "profil", lambda thema: SimpleNamespace(master="hermes", worker="codex"))
    text = sprach_agent.kontext_bauen()
    assert "Claude Code im Thema typefree (Master hermes): rechnet" in text
    assert "Hermes im Thema personal-ai-agent (Master hermes): vor 7 Minuten" in text
    assert "Claude Code ohne zugeordnetes Thema: vor 7 Minuten" in text
    for geheim in (GEHEIMTITEL, UUID, "h-geheim-1", "r-geheim-2"):
        assert geheim not in text


def test_kontext_chatzeilen_sind_begrenzt(monkeypatch):
    frisch = (datetime.now(timezone.utc) - timedelta(minutes=3)).strftime("%Y-%m-%dT%H:%M:%S")
    chats = [_vorschlag("Hermes", f"h{i}", "", zeit=frisch) for i in range(30)]
    _kontext_still(monkeypatch, chats, [])
    zeilen = sprach_agent._chat_zeilen_fuer_kontext()
    assert len(zeilen) == sprach_agent.KONTEXT_CHATZEILEN_MAX == 12



def test_sensible_fertig_meldung_ist_ruhig_ohne_hermes_vortrag(monkeypatch):
    """Wunsch 09.12.: sensible Themen melden nur „fertig, wartet auf dich“ – keine Inhalte, kein Hermes-Hinweis."""
    from orbitdesk import proaktiv_waechter

    monkeypatch.setattr(chat_inspektor, "ist_sensibles_thema", lambda t: t == "personal-ai-agent")

    def nie_lesen(*_a, **_k):
        raise AssertionError("bei sensiblen Themen nie Inhalte lesen")

    w = proaktiv_waechter.ProaktivWaechter()
    bindung = [("personal-ai-agent", "Claude", "s-1")]
    assert w.pruefen(bindung, status_fn=lambda _h, _s: {"status": "rechnet"}, stand_fn=nie_lesen) == []
    ereignis, = w.pruefen(bindung, status_fn=lambda _h, _s: {"status": "bereit"}, stand_fn=nie_lesen)
    assert ereignis.meldung == "personal-ai-agent in Claude Code ist fertig und wartet auf dich."
    assert "Hermes" not in ereignis.meldung and "sensibel" not in ereignis.meldung
