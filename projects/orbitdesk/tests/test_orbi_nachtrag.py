"""#303: Nur der geprüfte Hauptchat eines aktiven Issues erhält den Nachtrag."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from types import SimpleNamespace

import pytest

from orbitdesk import chat_inspektor, chat_nachricht, issue_thema, zustand
from orbitdesk import orbi_nachtrag as n


@pytest.fixture
def flug(monkeypatch):
    daten = dict(stand_alter_s=1, prs=[], worktrees=[], issues=[], aktivitaet=[])
    for thema, nr, h in [("alpha", 31, "Codex"), ("beta", 42, "Claude")]:
        daten["worktrees"].append(dict(name="wt-"+thema, projekt=thema, branch=f"fix/{thema}-{nr}"))
        daten["issues"].append(dict(nummer=nr, labels=["projekt:"+thema]))
        daten["aktivitaet"].append(dict(thema=thema, worktree="wt-"+thema, harness=h, art="testen"))
    daten["aktivitaet"].append(dict(thema="alpha", worktree="wt-alpha", harness="Claude", worker=True))
    ziel = dict(thema="alpha", issue=31, worktree="wt-alpha", branch="fix/alpha-31", harness="codex")
    chat = ["codex", "12345678-1234-1234-1234-123456789abc"]
    rollen = ["codex", "codex stand1"]
    sendungen = []
    def senden(h, sid, thema, text, **kw):
        sendungen.append((h, sid, thema, text))
        return SimpleNamespace(ok=True, status="eingereiht")
    monkeypatch.setattr(chat_nachricht, "senden", senden)
    monkeypatch.setattr(zustand, "thema_sperre", lambda thema: nullcontext(True))
    monkeypatch.setattr(issue_thema, "laden", lambda: {})
    monkeypatch.setattr(chat_inspektor, "ist_sensibles_thema", lambda t: False)
    monkeypatch.setattr(chat_inspektor, "gebundene_sitzungen",
                        lambda: [("alpha", *chat), ("beta", "claude", "test-beta")])
    monkeypatch.setattr(chat_inspektor, "agent_ausfuehrungs_status", lambda *a, **k: {"aktiv": True})
    monkeypatch.setattr(n, "_rolle", lambda t: tuple(rollen))
    return SimpleNamespace(daten=daten, stand=lambda: daten, ziel=ziel, chat=chat, rollen=rollen,
                           senden=sendungen, post=n.Nachtraege(), text="Bitte auch den Fehlerfall prüfen.")


def vorschau(f):
    return f.post.vorschau(f.stand, f.ziel, f.text)


def test_ziel_und_nur_ein_versand_auch_bei_doppelklick(flug):
    f = flug
    v = vorschau(f)
    assert not f.senden and f.chat[1] not in str(v)
    assert v["ziel"] == f.ziel
    def freigeben(_):
        try:
            return f.post.freigeben(f.stand, v["freigabe"], f.text)["status"]
        except n.Gesperrt:
            return "gesperrt"
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(freigeben, range(2))) == ["gesperrt", "wartet"]
    assert len(f.senden) == 1
    assert f.senden[0][:3] == ("codex", f.chat[1], "alpha")
    assert "#31" in f.senden[0][3] and f.text in f.senden[0][3]


@pytest.mark.parametrize("wechsel", ["chat", "rolle", "marke", "branch", "mehrdeutig", "gesperrt",
                                    "inaktiv", "sensibel", "veraltet", "text", "abgelaufen", "issue"])
def test_aenderung_verwirft_freigabe(flug, wechsel, monkeypatch):
    f = flug
    v = vorschau(f)
    if wechsel == "chat":
        f.chat[1] = "23456789-1234-1234-1234-123456789abc"
    elif wechsel == "rolle":
        f.rollen[0] = "claude"
    elif wechsel == "marke":
        f.rollen[1] = "codex stand2"
    elif wechsel == "branch":
        f.daten["worktrees"][0]["branch"] = "fix/neu-31"
    elif wechsel == "mehrdeutig":
        f.daten["aktivitaet"].append(f.daten["aktivitaet"][0])
    elif wechsel == "gesperrt":
        monkeypatch.setattr(zustand, "thema_sperre", lambda t: nullcontext(False))
    elif wechsel == "inaktiv":
        monkeypatch.setattr(chat_inspektor, "agent_ausfuehrungs_status", lambda *a, **k: {"aktiv": False})
    elif wechsel == "sensibel":
        monkeypatch.setattr(chat_inspektor, "ist_sensibles_thema", lambda t: True)
    elif wechsel == "veraltet":
        f.daten["stand_alter_s"] = 61
    elif wechsel == "text":
        f.text += "!"
    elif wechsel == "abgelaufen":
        monkeypatch.setattr(n, "monotonic", lambda: 10**12)
    elif wechsel == "issue":
        f.daten["issues"].clear()
    with pytest.raises(n.Gesperrt):
        f.post.freigeben(f.stand, v["freigabe"], f.text)
    assert not f.senden


@pytest.mark.parametrize("daten", [dict(issue=42), dict(harness="claude"), dict(harness="hermes"),
                                   dict(branch="fix/alpha-42"), dict(sitzung_id="fremd")])
def test_browser_darf_kein_anderes_ziel_bestimmen(flug, daten):
    with pytest.raises(n.Gesperrt):
        flug.post.vorschau(flug.stand, dict(flug.ziel, **daten), flug.text)
    assert not flug.senden


def test_transportfehler_keine_zweite_sendung(flug, monkeypatch):
    def unklar(*args, **kwargs):
        raise TimeoutError("INTERN")
    monkeypatch.setattr(chat_nachricht, "senden", unklar)
    v = vorschau(flug)
    erg = flug.post.freigeben(flug.stand, v["freigabe"], flug.text)
    assert erg["status"] == "unklar" and "INTERN" not in str(erg)
    with pytest.raises(n.Gesperrt):
        flug.post.freigeben(flug.stand, v["freigabe"], flug.text)


@pytest.mark.parametrize(("h", "name"), [("claude", "Claude"), ("agy", "Antigravity"), ("codex", "Codex")])
def test_aktiver_hauptchat(flug, h, name):
    f = flug
    f.daten["aktivitaet"][0]["harness"] = name
    f.ziel["harness"] = f.chat[0] = f.rollen[0] = h
    f.rollen[1] = h + " stand1"
    v = vorschau(f)
    assert f.post.freigeben(f.stand, v["freigabe"], f.text)["status"] == "wartet"
    assert len(f.senden) == 1 and f.senden[0][:3] == (h, f.chat[1], "alpha")


def test_besitz_und_feste_rolle_muessen_zusammenpassen(tmp_path, monkeypatch):
    marke = tmp_path / "alpha.master"
    monkeypatch.setattr(n.modi, "_paar_pruefen", lambda *a, **k: (None, marke))
    monkeypatch.setattr(n.modi, "profil", lambda t: SimpleNamespace(master="codex"))
    for inhalt in ("", "claude stand1", "reserviert wechsel"):
        marke.write_text(inhalt, encoding="utf-8")
        with pytest.raises(n.Gesperrt):
            n._rolle("alpha")
    marke.write_text("codex stand2", encoding="utf-8")
    assert n._rolle("alpha") == ("codex", "codex stand2")


@pytest.mark.parametrize("zweites", ["alpha", "beta"])
def test_doppelte_chatbindung_sperrt(flug, monkeypatch, zweites):
    f = flug
    sid = "test-weiterer" if zweites == "alpha" else f.chat[1]
    monkeypatch.setattr(chat_inspektor, "gebundene_sitzungen",
                        lambda: [("alpha", *f.chat), (zweites, "codex", sid)])
    with pytest.raises(n.Gesperrt):
        vorschau(f)
    assert not f.senden


@pytest.fixture
def beleg(flug, tmp_path, monkeypatch):
    import json
    from orbitdesk import nachtrag_beleg as b
    f = flug
    datei = tmp_path / "ziel.jsonl"
    datei.write_bytes(b"")
    monkeypatch.setattr(b, "_datei", lambda h, sid: datei if sid == f.chat[1] else None)
    def senden():
        v = vorschau(f)
        r = f.post.freigeben(f.stand, v["freigabe"], f.text)
        assert r["status"] == "wartet"
        kennung = f.senden[-1][3].split("ORBI-ACK ")[1].split()[0]
        assert kennung not in str(r) and f.chat[1] not in str(r)
        return r["beleg"], kennung
    def melden(text, rolle="assistant"):
        obj = dict(type="response_item", payload=dict(type="message", role=rolle, content=text))
        with datei.open("ab") as out:
            out.write(json.dumps(obj).encode() + b"\n")
    return f, senden, melden, datei


def test_getrennte_rueckmeldungen_ohne_neuversand(beleg):
    f, senden, melden, _ = beleg
    a, k = senden()
    b, j = senden()
    assert a != b and k != j
    for falsch in ("ORBI-DONE "+k, "Zitat\nORBI-ACK "+k, "ORBI-ACK "+k+"x"):
        melden(falsch)
    melden("ORBI-ACK "+k, "user")
    assert f.post.status(a)["status"] == "wartet"
    melden("ORBI-REF "+k, "user")
    assert f.post.status(a)["status"] == "zugestellt"
    melden("ORBI-ACK "+k+"\nPrüfe.")
    assert f.post.status(a)["status"] == "bestaetigt"
    melden("ORBI-DONE "+j)
    assert f.post.status(b)["status"] == "wartet"
    melden("ORBI-DONE "+k)
    melden("ORBI-ACK "+k)
    r = f.post.status(a)
    assert r["status"] == "umgesetzt" and r["zeit"]
    assert f.text not in str(r) and k not in str(r) and f.chat[1] not in str(r)
    assert len(f.senden) == 2


@pytest.mark.parametrize("fall", ["marke", "chat", "sensibel", "abgelaufen", "mehrdeutig"])
def test_nachtrag_beleg_verfaellt(beleg, fall, monkeypatch):
    f, senden, melden, _ = beleg
    a, k = senden()
    melden("ORBI-ACK "+k)
    if fall == "marke":
        f.rollen[1] += " neuer Master"
    elif fall == "chat":
        f.chat[1] = "neuer-chat"
    elif fall == "sensibel":
        monkeypatch.setattr(chat_inspektor, "ist_sensibles_thema", lambda t: True)
    elif fall == "mehrdeutig":
        monkeypatch.setattr(chat_inspektor, "gebundene_sitzungen", lambda: [("alpha", *f.chat), ("beta", *f.chat)])
    else:
        monkeypatch.setattr(n, "monotonic", lambda: 10**12)
    with pytest.raises(n.Gesperrt):
        f.post.status(a)
    assert len(f.senden) == 1


def test_nachtrag_nur_echte_antworten():
    from orbitdesk.nachtrag_beleg import stufe
    text = "ORBI-ACK probe"
    msg = dict(role="assistant", content=[dict(type="text", text=text)])
    c = dict(type="assistant", message=msg)
    assert stufe("claude", c, "probe") == "bestaetigt"
    assert not stufe("claude", dict(c, isSidechain=True), "probe")
    assert not stufe("claude", dict(c, type="user"), "probe")
    msg["content"] = [dict(type="thinking", text=text)]
    assert not stufe("claude", c, "probe")
    assert stufe("agy", dict(type="PLANNER_RESPONSE", content="ORBI-DONE probe"), "probe") == "umgesetzt"
    assert not stufe("agy", dict(type="PLANNER_RESPONSE", thinking=text), "probe")
    assert not stufe("agy", dict(type="USER_INPUT", content=text), "probe")
    assert not stufe("codex", dict(type="event_msg", payload=dict(type="user_message", message=text)), "probe")
    assert not stufe("hermes", c, "probe")


def test_nachtrag_ack_nach_gespiegelter_herkunftszeile():
    """Browserprobe #341: Der Versandkopf bittet, die Herkunft in der Kopfzeile zu spiegeln. Steht die Spiegelzeile
    vor ORBI-ACK, muss die Bestätigung trotzdem zählen; jede andere vorangestellte Zeile nicht."""
    from orbitdesk.nachtrag_beleg import stufe
    def codex(text):
        return dict(type="response_item", payload=dict(type="message", role="assistant", content=text))
    assert stufe("codex", codex(":Codex | Von: Orbi | An: Codex (alpha)\nORBI-ACK probe\nPrüfe."), "probe") == "bestaetigt"
    assert stufe("codex", codex(":Orbi | Von: Orbi\r\nORBI-DONE probe"), "probe") == "umgesetzt"
    assert not stufe("codex", codex("Zitat\nORBI-ACK probe"), "probe")
    assert not stufe("codex", codex(":Codex | Von: Orbi\n:Codex | nochmal\nORBI-ACK probe"), "probe")
    assert not stufe("codex", codex(":Codex ohne Trenner\nORBI-ACK probe"), "probe")
