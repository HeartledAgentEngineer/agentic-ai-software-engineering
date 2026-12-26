"""#285: toter Vorbesitzer blockiert die Kaskade nicht, Blocker ohne Ziel sichtbar, ehrlicher Trockenlauf.

Echtes Git-Repo (Monorepo-Zuordnung), Fakes für Verfügbarkeit, Transport und Chat-Anlage; kein echtes codex/agy.
"""
from __future__ import annotations

import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from orbitdesk import (abgabe_nachweis, anzeige, assistent, assistent_vorgaenge as av, automatik, besitz,
                             chat_zuordnung, kaskade, modi, paare)

JETZT = datetime(2026, 12, 8, 13, 0, tzinfo=timezone.utc)
AGY_CHAT = "aaaaaaaa-1111-4111-8111-111111111111"
THEMA = "typefree"
BESITZ_BEGINN = JETZT - timedelta(hours=5)
KOPF_ALT = JETZT - timedelta(hours=3)          # älter als 2 h, aber nach Besitzbeginn
KOPF_VOR_BESITZ = JETZT - timedelta(hours=6)   # älter als 2 h und vor Besitzbeginn


def _stand(h: str, z: str, grund: str | None = None) -> kaskade.HarnessStand:
    return kaskade.HarnessStand(h, z, z if grund is None else grund, 10.0, JETZT + timedelta(hours=3))


def _frei_ausser(limit: tuple[str, ...], frei: tuple[str, ...]):
    return lambda _t: {
        r: _stand(r, kaskade.LIMIT if r in limit else (kaskade.FREI if r in frei else kaskade.UNBEKANNT))
        for r in modi.ZIEL_ROLLEN
    }


def _fortsetzer(vid, *, repo=None, jetzt=None, git=None):
    return assistent.fortsetzen(vid, repo=repo, jetzt=jetzt, git=git, transport=lambda _c, _t: 0,
                                agy_transport=lambda *_a: (0, "{}"), hermes_transport=lambda _c: 0)


class Umgebung:
    def __init__(self, repo: Path, c1: str):
        self.repo, self.c1 = repo, c1

    def g(self, *args: str) -> str:
        return subprocess.run(["git", *args], cwd=self.repo, capture_output=True, text=True, encoding="utf-8",
                              check=True).stdout.strip()

    @property
    def laufend(self) -> Path:
        return self.repo / paare.laufend_bilden(THEMA)

    def kopf_schreiben(self, zeit: datetime, *, bereit: str = "ja") -> None:
        self.laufend.write_text(f"Übergabebereit: {bereit} · {zeit.isoformat()} · {self.c1[:8]}\nStand\n",
                                encoding="utf-8")


@pytest.fixture
def env(tmp_path, monkeypatch) -> Umgebung:
    repo = tmp_path / "monorepo"
    repo.mkdir()
    u = Umgebung(repo, "")
    u.g("init")
    u.g("config", "user.email", "test@example.invalid")
    u.g("config", "user.name", "OrbitDesk Test")
    (repo / ".githooks").mkdir()
    (repo / ".githooks" / "branch-projekte.txt").write_text(
        "@projektgebunden feat fix\n@uebergreifend docs\n@immer AGENTS.md\n"
        "typefree 02_Softwareentwicklung_IT/typeFREE/\n", encoding="utf-8")
    (repo / "AGENTS.md").write_text("# Regeln\n", encoding="utf-8")
    (repo / "02_Softwareentwicklung_IT" / "typeFREE").mkdir(parents=True)
    (repo / "02_Softwareentwicklung_IT" / "typeFREE" / "app.py").write_text("v = 1\n", encoding="utf-8")
    u.g("add", ".")
    u.g("commit", "-m", "init")
    u.c1 = u.g("rev-parse", "HEAD")
    monkeypatch.setenv("ORBITDESK_DATEN", str(tmp_path / "daten"))
    monkeypatch.setenv("ORBITDESK_CODEX_SESSIONS", str(tmp_path / "codex"))
    monkeypatch.setenv("ORBITDESK_REPO", str(repo))
    anzeige.automatik_setzen(True)
    modi.thema_anlegen(THEMA, master="kontingent", repo=repo)
    u.laufend.parent.mkdir(parents=True, exist_ok=True)
    u.kopf_schreiben(KOPF_ALT)
    besitz.schreiben(besitz.pfad(repo, paare.laufend_bilden(THEMA)), f"claude {BESITZ_BEGINN.isoformat()}")
    return u


def _punkt(u: Umgebung, **kw):
    return automatik.uebergabepunkt(u.laufend, u.c1, JETZT, thema=THEMA, repo=u.repo, **kw)


# --- automatik.uebergabepunkt ---------------------------------------------------

def test_punkt_alt_nach_besitzbeginn_und_sauber_ist_gueltig(env):
    assert _punkt(env, ohne_altersgrenze_ab=BESITZ_BEGINN) == (True, "")


def test_punkt_ohne_ausnahme_bleibt_veraltet(env):
    assert _punkt(env) == (False, automatik.STATUS_VERALTET)


def test_punkt_kopfzeile_vor_besitzbeginn_ist_veraltet(env):
    env.kopf_schreiben(KOPF_VOR_BESITZ)
    assert _punkt(env, ohne_altersgrenze_ab=BESITZ_BEGINN) == (False, automatik.STATUS_VERALTET)


def test_punkt_schmutziger_themenpfad_bei_exaktem_treffer_ist_veraltet(env):
    (env.repo / "02_Softwareentwicklung_IT" / "typeFREE" / "app.py").write_text("v = 2\n", encoding="utf-8")
    assert _punkt(env, ohne_altersgrenze_ab=BESITZ_BEGINN) == (False, automatik.STATUS_VERALTET)


def test_punkt_bereit_nein_bleibt_ungueltig(env):
    env.kopf_schreiben(KOPF_ALT, bereit="nein")
    assert _punkt(env, ohne_altersgrenze_ab=BESITZ_BEGINN) == (False, automatik.STATUS_UEBERGABEPUNKT)


def test_punkt_zukunftszeit_ist_immer_veraltet(env):
    # R1/5: auch ohne `vor` und unabhängig von der Ausnahme – schon die Vorprüfung weist sie ab
    env.kopf_schreiben(JETZT + timedelta(hours=1))
    assert _punkt(env, ohne_altersgrenze_ab=BESITZ_BEGINN) == (False, automatik.STATUS_VERALTET)
    assert _punkt(env) == (False, automatik.STATUS_VERALTET)


def test_trockenlauf_und_echtlauf_mit_zukunftszeit_ohne_chatanlage(env):
    env.kopf_schreiben(JETZT + timedelta(hours=1))
    verf = _frei_ausser(("claude", "codex"), ("agy",))
    trocken = kaskade.lauf(JETZT, repo=env.repo, schwelle=95, an=True, trocken=True, auto_chat_anlegen=True,
                           verfuegbarkeiten_fn=verf)
    assert [s.status for s in trocken] == [automatik.STATUS_VERALTET]
    staende = kaskade.lauf(JETZT, repo=env.repo, schwelle=95, an=True, auto_chat_anlegen=True,
                           warte=lambda _s: None, verfuegbarkeiten_fn=verf,
                           chat_anlegen=lambda *_a: pytest.fail("keine Chatanlage"), fortsetzer=_fortsetzer)
    assert [s.status for s in staende] == [automatik.STATUS_VERALTET] and av.lesen_geprueft() == []


def test_punkt_frische_kopfzeile_braucht_die_ausnahme_nicht(env):
    env.kopf_schreiben(JETZT - timedelta(minutes=5))
    (env.repo / "02_Softwareentwicklung_IT" / "typeFREE" / "app.py").write_text("v = 3\n", encoding="utf-8")
    assert _punkt(env, ohne_altersgrenze_ab=BESITZ_BEGINN)[0] is True    # wie bisher, Sauberkeit nur bei Ausnahme


def test_kopf_commit_passt_sauber_pflicht_ohne_thema_ist_none(env):
    assert automatik.kopf_commit_passt(env.c1[:8], env.c1, sauber_pflicht=True) is None
    assert automatik.kopf_commit_passt(env.c1[:8], env.c1) == env.c1


# --- abgabe_nachweis.pruefen ----------------------------------------------------

def _pruefen(u: Umgebung, **kw):
    return abgabe_nachweis.pruefen(THEMA, None, u.repo, JETZT, vorab=True, head=u.c1, ohne_paar=True, **kw)


def test_nachweis_ausnahme_traegt_felder(env):
    n = _pruefen(env, ohne_altersgrenze_ab=BESITZ_BEGINN)
    d = n.als_dict()
    assert d["ausnahme_alter"] is True and d["besitz_zeit"] == BESITZ_BEGINN.isoformat()


def test_nachweis_ohne_ausnahme_wirft_bei_altem_punkt(env):
    with pytest.raises(abgabe_nachweis.NachweisFehler):
        _pruefen(env)


def test_nachweis_vor_besitzbeginn_oder_schmutzig_wirft(env):
    (env.repo / "02_Softwareentwicklung_IT" / "typeFREE" / "app.py").write_text("v = 2\n", encoding="utf-8")
    with pytest.raises(abgabe_nachweis.NachweisFehler):
        _pruefen(env, ohne_altersgrenze_ab=BESITZ_BEGINN)
    env.g("checkout", "--", ".")
    env.kopf_schreiben(KOPF_VOR_BESITZ)
    with pytest.raises(abgabe_nachweis.NachweisFehler):
        _pruefen(env, ohne_altersgrenze_ab=BESITZ_BEGINN)


def test_nachweis_frisch_hat_keine_zusatzfelder(env):
    env.kopf_schreiben(JETZT - timedelta(minutes=5))
    assert set(_pruefen(env, ohne_altersgrenze_ab=BESITZ_BEGINN).als_dict()) == {
        "head", "kopfzeit", "datei_sha256", "geprueft_zeit"}


def test_vorgangsdatei_lehnt_halbe_ausnahmefelder_ab(env):
    from dataclasses import asdict
    n = _pruefen(env, ohne_altersgrenze_ab=BESITZ_BEGINN).als_dict()
    vorgang = av.automatik_anlegen(THEMA, f"{THEMA}@claude-agy-t1", {"werkzeug": "agy", "kennung": AGY_CHAT},
                                   f"claude {BESITZ_BEGINN.isoformat()}", n, JETZT)
    assert vorgang is not None and av.finden(vorgang.id).abgabe_nachweis["ausnahme_alter"] is True
    roh = asdict(vorgang)
    assert av._vorgang(roh) is not None
    for kaputt in ({k: v for k, v in n.items() if k != "besitz_zeit"},
                   {k: v for k, v in n.items() if k != "ausnahme_alter"},
                   {**n, "ausnahme_alter": "ja"}, {**n, "ausnahme_alter": False}, {**n, "besitz_zeit": "kein-datum"},
                   {**n, "unbekannt": "x"}):
        assert av._vorgang({**roh, "abgabe_nachweis": kaputt}) is None


# --- Kaskade --------------------------------------------------------------------

def _kandidat(**kw) -> kaskade.KaskadeKandidat:
    return kaskade.KaskadeKandidat(THEMA, "claude", "agy", "limit_wechsel", f"{THEMA}@x", "g", **kw)


def test_kaskade_limit_besitzer_alter_punkt_wird_bis_zur_zustellung_weitergegeben(env):
    chat_zuordnung.bestaetigen("agy", AGY_CHAT, THEMA)
    staende = kaskade.lauf(JETZT, repo=env.repo, schwelle=95, an=True, warte=lambda _s: None,
                           verfuegbarkeiten_fn=_frei_ausser(("claude", "codex"), ("agy",)),
                           fortsetzer=_fortsetzer)
    stand, = staende
    assert stand.phase == "im_postfach"
    vorgang, = av.lesen_geprueft()
    assert vorgang.von == "claude" and vorgang.ziel == "agy"
    assert vorgang.abgabe_nachweis["ausnahme_alter"] is True
    assert vorgang.abgabe_nachweis["besitz_zeit"] == BESITZ_BEGINN.isoformat()


def test_kaskade_frische_pruefung_nicht_limit_bleibt_veraltet_ohne_chatanlage(env):
    aufrufe: list[int] = []

    def verf(_t):
        aufrufe.append(1)
        return _frei_ausser(("claude",) if len(aufrufe) == 1 else (), ("agy", "codex"))(_t)

    angelegt: list[str] = []
    staende = kaskade.lauf(JETZT, repo=env.repo, schwelle=95, an=True, auto_chat_anlegen=True,
                           warte=lambda _s: None, verfuegbarkeiten_fn=verf,
                           chat_anlegen=lambda t, r: angelegt.append(t) or AGY_CHAT,
                           fortsetzer=_fortsetzer)
    # Reihenfolge claude, codex, agy: Ziel ist codex (frei, aber ohne Chat) -> agy per Auto-Chat
    stand, = staende
    assert stand.status == automatik.STATUS_VERALTET
    assert angelegt == [] and av.lesen_geprueft() == []



def test_kaskade_fortsetzung_nach_neustart_nutzt_gespeicherte_ausnahme(env):
    """R1/4: Lauf legt den Vorgang an, der Prozess endet vor der Zustellung; ein späterer Aufruf stellt zu."""
    chat_zuordnung.bestaetigen("agy", AGY_CHAT, THEMA)
    staende = kaskade.lauf(JETZT, repo=env.repo, schwelle=95, an=True, warte=lambda _s: None,
                           verfuegbarkeiten_fn=_frei_ausser(("claude", "codex"), ("agy",)),
                           fortsetzer=lambda *_a, **_k: (_ for _ in ()).throw(RuntimeError("Neustart")))
    assert [s.phase for s in staende] == ["fehler"]
    vorgang, = av.lesen_geprueft()
    assert vorgang.abgabe_nachweis["ausnahme_alter"] is True
    weiter = _fortsetzer(vorgang.id, repo=env.repo, jetzt=JETZT + timedelta(minutes=10))
    assert weiter.phase == "im_postfach"


def test_kaskade_neue_besitzphase_unter_sperre_bricht_ab(env):
    """R1/2: Wechselt der Besitz nach dem Lesen des Besitzbeginns auf eine neue Claude-Phase, kein Vorgang."""
    chat_zuordnung.bestaetigen("agy", AGY_CHAT, THEMA)
    pfad = besitz.pfad(env.repo, paare.laufend_bilden(THEMA))
    neu = f"claude {(JETZT - timedelta(hours=1)).isoformat()}"

    def head_lesen():
        if besitz.lesen(pfad) != neu:
            besitz.schreiben(pfad, neu)      # zwischen Ausnahme-Ermittlung und Sperre
        return env.c1

    stand = kaskade._kandidat_ausfuehren(
        _kandidat(vorbesitzer_limit=True, ziel_chat={"werkzeug": "agy", "kennung": AGY_CHAT}), repo=env.repo,
        jetzt=JETZT, warte=lambda _s: None, head_lesen=head_lesen, git=None, frist=1.0,
        chat_anlegen=lambda *_a: pytest.fail("keine Chatanlage"), fortsetzer=_fortsetzer,
        frisch=lambda _h: _stand("claude", kaskade.LIMIT))
    assert stand.status == "Besitz geändert (neue Besitzphase)"
    assert av.lesen_geprueft() == [] and besitz.lesen(pfad) == neu


def test_frische_pruefung_nutzt_aktuelle_uhr_und_schwelle(monkeypatch):
    """R1/3: frische Messung zur aktuellen Uhrzeit und mit der Schwelle des Laufs."""
    aufrufe: list[dict] = []
    monkeypatch.setattr(kaskade, "harness_verfuegbarkeit", lambda h, **kw: aufrufe.append({"h": h, **kw}))
    spaeter = JETZT + timedelta(seconds=30)
    kaskade._frisch_fuer(THEMA, JETZT, schwelle=90, uhr=lambda: spaeter)("claude")
    assert aufrufe == [{"h": "claude", "jetzt": spaeter, "schwelle": 90, "thema": THEMA}]


def test_kaskade_kandidat_ohne_vorbesitzer_limit_bekommt_keine_ausnahme(env):
    stand = kaskade._kandidat_ausfuehren(
        _kandidat(), repo=env.repo, jetzt=JETZT, warte=lambda _s: None, head_lesen=lambda: env.c1, git=None,
        frist=1.0, chat_anlegen=lambda *_a: pytest.fail("keine Chatanlage"), fortsetzer=_fortsetzer,
        frisch=lambda _h: _stand("claude", kaskade.LIMIT))
    assert stand.status == automatik.STATUS_VERALTET


def test_kaskade_besitzer_gewechselt_oder_besitzzeit_unlesbar_ergibt_keine_ausnahme(env):
    pfad = besitz.pfad(env.repo, paare.laufend_bilden(THEMA))
    frisch = lambda _h: _stand("claude", kaskade.LIMIT)
    k = _kandidat(vorbesitzer_limit=True)
    assert kaskade._altersausnahme_ab(k, pfad, JETZT, frisch) == BESITZ_BEGINN
    besitz.schreiben(pfad, "claude kein-datum")
    assert kaskade._altersausnahme_ab(k, pfad, JETZT, frisch) is None
    besitz.schreiben(pfad, f"codex v-1 {BESITZ_BEGINN.isoformat()}")
    assert kaskade._altersausnahme_ab(k, pfad, JETZT, frisch) is None          # Besitzer passt nicht zu `von`
    assert kaskade._altersausnahme_ab(_kandidat(vorbesitzer_limit=True), pfad, JETZT,
                                      lambda _h: _stand("claude", kaskade.FREI)) is None


def test_besitzzeit_formate():
    z = BESITZ_BEGINN.isoformat()
    assert besitz.besitzzeit(f"claude {z}") == BESITZ_BEGINN
    assert besitz.besitzzeit(f"agy {z} modus x") == BESITZ_BEGINN
    assert besitz.besitzzeit(f"codex v-1 {z}") == BESITZ_BEGINN
    assert besitz.besitzzeit(f"codex {z} assistent orbitdesk v-1") == BESITZ_BEGINN   # Wechselassistent
    assert besitz.besitzzeit("codex v-1 keine-zeit") is None
    assert besitz.besitzzeit(f"reserviert l-1 {z}") is None
    assert besitz.besitzzeit("") is None and besitz.besitzzeit("claude") is None


# --- Blocker ohne Ziel (B4) -------------------------------------------------------

def test_kein_freies_ziel_ergibt_sichtbaren_blocker_und_fuehrt_nichts_aus(env):
    chat_zuordnung.bestaetigen("agy", AGY_CHAT, THEMA)
    verf = lambda _t: {
        "claude": _stand("claude", kaskade.LIMIT, "Limit"),
        "codex": _stand("codex", kaskade.UNBEKANNT, "keine Daten"),
        "agy": _stand("agy", kaskade.LIMIT, "429"),
        "hermes": _stand("hermes", kaskade.FREI),
    }
    kandidaten = kaskade.kaskade_faellige(jetzt=JETZT, repo=env.repo, schwelle=95, an=True, verfuegbarkeiten_fn=verf)
    k, = kandidaten
    assert k.blocker == "kein_freies_ziel"
    assert "codex unbekannt (keine Daten)" in k.grund and "agy limit (429)" in k.grund
    assert "hermes frei, kein eindeutig gebundener Chat" in k.grund and "claude" not in k.grund.split(":", 1)[1]
    staende = kaskade.lauf(JETZT, repo=env.repo, schwelle=95, an=True, warte=lambda _s: None, verfuegbarkeiten_fn=verf,
                           chat_anlegen=lambda *_a: pytest.fail("keine Chatanlage"),
                           fortsetzer=lambda *_a, **_k: pytest.fail("nichts fortsetzen"))
    stand, = staende
    assert stand.phase == "kein_freies_ziel" and av.lesen_geprueft() == []
    assert automatik.ausgeloest_lesen() == frozenset()


# --- Trockenlauf (B6) -------------------------------------------------------------

def test_trockenlauf_meldet_vorpruefung_ok_mit_ausnahmehinweis(env):
    chat_zuordnung.bestaetigen("agy", AGY_CHAT, THEMA)
    stand, = kaskade.lauf(JETZT, repo=env.repo, schwelle=95, an=True, trocken=True,
                          verfuegbarkeiten_fn=_frei_ausser(("claude", "codex"), ("agy",)))
    assert stand.status == ("Vorprüfung ok (limit_wechsel: claude -> agy), "
                            "Kopfzeile alt – Ausnahme toter Vorbesitzer")
    assert av.lesen_geprueft() == []


def test_trockenlauf_frische_kopfzeile_ohne_hinweis_und_veralteter_punkt_mit_status(env):
    chat_zuordnung.bestaetigen("agy", AGY_CHAT, THEMA)
    env.kopf_schreiben(JETZT - timedelta(minutes=5))
    stand, = kaskade.lauf(JETZT, repo=env.repo, schwelle=95, an=True, trocken=True,
                          verfuegbarkeiten_fn=_frei_ausser(("claude", "codex"), ("agy",)))
    assert stand.status == "Vorprüfung ok (limit_wechsel: claude -> agy)"
    env.kopf_schreiben(KOPF_VOR_BESITZ)
    stand, = kaskade.lauf(JETZT, repo=env.repo, schwelle=95, an=True, trocken=True,
                          verfuegbarkeiten_fn=_frei_ausser(("claude", "codex"), ("agy",)))
    assert stand.status == automatik.STATUS_VERALTET
