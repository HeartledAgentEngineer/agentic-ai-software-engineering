"""#387: Bei Limit zeigen, welche Themen automatisch wechseln, welche nicht und warum."""
import json
import re
import shutil
import subprocess
import zlib
from html.parser import HTMLParser

import pytest
import test_kaskade

from orbitdesk import chat_inspektor, chat_zuordnung, kaskade, leitwarte_steuerung as ls, leitwarte_ui, matrix_konfiguration, paare
from test_kaskade import _stand, umgebung  # noqa: F401

FREI = {h: _stand(h, kaskade.FREI) for h in ("claude", "codex", "agy", "hermes")}


def _thema_vorbereiten(repo, thema, **felder):
    """Wie in test_kaskade, aber mit eigener Chat-Kennung je Thema."""
    with pytest.MonkeyPatch.context() as m:
        m.setattr(test_kaskade, "CODEX_THREAD", _kennung(thema))
        return test_kaskade._thema_vorbereiten(repo, thema, **felder)


def _kennung(thema):
    return f"015accde-1234-7000-8000-{zlib.crc32(thema.encode()):012x}"


def aussicht(repo, **staende):
    return kaskade.wechsel_aussicht(repo=repo, verfuegbarkeiten_fn=lambda thema: {**FREI, **staende})


def test_thema_nach_kontingent_mit_zielchat_wechselt(umgebung):  # noqa: F811
    _thema_vorbereiten(umgebung, "alpha")
    a = aussicht(umgebung)["alpha"]
    assert a.wechselt and a.von == "claude" and a.ziel == "codex" and a.grund == ""


def test_gruende_wenn_nichts_wechselt(umgebung):  # noqa: F811
    _thema_vorbereiten(umgebung, "fest", profil_master="claude")
    _thema_vorbereiten(umgebung, "ohne-chat", mit_paar=False)
    _thema_vorbereiten(umgebung, "gesperrt")
    paare.setzen("gesperrt", _kennung("gesperrt"), paare.laufend_bilden("gesperrt"), aktiv=False)
    erg = aussicht(umgebung)
    assert not any(a.wechselt for a in erg.values())
    assert "fester Master Claude" in erg["fest"].grund
    assert "kein Chat" in erg["ohne-chat"].grund
    assert "Auto-Freigabe aus" in erg["gesperrt"].grund


def test_ziel_ohne_freies_kontingent_wechselt_nicht(umgebung):  # noqa: F811
    _thema_vorbereiten(umgebung, "alpha")
    a = aussicht(umgebung, codex=_stand("codex", kaskade.LIMIT, 99.0))["alpha"]
    assert not a.wechselt and a.grund


@pytest.mark.parametrize("besitzer, chat, wechselt, text", [
    ("hermes", True, False, "bleibt immer bei Hermes"),
    ("claude", True, True, ""),                                       # wird nach Hermes eingezogen
    ("claude", False, False, "dort ist kein Chat verbunden"),
])
def test_sensibles_thema_gehoert_zu_hermes(umgebung, monkeypatch, besitzer, chat, wechselt, text):  # noqa: F811
    _thema_vorbereiten(umgebung, "alpha", profil_master="hermes", besitzer=besitzer)
    monkeypatch.setattr(chat_inspektor, "ist_sensibles_thema", lambda t: t == "alpha")
    monkeypatch.setattr(kaskade, "ziel_chat_fuer", lambda thema, rolle, **kw: {"id": "x"} if chat and rolle == "hermes" else None)
    a = aussicht(umgebung)["alpha"]
    assert a.wechselt is wechselt and text in a.grund and a.ziel == ("hermes" if wechselt else "")


def test_auskunft_stimmt_mit_dem_echten_lauf_ueberein_und_schreibt_nichts(umgebung):  # noqa: F811
    _thema_vorbereiten(umgebung, "alpha")
    _thema_vorbereiten(umgebung, "fest", profil_master="claude")
    matrix_konfiguration.kaskade_reihenfolge("alpha")       # legt ihre Standarddatei beim ersten Lesen selbst an
    vorher = {p: p.read_bytes() for p in umgebung.parent.rglob("*") if p.is_file()}
    erg = aussicht(umgebung)
    assert vorher == {p: p.read_bytes() for p in umgebung.parent.rglob("*") if p.is_file()}
    echt = kaskade.kaskade_faellige(repo=umgebung, an=True, rueckweg_an=False, verfuegbarkeiten_fn=lambda t: {
        **FREI, "claude": _stand("claude", kaskade.LIMIT, 99.0)})
    assert {k.thema for k in echt if k.blocker is None} == {t for t, a in erg.items() if a.wechselt} == {"alpha"}


def test_steuerung_liefert_die_auskunft_und_uebersteht_fehler(tmp_path):
    from test_leitwarte_steuerung import _snap
    a = kaskade.Aussicht("claude", True, "codex", "")
    d = ls.stand(lambda: _snap(tmp_path), aussicht_fn=lambda: {"orbitdesk": a})
    assert d["themen"][0]["aussicht"] == {"von": "claude", "wechselt": True, "ziel": "codex", "grund": ""}
    assert d["themen"][1]["aussicht"] is None
    json.dumps(d)

    def kaputt():
        raise OSError("weg")
    assert ls.stand(lambda: _snap(tmp_path), aussicht_fn=kaputt)["themen"][0]["aussicht"] is None


def _satz(automatik, themen, limit=("claude",)):
    node = shutil.which("node")
    if not node:
        pytest.skip("node fehlt")
    js = leitwarte_ui.render_js()
    start = js.index("  function limitWirkung(")
    code = js[start:js.index("\n  }", start) + 4] + """
var NAME = { claude: "Claude Code", codex: "Codex" };
console.log(JSON.stringify(limitWirkung(%s, %s, %s)));""" % (json.dumps(automatik), json.dumps(themen), json.dumps(list(limit)))
    r = subprocess.run([node, "-"], input=code, capture_output=True, encoding="utf-8", timeout=20)
    assert r.returncode == 0, r.stderr[-800:]
    return json.loads(r.stdout)


def test_limit_hinweis_nennt_wirkung_und_bleibende_themen():
    def t(name, **a):
        return {"thema": name, "aussicht": {"von": "claude", "wechselt": False, "ziel": "", "grund": "fester Master Claude", **a}}
    themen = [t("alpha", wechselt=True, ziel="codex", grund=""), t("beta"), t("gamma", von="codex"), {"thema": "x", "aussicht": None}]
    an = _satz(True, themen)
    assert an["text"] == "alpha macht mit Codex weiter. beta bleibt stehen: Claude ist fest gewählt." and an["bleibt"] == 1
    assert "alpha: macht mit Codex weiter" in an["liste"] and "beta: bleibt stehen, Claude ist fest gewählt" in an["liste"]
    assert not any(z.startswith("gamma") for z in an["liste"])
    aus = _satz(False, themen)
    assert aus["text"] == ("alpha könnte mit Codex weitermachen. beta bleibt stehen: Claude ist fest gewählt."
                           " Automatisch weitermachen?")
    assert _satz(True, themen[2:3])["text"] == "Kein Projekt ist betroffen."
    assert _satz(True, themen[3:])["text"] == "Welche Projekte weiterlaufen, ist gerade nicht prüfbar."
    viele = _satz(True, [t(n) for n in ("a", "b", "c", "d", "e")])
    assert viele["text"] == "a, b, c und 2 weitere bleiben stehen: Claude ist fest gewählt." and len(viele["liste"]) == 5


def test_auswahl_steht_auch_bei_eingeschalteter_automatik():
    js = leitwarte_ui.render_js()
    frage = js[js.index("  function limitFrage("):js.index("  // --- Karten & Spalten in GitHub-Sprache")]
    an = frage[frage.index("if (steuer.automatik === true)"):frage.index("var schluessel")]
    assert "Selbst wählen" in an and "selbstWaehlen" in an and "hinweisKnopf(z, zu)" in an


@pytest.mark.parametrize("kennung", ["limit-frage", "ticker", "fehler"])
def test_meldungen_stecken_nicht_in_ausgeblendeten_bereichen(kennung):
    """Seit v0.10.7 lagen Limit-Frage, Laufband und Fehlertext in Bereichen mit display:none - für niemanden sichtbar."""
    html = leitwarte_ui.render_html()
    css = re.sub(r"/\*.*?\*/", "", "".join(re.findall(r"<style[^>]*>(.*?)</style>", html, re.S)), flags=re.S)
    aus = {teil.strip()[1:] for auswahl, regeln in re.findall(r"([^{}]+)\{([^{}]*)\}", css)
           if re.search(r"display:\s*none\s*!important", regeln)
           for teil in auswahl.split(",") if re.fullmatch(r"#[\w-]+", teil.strip())}
    assert {"baum", "energie"} <= aus, "Gegenprobe: die ausgeblendeten Bereiche werden erkannt"

    class Baum(HTMLParser):
        offen, eltern = [], None

        def handle_starttag(self, tag, attrs):
            if dict(attrs).get("id") == kennung:
                self.eltern = [k for _, k in self.offen if k]
            if tag not in ("input", "br", "meta", "link", "img", "hr", "wbr"):
                self.offen = [*self.offen, (tag, dict(attrs).get("id"))]

        def handle_endtag(self, tag):
            while self.offen and self.offen[-1][0] != tag:
                self.offen = self.offen[:-1]
            self.offen = self.offen[:-1]

    baum = Baum()
    baum.feed(html)
    assert baum.eltern is not None and not aus & {*baum.eltern, kennung}, baum.eltern


def test_bestaetigte_aenderung_wird_nicht_vom_alten_stand_ueberschrieben():
    """Nach „Ja, Automatik an“ fragte der Hinweis noch 15 s weiter, weil der Server den vorgehaltenen Stand lieferte."""
    node = shutil.which("node")
    if not node:
        pytest.skip("node fehlt")
    js = leitwarte_ui.render_js()
    start = js.index("  function steuerAbrufen(")
    code = """
var jetzt = 1000, abrufe = 0, steuer = { automatik: true }, steuerRuheBis = 16000;
Date.now = function () { return jetzt; };
function limitFrage() {}
function token() { return "x"; }
function fetch() { abrufe += 1; return Promise.resolve({ ok: true, status: 200, json: function () { return Promise.resolve({ automatik: false }); } }); }
""" + js[start:js.index("\n  }", start) + 4] + """
var gerufen = 0;
steuerAbrufen(function () { gerufen += 1; });
var inRuhe = [abrufe, steuer.automatik, gerufen];
jetzt = 17000; steuerAbrufen();
console.log(JSON.stringify([inRuhe, abrufe]));"""
    r = subprocess.run([node, "-"], input=code, capture_output=True, encoding="utf-8", timeout=20)
    assert r.returncode == 0, r.stderr[-800:]
    assert json.loads(r.stdout) == [[0, True, 1], 1]
    aktion = js[js.index("  function steuerAktion("):js.index("  function steuerLokal(")]
    fertig = js[js.index("  function steuerFertig("):js.index("  function steuerPost(")]
    assert "steuerRuheBis = Date.now()" in fertig and "steuerFertig(" in aktion


@pytest.mark.parametrize("aufruf, bleibt", [
    ('steuerLokal("master", "a", "kontingent")', ["b"]), ('steuerLokal("auto", "a", true)', ["b"]),
    ('steuerLokal("alle", null, "kontingent")', []), ('steuerLokal("automatik", null, true)', ["a", "b"]),
    ('steuerLokal("pruefer", "a", "codex")', ["a", "b"]),
])
def test_ueberholte_auskunft_wird_nicht_weiter_gezeigt(aufruf, bleibt):
    node = shutil.which("node")
    if not node:
        pytest.skip("node fehlt")
    js = leitwarte_ui.render_js()
    start = js.index("  function steuerLokal(")
    code = 'var steuer = { themen: [{ thema: "a", aussicht: 1 }, { thema: "b", aussicht: 1 }] };\n' + \
        js[start:js.index("\n  }", start) + 4] + "\n" + aufruf + \
        ";\nconsole.log(JSON.stringify(steuer.themen.filter(function (t) { return t.aussicht; }).map(function (t) { return t.thema; })));"
    r = subprocess.run([node, "-"], input=code, capture_output=True, encoding="utf-8", timeout=20)
    assert r.returncode == 0, r.stderr[-800:]
    assert json.loads(r.stdout) == bleibt
