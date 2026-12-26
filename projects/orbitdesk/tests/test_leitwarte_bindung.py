"""#282 · Externe Arbeit eindeutig zuordnen und Doppelstarts abweisen."""
import json

import pytest

from orbitdesk import leitwarte_orbi as lo, leitwarte_aktivitaet as la


def daten():
    return dict(
        themen=[{"thema": n} for n in ("orbitdesk", "orbitdesk-test", "typefree")],
        issues=[{"nummer": n, "titel": "Probe", "labels": ["projekt:" + projekt]}
                for n, projekt in ((17, "orbitdesk"), (18, "orbitdesk"), (19, "typefree"))],
        worktrees=[dict(name="wt-orbitdesk", projekt="orbitdesk", branch="fix/orbitdesk-arbeit-17")],
        prs=[dict(nummer=50, branch="fix/orbitdesk-arbeit-17", projekt="orbitdesk", ci="gruen")],
        aktivitaet=[dict(thema="orbitdesk", harness="Codex", art="testen", zeit="2026-01-03T08:03:00Z",
                         text="testet", worktree="wt-orbitdesk", session_id="privat", cwd="privat")],
    )


def test_aktiver_chat_und_issue_ohne_durchsickern():
    from orbitdesk.leitwarte_bindung import belegungen
    b = daten()
    row = belegungen(b)["orbitdesk"]
    assert row["issue"] == 17 and row["pr"] == 50 and row["worktree"] == "wt-orbitdesk"
    assert row["harness"] == "Codex" and row["art"] == "testen"
    assert "privat" not in json.dumps(row)
    assert belegungen(b) == belegungen(b)
    assert "typefree" not in belegungen(b)


def test_zwei_chats_und_keine_namensvermutung():
    from orbitdesk.leitwarte_bindung import belegungen
    b = daten()
    aktiv = b["aktivitaet"]
    aktiv.append(dict(aktiv[0], harness="Claude", worktree=""))
    assert belegungen(b)["orbitdesk"]["harness"] == "Codex"
    aktiv[0]["worktree"] = ""
    assert belegungen(b)["orbitdesk"]["status"] == "mehrdeutig"
    aktiv.pop()
    assert belegungen(b)["orbitdesk"]["harness"] == "Codex"
    aktiv[0]["thema"] = "orbitdesk-test"
    row = belegungen(b)["orbitdesk"]
    assert row["harness"] == "" and row["status"] == "unbekannt"
    aktiv[0].update(thema="orbitdesk", worktree="wt-anders")
    assert not belegungen(b)["orbitdesk"]["harness"]
    b["issues"][0]["labels"] = ["projekt:typefree"]
    assert not belegungen(b)["orbitdesk"]["issue"]


def test_start_gesperrt_bis_aufraeumen_anderes_projekt_bleibt_frei(monkeypatch):
    monkeypatch.setattr(lo.issue_thema, "laden", lambda: {})
    b = daten()
    b["worktrees"].append(dict(name="wt-typefree", branch="", projekt=""))
    def vorschlag(*args):
        return {"wartet": True}
    for nummer in [17, 18]:
        with pytest.raises(lo.FrageFehler, match="gerade in Arbeit"):
            lo.starten(nummer, "auto", board=b, vorschlagen_fn=lambda *a: pytest.fail("Doppelstart"))
    assert lo.starten(19, "auto", board=b, vorschlagen_fn=vorschlag)["wartet"]
    b.update(aktivitaet=[], prs=[], gelandet=b["prs"])
    with pytest.raises(lo.FrageFehler, match="gerade in Arbeit"):
        lo.starten(18, "auto", board=b, vorschlagen_fn=vorschlag)
    b["worktrees"] = [dict(name="wt-orbitdesk", branch="", projekt="")]
    assert lo.starten(18, "auto", board=b, vorschlagen_fn=vorschlag)["wartet"]


def test_keine_aktivitaet_aus_unbestaetigtem_titel(monkeypatch):
    monkeypatch.setattr(la, "hermes_aktivitaet", lambda: [])
    assert la.aktivitaeten(lambda: [dict(thema="orbitdesk", harness="Codex", bestaetigt=False)],
                           lambda *a: pytest.fail("Nicht registriert")) == []


def test_reihenfolge_je_projekt_persistent_ohne_neustart(tmp_path):
    from orbitdesk import issue_reihenfolge as ir
    pfad = tmp_path / "folge.sqlite"
    b = daten()
    b["issues"].extend([{"nummer": 20, "labels": ["projekt:orbitdesk"]},
                        {"nummer": 21, "labels": ["projekt:typefree"]}])
    assert ir.lesen(b, pfad) == {"orbitdesk": [18, 20], "typefree": [19, 21]}
    assert not pfad.exists()
    ir.tauschen(b, 18, 20, pfad)
    assert ir.lesen(json.loads(json.dumps(b)), pfad) == {"orbitdesk": [20, 18], "typefree": [19, 21]}
    for x, y in ((18, 20), (17, 18), (18, 19), (20, 20), (True, 20), (17, 20)):
        with pytest.raises(ValueError):
            ir.tauschen(b, x, y, pfad)
    assert ir.lesen(b, pfad)["orbitdesk"] == [20, 18]
    assert b["worktrees"][0]["branch"].endswith("-17")
    # Erst nach Bereinigung wird C zur ersten verfügbaren Aufgabe.
    b.update(issues=b["issues"][1:], worktrees=[], prs=[], aktivitaet=[])
    assert ir.lesen(b, pfad)["orbitdesk"] == [20, 18]


def test_sortierung_gilt_nur_fuer_eindeutige_etiketten(tmp_path):
    from orbitdesk import issue_reihenfolge as ir
    b = daten()
    b["issues"][1]["labels"].append("projekt:typefree")
    assert ir.lesen(b, tmp_path / "sort.sqlite") == {"typefree": [19]}


def test_rueckfrage_zeit_bis_ins_board(tmp_path, monkeypatch):
    from orbitdesk.leitwarte_bindung import belegungen
    monkeypatch.setattr(la, "hermes_aktivitaet", lambda: [])
    monkeypatch.setattr(la.chat_inspektor, "ist_sensibles_thema", lambda thema: False)
    f = tmp_path / "test.jsonl"
    zeilen = []

    def signal(typ, kind="response_item", **payload):
        zeilen.append(json.dumps(dict(type=kind, timestamp="2026-03-26T14:00:00+01:00",
                                     payload=dict(type=typ, **payload))))
        f.write_text("\n".join(zeilen) + "\n", encoding="utf-8")
        b = daten()
        b["aktivitaet"] = la.aktivitaeten(lambda: [dict(thema="orbitdesk", harness="Codex", bestaetigt=True)],
                                         lambda *_: f)
        return belegungen(b)["orbitdesk"]

    assert signal("message", role="assistant", phase="commentary")["art"] != "wartet"
    assert signal("function_call", name="request_user_input_async")["art"] != "wartet"
    a = signal("function_call", name="functions.request_user_input", arguments="privat")
    assert a["art"] == "wartet" and a["wartet_seit"] == "2026-03-26T13:00:00+00:00"
    assert "privat" not in json.dumps(a)
    assert not signal("function_call_output").get("wartet_seit")
    signal("function_call", name="request_user_input")
    assert signal("task_started", "event_msg")["art"] != "wartet"


@pytest.mark.parametrize("zeit", ["privat", "2026-01-03T08:03:00", {}, None])
def test_warten_ohne_belegbare_zeit(tmp_path, zeit):
    f = tmp_path / "probe.jsonl"
    f.write_text(json.dumps(dict(type="assistant", timestamp=zeit, message=dict(
        content=[dict(type="tool_use", name="AskUserQuestion")]))), encoding="utf-8")
    a = la.letzte_taetigkeit(f)
    assert a["art"] == "wartet" and "wartet_seit" not in a
