"""Tests für den OrbitDesk MCP-Server (`mcp_server.py`)."""
from __future__ import annotations

import io
import json
from pathlib import Path
import sys
import pytest

from orbitdesk import entscheidungen, mcp_server, paare, ziele

THEMA = "orbitdesk"


@pytest.fixture
def umgebung(tmp_path, monkeypatch):
    daten = tmp_path / "daten"
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    monkeypatch.setenv("ORBITDESK_DATEN", str(daten))
    monkeypatch.setenv("ORBITDESK_REPO", str(repo))
    paare.setzen(THEMA, "015accde-1234-7000-8000-000000000000", paare.laufend_bilden(THEMA), aktiv=True)
    return repo


def test_mcp_initialize():
    anfrage = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}
    antwort = mcp_server.handle_rpc_anfrage(anfrage)
    assert antwort["jsonrpc"] == "2.0"
    assert antwort["id"] == 1
    assert antwort["result"]["serverInfo"]["name"] == "orbitdesk-mcp"


def test_mcp_tools_list():
    anfrage = {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}
    antwort = mcp_server.handle_rpc_anfrage(anfrage)
    tools = antwort["result"]["tools"]
    namen = [t["name"] for t in tools]
    assert "orbitdesk_status" in namen
    assert "orbitdesk_goal_lesen" in namen
    assert "orbitdesk_goal_aktualisieren" in namen
    assert "orbitdesk_chat_wecken" in namen
    assert "orbitdesk_kosten_status" in namen
    assert "orbitdesk_entscheidung_einreichen" in namen
    assert "orbitdesk_entscheidung_status" in namen
    assert "orbitdesk_ansage_sortieren" in namen
    # Sicherheitsgrenze M3b/M5b: Agenten dürfen über MCP niemals Karten beantworten, verschieben oder bestätigen
    assert not any(
        wort in n for n in namen for wort in ("antworten", "spaeter", "bestaetigen", "ausfuehren")
    )
    assert not any(
        wort in n for n in mcp_server.TOOL_ROUTER for wort in ("antworten", "spaeter", "bestaetigen", "ausfuehren")
    )


def test_mcp_goal_lifecycle(umgebung):
    # 1. Goal aktualisieren / neu anlegen
    call_mutation = {
        "jsonrpc": "2.0",
        "id": 3,
        "method": "tools/call",
        "params": {
            "name": "orbitdesk_goal_aktualisieren",
            "arguments": {
                "thema": THEMA,
                "titel": "MCP Leitwarte Test",
                "zieltext": "Automatisierter MCP-Aufruf",
                "neue_entscheidung": "Entscheidung via MCP getroffen",
                "neuer_fortschritt": "MCP-Handler aktiv",
                "naechster_schritt": "Sprachadapter prüfen",
            },
        },
    }
    ant_mut = mcp_server.handle_rpc_anfrage(call_mutation)
    assert "error" not in ant_mut
    inhalt_mut = json.loads(ant_mut["result"]["content"][0]["text"])
    assert inhalt_mut["erfolg"] is True
    assert inhalt_mut["goal"]["titel"] == "MCP Leitwarte Test"

    # 2. Goal lesen
    call_lesen = {
        "jsonrpc": "2.0",
        "id": 4,
        "method": "tools/call",
        "params": {
            "name": "orbitdesk_goal_lesen",
            "arguments": {"thema": THEMA},
        },
    }
    ant_les = mcp_server.handle_rpc_anfrage(call_lesen)
    inhalt_les = json.loads(ant_les["result"]["content"][0]["text"])
    assert inhalt_les["gefunden"] is True
    assert inhalt_les["goal"]["naechster_schritt"] == "Sprachadapter prüfen"
    assert "MCP Leitwarte Test" in inhalt_les["markdown"]

    # 3. Status abfragen
    call_status = {
        "jsonrpc": "2.0",
        "id": 5,
        "method": "tools/call",
        "params": {"name": "orbitdesk_status", "arguments": {}},
    }
    ant_stat = mcp_server.handle_rpc_anfrage(call_status)
    inhalt_stat = json.loads(ant_stat["result"]["content"][0]["text"])
    themen = inhalt_stat["themen"]
    assert any(t["thema"] == THEMA and t["goal_titel"] == "MCP Leitwarte Test" for t in themen)


def test_mcp_cli_vertrag_main_existiert():
    """Der stdio-Einstieg `masterwechsel mcp` braucht ein aufrufbares `main`."""
    assert callable(getattr(mcp_server, "main", None))


def test_mcp_main_stdio_roundtrip(monkeypatch, capsys):
    """main() verarbeitet Zeilen, antwortet auf Requests und schweigt bei Notifications."""
    eingabe = "\n".join([
        json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}),
        json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
        json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}),
        "",
        "kein json",
    ]) + "\n"
    monkeypatch.setattr(sys, "stdin", io.StringIO(eingabe))
    mcp_server.main()
    ausgabe = capsys.readouterr().out
    antworten = [json.loads(z) for z in ausgabe.splitlines() if z.strip()]
    assert [a.get("id") for a in antworten] == [1, 2, None]
    assert antworten[0]["result"]["serverInfo"]["name"] == "orbitdesk-mcp"
    assert any(t["name"] == "orbitdesk_status" for t in antworten[1]["result"]["tools"])
    assert antworten[2]["error"]["code"] == -32700


def test_mcp_entscheidung_lifecycle_und_sicherheit(umgebung):
    # 1. Karte einreichen über MCP
    einr = mcp_server.handle_rpc_anfrage({
        "jsonrpc": "2.0",
        "id": 10,
        "method": "tools/call",
        "params": {
            "name": "orbitdesk_entscheidung_einreichen",
            "arguments": {
                "thema": THEMA,
                "was": "M3b MCP-Tools freigeben?",
                "warum": "Agenten können dann strukturiert Fragen ins Decision Deck stellen.",
                "unveraendert": "Bestehende MCP-Tools bleiben unverändert.",
                "risiko": "Gering",
                "vorschlag": "Ja, mergen.",
                "kategorie": "pr_bereit",
                "kontext_ref": "https://github.com/HeartledAgentEngineer/agentic-engineering-playground/issues/308",
                "absender_werkzeug": "agy",
            },
        },
    })
    assert "error" not in einr
    daten = json.loads(einr["result"]["content"][0]["text"])
    assert daten["erfolg"] is True
    karte_id = daten["karte_id"]
    token = daten["abruf_token"]
    assert len(token) >= 32
    assert "abruf_token_hash" not in daten

    # 2. Status mit falschem Token -> fail-closed {"gefunden": False}
    falsch = mcp_server.handle_rpc_anfrage({
        "jsonrpc": "2.0",
        "id": 11,
        "method": "tools/call",
        "params": {
            "name": "orbitdesk_entscheidung_status",
            "arguments": {"karte_id": karte_id, "abruf_token": "falsches-token"},
        },
    })
    assert json.loads(falsch["result"]["content"][0]["text"]) == {"gefunden": False}

    # 3. Status mit gültigem Token -> offen
    offen = mcp_server.handle_rpc_anfrage({
        "jsonrpc": "2.0",
        "id": 12,
        "method": "tools/call",
        "params": {
            "name": "orbitdesk_entscheidung_status",
            "arguments": {"karte_id": karte_id, "abruf_token": token},
        },
    })
    stand_offen = json.loads(offen["result"]["content"][0]["text"])
    assert stand_offen["gefunden"] is True
    assert stand_offen["status"] == "offen"
    assert stand_offen["entscheidung"] is None
    assert "abruf_token_hash" not in stand_offen

    # 4. Robin entscheidet lokal -> Status per MCP spiegelt Entscheidung & Feedback
    entscheidungen.antworten(karte_id, "anders", feedback="Bitte noch README ergänzen.")
    fertig = mcp_server.handle_rpc_anfrage({
        "jsonrpc": "2.0",
        "id": 13,
        "method": "tools/call",
        "params": {
            "name": "orbitdesk_entscheidung_status",
            "arguments": {"karte_id": karte_id, "abruf_token": token},
        },
    })
    stand_fertig = json.loads(fertig["result"]["content"][0]["text"])
    assert stand_fertig["gefunden"] is True
    assert stand_fertig["status"] == "entschieden"
    assert stand_fertig["entscheidung"] == "anders"
    assert stand_fertig["feedback"] == "Bitte noch README ergänzen."

    # 5. Sensibles Thema wird über MCP immer abgelehnt (selbst mit absender_werkzeug='hermes')
    sens_einr = mcp_server.handle_rpc_anfrage({
        "jsonrpc": "2.0",
        "id": 14,
        "method": "tools/call",
        "params": {
            "name": "orbitdesk_entscheidung_einreichen",
            "arguments": {
                "thema": "personal-ai-agent",
                "was": "Verbotener Test",
                "warum": "Darf nie durchkommen",
                "unveraendert": "Alles",
                "risiko": "Keins",
                "vorschlag": "Ablehnen",
                "absender_werkzeug": "hermes",
            },
        },
    })
    assert "error" in sens_einr
    assert sens_einr["error"]["code"] == -32000

    # 6. Interne sensible Karte bleibt für orbitdesk_entscheidung_status unsichtbar
    k_sens, tok_sens = entscheidungen.einreichen(
        thema="personal-ai-agent",
        was="Intern",
        warum="Nur Hermes",
        unveraendert="Alles",
        risiko="Keins",
        vorschlag="Ja",
        absender_werkzeug="hermes",
        erlaube_sensibel=True,
    )
    sens_status = mcp_server.handle_rpc_anfrage({
        "jsonrpc": "2.0",
        "id": 15,
        "method": "tools/call",
        "params": {
            "name": "orbitdesk_entscheidung_status",
            "arguments": {"karte_id": k_sens.karte_id, "abruf_token": tok_sens},
        },
    })
    assert json.loads(sens_status["result"]["content"][0]["text"]) == {"gefunden": False}


def test_mcp_ansage_sortieren_und_sensibel_sperre(umgebung):
    # Gemischte Sprachansage über MCP sortieren & ins Decision Deck legen
    ant = mcp_server.handle_rpc_anfrage({
        "jsonrpc": "2.0",
        "id": 20,
        "method": "tools/call",
        "params": {
            "name": "orbitdesk_ansage_sortieren",
            "arguments": {
                "text": "Für OrbitDesk neues Goal: M5b abschließen. Und irgendwas ohne Projekt.",
                "als_karten": True,
            },
        },
    })
    assert "error" not in ant
    daten = json.loads(ant["result"]["content"][0]["text"])
    assert daten["erfolg"] is True
    assert len(daten["karten"]) == 1
    assert daten["karten"][0]["thema"] == "orbitdesk"
    assert len(daten["unklar"]) == 1

    # Sensible Ansage über MCP -> immer JSON-RPC-Fehler -32000
    sens = mcp_server.handle_rpc_anfrage({
        "jsonrpc": "2.0",
        "id": 21,
        "method": "tools/call",
        "params": {
            "name": "orbitdesk_ansage_sortieren",
            "arguments": {"text": "Bei personal-ai-agent bitte die privaten Daten prüfen."},
        },
    })
    assert "error" in sens
    assert sens["error"]["code"] == -32000


