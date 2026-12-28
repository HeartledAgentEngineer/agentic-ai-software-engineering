"""Tests für die einheitliche 4-Harness-Übergabe-Kaskade (`kaskade.py`, #106/#209)."""
from __future__ import annotations

import json
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from orbitdesk import (
    agy_senden,
    anzeige,
    assistent,
    assistent_vorgaenge as av,
    besitz,
    chat_nachricht,
    chat_zuordnung,
    claude_hook,
    codex_senden,
    kaskade,
    kosten_budget,
    matrix_konfiguration as mk,
    modi,
    paare,
    postfach,
    signale,
    vorgaenge,
    zustand,
)

JETZT = datetime(2026, 11, 29, 13, 0, tzinfo=timezone.utc)
KOPF_ZEIT = JETZT - timedelta(minutes=2)
HEAD = "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678"
HEAD_KURZ = HEAD[:8]
CODEX_THREAD = "015accde-1234-7000-8000-000000000000"
AGY_CHAT = "aaaaaaaa-1111-4111-8111-111111111111"
CLAUDE_CHAT = "bbbbbbbb-2222-4222-8222-222222222222"
HERMES_CHAT = "local_hermes_20261129_01"


@pytest.fixture
def umgebung(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    monkeypatch.setenv("ORBITDESK_DATEN", str(tmp_path / "daten"))
    monkeypatch.setenv("ORBITDESK_CODEX_SESSIONS", str(tmp_path / "codex"))
    monkeypatch.setenv("ORBITDESK_REPO", str(repo))
    anzeige.automatik_setzen(True)
    return repo


def _thema_vorbereiten(
    repo: Path,
    thema: str,
    *,
    profil_master: str = "kontingent",
    besitzer: str = "claude",
    mit_paar: bool = True,
    bereit: bool = True,
    kopf_zeit: datetime = KOPF_ZEIT,
) -> Path:
    laufend = paare.laufend_bilden(thema)
    if mit_paar:
        paare.setzen(thema, CODEX_THREAD, laufend, aktiv=True)
    else:
        modi.thema_anlegen(thema, master=profil_master, repo=repo)
    datei = repo / laufend
    datei.parent.mkdir(parents=True, exist_ok=True)
    status_wort = "ja" if bereit else "nein"
    datei.write_text(f"Übergabebereit: {status_wort} · {kopf_zeit.isoformat()} · {HEAD_KURZ}\n# Stand\n", encoding="utf-8")
    if mit_paar:
        modi.master_setzen(thema, profil_master, repo=repo)
    besitz.schreiben(besitz.pfad(repo, laufend), f"{besitzer} {kopf_zeit.isoformat()} modus {thema}")
    return datei


def _stand(h: str, z: str, prozent: float | None = 10.0, reset_delta: timedelta | None = timedelta(hours=3)) -> kaskade.HarnessStand:
    return kaskade.HarnessStand(h, z, z, prozent, (JETZT + reset_delta) if reset_delta else None)


# --- Rotation & Einstellungen -----------------------------------------------------------

def test_rotation_parsen_und_standard_kaskade(umgebung):
    assert mk.STANDARD_ROTATION_TEXT in mk.VERFUEGBARE_ROTATIONEN
    assert mk.themen_einstellungen_lesen("unbekanntes-thema")["rotation"] == mk.STANDARD_ROTATION_TEXT
    assert mk.kaskade_reihenfolge("unbekanntes-thema") == ("claude", "codex", "agy", "hermes")
    assert mk.rotation_parsen("Antigravity ➔ Hermes ➔ Codex") == ("agy", "hermes", "codex")
    assert mk.rotation_parsen("Standard (nach globalem Kontingent)") == ("claude", "codex", "agy", "hermes")
    assert mk.rotation_parsen("unsinn") == ("claude", "codex", "agy", "hermes")
    assert anzeige.kaskade_rueckweg_an() is False
    anzeige.kaskade_rueckweg_setzen(True)
    assert anzeige.kaskade_rueckweg_an() is True
    assert anzeige.auto_chat_anlegen_lesen() is False
    anzeige.auto_chat_anlegen_setzen(True)
    assert anzeige.auto_chat_anlegen_lesen() is True


# --- Verfügbarkeit aller 4 Harnesses (fail-closed, inkl. #141 Antigravity) ---------------

def test_harness_verfuegbarkeit_fail_closed_alle_vier(umgebung):
    frisch = JETZT - timedelta(minutes=1)
    veraltet = JETZT - timedelta(minutes=15)
    reset_zukunft = JETZT + timedelta(hours=3)

    # Claude frei vs Limit vs veraltet
    cl_frei = signale.Kontingent("Claude", (signale.Fenster("5h", 20.0, reset_zukunft), signale.Fenster("Woche", 40.0, reset_zukunft)), stand=frisch)
    cl_limit = signale.Kontingent("Claude", (signale.Fenster("5h", 10.0, reset_zukunft), signale.Fenster("Woche", 98.0, reset_zukunft)), stand=frisch)
    cl_alt = signale.Kontingent("Claude", (signale.Fenster("5h", 10.0, reset_zukunft), signale.Fenster("Woche", 10.0, reset_zukunft)), stand=veraltet)
    assert kaskade.harness_verfuegbarkeit("claude", jetzt=JETZT, schwelle=95, claude=cl_frei).zustand == kaskade.FREI
    assert kaskade.harness_verfuegbarkeit("claude", jetzt=JETZT, schwelle=95, claude=cl_limit).zustand == kaskade.LIMIT
    assert kaskade.harness_verfuegbarkeit("claude", jetzt=JETZT, schwelle=95, claude=cl_alt).zustand == kaskade.UNBEKANNT

    # Antigravity (5h und Woche gemessen): frei, Limit, 429-Probe, unkonfiguriert
    gem_frei = signale.Kontingent(
        "Gemini",
        (
            signale.Fenster("Gemini 5h", 50.0, reset_zukunft),
            signale.Fenster("Gemini Woche", 60.0, reset_zukunft),
            signale.Fenster("GPT/Claude 5h", 0.0, reset_zukunft),
            signale.Fenster("GPT/Claude Woche", None, None),
        ),
        stand=frisch,
    )
    assert kaskade.harness_verfuegbarkeit(
        "agy", jetzt=JETZT, schwelle=95, gemini=gem_frei, agy_konfiguriert=True, agy_probe_429=False
    ).zustand == kaskade.FREI
    assert kaskade.harness_verfuegbarkeit(
        "agy", jetzt=JETZT, schwelle=95, gemini=gem_frei, agy_konfiguriert=True, agy_probe_429=True
    ).zustand == kaskade.LIMIT
    assert kaskade.harness_verfuegbarkeit(
        "agy", jetzt=JETZT, schwelle=95, gemini=gem_frei, agy_konfiguriert=False, agy_probe_429=False
    ).zustand == kaskade.UNBEKANNT

    # Hermes: ohne Chat unbekannt, mit Budget-Stopp Limit, mit Chat + Budget frei
    assert kaskade.harness_verfuegbarkeit("hermes", jetzt=JETZT, thema="typefree").zustand == kaskade.UNBEKANNT
    chat_zuordnung.bestaetigen("hermes", HERMES_CHAT, "typefree")
    assert kaskade.harness_verfuegbarkeit("hermes", jetzt=JETZT, thema="typefree").zustand == kaskade.FREI
    kosten_budget.budget_limit_setzen("typefree", 0.14)
    kosten_budget.verbrauch_buchen("typefree", modell="deepseek-v4.1-flash", input_tokens=1_000_000, output_tokens=0)
    assert kaskade.harness_verfuegbarkeit("hermes", jetzt=JETZT, thema="typefree").zustand == kaskade.LIMIT


# --- Datenschutz-Vorrangregel (R116/R117 Pflichtfall) -----------------------------------

def test_sensibles_thema_auf_festem_nicht_hermes_master_befund_und_harter_einzug(umgebung):
    """Sensibles Thema fest auf `agy` wird profilunabhängig erkannt und hart nach `hermes` eingezogen."""
    _thema_vorbereiten(umgebung, "personal-ai-agent", profil_master="agy", besitzer="agy", mit_paar=False)

    # Stufe A: Profilunabhängige Erkennung (auch bei Automatik aus!)
    befunde = kaskade.sensible_befunde(repo=umgebung)
    assert len(befunde) == 1
    assert befunde[0].thema == "personal-ai-agent"
    assert befunde[0].status == "sensibel_verstoss"
    assert befunde[0].profil_master == "agy"

    # Stufe B1: Ohne gebundenen Hermes-Chat -> sichtbarer Blocker, nie Rotation zu Codex/Claude
    staende_ohne_chat = kaskade.lauf(
        JETZT, repo=umgebung, schwelle=95, an=True, head=HEAD, warte=lambda _s: None,
        verfuegbarkeiten_fn=lambda _t: {
            "claude": _stand("claude", kaskade.FREI),
            "codex": _stand("codex", kaskade.FREI),
            "agy": _stand("agy", kaskade.LIMIT, 100.0),
            "hermes": _stand("hermes", kaskade.UNBEKANNT),
        },
    )
    assert len(staende_ohne_chat) == 1
    assert staende_ohne_chat[0].phase == "sensibel_verstoss_kein_hermes_chat"
    assert modi.profil("personal-ai-agent").master == "agy"

    # Stufe B2: Mit gebundenem Hermes-Chat -> harter Sicherheits-Einzug nach `hermes` (`master="hermes"` dauerhaft)
    chat_zuordnung.bestaetigen("hermes", HERMES_CHAT, "personal-ai-agent")
    geweckt: list[list[str]] = []

    def _fortsetzer(vid, *, repo=None, jetzt=None, git=None):
        return assistent.fortsetzen(
            vid, repo=repo, jetzt=jetzt, git=git,
            hermes_transport=lambda cmd: (geweckt.append(cmd), 0)[1],
        )

    staende = kaskade.lauf(
        JETZT, repo=umgebung, schwelle=95, an=True, git=lambda _r, _a: HEAD, warte=lambda _s: None,
        verfuegbarkeiten_fn=lambda _t: {
            "claude": _stand("claude", kaskade.FREI),
            "codex": _stand("codex", kaskade.FREI),
            "agy": _stand("agy", kaskade.FREI),
            "hermes": _stand("hermes", kaskade.FREI),
        },
        fortsetzer=_fortsetzer,
    )
    assert len(staende) == 1
    assert staende[0].phase == "im_postfach"
    # Profil steht jetzt dauerhaft fest auf `hermes` (`kontingent_behalten=False`)!
    assert modi.profil("personal-ai-agent").master == "hermes"
    marke = besitz.lesen(besitz.pfad(umgebung, paare.laufend_bilden("personal-ai-agent")))
    assert besitz.besitzer(marke) == "hermes"
    assert len(geweckt) == 1 and "--resume" in geweckt[0] and HERMES_CHAT in geweckt[0]

    # Quittieren des nicht-Codex-Automatikvorgangs über `marke_pruefen` klappt
    vorgang = av.lesen_geprueft()[-1]
    quittiert = av.quittieren(vorgang.id, "neu", repo=umgebung)
    assert quittiert.phase == "bestaetigt"

    # Stufe C: Auf Hermes sicher angekommen -> 0 Befunde und verlässt Hermes niemals (auch nicht bei `master=kontingent`)
    assert kaskade.sensible_befunde(repo=umgebung) == []
    assert kaskade.kaskade_faellige(
        jetzt=JETZT + timedelta(hours=1), repo=umgebung, schwelle=95, an=True, rueckweg_an=True,
        verfuegbarkeiten_fn=lambda _t: {
            "claude": _stand("claude", kaskade.FREI, 0.0),
            "codex": _stand("codex", kaskade.FREI, 0.0),
            "agy": _stand("agy", kaskade.FREI, 0.0),
            "hermes": _stand("hermes", kaskade.LIMIT, 100.0),
        },
    ) == []


# --- 4-Harness-Rotation, Profil-Erhalt & Rückweg ----------------------------------------

def test_kaskade_claude_zu_agy_behaelt_kontingent_profil_und_schuetzt_feste_master(umgebung):
    """Bei Claude+Codex im Limit rotiert `kontingent`-Thema direkt `claude -> agy` und behält `master='kontingent'`."""
    _thema_vorbereiten(umgebung, "orbitdesk", profil_master="kontingent", besitzer="claude", mit_paar=True)
    _thema_vorbereiten(umgebung, "fest-thema", profil_master="claude", besitzer="claude", mit_paar=False)
    chat_zuordnung.bestaetigen("agy", AGY_CHAT, "orbitdesk")
    chat_zuordnung.bestaetigen("agy", "cccccccc-3333-4333-8333-333333333333", "fest-thema")

    def _fortsetzer(vid, *, repo=None, jetzt=None, git=None):
        return assistent.fortsetzen(vid, repo=repo, jetzt=jetzt, git=git, agy_transport=lambda *_a: (0, "{}"))

    staende = kaskade.lauf(
        JETZT, repo=umgebung, schwelle=95, an=True, git=lambda _r, _a: HEAD, warte=lambda _s: None,
        verfuegbarkeiten_fn=lambda _t: {
            "claude": _stand("claude", kaskade.LIMIT, 100.0),
            "codex": _stand("codex", kaskade.LIMIT, 99.0),
            "agy": _stand("agy", kaskade.FREI, 30.0),
            "hermes": _stand("hermes", kaskade.UNBEKANNT),
        },
        fortsetzer=_fortsetzer,
    )
    assert [s.thema for s in staende] == ["orbitdesk"]
    assert staende[0].phase == "im_postfach"
    # Profil-Erhalt-Fix: `master` bleibt `"kontingent"` statt auf `"agy"` eingefroren zu werden!
    assert modi.profil("orbitdesk").master == modi.KONTINGENT
    marke = besitz.lesen(besitz.pfad(umgebung, paare.laufend_bilden("orbitdesk")))
    assert besitz.besitzer(marke) == "agy"
    # Festes Thema bleibt unberührt
    assert modi.profil("fest-thema").master == "claude"


@pytest.mark.parametrize("aenderung", ["master_fest", "sensibel_beim_warten"])
def test_kaskade_prueft_schutz_vor_vorgangsanlage_erneut(umgebung, monkeypatch, aenderung):
    thema = "orbitdesk"
    _thema_vorbereiten(umgebung, thema)
    chat_zuordnung.bestaetigen("agy", AGY_CHAT, thema)
    marke = besitz.pfad(umgebung, paare.laufend_bilden(thema))
    erwarteter_besitz = besitz.lesen(marke)
    ausfuehren = kaskade._kandidat_ausfuehren
    transporte = []

    def nach_auswahl(kandidat, **kwargs):
        nonlocal erwarteter_besitz
        if aenderung == "master_fest":
            modi.master_setzen(thema, "claude", repo=umgebung)
            erwarteter_besitz = besitz.lesen(marke)
        return ausfuehren(kandidat, **kwargs)

    def warten(_sekunden):
        if aenderung == "sensibel_beim_warten":
            anzeige.sensible_themen_setzen((thema,))

    def fortsetzen(vid, **_kw):
        transporte.append(vid)
        return av.finden(vid)

    monkeypatch.setattr(kaskade, "_kandidat_ausfuehren", nach_auswahl)
    staende = kaskade.lauf(
        JETZT, repo=umgebung, schwelle=95, an=True, git=lambda _r, _a: HEAD, warte=warten,
        verfuegbarkeiten_fn=lambda _t: {
            rolle: _stand(rolle, kaskade.FREI if rolle == "agy" else kaskade.LIMIT)
            for rolle in modi.ZIEL_ROLLEN
        },
        fortsetzer=fortsetzen,
    )
    assert len(staende) == 1
    assert not transporte
    assert not av.lesen_geprueft()
    assert besitz.lesen(marke) == erwarteter_besitz
    assert modi.profil(thema).master == ("claude" if aenderung == "master_fest" else modi.KONTINGENT)


@pytest.mark.parametrize("zuordnung_nach_versand", ["eindeutig", "mehrdeutig", "paar_inaktiv"])
def test_codex_quittiert_profilthema_ohne_paar(umgebung, monkeypatch, zuordnung_nach_versand):
    thema = "orbitdesk"
    _thema_vorbereiten(umgebung, thema, mit_paar=False)
    monkeypatch.setenv("ORBITDESK_CODEX", "C:/werkzeuge/codex.exe")
    register = chat_zuordnung.zuordnung_datei()
    register.write_text(json.dumps({f"codex:{CODEX_THREAD}": thema}), encoding="utf-8")
    assert not paare.lesen()

    staende = kaskade.lauf(
        JETZT, repo=umgebung, schwelle=95, an=True, git=lambda _r, _a: HEAD, warte=lambda _s: None,
        verfuegbarkeiten_fn=lambda _t: {
            rolle: _stand(rolle, kaskade.FREI if rolle == "codex" else kaskade.LIMIT)
            for rolle in modi.ZIEL_ROLLEN
        },
        fortsetzer=lambda vid, *, repo=None, jetzt=None, git=None: assistent.fortsetzen(
            vid, repo=repo, jetzt=jetzt, git=git, transport=lambda _cmd, _timeout: 0
        ),
    )
    assert len(staende) == 1 and staende[0].phase == "gesendet"
    vorgang = av.lesen_geprueft()[-1]
    zeit = datetime.fromisoformat(vorgang.zustellung_seit)
    ordner = signale.codex_ordner()
    ordner.mkdir(parents=True, exist_ok=True)
    ack = {"timestamp": zeit.isoformat(), "type": "response_item", "payload": {
        "type": "message", "role": "assistant", "content": [{"type": "output_text", "text": f"ACK {vorgang.id}"}],
    }}
    (ordner / f"rollout-test-{CODEX_THREAD}.jsonl").write_text(json.dumps(ack) + "\n", encoding="utf-8")
    if zuordnung_nach_versand == "mehrdeutig":
        register.write_text(json.dumps({
            f"codex:{CODEX_THREAD}": thema, "codex:aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee": thema,
        }), encoding="utf-8")
    elif zuordnung_nach_versand == "paar_inaktiv":
        paare.setzen(thema, CODEX_THREAD, paare.laufend_bilden(thema), aktiv=False)

    if zuordnung_nach_versand == "eindeutig":
        assert av.quittieren(vorgang.id, "neu", repo=umgebung).phase == "bestaetigt"
    else:
        with pytest.raises(av.AssistentFehler):
            av.quittieren(vorgang.id, "neu", repo=umgebung)
        assert av.finden(vorgang.id).phase == "gesendet"


def test_kaskade_codex_limit_waehlt_gebundenen_claude_chat(umgebung):
    _thema_vorbereiten(umgebung, "typefree", besitzer="codex", mit_paar=False)
    chat_zuordnung.bestaetigen("claude", CLAUDE_CHAT, "typefree")
    chat_nachricht.claude_watch_registrieren(json.dumps({
        "hook_event_name": "SessionStart", "session_id": CLAUDE_CHAT,
    }).encode("utf-8"))

    staende = kaskade.lauf(
        JETZT, repo=umgebung, schwelle=95, an=True, git=lambda _r, _a: HEAD, warte=lambda _s: None,
        verfuegbarkeiten_fn=lambda _t: {
            "claude": _stand("claude", kaskade.FREI, 10.0),
            "codex": _stand("codex", kaskade.LIMIT, 95.0),
            "agy": _stand("agy", kaskade.UNBEKANNT, None),
            "hermes": _stand("hermes", kaskade.UNBEKANNT, None),
        },
    )

    stand, = staende
    vorgang, = av.lesen_geprueft()
    assert stand.phase == "im_postfach"
    assert vorgang.von == "codex"
    assert vorgang.ziel == "claude"
    assert vorgang.nach_chat == {"werkzeug": "claude", "kennung": CLAUDE_CHAT}
    assert modi.profil("typefree").master == modi.KONTINGENT


def test_kaskade_codex_95_prozent_echte_signale_uebergibt_an_claude(umgebung):
    """Künstliche Signale (Codex 95 %, Claude 10 %) ohne `verfuegbarkeiten_fn` belegen `codex -> claude`."""
    _thema_vorbereiten(umgebung, "typefree", besitzer="codex", mit_paar=False)
    chat_zuordnung.bestaetigen("claude", CLAUDE_CHAT, "typefree")
    reset_ts = int((JETZT + timedelta(hours=3)).timestamp())
    assert signale.claude_schreiben(
        {"five_hour": {"used_percentage": 10.0, "resets_at": reset_ts},
         "seven_day": {"used_percentage": 20.0, "resets_at": reset_ts}},
        jetzt=JETZT - timedelta(minutes=1),
    )
    assert signale.codex_schreiben(
        {"5h": {"used_percent": 95.0, "resets_at": reset_ts},
         "Woche": {"used_percent": 30.0, "resets_at": reset_ts}},
        jetzt=JETZT - timedelta(minutes=1),
    )

    staende = kaskade.lauf(
        JETZT, repo=umgebung, schwelle=95, an=True, git=lambda _r, _a: HEAD, warte=lambda _s: None,
    )

    stand, = staende
    vorgang, = av.lesen_geprueft()
    assert stand.phase == "im_postfach"
    assert vorgang.von == "codex"
    assert vorgang.ziel == "claude"
    assert vorgang.nach_chat == {"werkzeug": "claude", "kennung": CLAUDE_CHAT}
    assert modi.profil("typefree").master == modi.KONTINGENT
    assert besitz.besitzer(besitz.lesen(besitz.pfad(umgebung, paare.laufend_bilden("typefree")))) == "claude"


@pytest.mark.parametrize(
    ("von", "ziel", "limit", "erwartete_phase"),
    [
        # Alle 12 zulässigen Richtungen zwischen den 4 Harnesses bei nicht-sensiblem `kontingent`-Thema.
        # (Ausgeschlossen bleiben: manueller Hermes-Besitz sowie sensible Themen; dafür eigene Schutztests.)
        ("claude", "codex", ("claude",), "gesendet"),
        ("claude", "agy", ("claude", "codex"), "im_postfach"),
        ("claude", "hermes", ("claude", "codex", "agy"), "im_postfach"),
        ("codex", "claude", ("codex",), "im_postfach"),
        ("codex", "agy", ("claude", "codex"), "im_postfach"),
        ("codex", "hermes", ("claude", "codex", "agy"), "im_postfach"),
        ("agy", "claude", ("agy",), "im_postfach"),
        ("agy", "codex", ("claude", "agy"), "gesendet"),
        ("agy", "hermes", ("claude", "codex", "agy"), "im_postfach"),
        ("hermes", "claude", ("hermes",), "im_postfach"),
        ("hermes", "codex", ("claude", "hermes"), "gesendet"),
        ("hermes", "agy", ("claude", "codex", "hermes"), "im_postfach"),
    ],
)
def test_kaskade_alle_zulaessigen_richtungen_zwischen_vier_harnesses(
    umgebung, monkeypatch, von, ziel, limit, erwartete_phase
):
    thema = "typefree"
    _thema_vorbereiten(umgebung, thema, besitzer=von, mit_paar=(ziel == "codex"))
    if von == "hermes":
        # Nur temporärer Kaskaden-Hermes darf weiterrotieren; manueller Hermes bleibt geschützt.
        vorher_zeit = (JETZT - timedelta(minutes=30)).isoformat()
        besitz.schreiben(
            besitz.pfad(umgebung, paare.laufend_bilden(thema)),
            f"hermes {vorher_zeit} assistent {thema} v-vorher",
        )
        av.aendern(lambda alt: [
            *alt,
            av.Vorgang(
                "v-vorher", thema, "hermes", "agy", "bestaetigt", vorher_zeit,
                {"master": "kontingent", "worker": "workflow", "modell": None}, "",
                automatik_id=f"{thema}@agy-hermes-1",
            ),
        ])
    chat_zuordnung.bestaetigen("claude", CLAUDE_CHAT, thema)
    chat_zuordnung.bestaetigen("agy", AGY_CHAT, thema)
    chat_zuordnung.bestaetigen("hermes", HERMES_CHAT, thema)
    if ziel == "codex":
        monkeypatch.setenv("ORBITDESK_CODEX", "C:/werkzeuge/codex.exe")

    def _fortsetzer(vid, *, repo=None, jetzt=None, git=None):
        return assistent.fortsetzen(
            vid, repo=repo, jetzt=jetzt, git=git,
            transport=lambda _cmd, _timeout: 0,
            agy_transport=lambda *_a: (0, "{}"),
            hermes_transport=lambda _cmd: 0,
        )

    staende = kaskade.lauf(
        JETZT, repo=umgebung, schwelle=95, an=True, git=lambda _r, _a: HEAD, warte=lambda _s: None,
        verfuegbarkeiten_fn=_alle_frei_ausser(limit, (ziel,)),
        fortsetzer=_fortsetzer,
    )

    stand, = staende
    neu_vorgaenge = [v for v in av.lesen_geprueft() if v.id != "v-vorher"]
    vorgang, = neu_vorgaenge
    erwarteter_chat = {"claude": CLAUDE_CHAT, "codex": CODEX_THREAD, "agy": AGY_CHAT, "hermes": HERMES_CHAT}[ziel]
    assert stand.phase == erwartete_phase
    assert vorgang.von == von
    assert vorgang.ziel == ziel
    assert vorgang.nach_chat == {"werkzeug": ziel, "kennung": erwarteter_chat}
    assert modi.profil(thema).master == modi.KONTINGENT


@pytest.mark.parametrize("fehlerfall", ["codex_veraltet", "codex_fehlt", "claude_veraltet", "claude_fehlt"])
def test_kaskade_fehlende_oder_veraltete_messwerte_blockieren_fail_closed(umgebung, fehlerfall):
    _thema_vorbereiten(umgebung, "typefree", besitzer="codex", mit_paar=False)
    chat_zuordnung.bestaetigen("claude", CLAUDE_CHAT, "typefree")
    reset_ts = int((JETZT + timedelta(hours=3)).timestamp())
    frisch = JETZT - timedelta(minutes=1)
    veraltet = JETZT - timedelta(minutes=15)

    if fehlerfall != "claude_fehlt":
        signale.claude_schreiben(
            {"five_hour": {"used_percentage": 10.0, "resets_at": reset_ts},
             "seven_day": {"used_percentage": 15.0, "resets_at": reset_ts}},
            jetzt=veraltet if fehlerfall == "claude_veraltet" else frisch,
        )
    if fehlerfall != "codex_fehlt":
        signale.codex_schreiben(
            {"5h": {"used_percent": 98.0, "resets_at": reset_ts},
             "Woche": {"used_percent": 20.0, "resets_at": reset_ts}},
            jetzt=veraltet if fehlerfall == "codex_veraltet" else frisch,
        )

    staende = kaskade.lauf(
        JETZT, repo=umgebung, schwelle=95, an=True, git=lambda _r, _a: HEAD, warte=lambda _s: None,
    )
    if fehlerfall.startswith("claude"):
        # Codex im Limit, Claude nicht belegbar: seit #285 sichtbarer Blocker statt Schweigen (nie ausgeführt)
        stand, = staende
        assert stand.phase == "kein_freies_ziel" and "kein freies Ziel" in stand.status
    else:
        assert staende == []
    assert av.lesen_geprueft() == []


@pytest.mark.parametrize("fester_master", ["claude", "codex", "agy", "hermes"])
def test_kaskade_feste_rollen_aller_vier_harnesses_bleiben_geschuetzt(umgebung, fester_master):
    thema = "typefree"
    _thema_vorbereiten(umgebung, thema, profil_master=fester_master, besitzer=fester_master, mit_paar=False)
    chat_zuordnung.bestaetigen("claude", CLAUDE_CHAT, thema)
    chat_zuordnung.bestaetigen("codex", CODEX_THREAD, thema)
    chat_zuordnung.bestaetigen("agy", AGY_CHAT, thema)
    chat_zuordnung.bestaetigen("hermes", HERMES_CHAT, thema)

    andere = tuple(r for r in modi.ZIEL_ROLLEN if r != fester_master)
    staende = kaskade.lauf(
        JETZT, repo=umgebung, schwelle=95, an=True, git=lambda _r, _a: HEAD, warte=lambda _s: None,
        verfuegbarkeiten_fn=_alle_frei_ausser((fester_master,), andere),
    )

    assert staende == []
    assert av.lesen_geprueft() == []
    assert modi.profil(thema).master == fester_master


def test_kaskade_codex_queue_annahme_quittung_und_arbeitsstart_bleiben_getrennt(umgebung, monkeypatch):
    """Queue Exit 0 (`gesendet`), Quittung (`bestaetigt` erst mit ACK) und Arbeitsstart (`nein`) sind getrennt."""
    thema = "orbitdesk"
    datei = _thema_vorbereiten(umgebung, thema, besitzer="claude", mit_paar=True)
    monkeypatch.setenv("ORBITDESK_CODEX", "C:/werkzeuge/codex.exe")

    staende = kaskade.lauf(
        JETZT, repo=umgebung, schwelle=95, an=True, git=lambda _r, _a: HEAD, warte=lambda _s: None,
        verfuegbarkeiten_fn=_alle_frei_ausser(("claude",), ("codex",)),
        fortsetzer=lambda vid, *, repo=None, jetzt=None, git=None: assistent.fortsetzen(
            vid, repo=repo, jetzt=jetzt, git=git, transport=lambda _cmd, _timeout: 0
        ),
    )

    from orbitdesk import automatik
    stand, = staende
    vorgang, = av.lesen_geprueft()
    # Stufe 1: Queue-Annahme ist weder Bestätigung noch Arbeitsstart.
    assert stand.phase == "gesendet"
    assert automatik.STATUS_IN_WARTESCHLANGE in stand.status
    assert vorgang.phase == "gesendet"
    assert vorgang.nach_chat == {"werkzeug": "codex", "kennung": CODEX_THREAD}
    assert datei.read_text(encoding="utf-8").startswith("Übergabebereit: ja")

    # Ohne ACK im Rollout wird die Übernahme nicht bestätigt.
    with pytest.raises(av.AssistentFehler):
        av.quittieren(vorgang.id, "neu", repo=umgebung)
    assert av.finden(vorgang.id).phase == "gesendet"

    # Stufe 2: Erst mit echtem ACK im Rollout wird die Übernahme bestätigt; Übergabedatei bleibt noch auf `ja`.
    zeit = datetime.fromisoformat(vorgang.zustellung_seit)
    ordner = signale.codex_ordner()
    ordner.mkdir(parents=True, exist_ok=True)
    ack = {"timestamp": zeit.isoformat(), "type": "response_item", "payload": {
        "type": "message", "role": "assistant", "content": [{"type": "output_text", "text": f"ACK {vorgang.id}"}],
    }}
    (ordner / f"rollout-test-{CODEX_THREAD}.jsonl").write_text(json.dumps(ack) + "\n", encoding="utf-8")
    quittiert = av.quittieren(vorgang.id, "neu", repo=umgebung)
    assert quittiert.phase == "bestaetigt"
    assert datei.read_text(encoding="utf-8").startswith("Übergabebereit: ja")

    # Stufe 3: Arbeitsstart (`Übergabebereit: nein`) wirkt im Produktivcode der Kaskade als eigener Nachweis:
    # Solange der neue Master arbeitet (`nein`), blockiert `kaskade.lauf` selbst bei erneutem Limit jede weitere
    # Übergabe (Status `STATUS_UEBERGABEPUNKT`, kein zweiter Vorgang). Der eigene Rollout-Beleg `START <id>` ist #229.
    chat_zuordnung.bestaetigen("claude", CLAUDE_CHAT, thema)
    arbeitszeit = (zeit + timedelta(seconds=10)).isoformat()
    datei.write_text(f"Übergabebereit: nein · {arbeitszeit} · {HEAD_KURZ}\n# Arbeit läuft\n", encoding="utf-8")
    staende_arbeit = kaskade.lauf(
        zeit + timedelta(minutes=1), repo=umgebung, schwelle=95, an=True,
        git=lambda _r, _a: HEAD, warte=lambda _s: None,
        verfuegbarkeiten_fn=_alle_frei_ausser(("codex",), ("claude",)),
    )
    assert len(staende_arbeit) == 1
    assert staende_arbeit[0].status == automatik.STATUS_UEBERGABEPUNKT
    assert len(av.lesen_geprueft()) == 1


@pytest.mark.parametrize("prozessabbruch", [False, True])
def test_codex_weckung_frist_und_spaete_quittung(umgebung, monkeypatch, prozessabbruch):
    thema = "orbitdesk"
    _thema_vorbereiten(umgebung, thema, besitzer="claude", mit_paar=True)
    monkeypatch.setenv("ORBITDESK_CODEX", "C:/werkzeuge/codex.exe")
    aufrufe = 0

    def transport(_args, _timeout):
        nonlocal aufrufe
        aufrufe += 1
        assert av.lesen_geprueft()[0].phase == "sende"
        if prozessabbruch:
            raise SystemExit()
        raise codex_senden.ResumeFehlgeschlagen()

    def kaskade_starten():
        return kaskade.lauf(
            JETZT, repo=umgebung, schwelle=95, an=True, git=lambda _r, _a: HEAD, warte=lambda _s: None,
            verfuegbarkeiten_fn=_alle_frei_ausser(("claude",), ("codex",)),
            fortsetzer=lambda vid, *, repo=None, jetzt=None, git=None: assistent.fortsetzen(
                vid, repo=repo, jetzt=jetzt, git=git, transport=transport
            ),
        )

    if prozessabbruch:
        with pytest.raises(SystemExit):
            kaskade_starten()
        vorher = "sende"
    else:
        stand, = kaskade_starten()
        assert vorgaenge.WECKUNG_WARTET in stand.status
        vorher = vorgaenge.WARTET_AUF_WECKUNG

    vorgang, = av.lesen_geprueft()
    assert vorgang.phase == vorher
    assert vorgang.zustellung_seit == JETZT.isoformat()
    vor_frist = assistent.fortsetzen(
        vorgang.id, repo=umgebung, jetzt=JETZT + timedelta(seconds=59), transport=transport,
    )
    assert vor_frist.phase == vorher
    ab_frist = assistent.fortsetzen(
        vorgang.id, repo=umgebung, jetzt=JETZT + timedelta(seconds=60), transport=transport,
    )
    assert (ab_frist.phase, ab_frist.fehler) == ("unklar", vorgaenge.WECKUNG_UNBESTAETIGT)
    assert aufrufe == 1

    ordner = signale.codex_ordner()
    ordner.mkdir(parents=True, exist_ok=True)
    ack_zeit = (JETZT + timedelta(seconds=61)).isoformat()

    def antwort(kennung, vorgangs_id):
        zeile = {"timestamp": ack_zeit, "type": "response_item", "payload": {
            "type": "message", "role": "assistant", "content": [{"type": "output_text", "text": f"ACK {vorgangs_id}"}],
        }}
        (ordner / f"rollout-test-{kennung}.jsonl").write_text(json.dumps(zeile) + "\n", encoding="utf-8")

    antwort("bbbbbbbb-2222-4222-8222-222222222222", vorgang.id)
    antwort(CODEX_THREAD, "anderer-vorgang")
    assert assistent.fortsetzen(vorgang.id, repo=umgebung, jetzt=JETZT + timedelta(seconds=61)).phase == "unklar"

    antwort(CODEX_THREAD, vorgang.id)
    quittiert = assistent.fortsetzen(vorgang.id, repo=umgebung, jetzt=JETZT + timedelta(seconds=61))
    assert quittiert.phase == "bestaetigt"
    behaupteter_versand = av.phase_wechseln(vorgang.id, ("sende",), vorgaenge.WARTET_AUF_WECKUNG)
    assert behaupteter_versand.phase == "bestaetigt"
    assert aufrufe == 1


def test_kaskade_agy_zu_hermes_und_rueckweg_mit_hysterese_und_cooldown(umgebung, capsys):
    """Nicht-sensibles Kontingent-Thema rotiert `agy -> hermes` und darf nach Cooldown + Hysterese zurück zu `claude`."""
    datei = _thema_vorbereiten(umgebung, "typefree", profil_master="kontingent", besitzer="agy", mit_paar=False)
    chat_zuordnung.bestaetigen("hermes", HERMES_CHAT, "typefree")
    chat_zuordnung.bestaetigen("claude", CLAUDE_CHAT, "typefree")
    # Claude-Watch registrieren für Wecksignal-Nachweis
    chat_nachricht.claude_watch_registrieren(json.dumps({"hook_event_name": "SessionStart", "session_id": CLAUDE_CHAT}).encode("utf-8"))

    # Schritt 1: agy im Limit -> temporärer Kaskaden-Besitz auf `hermes`
    staende_1 = kaskade.lauf(
        JETZT, repo=umgebung, schwelle=95, an=True, git=lambda _r, _a: HEAD, warte=lambda _s: None,
        verfuegbarkeiten_fn=lambda _t: {
            "claude": _stand("claude", kaskade.LIMIT, 100.0),
            "codex": _stand("codex", kaskade.LIMIT, 100.0),
            "agy": _stand("agy", kaskade.LIMIT, 100.0),
            "hermes": _stand("hermes", kaskade.FREI, 0.0),
        },
        fortsetzer=lambda vid, *, repo=None, jetzt=None, git=None: assistent.fortsetzen(
            vid, repo=repo, jetzt=jetzt, git=git, hermes_transport=lambda _cmd: 0
        ),
    )
    assert len(staende_1) == 1 and staende_1[0].phase == "im_postfach"
    assert modi.profil("typefree").master == modi.KONTINGENT
    # Temporärer Kaskaden-Hermes blockiert `modi.fuehrt` NICHT (im Gegensatz zu manuellem Hermes)
    assert modi.fuehrt("typefree", repo=umgebung) is None

    # Schritt 2: 5 min später (Cooldown 15 min noch aktiv) -> kein Rückweg
    assert kaskade.kaskade_faellige(
        jetzt=JETZT + timedelta(minutes=5), repo=umgebung, schwelle=95, an=True, rueckweg_an=True,
        verfuegbarkeiten_fn=lambda _t: {
            "claude": _stand("claude", kaskade.FREI, 10.0),
            "codex": _stand("codex", kaskade.FREI, 10.0),
            "agy": _stand("agy", kaskade.FREI, 10.0),
            "hermes": _stand("hermes", kaskade.FREI, 0.0),
        },
    ) == []

    # Schritt 3: 20 min später, aber Claude bei 85 % (> 95 - 15 = 80 %) -> Hysterese blockiert Rückweg
    t_spaet = JETZT + timedelta(minutes=20)
    assert kaskade.kaskade_faellige(
        jetzt=t_spaet, repo=umgebung, schwelle=95, an=True, rueckweg_an=True,
        verfuegbarkeiten_fn=lambda _t: {
            "claude": _stand("claude", kaskade.FREI, 85.0),
            "codex": _stand("codex", kaskade.LIMIT, 99.0),
            "agy": _stand("agy", kaskade.LIMIT, 99.0),
            "hermes": _stand("hermes", kaskade.FREI, 0.0),
        },
    ) == []

    # Schritt 4: 20 min später, Claude bei 20 % (<= 80 %) + frischer Übergabepunkt -> Rückweg `hermes -> claude` + Claude-Hook Exit 2!
    datei.write_text(
        f"Übergabebereit: ja · {(t_spaet - timedelta(minutes=1)).isoformat()} · {HEAD_KURZ}\n# Stand 2\n",
        encoding="utf-8",
    )
    staende_2 = kaskade.lauf(
        t_spaet, repo=umgebung, schwelle=95, an=True, rueckweg_an=True, git=lambda _r, _a: HEAD, warte=lambda _s: None,
        verfuegbarkeiten_fn=lambda _t: {
            "claude": _stand("claude", kaskade.FREI, 20.0),
            "codex": _stand("codex", kaskade.LIMIT, 99.0),
            "agy": _stand("agy", kaskade.LIMIT, 99.0),
            "hermes": _stand("hermes", kaskade.FREI, 0.0),
        },
    )
    assert len(staende_2) == 1 and staende_2[0].phase == "im_postfach"
    assert modi.profil("typefree").master == modi.KONTINGENT
    marke_2 = besitz.lesen(besitz.pfad(umgebung, paare.laufend_bilden("typefree")))
    assert besitz.besitzer(marke_2) == "claude"

    # Claude FileChanged-Hook liefert die Postfach-Wechselnachricht auf stderr + Exit 2 und bestätigt atomar
    ereignis = json.dumps({"hook_event_name": "FileChanged", "session_id": CLAUDE_CHAT}).encode("utf-8")
    code = claude_hook.verarbeiten(ereignis)
    assert code == 2
    err = capsys.readouterr().err
    assert "typefree" in err and claude_hook.EINLEITUNG in err
    assert list((postfach.ordner("claude", CLAUDE_CHAT) / postfach.ERLEDIGT).glob("*.json"))


# --- Dynamische Worker-Auflösung --------------------------------------------------------

def test_worker_aufloesen_sensibel_und_kontingent(umgebung):
    _thema_vorbereiten(umgebung, "personal-ai-agent", profil_master="hermes", besitzer="hermes", mit_paar=False)
    _thema_vorbereiten(umgebung, "orbitdesk", profil_master="kontingent", besitzer="claude", mit_paar=False)

    w_sens = kaskade.worker_aufloesen("personal-ai-agent")
    assert w_sens.worker == "hermes" and w_sens.modell == modi.HERMES_MODELL and w_sens.sensibel is True

    staende = {
        "claude": _stand("claude", kaskade.LIMIT, 100.0),
        "codex": _stand("codex", kaskade.FREI, 20.0),
        "agy": _stand("agy", kaskade.FREI, 40.0),
        "hermes": _stand("hermes", kaskade.FREI, 0.0),
    }
    w_orb = kaskade.worker_aufloesen("orbitdesk", verfuegbarkeiten=staende, aktueller_master="claude")
    assert w_orb.worker == "codex" and w_orb.modell == "gpt-6-luna" and w_orb.sensibel is False

    w_orb_master = kaskade.worker_aufloesen("orbitdesk", verfuegbarkeiten=staende, aktueller_master="agy")
    assert w_orb_master.worker == "agy" and w_orb_master.modell is None


# --- R137 Härtungspunkte 3-7 -------------------------------------------------------------

def _alle_frei_ausser(limit: tuple[str, ...], frei: tuple[str, ...]):
    return lambda _t: {
        rolle: _stand(rolle, kaskade.LIMIT if rolle in limit else (kaskade.FREI if rolle in frei else kaskade.UNBEKANNT))
        for rolle in modi.ZIEL_ROLLEN
    }


def _reservierung_schreiben(repo: Path, thema: str, vorzustand: str, lauf_id: str = "lauf-r137") -> None:
    marke = besitz.pfad(repo, paare.laufend_bilden(thema))
    besitz.schreiben(marke, besitz.zeile(besitz.RESERVIERT, lauf_id, KOPF_ZEIT.isoformat(), "vorzustand", vorzustand))


def test_punkt3_verwaiste_reservierung_wird_auf_vorbesitzer_aufgeloest(umgebung):
    thema = "orbitdesk"
    _thema_vorbereiten(umgebung, thema, mit_paar=False)
    chat_zuordnung.bestaetigen("agy", AGY_CHAT, thema)
    _reservierung_schreiben(umgebung, thema, f"claude {KOPF_ZEIT.isoformat()} modus {thema}")

    kandidaten = kaskade.kaskade_faellige(
        jetzt=JETZT, repo=umgebung, schwelle=95, an=True,
        verfuegbarkeiten_fn=_alle_frei_ausser(("claude",), ("agy",)),
    )
    assert [(k.thema, k.von, k.ziel, k.aktion) for k in kandidaten] == [(thema, "claude", "agy", "limit_wechsel")]


def test_punkt3_reservierung_mit_laufendem_vorgang_wird_nicht_aufgeloest(umgebung):
    thema = "orbitdesk"
    _thema_vorbereiten(umgebung, thema, mit_paar=False)
    chat_zuordnung.bestaetigen("agy", AGY_CHAT, thema)
    _reservierung_schreiben(umgebung, thema, f"claude {KOPF_ZEIT.isoformat()} modus {thema}", lauf_id="lauf-aktiv")
    vorgaenge.datei().write_text(json.dumps([{
        "id": "v-1", "thema": thema, "lauf_id": "lauf-aktiv", "phase": "gesendet", "zeit": JETZT.isoformat(),
    }]), encoding="utf-8")

    assert kaskade.kaskade_faellige(
        jetzt=JETZT, repo=umgebung, schwelle=95, an=True,
        verfuegbarkeiten_fn=_alle_frei_ausser(("claude",), ("agy",)),
    ) == []


@pytest.mark.parametrize("inhalt", ["{kaputt", '{"a": 1}', '[{"id": "x"}]', "[1]"])
def test_einwand_a_unlesbare_vorgangsliste_gibt_reservierung_nicht_frei(umgebung, inhalt):
    thema = "orbitdesk"
    _thema_vorbereiten(umgebung, thema, mit_paar=False)
    chat_zuordnung.bestaetigen("agy", AGY_CHAT, thema)
    _reservierung_schreiben(umgebung, thema, f"claude {KOPF_ZEIT.isoformat()} modus {thema}")
    vorgaenge.datei().write_text(inhalt, encoding="utf-8")

    assert kaskade._verwaister_vorbesitz(thema, besitz.lesen(besitz.pfad(umgebung, paare.laufend_bilden(thema)))) is None
    assert kaskade.kaskade_faellige(
        jetzt=JETZT, repo=umgebung, schwelle=95, an=True,
        verfuegbarkeiten_fn=_alle_frei_ausser(("claude",), ("agy",)),
    ) == []


def test_einwand_a_lesen_streng_fehlende_datei_ist_leer_und_defekte_wirft(umgebung):
    assert vorgaenge.lesen_streng() == []
    vorgaenge.datei().write_text("[]", encoding="utf-8")
    assert vorgaenge.lesen_streng() == []
    for inhalt in ("{kaputt", "{}", '[{"id": "x"}]'):
        vorgaenge.datei().write_text(inhalt, encoding="utf-8")
        with pytest.raises(ValueError):
            vorgaenge.lesen_streng()


def test_einwand_a_automatik_reservierung_aufloesen_bei_unlesbarer_liste_fail_closed(umgebung):
    from orbitdesk import automatik
    thema = "orbitdesk"
    _thema_vorbereiten(umgebung, thema, mit_paar=False)
    _reservierung_schreiben(umgebung, thema, f"claude {KOPF_ZEIT.isoformat()} modus {thema}")
    marke = besitz.pfad(umgebung, paare.laufend_bilden(thema))
    vorher = besitz.lesen(marke)
    vorgaenge.datei().write_text("{kaputt", encoding="utf-8")
    assert automatik._reservierung_aufloesen(marke, JETZT, thema) == vorher
    assert besitz.lesen(marke) == vorher


def test_einwand_b2_hermes_frei_aber_budgetstopp_wird_nicht_worker(umgebung):
    _thema_vorbereiten(umgebung, "orbitdesk", profil_master="kontingent", besitzer="claude", mit_paar=False)
    kosten_budget.budget_limit_setzen("orbitdesk", 0.14)
    kosten_budget.verbrauch_buchen("orbitdesk", modell="deepseek-v4.1-flash", input_tokens=1_000_000, output_tokens=0)
    nur_hermes = {**{r: _stand(r, kaskade.LIMIT, 100.0) for r in modi.ZIEL_ROLLEN}, "hermes": _stand("hermes", kaskade.FREI, 0.0)}
    assert kaskade.worker_aufloesen("orbitdesk", verfuegbarkeiten=nur_hermes, aktueller_master="claude").worker == ""
    # Master ist Hermes und frei: Budgetstopp sperrt trotzdem
    assert kaskade.worker_aufloesen("orbitdesk", verfuegbarkeiten=nur_hermes, aktueller_master="hermes").worker == ""
    # anderer freier Kandidat bleibt wählbar
    mit_codex = {**nur_hermes, "codex": _stand("codex", kaskade.FREI, 0.0)}
    assert kaskade.worker_aufloesen("orbitdesk", verfuegbarkeiten=mit_codex, aktueller_master="hermes").worker == "codex"


def test_punkt3_verwaiste_reservierung_zieht_sensibles_thema_ein(umgebung):
    thema = "personal-ai-agent"
    _thema_vorbereiten(umgebung, thema, profil_master="claude", besitzer="claude", mit_paar=False)
    chat_zuordnung.bestaetigen("hermes", HERMES_CHAT, thema)
    _reservierung_schreiben(umgebung, thema, f"claude {KOPF_ZEIT.isoformat()} modus {thema}")

    kandidaten = kaskade.kaskade_faellige(
        jetzt=JETZT, repo=umgebung, schwelle=95, an=True,
        verfuegbarkeiten_fn=_alle_frei_ausser((), ("claude", "codex", "agy", "hermes")),
    )
    assert [(k.thema, k.von, k.ziel, k.aktion, k.blocker) for k in kandidaten] == [
        (thema, "claude", "hermes", "sensibel_einzug", None)
    ]


def test_punkt4_worker_faellt_bei_hermes_limit_nicht_blind_auf_hermes_zurueck(umgebung):
    _thema_vorbereiten(umgebung, "orbitdesk", profil_master="kontingent", besitzer="claude", mit_paar=False)
    alle_limit = {r: _stand(r, kaskade.LIMIT, 100.0) for r in modi.ZIEL_ROLLEN}
    w = kaskade.worker_aufloesen("orbitdesk", verfuegbarkeiten=alle_limit, aktueller_master="claude")
    assert w.worker == "" and w.modell is None and w.sensibel is False

    # Hermes frei und Budget in Ordnung: der bisherige Rückfall bleibt
    hermes_frei = {**alle_limit, "hermes": _stand("hermes", kaskade.FREI, 0.0)}
    w2 = kaskade.worker_aufloesen("orbitdesk", verfuegbarkeiten=hermes_frei, aktueller_master="claude")
    assert w2.worker == "hermes" and w2.modell == modi.HERMES_MODELL


def test_punkt4_worker_faellt_bei_budgetstopp_oder_defekter_budgetdatei_nicht_auf_hermes_zurueck(umgebung):
    _thema_vorbereiten(umgebung, "orbitdesk", profil_master="kontingent", besitzer="claude", mit_paar=False)
    staende = {**{r: _stand(r, kaskade.LIMIT, 100.0) for r in modi.ZIEL_ROLLEN}, "hermes": _stand("hermes", kaskade.UNBEKANNT)}
    kosten_budget.budget_limit_setzen("orbitdesk", 0.14)
    kosten_budget.verbrauch_buchen("orbitdesk", modell="deepseek-v4.1-flash", input_tokens=1_000_000, output_tokens=0)
    assert kaskade.worker_aufloesen("orbitdesk", verfuegbarkeiten=staende, aktueller_master="claude").worker == ""

    kosten_budget.kosten_datei("orbitdesk").write_text("{kaputt", encoding="utf-8")
    assert kaskade.worker_aufloesen("orbitdesk", verfuegbarkeiten=staende, aktueller_master="claude").worker == ""


def test_punkt5_agy_chat_wird_unter_themensperre_und_nach_frischer_pruefung_angelegt(umgebung):
    thema = "orbitdesk"
    _thema_vorbereiten(umgebung, thema, mit_paar=False)
    beobachtet: list[bool] = []

    def anlegen(_thema, _laufend):
        with zustand.thema_sperre(thema) as frei:
            beobachtet.append(not frei)       # nicht erwerbbar = die Kaskade hält die Sperre
        return AGY_CHAT

    staende = kaskade.lauf(
        JETZT, repo=umgebung, schwelle=95, an=True, auto_chat_anlegen=True, git=lambda _r, _a: HEAD,
        warte=lambda _s: None, chat_anlegen=anlegen,
        verfuegbarkeiten_fn=_alle_frei_ausser(("claude",), ("agy",)),
        fortsetzer=lambda vid, **_kw: av.finden(vid),
    )
    assert len(staende) == 1
    assert beobachtet == [True]
    assert av.lesen_geprueft()[-1].nach_chat == {"werkzeug": "agy", "kennung": AGY_CHAT}


def test_punkt5_parallel_gebundener_agy_chat_verhindert_zweite_neuanlage(umgebung, monkeypatch):
    thema = "orbitdesk"
    _thema_vorbereiten(umgebung, thema, mit_paar=False)
    ausfuehren = kaskade._kandidat_ausfuehren
    angelegt: list[str] = []

    def mit_paralleler_anlage(kandidat, **kwargs):
        assert kandidat.ziel_chat is None             # zum Zeitpunkt der Auswahl gab es keinen Chat
        chat_zuordnung.bestaetigen("agy", AGY_CHAT, thema)   # ein paralleler Lauf war schneller
        return ausfuehren(kandidat, **kwargs)

    monkeypatch.setattr(kaskade, "_kandidat_ausfuehren", mit_paralleler_anlage)
    kaskade.lauf(
        JETZT, repo=umgebung, schwelle=95, an=True, auto_chat_anlegen=True, git=lambda _r, _a: HEAD,
        warte=lambda _s: None, chat_anlegen=lambda *_a: angelegt.append("neu") or "dd-unerwuenscht",
        verfuegbarkeiten_fn=_alle_frei_ausser(("claude",), ("agy",)),
        fortsetzer=lambda vid, **_kw: av.finden(vid),
    )
    assert angelegt == []
    assert av.lesen_geprueft()[-1].nach_chat == {"werkzeug": "agy", "kennung": AGY_CHAT}


def test_einwand_c_scheiternde_bestaetigung_fuehrt_nicht_zu_zweitem_agy_chat(umgebung, monkeypatch):
    thema = "orbitdesk"
    _thema_vorbereiten(umgebung, thema, mit_paar=False)
    angelegt: list[str] = []
    echt = chat_zuordnung.bestaetigen
    kaputt = {"an": True}

    def bestaetigen(*args, **kwargs):
        if kaputt["an"]:
            raise OSError("Platte voll")
        return echt(*args, **kwargs)

    monkeypatch.setattr(chat_zuordnung, "bestaetigen", bestaetigen)

    def lauf(chat_anlegen):
        return kaskade.lauf(
            JETZT, repo=umgebung, schwelle=95, an=True, auto_chat_anlegen=True, git=lambda _r, _a: HEAD,
            warte=lambda _s: None, chat_anlegen=chat_anlegen,
            verfuegbarkeiten_fn=_alle_frei_ausser(("claude",), ("agy",)),
            fortsetzer=lambda vid, **_kw: av.finden(vid),
        )

    erster = lauf(lambda *_a: angelegt.append("neu") or AGY_CHAT)
    assert angelegt == ["neu"] and erster[0].phase == "fehler"
    assert kaskade._agy_anlage_lesen(thema) == ("kennung", AGY_CHAT)

    # Bestätigung scheitert weiter: Stand fehler mit klarem Text, keine Neuanlage
    zweiter = lauf(lambda *_a: angelegt.append("zweiter") or "ee-neu")
    assert angelegt == ["neu"] and zweiter[0].phase == "fehler"
    assert "keine Neuanlage" in zweiter[0].status and AGY_CHAT in zweiter[0].status

    # Bestätigung klappt wieder: vorhandene Kennung wird bestätigt, Eintrag entfernt, kein neuer Chat
    kaputt["an"] = False
    dritter = lauf(lambda *_a: angelegt.append("dritter") or "ff-neu")
    assert angelegt == ["neu"] and len(dritter) == 1
    assert kaskade._agy_anlage_lesen(thema) == ("fehlt", None)
    assert av.lesen_geprueft()[-1].nach_chat == {"werkzeug": "agy", "kennung": AGY_CHAT}


def _agy_lauf(umgebung, chat_anlegen):
    return kaskade.lauf(
        JETZT, repo=umgebung, schwelle=95, an=True, auto_chat_anlegen=True, git=lambda _r, _a: HEAD,
        warte=lambda _s: None, chat_anlegen=chat_anlegen,
        verfuegbarkeiten_fn=_alle_frei_ausser(("claude",), ("agy",)),
        fortsetzer=lambda vid, **_kw: av.finden(vid),
    )


def test_einwand_5a_vermerk_steht_vor_der_anlage_und_scheitert_er_wird_nicht_angelegt(umgebung, monkeypatch):
    thema = "orbitdesk"
    _thema_vorbereiten(umgebung, thema, mit_paar=False)
    gesehen: list[tuple[str, str | None]] = []
    _agy_lauf(umgebung, lambda *_a: gesehen.append(kaskade._agy_anlage_lesen(thema)) or AGY_CHAT)
    assert gesehen == [("laeuft", None)]
    assert kaskade._agy_anlage_lesen(thema) == ("fehlt", None)

    # Vermerk nicht schreibbar: keine Anlage
    thema2 = "typefree"
    _thema_vorbereiten(umgebung, thema2, mit_paar=False)
    angelegt: list[str] = []

    def kaputt(_thema, _kennung):
        raise OSError("Platte voll")

    monkeypatch.setattr(kaskade, "_agy_anlage_schreiben", kaputt)
    staende = _agy_lauf(umgebung, lambda *_a: angelegt.append("neu") or "xx-neu")
    assert angelegt == []
    assert any(st.phase == "fehler" and "kein Chat angelegt" in st.status for st in staende)


@pytest.mark.parametrize("zustand_vermerk", ["ohne_kennung", "unlesbar"])
def test_einwand_5d_vermerk_ohne_kennung_oder_unlesbar_legt_nie_neu_an(umgebung, zustand_vermerk):
    thema = "orbitdesk"
    _thema_vorbereiten(umgebung, thema, mit_paar=False)
    datei = kaskade._agy_anlage_datei(thema)
    datei.parent.mkdir(parents=True, exist_ok=True)
    if zustand_vermerk == "ohne_kennung":
        kaskade._agy_anlage_schreiben(thema, None)
    else:
        datei.write_text("{kaputt", encoding="utf-8")
    angelegt: list[str] = []
    staende = _agy_lauf(umgebung, lambda *_a: angelegt.append("neu") or "xx-neu")
    assert angelegt == []
    assert staende[0].phase == "fehler"
    assert staende[0].status == "Antigravity-Chat-Anlage unklar – bitte Zielchat in OrbitDesk zuordnen"


def test_einwand_5e_ohne_kennung_von_chat_anlegen_bleibt_vermerk_stehen_und_legt_nie_neu_an(umgebung):
    thema = "orbitdesk"
    _thema_vorbereiten(umgebung, thema, mit_paar=False)
    angelegt: list[str] = []
    meldung = "Antigravity-Chat-Anlage unklar – bitte Zielchat in OrbitDesk zuordnen"
    # Zeitlimit nach der Anlage: keine Kennung -> Vermerk bleibt, Stand fehler
    staende = _agy_lauf(umgebung, lambda *_a: angelegt.append("erster") or None)
    assert staende[0].phase == "fehler" and staende[0].status == meldung
    assert kaskade._agy_anlage_lesen(thema) == ("laeuft", None)
    # nächster Lauf: keine Neuanlage
    staende = _agy_lauf(umgebung, lambda *_a: angelegt.append("zweiter") or "xx-neu")
    assert angelegt == ["erster"] and staende[0].status == meldung


def test_einwand_5b_ungueltige_utf8_bytes_im_vermerk_gelten_als_unklar(umgebung):
    thema = "orbitdesk"
    _thema_vorbereiten(umgebung, thema, mit_paar=False)
    datei = kaskade._agy_anlage_datei(thema)
    datei.parent.mkdir(parents=True, exist_ok=True)
    datei.write_bytes(b"\xff\xfe")
    assert kaskade._agy_anlage_lesen(thema) == ("unklar", None)
    angelegt: list[str] = []
    staende = _agy_lauf(umgebung, lambda *_a: angelegt.append("neu") or "xx-neu")
    assert angelegt == [] and staende[0].phase == "fehler"


def test_einwand_5c_loeschfehler_des_vermerks_bricht_den_lauf_bei_gueltiger_zuordnung_nicht_ab(umgebung, monkeypatch):
    thema = "orbitdesk"
    _thema_vorbereiten(umgebung, thema, mit_paar=False)
    kaskade._agy_anlage_schreiben(thema, None)
    chat_zuordnung.bestaetigen("agy", AGY_CHAT, thema)
    echt = Path.unlink

    def unlink(self, *a, **kw):
        if self.name.startswith("agy_anlage_"):
            raise PermissionError("gesperrt")
        return echt(self, *a, **kw)

    monkeypatch.setattr(Path, "unlink", unlink)
    angelegt: list[str] = []
    _agy_lauf(umgebung, lambda *_a: angelegt.append("neu") or "xx-neu")
    assert angelegt == []
    assert av.lesen_geprueft()[-1].nach_chat == {"werkzeug": "agy", "kennung": AGY_CHAT}


@pytest.mark.parametrize("vermerk", ["ohne_kennung", "unlesbar", "kennung"])
def test_einwand_5f_bestehende_zuordnung_loest_vermerk_auf_und_wird_genutzt(umgebung, vermerk):
    thema = "orbitdesk"
    _thema_vorbereiten(umgebung, thema, mit_paar=False)
    datei = kaskade._agy_anlage_datei(thema)
    datei.parent.mkdir(parents=True, exist_ok=True)
    if vermerk == "ohne_kennung":
        kaskade._agy_anlage_schreiben(thema, None)
    elif vermerk == "kennung":
        kaskade._agy_anlage_schreiben(thema, "alt-vermerk")
    else:
        datei.write_text("{kaputt", encoding="utf-8")
    chat_zuordnung.bestaetigen("agy", AGY_CHAT, thema)    # von Hand gesetzt
    angelegt: list[str] = []
    _agy_lauf(umgebung, lambda *_a: angelegt.append("neu") or "xx-neu")
    assert angelegt == []
    assert kaskade._agy_anlage_lesen(thema) == ("fehlt", None)
    assert av.lesen_geprueft()[-1].nach_chat == {"werkzeug": "agy", "kennung": AGY_CHAT}


def test_punkt6_phasenwechsel_und_aktualisieren_nehmen_jetzt_als_zeit(umgebung):
    ziel = datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)
    vorlage = av.Vorgang("v-1", "orbitdesk", "agy", "claude", "sende", "2020-01-01T00:00:00+00:00",
                         {"master": "kontingent", "worker": "workflow", "modell": None}, "")
    av.aendern(lambda alt: [*alt, vorlage, replace(vorlage, id="v-2"), replace(vorlage, id="v-3")])

    neu, gewonnen = av.phase_gewinnen("v-1", ("sende",), "gesendet", jetzt=ziel)
    assert gewonnen and neu.zeit == ziel.isoformat()
    assert av.phase_wechseln("v-2", ("sende",), "gesendet", jetzt=ziel).zeit == ziel.isoformat()
    assert av.aktualisieren("v-3", jetzt=ziel, phase="gesendet").zeit == ziel.isoformat()


def test_punkt6_cooldown_rechnet_ueber_abschlusszeit_statt_anlagezeit(umgebung):
    anlage = JETZT - timedelta(hours=2)
    abschluss = JETZT - timedelta(minutes=5)
    v = av.Vorgang("v-1", "orbitdesk", "hermes", "claude", "im_postfach", abschluss.isoformat(),
                   {"master": "kontingent", "worker": "workflow", "modell": None}, "",
                   abgabe_seit=anlage.isoformat(), automatik_id="orbitdesk@claude-hermes-1")
    assert kaskade._letzter_kaskaden_wechsel("orbitdesk", [v]) == abschluss


def test_punkt6_rueckweg_cooldown_zaehlt_ab_abschluss_des_wechsels(umgebung):
    thema = "typefree"
    _thema_vorbereiten(umgebung, thema, besitzer="hermes", mit_paar=False)
    chat_zuordnung.bestaetigen("claude", CLAUDE_CHAT, thema)
    anlage = JETZT - timedelta(hours=2)
    abschluss = JETZT - timedelta(minutes=5)
    besitz.schreiben(besitz.pfad(umgebung, paare.laufend_bilden(thema)), f"hermes {anlage.isoformat()} assistent {thema} v-1")
    v = av.Vorgang("v-1", thema, "hermes", "claude", "im_postfach", abschluss.isoformat(),
                   {"master": "kontingent", "worker": "workflow", "modell": None}, "",
                   abgabe_seit=anlage.isoformat(), automatik_id=f"{thema}@claude-hermes-1")
    av.aendern(lambda alt: [*alt, v])      # macht den Hermes-Besitz zum temporären Kaskaden-Hermes
    assert kaskade.kaskade_faellige(
        jetzt=JETZT, repo=umgebung, schwelle=95, an=True, rueckweg_an=True, vorgangsliste=[v],
        verfuegbarkeiten_fn=lambda _t: {
            "claude": _stand("claude", kaskade.FREI, 10.0), "codex": _stand("codex", kaskade.LIMIT, 99.0),
            "agy": _stand("agy", kaskade.LIMIT, 99.0), "hermes": _stand("hermes", kaskade.FREI, 0.0),
        },
    ) == []


def test_kaskade_uebergabe_bleibt_gueltig_nach_fremdem_monorepo_commit(tmp_path, monkeypatch):
    import subprocess
    repo = tmp_path / "monorepo"
    repo.mkdir()

    def _g(*args):
        return subprocess.run(
            ["git", *args], cwd=repo, capture_output=True, text=True, encoding="utf-8", check=True,
        ).stdout.strip()

    _g("init")
    _g("config", "user.email", "test@example.invalid")
    _g("config", "user.name", "OrbitDesk Test")
    (repo / ".githooks").mkdir()
    (repo / ".githooks" / "branch-projekte.txt").write_text(
        "@projektgebunden feat fix\n"
        "@uebergreifend docs\n"
        "@immer AGENTS.md\n"
        "orbitdesk 02_Softwareentwicklung_IT/OrbitDesk/\n"
        "typefree 02_Softwareentwicklung_IT/typeFREE/\n",
        encoding="utf-8",
    )
    (repo / "AGENTS.md").write_text("# Regeln\n", encoding="utf-8")
    (repo / "02_Softwareentwicklung_IT" / "typeFREE").mkdir(parents=True)
    (repo / "02_Softwareentwicklung_IT" / "typeFREE" / "app.py").write_text("v = 1\n", encoding="utf-8")
    (repo / "02_Softwareentwicklung_IT" / "OrbitDesk").mkdir(parents=True)
    (repo / "02_Softwareentwicklung_IT" / "OrbitDesk" / "m.py").write_text("m = 1\n", encoding="utf-8")
    _g("add", ".")
    _g("commit", "-m", "init")
    c1 = _g("rev-parse", "HEAD")

    monkeypatch.setenv("ORBITDESK_DATEN", str(tmp_path / "daten"))
    monkeypatch.setenv("ORBITDESK_REPO", str(repo))
    thema = "typefree"
    modi.thema_anlegen(thema, master="kontingent", repo=repo)
    laufend = repo / paare.laufend_bilden(thema)
    laufend.parent.mkdir(parents=True, exist_ok=True)
    kopfzeit = (JETZT - timedelta(minutes=15)).isoformat()
    laufend.write_text(f"Übergabebereit: ja · {kopfzeit} · {c1[:8]}\nStand\n", encoding="utf-8")
    besitz.schreiben(besitz.pfad(repo, paare.laufend_bilden(thema)), f"claude {kopfzeit}")
    chat_zuordnung.bestaetigen("agy", AGY_CHAT, thema)

    # Fremder Commit in orbitdesk schiebt HEAD weiter
    (repo / "02_Softwareentwicklung_IT" / "OrbitDesk" / "m.py").write_text("m = 2\n", encoding="utf-8")
    _g("add", "02_Softwareentwicklung_IT/OrbitDesk/m.py")
    _g("commit", "-m", "feat(orbitdesk): anderer projektcommit")

    fortgesetzt: list[str] = []

    def _fortsetzen(vorgang_id, *, repo, jetzt, git=None):
        fortgesetzt.append(vorgang_id)
        return av.aktualisieren(vorgang_id, jetzt=jetzt, phase="gesendet")

    staende = kaskade.lauf(
        jetzt=JETZT, repo=repo, schwelle=95, an=True, rueckweg_an=False,
        warte=lambda _s: None, fortsetzer=_fortsetzen,
        verfuegbarkeiten_fn=lambda _t: {
            "claude": _stand("claude", kaskade.LIMIT, 99.0),
            "codex": _stand("codex", kaskade.LIMIT, 99.0),
            "agy": _stand("agy", kaskade.FREI, 20.0),
            "hermes": _stand("hermes", kaskade.FREI, 0.0),
        },
    )
    assert len(staende) == 1 and staende[0].phase == "gesendet"
    assert len(fortgesetzt) == 1
    assert av.lesen_geprueft()[-1].abgabe_nachweis["head"] == c1


@pytest.mark.parametrize(
    ("gemini_voll", "claude_voll", "erwartet"),
    [
        (False, False, (kaskade.FREI, kaskade.FREI)),
        (True, False, (kaskade.LIMIT, kaskade.FREI)),
        (False, True, (kaskade.FREI, kaskade.LIMIT)),
        (True, True, (kaskade.LIMIT, kaskade.LIMIT)),
    ],
)
def test_547_agy_gruppen_getrennte_kontingente(gemini_voll, claude_voll, erwartet):
    reset = JETZT + timedelta(hours=3)
    k = signale.Kontingent(
        "Gemini",
        (
            signale.Fenster("Gemini 5h", 98.0 if gemini_voll else 20.0, reset),
            signale.Fenster("Gemini Woche", 30.0, reset),
            signale.Fenster("GPT/Claude 5h", 25.0, reset),
            signale.Fenster("GPT/Claude Woche", 98.0 if claude_voll else 35.0, reset),
        ),
        stand=JETZT - timedelta(minutes=1),
    )
    for gruppe, zustand_erwartet in zip(("gemini", "claude"), erwartet):
        stand = kaskade._agy_gruppe(k, gruppe, 95)
        assert stand.harness == "agy"
        assert stand.gruppe == gruppe
        assert stand.zustand == zustand_erwartet
        assert stand.neuer_chat is False


@pytest.mark.parametrize("gruppe", ["gemini", "claude"])
@pytest.mark.parametrize("fehlend", ["5h", "Woche"])
def test_547_agy_fehlende_gruppenmessung(gruppe, fehlend):
    reset = JETZT + timedelta(hours=3)
    k = signale.Kontingent(
        "Gemini",
        tuple(
            signale.Fenster(name, None if name.endswith(fehlend) else 98.0, reset)
            for namen in kaskade.AGY_FENSTER.values()
            for name in namen
        ),
        stand=JETZT - timedelta(minutes=1),
    )
    stand = kaskade._agy_gruppe(k, gruppe, 95)
    assert stand.zustand == kaskade.UNBEKANNT
    assert stand.gruppe == gruppe
    assert stand.max_prozent is None


@pytest.mark.parametrize("gruppe", ["gemini", "claude"])
def test_547_agy_zurueckgesetztes_fenster_unbekannt(gruppe):
    reset = JETZT + timedelta(hours=3)
    f5, fw = kaskade.AGY_FENSTER[gruppe]
    k = signale.Kontingent(
        "Gemini",
        (
            signale.Fenster(f5, 20.0, reset),
            signale.Fenster(fw, 0.0, reset, zurueckgesetzt=True),
        ),
        stand=JETZT - timedelta(minutes=1),
    )
    assert kaskade._agy_gruppe(k, gruppe, 95).zustand == kaskade.UNBEKANNT


@pytest.mark.parametrize("gruppe", ["gemini", "claude"])
@pytest.mark.parametrize("fenster_index", [0, 1])
def test_547_agy_schwelle_gilt_fuer_beide_fenster(gruppe, fenster_index):
    reset = JETZT + timedelta(hours=3)
    namen = kaskade.AGY_FENSTER[gruppe]
    k = signale.Kontingent(
        "Gemini",
        tuple(
            signale.Fenster(name, 95.0 if i == fenster_index else 20.0, reset)
            for i, name in enumerate(namen)
        ),
        stand=JETZT - timedelta(minutes=1),
    )
    stand = kaskade._agy_gruppe(k, gruppe, 95)
    assert stand.zustand == kaskade.LIMIT
    assert stand.max_prozent == 95.0
    assert namen[fenster_index] in stand.grund
    assert stand.reset == reset


def test_547_agy_chat_gruppe_und_zuordnung_ersetzen(umgebung):
    alt = "00000000-0000-4000-8000-00000000a001"
    neu = "00000000-0000-4000-8000-00000000a002"
    assert agy_senden.chat_gruppe(alt) == "gemini"
    agy_senden.chat_gruppe_merken(neu, "claude")
    assert agy_senden.chat_gruppe(neu) == "claude"
    with pytest.raises(ValueError):
        agy_senden.chat_gruppe_merken(neu, "unbekannt")

    chat_zuordnung.bestaetigen("agy", alt, "typefree")
    chat_zuordnung.ersetzen("agy", alt, neu, "typefree")
    z = chat_zuordnung.zuordnung_lesen()
    assert f"agy:{alt}" not in z and z[f"agy:{neu}"] == "typefree"

    with pytest.raises(chat_zuordnung.ZuordnungFehler):
        chat_zuordnung.ersetzen("agy", alt, neu, "typefree")
    with pytest.raises(chat_zuordnung.ZuordnungFehler):
        chat_zuordnung.ersetzen("codex", alt, neu, "typefree")


def test_547_agy_verfuegbarkeit_wechselt_auf_andere_gruppe_nur_mit_auto_chat(umgebung, monkeypatch):
    alt = "00000000-0000-4000-8000-00000000a011"
    chat_zuordnung.bestaetigen("agy", alt, "typefree")
    reset = JETZT + timedelta(hours=2)
    monkeypatch.setattr(agy_senden, "verbindungsstatus", lambda *_a, **_k: {"konfiguriert": True})
    monkeypatch.setattr(
        signale,
        "gemini_lesen",
        lambda *_a, **_k: signale.Kontingent(
            "Gemini",
            (
                signale.Fenster("Gemini 5h", 99.0, reset),
                signale.Fenster("Gemini Woche", 25.0, reset),
                signale.Fenster("GPT/Claude 5h", 15.0, reset),
                signale.Fenster("GPT/Claude Woche", 20.0, reset),
            ),
            stand=JETZT - timedelta(minutes=1),
        ),
    )
    ohne = kaskade.harness_verfuegbarkeit("agy", jetzt=JETZT, schwelle=95, thema="typefree", agy_gruppen=False)
    assert ohne.zustand == kaskade.LIMIT and ohne.gruppe == "gemini" and ohne.neuer_chat is False

    mit = kaskade.harness_verfuegbarkeit("agy", jetzt=JETZT, schwelle=95, thema="typefree", agy_gruppen=True)
    assert mit.zustand == kaskade.FREI and mit.gruppe == "claude" and mit.neuer_chat is True
    assert "Claude" in mit.grund


def test_547_agy_zu_agy_chatwechsel_und_modell_anzeige(umgebung, monkeypatch):
    from orbitdesk import uebersicht_modell

    alt = "00000000-0000-4000-8000-00000000a021"
    neu = "00000000-0000-4000-8000-00000000a022"
    thema = "typefree"
    modi.thema_anlegen(thema, master="kontingent", repo=umgebung)
    laufend = umgebung / paare.laufend_bilden(thema)
    laufend.parent.mkdir(parents=True, exist_ok=True)
    kopfzeit = (JETZT - timedelta(minutes=2)).isoformat()
    laufend.write_text(f"Übergabebereit: ja · {kopfzeit} · {HEAD_KURZ}\nStand\n", encoding="utf-8")
    besitz.schreiben(besitz.pfad(umgebung, paare.laufend_bilden(thema)), f"agy {kopfzeit}")
    chat_zuordnung.bestaetigen("agy", alt, thema)

    reset = JETZT + timedelta(hours=2)
    monkeypatch.setattr(agy_senden, "verbindungsstatus", lambda *_a, **_k: {"konfiguriert": True})
    monkeypatch.setattr(
        signale,
        "gemini_lesen",
        lambda *_a, **_k: signale.Kontingent(
            "Gemini",
            (
                signale.Fenster("Gemini 5h", 99.0, reset),
                signale.Fenster("Gemini Woche", 20.0, reset),
                signale.Fenster("GPT/Claude 5h", 10.0, reset),
                signale.Fenster("GPT/Claude Woche", 15.0, reset),
            ),
            stand=JETZT - timedelta(minutes=1),
        ),
    )
    monkeypatch.setattr(signale, "claude_lesen", lambda *_a, **_k: signale.Kontingent("Claude", (signale.Fenster("5h", 99.0, reset),), stand=JETZT - timedelta(minutes=1)))
    monkeypatch.setattr(signale, "codex_lesen", lambda *_a, **_k: signale.Kontingent("Codex", (signale.Fenster("5h", 99.0, reset),), stand=JETZT - timedelta(minutes=1)))
    monkeypatch.setattr(anzeige, "auto_chat_anlegen_lesen", lambda: True)

    kandidaten = kaskade.kaskade_faellige(jetzt=JETZT, repo=umgebung, schwelle=95, an=True, rueckweg_an=False)
    assert len(kandidaten) == 1
    k = kandidaten[0]
    assert (k.von, k.ziel, k.agy_gruppe, k.ziel_chat) == ("agy", "agy", "claude", None)
    assert "agy (Claude)" in k.grund

    angelegt_aufrufe: list[tuple[str, str, str]] = []

    def _chat_anlegen(th, rel, *, modell="pro"):
        angelegt_aufrufe.append((th, rel, modell))
        return neu

    def _fortsetzen(vorgang_id, *, repo, jetzt, git=None):
        return av.aktualisieren(vorgang_id, jetzt=jetzt, phase="gesendet")

    staende = kaskade.lauf(
        jetzt=JETZT, repo=umgebung, schwelle=95, an=True, rueckweg_an=False,
        warte=lambda _s: None, fortsetzer=_fortsetzen, chat_anlegen=_chat_anlegen,
        head=HEAD,
    )
    assert len(staende) == 1 and staende[0].phase == "gesendet"
    assert angelegt_aufrufe == [(thema, paare.laufend_bilden(thema), agy_senden.MODELL_JE_GRUPPE["claude"])]
    assert agy_senden.chat_gruppe(neu) == "claude"
    z = chat_zuordnung.zuordnung_lesen()
    assert f"agy:{alt}" not in z and z[f"agy:{neu}"] == thema

    # Gebundener Antigravity-Claude-Chat erscheint in der Übersicht als „Antigravity (Claude)“
    anzeige_chats = uebersicht_modell.gebundene_chats_anzeige(thema, mapping=z)
    assert any(name == "Antigravity (Claude)" for name, _, _ in anzeige_chats)


def test_547_rueckweg_von_agy_claude_auf_agy_gemini_nach_reset(umgebung, monkeypatch):
    claude_chat = "00000000-0000-4000-8000-00000000a031"
    thema = "typefree"
    modi.thema_anlegen(thema, master="kontingent", repo=umgebung)
    besitz.schreiben(besitz.pfad(umgebung, paare.laufend_bilden(thema)), f"agy {(JETZT - timedelta(hours=1)).isoformat()}")
    chat_zuordnung.bestaetigen("agy", claude_chat, thema)
    agy_senden.chat_gruppe_merken(claude_chat, "claude")

    reset = JETZT + timedelta(hours=3)
    monkeypatch.setattr(agy_senden, "verbindungsstatus", lambda *_a, **_k: {"konfiguriert": True})
    monkeypatch.setattr(
        signale,
        "gemini_lesen",
        lambda *_a, **_k: signale.Kontingent(
            "Gemini",
            (
                signale.Fenster("Gemini 5h", 10.0, reset),
                signale.Fenster("Gemini Woche", 15.0, reset),
                signale.Fenster("GPT/Claude 5h", 40.0, reset),
                signale.Fenster("GPT/Claude Woche", 30.0, reset),
            ),
            stand=JETZT - timedelta(minutes=1),
        ),
    )
    monkeypatch.setattr(signale, "claude_lesen", lambda *_a, **_k: signale.Kontingent("Claude", (signale.Fenster("5h", 99.0, reset),), stand=JETZT - timedelta(minutes=1)))
    monkeypatch.setattr(signale, "codex_lesen", lambda *_a, **_k: signale.Kontingent("Codex", (signale.Fenster("5h", 99.0, reset),), stand=JETZT - timedelta(minutes=1)))
    monkeypatch.setattr(anzeige, "auto_chat_anlegen_lesen", lambda: True)

    kandidaten = kaskade.kaskade_faellige(jetzt=JETZT, repo=umgebung, schwelle=95, an=True, rueckweg_an=True)
    assert len(kandidaten) == 1
    k = kandidaten[0]
    assert (k.von, k.ziel, k.aktion, k.agy_gruppe, k.ziel_chat) == ("agy", "agy", "rueckweg", "gemini", None)


def test_547_zurueck_tauschen_bei_automatik_fehler(umgebung, monkeypatch):
    alt = "00000000-0000-4000-8000-00000000a041"
    neu = "00000000-0000-4000-8000-00000000a042"
    thema = "typefree"
    modi.thema_anlegen(thema, master="kontingent", repo=umgebung)
    laufend = umgebung / paare.laufend_bilden(thema)
    laufend.parent.mkdir(parents=True, exist_ok=True)
    kopfzeit = (JETZT - timedelta(minutes=2)).isoformat()
    laufend.write_text(f"Übergabebereit: ja · {kopfzeit} · {HEAD_KURZ}\nStand\n", encoding="utf-8")
    besitz.schreiben(besitz.pfad(umgebung, paare.laufend_bilden(thema)), f"agy {kopfzeit}")
    chat_zuordnung.bestaetigen("agy", alt, thema)

    reset = JETZT + timedelta(hours=2)
    monkeypatch.setattr(agy_senden, "verbindungsstatus", lambda *_a, **_k: {"konfiguriert": True})
    monkeypatch.setattr(
        signale,
        "gemini_lesen",
        lambda *_a, **_k: signale.Kontingent(
            "Gemini",
            (
                signale.Fenster("Gemini 5h", 99.0, reset),
                signale.Fenster("Gemini Woche", 20.0, reset),
                signale.Fenster("GPT/Claude 5h", 10.0, reset),
                signale.Fenster("GPT/Claude Woche", 15.0, reset),
            ),
            stand=JETZT - timedelta(minutes=1),
        ),
    )
    monkeypatch.setattr(signale, "claude_lesen", lambda *_a, **_k: signale.Kontingent("Claude", (signale.Fenster("5h", 99.0, reset),), stand=JETZT - timedelta(minutes=1)))
    monkeypatch.setattr(signale, "codex_lesen", lambda *_a, **_k: signale.Kontingent("Codex", (signale.Fenster("5h", 99.0, reset),), stand=JETZT - timedelta(minutes=1)))
    monkeypatch.setattr(anzeige, "auto_chat_anlegen_lesen", lambda: True)
    monkeypatch.setattr(av, "automatik_anlegen", lambda *_a, **_k: (_ for _ in ()).throw(OSError("Platte voll")))

    staende = kaskade.lauf(
        jetzt=JETZT, repo=umgebung, schwelle=95, an=True, rueckweg_an=False,
        warte=lambda _s: None, chat_anlegen=lambda _th, _rel, *, modell="pro": neu,
        head=HEAD,
    )
    assert len(staende) == 1 and staende[0].phase == "fehler"
    z = chat_zuordnung.zuordnung_lesen()
    assert z[f"agy:{alt}"] == thema and f"agy:{neu}" not in z
