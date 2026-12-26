"""Tests für den Orbi-Planer (Werkzeugliste, Validierung, Ausführung, Chat-Anstoßen)."""
from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from orbitdesk import assistent, chat_register, chat_zuordnung, modi, orbi_planer as op

THEMEN = ["master-schalter", "personal-ai-agent", "portfolio-optimierung", "typefree"]


def roh(werkzeug: str, **args) -> dict:
    return {"werkzeug": werkzeug, "args": args}


def pruefen(schritte, aeusserung="", vorige="", themen=THEMEN):
    return op.validieren(schritte, themen, aeusserung, vorige)


def chat(werkzeug: str, kennung: str = "k-1", titel: str = "Titel") -> chat_register.Chat:
    return chat_register.Chat(werkzeug, kennung, titel, "", datetime.now(timezone.utc), werkzeug)


# --- Validator: Ablehnung ohne Ausführung ---------------------------------------------------------------

@pytest.mark.parametrize("schritte", [
    [roh("rm_rf")],                                                                     # unbekanntes Werkzeug
    [roh("status", unfug="x")],                                                         # unbekanntes Argument
    [roh("status")] * 13,                                                               # 13 Schritte
    [roh("thema_loeschen", thema="gibt-es-nicht")],                                     # unbekanntes Thema
    [roh("thema_loeschen", thema="master")],                                            # Teilstring-Thema
    [roh("thema_loeschen", thema="typefre")],                                           # Teilstring-Thema
    [roh("master_setzen", thema="typefree", rolle="gemini")],                           # unbekannte Rolle
    [roh("thema_uebergeben", thema="typefree", ziel="irgendwer")],                      # unbekannte Rolle
    [roh("master_setzen", thema="typefree", rolle="hermes")],                           # Hermes ohne Nennung
    [roh("thema_uebergeben", thema="typefree", ziel="hermes")],                         # Hermes ohne Nennung
    [roh("thema_uebergeben", thema="typefree")],                                        # Ziel fehlt: kein Standardziel
    [roh("thema_uebergeben")],                                                          # Thema und Ziel fehlen
    [roh("master_setzen", thema="typefree", rolle="claude", extra=1)],                  # unbekanntes Argument
    [],                                                                                 # leer
])
def test_validator_lehnt_ab_ohne_auszufuehren(schritte, monkeypatch):
    aufrufe = []
    for name in op.WERKZEUGE:
        w = op.WERKZEUGE[name]
        monkeypatch.setitem(op.WERKZEUGE, name, op.Werkzeug(w.name, w.art, w.erlaubt, w.vorlesen,
                                                           lambda a, n=name: aufrufe.append(n) or op.Ergebnis(True, "")))
    ergebnis = pruefen(schritte, "mach bitte etwas")
    assert isinstance(ergebnis, op.Rueckfrage)
    assert ergebnis.text
    assert aufrufe == []


def test_thema_nie_raten_exakt_und_aliasse():
    assert op.thema_aufloesen("Master Schalter", THEMEN) == "master-schalter"
    assert op.thema_aufloesen("personal_ai_agent", THEMEN) == "personal-ai-agent"
    assert op.thema_aufloesen("type free", THEMEN) == "typefree"
    assert op.thema_aufloesen("masterschalter", THEMEN) == "master-schalter"       # fester Alias
    assert op.thema_aufloesen("orbit desk", THEMEN) is None                         # Alias nur, wenn das Zielthema existiert
    assert op.thema_aufloesen("orbit desk", THEMEN + ["orbitdesk"]) == "orbitdesk"
    assert op.thema_aufloesen("master", THEMEN) is None                             # kein Teilstring
    assert op.thema_aufloesen("kosten", THEMEN + ["kosten-management"]) is None     # kein festes Muster


@pytest.mark.parametrize("text, erwartet", [
    ("antigravity", "agy"), ("Anti-Gravity", "agy"), ("anti gravity", "agy"), ("agy", "agy"),
    ("claude", "claude"), ("Claude Code", "claude"), ("codex", "codex"), ("Hermes", "hermes"),
    ("gemini", None), ("", None), ("irgendwer", None),
])
def test_rolle_erkennen(text, erwartet):
    assert op.rolle_erkennen(text) == erwartet


def test_hermes_nur_ausdruecklich_aktuell_oder_vorige_aeusserung():
    schritt = [roh("thema_uebergeben", thema="typefree", ziel="hermes")]
    assert isinstance(pruefen(schritt, "übergib typefree"), op.Rueckfrage)
    assert isinstance(pruefen(schritt, "übergib typefree an Hermes"), op.Plan)
    assert isinstance(pruefen(schritt, "und das gleiche für typefree", vorige="setze alles auf Hermes"), op.Plan)


def test_antigravity_wird_agy_nie_hermes():
    plan = pruefen([roh("thema_uebergeben", thema="master-schalter", ziel="antigravity")], "übergebe an antigravity")
    assert isinstance(plan, op.Plan)
    assert plan.schritte[0].args["ziel"] == "agy"
    assert plan.schritte[0].args["anstossen"] is False


def test_ziel_setzen_validiert_thema_und_text():
    plan = pruefen([roh("ziel_setzen", thema="typefree", text="PDF-Export stabil machen")], "setze ziel")
    assert isinstance(plan, op.Plan)
    assert plan.schritte[0].args["thema"] == "typefree"
    assert plan.schritte[0].args["text"] == "PDF-Export stabil machen"
    assert "Ziel" in plan.vorlesen()
    assert isinstance(pruefen([roh("ziel_setzen", thema="gibtsnicht", text="x")], "y"), op.Rueckfrage)
    assert isinstance(pruefen([roh("ziel_setzen", thema="typefree", text="x" * 301)], "z"), op.Rueckfrage)


def test_master_abgleichen_nennt_und_setzt_nur_abweichungen(monkeypatch):
    from orbitdesk import sprach_zentrale

    monkeypatch.setattr(sprach_zentrale, "master_wirklichkeit", lambda: [
        {"thema": "typefree", "master": "claude", "wirklich": "agy", "wirklich_alter": 600.0, "chats": 1},
        {"thema": "orbitdesk", "master": "claude", "wirklich": "claude", "wirklich_alter": 60.0, "chats": 2},
        {"thema": "personal-ai-agent", "master": "kontingent", "wirklich": "codex", "wirklich_alter": 60.0, "chats": 1},
        {"thema": "portfolio-optimierung", "master": "codex", "wirklich": None, "wirklich_alter": None, "chats": 0},
    ])
    plan = pruefen([roh("master_abgleichen")], "gleiche die master ab")
    assert isinstance(plan, op.Plan)
    text = plan.vorlesen()
    assert "typefree von claude auf agy" in text
    assert "orbitdesk" not in text and "personal-ai-agent" not in text   # passend bzw. „kontingent“ bleibt außen vor

    aufrufe = []
    monkeypatch.setattr("orbitdesk.modi.master_setzen",
                        lambda thema, master, **k: aufrufe.append((thema, master)))
    lauf = op.ausfuehren(plan)
    assert aufrufe == [("typefree", "agy")]
    assert lauf.ok and "typefree" in lauf.text()


def test_master_abgleichen_ohne_abweichung_sagt_das_ehrlich(monkeypatch):
    from orbitdesk import sprach_zentrale

    monkeypatch.setattr(sprach_zentrale, "master_wirklichkeit", lambda: [
        {"thema": "orbitdesk", "master": "claude", "wirklich": "claude", "wirklich_alter": 60.0, "chats": 1},
    ])
    plan = pruefen([roh("master_abgleichen")], "x")
    assert isinstance(plan, op.Plan)
    assert "nichts anzugleichen" in plan.vorlesen()
    lauf = op.ausfuehren(plan)
    assert lauf.ok and "Nichts abzugleichen" in lauf.text()


def test_umbenennung_wird_mitgefuehrt():
    plan = pruefen([
        roh("thema_umbenennen", alt="master schalter", neu="Orbit Desk"),
        roh("master_setzen", thema="master-schalter", rolle="claude"),      # altes Thema A ...
        roh("goal_schritt_setzen", thema="orbitdesk", text="weiter"),       # ... und neues B gelten, laufen auf B
    ], "benenne um")
    assert isinstance(plan, op.Plan)
    assert plan.schritte[0].args == {"alt": "master-schalter", "neu": "orbitdesk"}
    assert plan.schritte[1].args["thema"] == "orbitdesk"
    assert plan.schritte[2].args["thema"] == "orbitdesk"


def test_umbenennung_auf_vorhandenen_namen_wird_abgelehnt():
    assert isinstance(pruefen([roh("thema_umbenennen", alt="typefree", neu="master-schalter")], "x"), op.Rueckfrage)
    assert isinstance(pruefen([roh("thema_umbenennen", alt="typefree", neu="Ungültig!")], "x"), op.Rueckfrage)


def test_vorlesen_kommt_aus_dem_code_und_loeschen_verlangt_ja_loeschen():
    plan = pruefen([roh("thema_umbenennen", alt="typefree", neu="tf"), roh("master_setzen", thema="tf", rolle="codex")], "x")
    text = plan.vorlesen()
    assert "Erstens" in text and "Zweitens" in text and text.endswith("Passt das?")
    loeschen = pruefen([roh("thema_loeschen", thema="typefree")], "x")
    assert loeschen.hat_loeschen and not loeschen.nur_lesend
    assert "ja, löschen" in loeschen.vorlesen()
    assert pruefen([roh("status")], "x").nur_lesend


def test_vorlesen_der_uebergabe_nennt_den_alten_chat_nicht_benachrichtigt():
    plan = pruefen([roh("thema_uebergeben", thema="typefree", ziel="codex", anstossen=True)], "x")
    assert "der alte Chat wird nicht benachrichtigt" in plan.vorlesen()


# --- Ausführung ---------------------------------------------------------------------------------------

def test_zweiter_schritt_scheitert_dritter_laeuft_nicht(monkeypatch):
    log = []
    monkeypatch.setattr(assistent, "thema_umbenennen", lambda a, b: log.append(("ren", a, b)) or (True, "ok"))
    monkeypatch.setattr(modi, "master_setzen", lambda t, r: (_ for _ in ()).throw(
        modi.ModusFehler(r"Datei C:\Users\<user>\geheim\x.json nicht lesbar")))
    monkeypatch.setattr(modi, "worker_setzen", lambda t, r: log.append(("worker", t, r)))
    plan = pruefen([
        roh("thema_umbenennen", alt="typefree", neu="tf"),
        roh("master_setzen", thema="tf", rolle="codex"),
        roh("worker_setzen", thema="tf", rolle="claude"),
    ], "x")
    gesehen = []
    lauf = op.ausfuehren(plan, lambda s, e: gesehen.append((s.werkzeug, e.ok)))
    assert log == [("ren", "typefree", "tf")]                      # der dritte Schritt lief NICHT
    assert [(s.werkzeug, e.ok) for s, e in lauf.ergebnisse] == [("thema_umbenennen", True), ("master_setzen", False)]
    assert gesehen == [("thema_umbenennen", True), ("master_setzen", False)]
    assert [s.werkzeug for s in lauf.offen] == ["worker_setzen"]
    assert not lauf.ok
    text = lauf.text()
    assert "Erstens" in text and "Zweitens ist fehlgeschlagen" in text and "Nicht ausgeführt" in text
    assert "drittens den Ausführer für tf" in text
    assert "C:\\" not in text and "geheim" not in text            # Pfade werden bereinigt


def test_lesender_plan_ruft_nur_lesende_funktion(monkeypatch):
    monkeypatch.setattr(op.sprach_zentrale, "wartende_limit_tasks_bericht", lambda: "Es warten 2 Chats")
    lauf = op.ausfuehren(pruefen([roh("wartende_tasks")], "x"))
    assert lauf.ok and lauf.text() == "Es warten 2 Chats."


# --- partner_chat und Rückmeldung je Vorgangsphase ---------------------------------------------------------

def uebersicht_mit(monkeypatch, *zeilen):
    monkeypatch.setattr(chat_zuordnung, "uebersicht", lambda *a, **k: list(zeilen))


def test_partner_chat_nur_bestaetigt_oder_paar(monkeypatch):
    uebersicht_mit(monkeypatch, (chat("agy", "a-1"), "typefree", chat_zuordnung.GRUND_BESTAETIGT))
    ref = op.partner_chat("typefree", "agy")
    assert isinstance(ref, assistent.ChatRef) and (ref.werkzeug, ref.kennung) == ("agy", "a-1")
    uebersicht_mit(monkeypatch, (chat("codex", "c-1"), "typefree", chat_zuordnung.GRUND_PAAR))
    assert isinstance(op.partner_chat("typefree", "codex"), assistent.ChatRef)


@pytest.mark.parametrize("grund", [chat_zuordnung.GRUND_ORDNER, chat_zuordnung.GRUND_STICHWORT, chat_zuordnung.GRUND_UNBEKANNT])
def test_partner_chat_vorschlaege_zaehlen_nicht(monkeypatch, grund):
    uebersicht_mit(monkeypatch, (chat("agy", "a-1"), "typefree", grund))
    antwort = op.partner_chat("typefree", "agy")
    assert isinstance(antwort, str) and "kein bestätigter Chat" in antwort


def test_partner_chat_mehrere_oder_falsches_thema_oder_werkzeug(monkeypatch):
    uebersicht_mit(monkeypatch,
                   (chat("agy", "a-1"), "typefree", chat_zuordnung.GRUND_BESTAETIGT),
                   (chat("agy", "a-2"), "typefree", chat_zuordnung.GRUND_BESTAETIGT))
    assert "mehrere" in op.partner_chat("typefree", "agy")
    uebersicht_mit(monkeypatch, (chat("agy", "a-1"), "anderes", chat_zuordnung.GRUND_BESTAETIGT),
                   (chat("codex", "c-1"), "typefree", chat_zuordnung.GRUND_BESTAETIGT))
    assert isinstance(op.partner_chat("typefree", "agy"), str)


def test_partner_chat_lesefehler_nennt_keinen_pfad(monkeypatch):
    def kaputt(*a, **k):
        raise OSError(r"C:\geheim\register")
    monkeypatch.setattr(chat_zuordnung, "uebersicht", kaputt)
    text = op.partner_chat("typefree", "agy")
    assert isinstance(text, str) and "geheim" not in text


@pytest.mark.parametrize("phase, muss, darf_nicht, ok", [
    ("gesendet", "abgeschickt, Empfang noch nicht bestätigt", ("erfolgreich",), True),
    ("im_postfach", "liegt im Postfach und wartet auf Abholung", ("erfolgreich", "angestoßen"), True),
    ("rolle_gesetzt", "Chat nicht angestoßen, weil kein Chat da ist", ("erfolgreich", "abgeschickt"), True),
    ("fehler", "Zustellung nicht gestartet", ("erfolgreich", "abgeschickt"), False),
    ("unklar", "Zustellung unklar, nicht erneut gesendet", ("erfolgreich", "abgeschickt"), False),
])
def test_phase_text_je_vorgangsphase(phase, muss, darf_nicht, ok):
    erg = op.phase_text("typefree", "agy", phase, "Grund X" if phase in ("fehler", "unklar") else None, True, "kein Chat da ist")
    assert erg.ok is ok
    assert muss in erg.text
    for wort in darf_nicht:
        assert wort not in erg.text


def test_uebergeben_ruft_assistent_mit_ref_und_ohne_von_chat(monkeypatch):
    uebersicht_mit(monkeypatch, (chat("agy", "a-1"), "typefree", chat_zuordnung.GRUND_BESTAETIGT))
    monkeypatch.setattr(op, "_aktueller_master", lambda thema: "hermes")
    aufrufe = []

    def uebergeben(thema, ziel, **kw):
        aufrufe.append((thema, ziel, kw))
        return SimpleNamespace(phase="gesendet", fehler=None)
    monkeypatch.setattr(assistent, "uebergeben", uebergeben)
    plan = pruefen([roh("thema_uebergeben", thema="typefree", ziel="antigravity", anstossen=True, von="hermes")],
                   "von Hermes zu Antigravity")
    lauf = op.ausfuehren(plan)
    assert lauf.ok and "abgeschickt" in lauf.text()
    (thema, ziel, kw), = aufrufe
    assert (thema, ziel) == ("typefree", "agy")
    assert kw["von_chat"] is None
    assert kw["nach_chat"] == assistent.ChatRef("agy", "a-1")


def test_von_ist_nur_vorbedingung_abweichung_aendert_nichts(monkeypatch):
    monkeypatch.setattr(op, "_aktueller_master", lambda thema: "claude")
    monkeypatch.setattr(assistent, "uebergeben", lambda *a, **k: pytest.fail("darf nicht gerufen werden"))
    plan = pruefen([roh("thema_uebergeben", thema="typefree", ziel="agy", von="hermes")], "von hermes zu agy")
    lauf = op.ausfuehren(plan)
    assert not lauf.ok and "nicht Hermes" in lauf.text() and "nichts geändert" in lauf.text()


def test_uebergeben_ohne_chat_sagt_rolle_gesetzt_chat_nicht_angestossen(monkeypatch):
    uebersicht_mit(monkeypatch)
    monkeypatch.setattr(assistent, "uebergeben", lambda *a, **k: SimpleNamespace(phase="rolle_gesetzt", fehler=None))
    lauf = op.ausfuehren(pruefen([roh("thema_uebergeben", thema="typefree", ziel="agy", anstossen=True)], "x"))
    text = lauf.text()
    assert "Rolle auf Antigravity gesetzt" in text and "Chat nicht angestoßen, weil kein bestätigter Chat" in text
    assert "erfolgreich" not in text and "abgeschickt" not in text


def test_ausfuehren_schreibt_aktionen_ins_entscheidungsprotokoll(monkeypatch):
    """Jede bestätigt ausgeführte Orbi-Aktion landet im Entscheidungsprotokoll (feste Begriffe, kein Inhalt)."""
    from orbitdesk import protokoll

    monkeypatch.setattr("orbitdesk.modi.master_setzen", lambda thema, master, **k: None)
    lauf = op.ausfuehren(pruefen([roh("master_setzen", thema="typefree", rolle="claude")], "setze den master auf claude"))
    assert lauf.ok
    eintraege = protokoll.lesen(limit=10)
    assert eintraege, "Es muss ein Protokolleintrag entstehen"
    letzter = eintraege[-1]
    assert letzter["entscheidung"] == "orbi_master_setzen"
    assert letzter["thema"] == "typefree"
    assert letzter["grund"] == "ok"


def test_ausfuehren_protokolliert_fehler_mit_grund(monkeypatch):
    from orbitdesk import protokoll

    def kaputt(*a, **k):
        raise assistent.AssistentFehler("Thema gerade belegt")
    monkeypatch.setattr(assistent, "uebergeben", kaputt)
    uebersicht_mit(monkeypatch)
    lauf = op.ausfuehren(pruefen([roh("thema_uebergeben", thema="typefree", ziel="codex")], "x"))
    assert not lauf.ok
    eintraege = protokoll.lesen(limit=10)
    assert eintraege[-1]["entscheidung"] == "orbi_thema_uebergeben"
    assert "Thema gerade belegt" in eintraege[-1]["grund"]


def test_ausnahme_wird_zu_bereinigtem_ergebnis(monkeypatch):
    def kaputt(*a, **k):
        raise assistent.AssistentFehler(r"Thema gerade belegt: C:\Users\<user>\y.json")  # pii-schranke: erlaubt
    monkeypatch.setattr(assistent, "uebergeben", kaputt)
    uebersicht_mit(monkeypatch)
    lauf = op.ausfuehren(pruefen([roh("thema_uebergeben", thema="typefree", ziel="codex")], "x"))
    assert not lauf.ok and "C:\\" not in lauf.text() and "Thema gerade belegt" in lauf.text()
