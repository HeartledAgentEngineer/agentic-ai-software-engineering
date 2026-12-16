"""
tests/external/test_claude_clients.py
=====================================
Mocked unit tests for ClaudeSetlistClient and ClaudeConcertClient (Issue #151).
Verifies model/web_search tool version compatibility and visible error reporting
without making paid API calls.
"""

from types import SimpleNamespace
import logging

import external.claude_concert_client as claude_concert_mod
import external.claude_setlist_client as claude_setlist_mod


class _FakeMessages:
    def __init__(self, response=None, exc: Exception | None = None):
        self.calls: list[dict] = []
        self.response = response
        self.exc = exc

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if self.exc is not None:
            raise self.exc
        return self.response


class _FakeAnthropic:
    def __init__(self, messages: _FakeMessages):
        self.messages = messages


def _text_response(text: str):
    return SimpleNamespace(content=[SimpleNamespace(type="text", text=text)])


def test_claude_setlist_client_uses_haiku_4_5_with_web_search_20250305(monkeypatch):
    fake_messages = _FakeMessages(
        response=_text_response(
            '1. Holy Water\n- "TIME\'S UP"\n• The Scandinavian Dream\nhttps://example.com\n4. ONE OF US\n'
        )
    )
    monkeypatch.setattr(
        claude_setlist_mod.anthropic,
        "Anthropic",
        lambda api_key=None: _FakeAnthropic(fake_messages),
    )

    client = claude_setlist_mod.ClaudeSetlistClient(api_key="test-key")
    result = client.get_setlist_tracks("Self Deception", setlist_songs=3)

    assert len(fake_messages.calls) == 1
    call = fake_messages.calls[0]
    assert call["model"] == "claude-haiku-4-5"
    assert call["tools"] == [{"type": "web_search_20250305", "name": "web_search"}]
    assert call["tools"][0]["type"] != "web_search_20260209"

    assert result["setlist_titles"] == [
        "Holy Water",
        "TIME'S UP",
        "The Scandinavian Dream",
    ]
    assert result["new_titles"] == []
    assert result["error"] is None
    assert client.last_error is None


def test_claude_setlist_client_reports_visible_error_on_api_failure(
    monkeypatch, caplog, capsys
):
    fake_messages = _FakeMessages(exc=RuntimeError("invalid tool version"))
    monkeypatch.setattr(
        claude_setlist_mod.anthropic,
        "Anthropic",
        lambda api_key=None: _FakeAnthropic(fake_messages),
    )

    client = claude_setlist_mod.ClaudeSetlistClient(api_key="test-key")
    with caplog.at_level(logging.WARNING, logger=claude_setlist_mod.__name__):
        result = client.get_setlist_tracks("Self Deception", setlist_songs=5)

    assert result["setlist_titles"] == []
    assert result["new_titles"] == []
    assert result["error"] is not None
    assert "Self Deception" in result["error"]
    assert "claude-haiku-4-5" in result["error"]
    assert "web_search_20250305" in result["error"]
    assert "invalid tool version" in result["error"]
    assert client.last_error == result["error"]

    assert any("invalid tool version" in rec.message for rec in caplog.records)
    captured = capsys.readouterr()
    assert "invalid tool version" in captured.err
    # Must remain cp1252-encodable for redirected Windows console runs
    captured.err.encode("cp1252")


def test_claude_setlist_client_detects_http_200_web_search_tool_result_error(
    monkeypatch, caplog, capsys
):
    error_block = SimpleNamespace(
        type="web_search_tool_result",
        content=SimpleNamespace(
            type="web_search_tool_result_error",
            error_code="too_many_requests",
        ),
    )
    fallback_text = SimpleNamespace(type="text", text="Could not search right now.")
    fake_messages = _FakeMessages(
        response=SimpleNamespace(content=[error_block, fallback_text])
    )
    monkeypatch.setattr(
        claude_setlist_mod.anthropic,
        "Anthropic",
        lambda api_key=None: _FakeAnthropic(fake_messages),
    )

    client = claude_setlist_mod.ClaudeSetlistClient(api_key="test-key")
    with caplog.at_level(logging.WARNING, logger=claude_setlist_mod.__name__):
        result = client.get_setlist_tracks("Self Deception", setlist_songs=5)

    assert result["setlist_titles"] == []
    assert result["new_titles"] == []
    assert result["error"] is not None
    assert "too_many_requests" in result["error"]
    assert client.last_error == result["error"]
    assert any("too_many_requests" in rec.message for rec in caplog.records)
    captured = capsys.readouterr()
    assert "too_many_requests" in captured.err
    captured.err.encode("cp1252")


def test_claude_setlist_client_clears_last_error_after_recovery(monkeypatch):
    fake_messages = _FakeMessages(exc=RuntimeError("temporary error"))
    monkeypatch.setattr(
        claude_setlist_mod.anthropic,
        "Anthropic",
        lambda api_key=None: _FakeAnthropic(fake_messages),
    )

    client = claude_setlist_mod.ClaudeSetlistClient(api_key="test-key")
    first = client.get_setlist_tracks("Band A")
    assert first["error"] is not None
    assert client.last_error is not None

    fake_messages.exc = None
    fake_messages.response = _text_response("Song One\nSong Two\n")
    second = client.get_setlist_tracks("Band A")
    assert second["error"] is None
    assert second["setlist_titles"] == ["Song One", "Song Two"]
    assert client.last_error is None


def test_claude_concert_client_uses_opus_4_6_with_web_search_20260209_and_parses_shows(
    monkeypatch,
):
    fake_messages = _FakeMessages(
        response=_text_response(
            "# Ergebnis\n"
            "Ankor | 2026-11-28 | Gruenspan\n"
            "Unknown Band | 2026-12-01 | Knust\n"
            "- ignorierte Zeile\n"
            "Self Deception | 2026-11 | Markthalle\n"
        )
    )
    monkeypatch.setattr(
        claude_concert_mod.anthropic,
        "Anthropic",
        lambda api_key=None: _FakeAnthropic(fake_messages),
    )

    client = claude_concert_mod.ClaudeConcertClient(api_key="test-key")
    text = client._run_search("Hamburg Konzerte")

    assert len(fake_messages.calls) == 1
    call = fake_messages.calls[0]
    assert call["model"] == "claude-opus-4-6"
    assert call["tools"] == [{"type": "web_search_20260209", "name": "web_search"}]

    parsed = client._parse_lines(
        text,
        {"ankor": "Ankor", "self deception": "Self Deception"},
    )
    assert list(parsed.keys()) == ["Ankor", "Self Deception"]
    assert parsed["Ankor"][0]["date"] == "2026-11-28"
    assert parsed["Ankor"][0]["venue"] == "Gruenspan"
    assert parsed["Self Deception"][0]["date"] == "2026-11"
