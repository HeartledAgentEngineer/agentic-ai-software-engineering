"""Tests für die ACK-Prüfung: nur Assistentenantworten des Zielchats zählen."""
import json
from datetime import datetime, timedelta, timezone
from hashlib import sha256

import pytest

from orbitdesk import ack

THREAD = "016bccde-1234-7000-8000-000000000001"
ANDERER = "016accde-1234-7000-8000-000000000001"
ID = "engineering@4102444800"
SENDUNG = datetime(2026, 10, 15, 12, 0, tzinfo=timezone.utc)


@pytest.fixture
def ordner(tmp_path, monkeypatch):
    monkeypatch.setenv("ORBITDESK_CODEX_SESSIONS", str(tmp_path / "codex"))
    return tmp_path / "codex"


def _antwort(text, *, zeit=SENDUNG + timedelta(minutes=1), art="response_item",
             rolle="assistant", thread=THREAD, ordner=None):
    ordner = ordner or ack.signale.codex_ordner()
    unter = ordner / "2026" / "10" / "15"
    unter.mkdir(parents=True, exist_ok=True)
    datei = unter / f"rollout-2026-10-15T12-00-00-{thread}.jsonl"
    if art == "response_item":
        nutzlast = {"type": "message", "role": rolle,
                    "content": [{"type": "output_text", "text": text}]}
        zeile = {"timestamp": zeit.isoformat(), "type": "response_item", "payload": nutzlast}
    else:
        zeile = {"timestamp": zeit.isoformat(), "type": "event_msg",
                 "payload": {"type": art if rolle is None else "agent_message", "message": text}}
    with datei.open("a", encoding="utf-8") as f:
        f.write(json.dumps(zeile) + "\n")
    return datei


def test_exakte_kennung_in_assistentenantwort_bestaetigt(ordner):
    _antwort(f"ACK {ID}")
    assert ack.pruefen(ID, THREAD, SENDUNG, ordner) is True


def test_agent_message_bestaetigt_ebenso(ordner):
    _antwort(f"ACK {ID}\nAlles übernommen.", art="event_msg")
    assert ack.pruefen(ID, THREAD, SENDUNG, ordner) is True


def test_ack_muss_den_text_beginnen(ordner):
    _antwort(f"Kurz zur Info: ACK {ID}")
    assert ack.pruefen(ID, THREAD, SENDUNG, ordner) is False


def test_falsche_kennung_bestaetigt_nicht(ordner):
    _antwort("ACK engineering@9999999999")
    assert ack.pruefen(ID, THREAD, SENDUNG, ordner) is False


def test_nutzerprompt_allein_bestaetigt_nicht(ordner):
    _antwort(f"Antworte mit ACK {ID}", rolle="user")
    assert ack.pruefen(ID, THREAD, SENDUNG, ordner) is False


def test_eintrag_vor_dem_sendezeitpunkt_zaehlt_nicht(ordner):
    _antwort(f"ACK {ID}", zeit=SENDUNG - timedelta(seconds=1))
    assert ack.pruefen(ID, THREAD, SENDUNG, ordner) is False


def test_antwort_in_einem_anderen_chat_zaehlt_nicht(ordner):
    _antwort(f"ACK {ID}", thread=ANDERER)
    assert ack.pruefen(ID, THREAD, SENDUNG, ordner) is False


def test_leerer_ordner_bestaetigt_nicht(ordner):
    assert ack.pruefen(ID, THREAD, SENDUNG, ordner) is False


def test_kaputte_zeile_wird_uebersprungen(ordner):
    unter = ordner / "2026" / "10" / "15"
    unter.mkdir(parents=True, exist_ok=True)
    datei = unter / f"rollout-x-{THREAD}.jsonl"
    datei.write_text("kein json mit ACK\n" + json.dumps({
        "timestamp": (SENDUNG + timedelta(minutes=1)).isoformat(), "type": "response_item",
        "payload": {"type": "message", "role": "assistant",
                    "content": [{"text": f"ACK {ID}"}]}}) + "\n", encoding="utf-8")
    assert ack.pruefen(ID, THREAD, SENDUNG, ordner) is True


def test_rollout_dateien_nur_des_zielchats(ordner):
    _antwort(f"ACK {ID}")
    _antwort(f"ACK {ID}", thread=ANDERER)
    assert [p.name for p in ack.rollout_dateien(THREAD, ordner)] == \
        [f"rollout-2026-10-15T12-00-00-{THREAD}.jsonl"]


def test_aktivierungsnachweis_nur_fuer_exakten_prompt_im_gebundenen_thread(ordner):
    prompt = f"Übernimm den Auftrag und bestätige mit ACK {ID}"
    digest = sha256(prompt.encode("utf-8")).hexdigest()
    _antwort(prompt, rolle="assistant", zeit=SENDUNG)
    _antwort(prompt, rolle="user", zeit=SENDUNG - timedelta(seconds=1))
    _antwort(prompt, rolle="user", thread=ANDERER, zeit=SENDUNG)
    _antwort(prompt + "?", rolle="user", zeit=SENDUNG)
    assert ack.aktivierungszeiten(ID, THREAD, SENDUNG, digest, ordner=ordner) == (None, None, None)

    zeit = SENDUNG + timedelta(seconds=10)
    _antwort(f"  {prompt}\n", art="user_message", rolle=None, zeit=zeit)
    assert ack.aktivierungszeiten(ID, THREAD, SENDUNG, digest, ordner=ordner) == (zeit, None, None)


def test_arbeitsbeginn_braucht_antwort_nach_quittung(ordner):
    digest = sha256(b"Auftrag").hexdigest()
    _antwort("Auftrag", rolle="user", zeit=SENDUNG)
    _antwort(f"START {ID}", zeit=SENDUNG + timedelta(seconds=1))
    quittung = SENDUNG + timedelta(seconds=2)
    _antwort(f"ACK {ID}\nUebernommen.", zeit=quittung)
    _antwort(f"START {ID} extra")
    _antwort(f"START {ID}", rolle="user")
    _antwort(f"START {ID}", thread=ANDERER)
    assert ack.aktivierungszeiten(ID, THREAD, SENDUNG, digest, ordner=ordner) == (SENDUNG, quittung, None)

    start = SENDUNG + timedelta(minutes=2)
    _antwort(f"START {ID}\nIch bearbeite den nächsten Schritt.", zeit=start, art="event_msg")
    assert ack.aktivierungszeiten(ID, THREAD, SENDUNG, digest, ordner=ordner) == (SENDUNG, quittung, start)


def test_aktivierungszeiten_liefern_fruehesten_beleg_ueber_alle_dateien(ordner):
    digest = sha256(b"Auftrag").hexdigest()
    _antwort("Auftrag", rolle="user", zeit=SENDUNG)
    _antwort(f"ACK {ID}", zeit=SENDUNG + timedelta(seconds=4))
    frueher = SENDUNG + timedelta(seconds=2)
    fruehe_datei = _antwort(f"ACK {ID}", zeit=frueher)
    spaet = fruehe_datei.with_name(f"rollout-2026-10-15T12-01-00-{THREAD}.jsonl")
    with spaet.open("w", encoding="utf-8") as datei:
        datei.write("kaputte Zeile\n" + fruehe_datei.read_text(encoding="utf-8").splitlines()[-1] + "\n")
    inhalt = fruehe_datei.read_text(encoding="utf-8").splitlines()
    fruehe_datei.write_text("\n".join(inhalt[:-1]) + "\n", encoding="utf-8")
    assert ack.aktivierungszeiten(ID, THREAD, SENDUNG, digest, ordner=ordner) == (SENDUNG, frueher, None)
