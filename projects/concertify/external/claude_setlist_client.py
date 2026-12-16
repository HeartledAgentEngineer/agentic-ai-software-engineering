"""
Claude AI Setlist Finder
========================
Uses Claude + web search to find current tour setlists for artists
not covered by setlist.fm.
"""

import logging
import os
import re
import sys

import anthropic

logger = logging.getLogger(__name__)

# Haiku 4.5 unterstützt die Basisversion web_search_20250305;
# web_search_20260209 (Dynamic Filtering) ist erst ab Claude 4.6+ verfügbar.
MODEL = "claude-haiku-4-5"
WEB_SEARCH_TOOL_TYPE = "web_search_20250305"


class ClaudeSetlistClient:
    def __init__(self, api_key: str | None = None):
        self.client = anthropic.Anthropic(
            api_key=api_key or os.environ.get("ANTHROPIC_API_KEY")
        )
        self.last_error: str | None = None
        self.last_error_kind: str | None = None

    def get_setlist_tracks(
        self,
        artist_name: str,
        setlist_songs: int = 8,
        new_songs: int = 2,
    ) -> dict:
        """
        Returns {"setlist_titles": [...], "new_titles": [], "error": None | str}
        Uses web search to find the artist's current live setlist.
        """
        prompt = (
            f"Search the web for '{artist_name} setlist 2024 2025 most played songs' "
            f"and '{artist_name} live concert setlist'. "
            f"Find the {setlist_songs} songs they play most often in their live shows. "
            f"Reply ONLY with song titles, one per line, no numbering, no bullets, "
            f"no extra text, no explanations. Maximum {setlist_songs} lines."
        )

        try:
            response = self.client.messages.create(
                model=MODEL,
                max_tokens=1024,
                tools=[{"type": WEB_SEARCH_TOOL_TYPE, "name": "web_search"}],
                messages=[{"role": "user", "content": prompt}],
            )
            search_errors = _extract_web_search_errors(getattr(response, "content", []))
            if search_errors:
                msg = (
                    f"Claude web_search error for {artist_name} "
                    f"({MODEL} / {WEB_SEARCH_TOOL_TYPE}): {', '.join(search_errors)}"
                )
                self.last_error = msg
                self.last_error_kind = tool_error_kind(search_errors)
                logger.warning(msg)
                safe_msg = msg.encode("ascii", "replace").decode("ascii")
                print(f"      [WARN] {safe_msg}", file=sys.stderr)
                return {"setlist_titles": [], "new_titles": [], "error": msg}

            text = "\n".join(b.text for b in response.content if b.type == "text")
            titles = _parse_song_titles(text)
            self.last_error = None
            self.last_error_kind = None
            return {
                "setlist_titles": titles[:setlist_songs],
                "new_titles": [],
                "error": None,
            }
        except anthropic.APIError as e:
            return self._fail(artist_name, *classify_error(e))
        except Exception as e:
            # Letztes Netz: Antwort-/Parsefehler duerfen den Subprozess nicht abbrechen.
            return self._fail(artist_name, *classify_error(e))

    def _fail(self, artist_name: str, kind: str, detail: str) -> dict:
        msg = (
            f"Claude setlist error for {artist_name} "
            f"({MODEL} / {WEB_SEARCH_TOOL_TYPE}) [{kind}]: {detail}"
        )
        self.last_error = msg
        self.last_error_kind = kind
        logger.warning(msg)
        safe_msg = msg.encode("ascii", "replace").decode("ascii")
        print(f"      [WARN] {safe_msg}", file=sys.stderr)
        return {"setlist_titles": [], "new_titles": [], "error": msg}


# Fehlerarten (last_error_kind): rate_limit, verbindung, server, api,
# werkzeug, unerwartet.
def classify_error(exc: Exception) -> tuple[str, str]:
    """Ordnet eine Ausnahme einer Fehlerart zu und liefert (kind, Text)."""
    if isinstance(exc, anthropic.RateLimitError):
        retry_after = None
        response = getattr(exc, "response", None)
        if response is not None:
            retry_after = response.headers.get("retry-after")
        extra = f" (retry_after={retry_after})" if retry_after else ""
        return "rate_limit", f"HTTP 429 rate limit{extra}: {exc}"
    if isinstance(exc, anthropic.APIConnectionError):
        return "verbindung", f"{type(exc).__name__}: {exc}"
    if isinstance(exc, anthropic.APIStatusError):
        kind = "server" if exc.status_code >= 500 else "api"
        return kind, f"HTTP {exc.status_code}: {exc}"
    if isinstance(exc, anthropic.APIError):
        return "api", f"{type(exc).__name__}: {exc}"
    return "unerwartet", f"{type(exc).__name__}: {exc}"


def tool_error_kind(error_codes: list[str]) -> str:
    """HTTP-200-Werkzeugfehler: too_many_requests ist ein Rate-Limit."""
    return "rate_limit" if "too_many_requests" in error_codes else "werkzeug"


def _extract_web_search_errors(blocks) -> list[str]:
    """Extract Anthropic web_search_tool_result_error codes from HTTP-200 response blocks."""
    errors: list[str] = []
    for block in blocks or []:
        b_type = getattr(block, "type", None) or (block.get("type") if isinstance(block, dict) else None)
        if b_type == "web_search_tool_result":
            content = getattr(block, "content", None)
            if content is None and isinstance(block, dict):
                content = block.get("content")
            c_type = getattr(content, "type", None) or (
                content.get("type") if isinstance(content, dict) else None
            )
            if c_type == "web_search_tool_result_error":
                code = getattr(content, "error_code", None) or (
                    content.get("error_code") if isinstance(content, dict) else None
                )
                errors.append(str(code or "web_search_tool_result_error"))
        elif b_type == "web_search_tool_result_error":
            code = getattr(block, "error_code", None) or (
                block.get("error_code") if isinstance(block, dict) else None
            )
            errors.append(str(code or "web_search_tool_result_error"))
    return errors


def _parse_song_titles(text: str) -> list[str]:
    titles = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        line = re.sub(r"^[\d]+[.)]\s*", "", line)   # remove "1. " or "1) "
        line = re.sub(r"^[-*•·]\s*", "", line)       # remove "- " or "* "
        line = line.strip('"\'')
        if line and len(line) > 1 and not line.startswith("http"):
            titles.append(line)
    return titles
