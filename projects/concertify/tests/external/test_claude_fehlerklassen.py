"""
tests/external/test_claude_fehlerklassen.py
===========================================
Gezielte Fehlerklassen und sichtbarer Fehlerzustand der beiden Claude-Clients
(Issue #241). Schein-Server im Prozess (httpx.MockTransport), kein Netz,
kein API-Schluessel noetig. Das echte SDK bildet die Antwort auf die
Fehlerklasse ab (max_retries=0 haelt die Tests schnell).
"""

import json
import logging

import anthropic
import anthropic._base_client as _sdk_basis

# Der Schein-Server muss dieselbe HTTP-Bibliothek nutzen wie das SDK, sonst
# lehnt es den http_client ab. Je nach SDK-Version ist das httpx (0.x) oder
# httpx2 (ab 1.0, gleiche Schnittstelle). Statt einer Versionsgrenze nehmen
# wir genau das Modul, das das SDK selbst importiert hat.
httpx = getattr(_sdk_basis, "httpx2", None) or _sdk_basis.httpx

import external.claude_concert_client as claude_concert_mod
import external.claude_setlist_client as claude_setlist_mod


# --------------------------------------------------------------------------- #
# Hilfen                                                                      #
# --------------------------------------------------------------------------- #

def _json_response(status: int, body: dict, headers: dict | None = None):
    return httpx.Response(status, json=body, headers=headers or {})


def _error_response(status: int, err_type: str, message: str = "boom", headers=None):
    return _json_response(
        status,
        {"type": "error", "error": {"type": err_type, "message": message}},
        headers,
    )


def _message_response(blocks: list[dict]):
    return _json_response(
        200,
        {
            "id": "msg_test",
            "type": "message",
            "role": "assistant",
            "model": "test-model",
            "content": blocks,
            "stop_reason": "end_turn",
            "stop_sequence": None,
            "usage": {"input_tokens": 1, "output_tokens": 1},
        },
    )


def _text_message(text: str):
    return _message_response([{"type": "text", "text": text}])


def _tool_error_message(code: str):
    return _message_response(
        [
            {
                "type": "web_search_tool_result",
                "tool_use_id": "srvtoolu_test",
                "content": {
                    "type": "web_search_tool_result_error",
                    "error_code": code,
                },
            },
            {"type": "text", "text": "kein Ergebnis"},
        ]
    )


class _Server:
    """Schein-Server: liefert nacheinander die vorbereiteten Antworten.

    Eintraege sind httpx.Response, eine Ausnahme (wird geworfen) oder ein
    Callable ohne Argumente, das eines von beiden liefert. Ist die Liste
    erschoepft, wird die letzte Antwort wiederholt.
    """

    def __init__(self, *steps):
        self.steps = list(steps)
        self.calls = 0

    def __call__(self, request: httpx.Request):
        idx = min(self.calls, len(self.steps) - 1)
        self.calls += 1
        step = self.steps[idx]
        if callable(step):
            step = step()
        if isinstance(step, Exception):
            raise step
        return step


def _sdk_client(server: _Server) -> anthropic.Anthropic:
    return anthropic.Anthropic(
        api_key="test",
        http_client=httpx.Client(transport=httpx.MockTransport(server)),
        max_retries=0,
    )


def _concert_client(server: _Server, monkeypatch):
    monkeypatch.setattr(claude_concert_mod.time, "sleep", lambda *_a, **_k: None)
    client = claude_concert_mod.ClaudeConcertClient(api_key="test")
    client.client = _sdk_client(server)
    return client


def _setlist_client(server: _Server):
    client = claude_setlist_mod.ClaudeSetlistClient(api_key="test")
    client.client = _sdk_client(server)
    return client


_ARTISTS = [{"name": "Ankor"}]


# --------------------------------------------------------------------------- #
# Konzert-Client: Fehlerarten                                                 #
# --------------------------------------------------------------------------- #

def test_concert_429_sets_rate_limit_attributes_and_returns_empty(monkeypatch):
    server = _Server(
        _error_response(429, "rate_limit_error", "slow down", {"retry-after": "30"})
    )
    client = _concert_client(server, monkeypatch)

    result = client.get_hamburg_artists(_ARTISTS)

    assert result == {}
    assert client.last_error_kind == "rate_limit"
    assert client.last_error is not None
    assert "429" in client.last_error
    assert "30" in client.last_error  # retry_after aus dem Header
    assert client.fehlgeschlagene_suchen >= 1


def test_concert_500_is_kind_server(monkeypatch):
    server = _Server(_error_response(500, "api_error"))
    client = _concert_client(server, monkeypatch)

    result = client.get_hamburg_artists(_ARTISTS)

    assert result == {}
    assert client.last_error_kind == "server"
    assert "500" in client.last_error
    assert client.fehlgeschlagene_suchen >= 1


def test_concert_529_overloaded_is_kind_server(monkeypatch):
    server = _Server(_error_response(529, "overloaded_error"))
    client = _concert_client(server, monkeypatch)

    client.get_hamburg_artists(_ARTISTS)

    assert client.last_error_kind == "server"
    assert "529" in client.last_error


def test_concert_400_is_kind_api_not_server(monkeypatch):
    server = _Server(_error_response(400, "invalid_request_error", "bad tool"))
    client = _concert_client(server, monkeypatch)

    client.get_hamburg_artists(_ARTISTS)

    assert client.last_error_kind == "api"
    assert "400" in client.last_error


def test_concert_connection_error_is_kind_verbindung(monkeypatch):
    server = _Server(httpx.ConnectError("kein Netz"))
    client = _concert_client(server, monkeypatch)

    result = client.get_hamburg_artists(_ARTISTS)

    assert result == {}
    assert client.last_error_kind == "verbindung"
    assert client.last_error is not None
    assert client.fehlgeschlagene_suchen >= 1


def test_concert_timeout_is_kind_verbindung(monkeypatch):
    server = _Server(httpx.ReadTimeout("zu langsam"))
    client = _concert_client(server, monkeypatch)

    client.get_hamburg_artists(_ARTISTS)

    assert client.last_error_kind == "verbindung"


def test_concert_parse_error_is_kind_unerwartet_with_exception_type(monkeypatch):
    server = _Server(_text_message("Ankor|2026-11-28|Gruenspan"))
    client = _concert_client(server, monkeypatch)

    def _boom(*_a, **_k):
        raise ValueError("kaputte Zeile")

    monkeypatch.setattr(client, "_parse_lines", _boom)

    result = client.get_hamburg_artists(_ARTISTS)

    assert result == {}
    assert client.last_error_kind == "unerwartet"
    assert "ValueError" in client.last_error
    assert client.fehlgeschlagene_suchen >= 1


def test_concert_http_200_tool_error_too_many_requests_is_rate_limit(monkeypatch):
    server = _Server(_tool_error_message("too_many_requests"))
    client = _concert_client(server, monkeypatch)

    result = client.get_hamburg_artists(_ARTISTS)

    assert result == {}
    assert client.last_error_kind == "rate_limit"
    assert "too_many_requests" in client.last_error
    assert client.fehlgeschlagene_suchen >= 1


def test_concert_http_200_other_tool_error_is_kind_werkzeug(monkeypatch):
    server = _Server(_tool_error_message("unavailable"))
    client = _concert_client(server, monkeypatch)

    client.get_hamburg_artists(_ARTISTS)

    assert client.last_error_kind == "werkzeug"
    assert "unavailable" in client.last_error


def test_concert_error_messages_are_cp1252_safe(monkeypatch, capsys):
    server = _Server(_error_response(500, "api_error", "Fehler ☃ …"))
    client = _concert_client(server, monkeypatch)

    client.get_hamburg_artists(_ARTISTS)

    client.last_error.encode("cp1252")
    out = capsys.readouterr().out
    assert "General search failed [server]" in out
    out.encode("cp1252")


def test_concert_failure_is_logged(monkeypatch, caplog):
    server = _Server(_error_response(500, "api_error"))
    client = _concert_client(server, monkeypatch)

    with caplog.at_level(logging.WARNING, logger=claude_concert_mod.__name__):
        client.get_hamburg_artists(_ARTISTS)

    assert any("500" in rec.message for rec in caplog.records)


# --------------------------------------------------------------------------- #
# Konzert-Client: Erfolg, Ruecksetzung, Sperre                                #
# --------------------------------------------------------------------------- #

def test_concert_success_leaves_error_state_empty(monkeypatch):
    server = _Server(_text_message("Ankor|2026-11-28|Gruenspan"))
    client = _concert_client(server, monkeypatch)

    result = client.get_hamburg_artists(_ARTISTS)

    assert list(result) == ["Ankor"]
    assert client.last_error is None
    assert client.last_error_kind is None
    assert client.fehlgeschlagene_suchen == 0


def test_concert_next_run_resets_error_state(monkeypatch):
    server = _Server(
        _error_response(500, "api_error"),
        _text_message("Ankor|2026-11-28|Gruenspan"),
    )
    client = _concert_client(server, monkeypatch)

    client.get_hamburg_artists(_ARTISTS)
    assert client.last_error_kind == "server"

    result = client.get_hamburg_artists(_ARTISTS)

    assert list(result) == ["Ankor"]
    assert client.last_error is None
    assert client.last_error_kind is None
    assert client.fehlgeschlagene_suchen == 0


def test_concert_lock_after_429_in_general_search_makes_exactly_one_call(monkeypatch):
    server = _Server(_error_response(429, "rate_limit_error"))
    client = _concert_client(server, monkeypatch)
    artists = [{"name": f"Band {i}"} for i in range(60)]

    result = client.get_hamburg_artists(artists)

    assert result == {}
    assert server.calls == 1
    assert client.last_error_kind == "rate_limit"


def _many_artists(n: int = 27) -> list[dict]:
    return [{"name": f"Band{i}"} for i in range(n)]


def test_concert_lock_after_429_in_first_batch_keeps_general_hit(monkeypatch):
    server = _Server(
        _text_message("Band0|2026-11-28|Gruenspan"),
        _error_response(429, "rate_limit_error"),
    )
    client = _concert_client(server, monkeypatch)

    result = client.get_hamburg_artists(_many_artists(27))

    # 26 verbleibende Kuenstler = zwei Chargen; nach 429 keine dritte Anfrage
    assert server.calls == 2
    assert list(result) == ["Band0"]
    assert client.last_error_kind == "rate_limit"
    assert client.fehlgeschlagene_suchen == 1


def test_concert_lock_after_tool_error_in_first_batch_keeps_general_hit(monkeypatch):
    server = _Server(
        _text_message("Band0|2026-11-28|Gruenspan"),
        _tool_error_message("too_many_requests"),
    )
    client = _concert_client(server, monkeypatch)

    result = client.get_hamburg_artists(_many_artists(27))

    assert server.calls == 2
    assert list(result) == ["Band0"]
    assert client.last_error_kind == "rate_limit"
    assert client.fehlgeschlagene_suchen == 1


def test_concert_error_state_survives_later_successful_batch(monkeypatch):
    server = _Server(
        _text_message("Band0|2026-11-28|Gruenspan"),
        _error_response(500, "api_error"),
        _text_message("Band1|2026-12-01|Knust"),
    )
    client = _concert_client(server, monkeypatch)

    result = client.get_hamburg_artists(_many_artists(27))

    assert server.calls == 3  # 500 sperrt nicht
    assert set(result) == {"Band0", "Band1"}
    assert client.last_error_kind == "server"
    assert client.fehlgeschlagene_suchen == 1


# --------------------------------------------------------------------------- #
# Setlist-Client                                                              #
# --------------------------------------------------------------------------- #

def _assert_setlist_error(client, result, kind: str, needle: str):
    assert result["setlist_titles"] == []
    assert result["new_titles"] == []
    assert result["error"] is not None
    assert needle in result["error"]
    assert client.last_error == result["error"]
    assert client.last_error_kind == kind


def test_setlist_429_is_rate_limit(monkeypatch):
    server = _Server(_error_response(429, "rate_limit_error", headers={"retry-after": "12"}))
    client = _setlist_client(server)

    result = client.get_setlist_tracks("Band A")

    _assert_setlist_error(client, result, "rate_limit", "429")
    assert "12" in result["error"]


def test_setlist_500_is_server(monkeypatch):
    client = _setlist_client(_Server(_error_response(500, "api_error")))

    result = client.get_setlist_tracks("Band A")

    _assert_setlist_error(client, result, "server", "500")


def test_setlist_529_is_server():
    client = _setlist_client(_Server(_error_response(529, "overloaded_error")))

    result = client.get_setlist_tracks("Band A")

    _assert_setlist_error(client, result, "server", "529")


def test_setlist_400_is_api_not_server():
    client = _setlist_client(_Server(_error_response(400, "invalid_request_error")))

    result = client.get_setlist_tracks("Band A")

    _assert_setlist_error(client, result, "api", "400")


def test_setlist_connection_error_is_verbindung():
    client = _setlist_client(_Server(httpx.ConnectError("kein Netz")))

    result = client.get_setlist_tracks("Band A")

    assert client.last_error_kind == "verbindung"
    assert result["error"] == client.last_error


def test_setlist_http_200_tool_error_kinds():
    client = _setlist_client(_Server(_tool_error_message("too_many_requests")))
    result = client.get_setlist_tracks("Band A")
    _assert_setlist_error(client, result, "rate_limit", "too_many_requests")

    client = _setlist_client(_Server(_tool_error_message("unavailable")))
    result = client.get_setlist_tracks("Band A")
    _assert_setlist_error(client, result, "werkzeug", "unavailable")


def test_setlist_unexpected_error_is_unerwartet(monkeypatch):
    client = _setlist_client(_Server(_text_message("Song One")))

    def _boom(_text):
        raise ValueError("kaputt")

    monkeypatch.setattr(claude_setlist_mod, "_parse_song_titles", _boom)

    result = client.get_setlist_tracks("Band A")

    _assert_setlist_error(client, result, "unerwartet", "ValueError")


def test_setlist_success_after_error_resets_last_error_and_kind():
    server = _Server(
        _error_response(500, "api_error"),
        _text_message("Song One\nSong Two\n"),
    )
    client = _setlist_client(server)

    first = client.get_setlist_tracks("Band A")
    assert first["error"] is not None
    assert client.last_error_kind == "server"

    second = client.get_setlist_tracks("Band A")

    assert second["error"] is None
    assert second["setlist_titles"] == ["Song One", "Song Two"]
    assert client.last_error is None
    assert client.last_error_kind is None


def test_setlist_error_is_logged_and_cp1252_safe(caplog, capsys):
    client = _setlist_client(
        _Server(_error_response(500, "api_error", "Fehler ☃ …"))
    )

    with caplog.at_level(logging.WARNING, logger=claude_setlist_mod.__name__):
        client.get_setlist_tracks("Band A")

    assert any("500" in rec.message for rec in caplog.records)
    err = capsys.readouterr().err
    assert "[WARN]" in err and "[server]" in err
    err.encode("cp1252")
