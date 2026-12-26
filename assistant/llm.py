"""The one call to the language model: an OpenAI-compatible chat API, DeepSeek by default (issue #353).

The key is read from settings and goes only into the request's header. A failure comes back as what
the user can do about it -- tell the owner, or try again -- never as the provider's own answer.
"""

from __future__ import annotations

import http.client
import json
import logging
import socket
import time
import urllib.error
import urllib.request
from http import HTTPStatus

from django.conf import settings

from agent.config import DEFAULT_LLM_MODEL

logger = logging.getLogger(__name__)

# A full set of titles, descriptions and link previews measured 764 tokens. Room for a long text in
# two more languages besides, which takes about a minute to write; an answer over it is cut off.
MAX_TOKENS = 16_000
# Under the 100 s the site's proxy waits for a page: past it the reader would get the proxy's error
# page instead of the assistant's own "send it again".
TIMEOUT_SECONDS = 90


class UnavailableError(Exception):
    """The model gave no usable answer; ``reason`` is one of the constants below. ``spent``: it may have written one all
    the same, and that is paid for -- not when the provider turned the request down or was not reached."""

    NO_KEY = "no_key"
    NO_BALANCE = "no_balance"
    KEY_REFUSED = "key_refused"
    BUSY = "busy"
    BAD_ANSWER = "bad_answer"
    TOO_LONG = "too_long"

    def __init__(self, reason: str, spent: bool = False):
        super().__init__(reason)
        self.reason = reason
        self.spent = spent


_REASONS: dict[int, str] = {
    HTTPStatus.UNAUTHORIZED: UnavailableError.KEY_REFUSED,
    HTTPStatus.PAYMENT_REQUIRED: UnavailableError.NO_BALANCE,
    HTTPStatus.FORBIDDEN: UnavailableError.KEY_REFUSED,
}


def _whole(response, until: float) -> bytes:
    """The whole answer, by ``until``: while it works on one, the provider sends empty lines, and each would start the
    connection's own timeout again."""
    read = b""
    while True:
        _wait_no_longer_than(response, until - time.monotonic())
        chunk = response.read1(65536)
        if not chunk:
            return read
        read += chunk
        if time.monotonic() > until:
            raise TimeoutError


def _wait_no_longer_than(response, seconds: float) -> None:
    """Silence on the connection ends the wait in ``seconds``. Python opens no public way to the socket of an answer
    half read; were this one to go, silence would last the connection's whole timeout, as before."""
    connection = getattr(getattr(getattr(response, "fp", None), "raw", None), "_sock", None)
    if isinstance(connection, socket.socket):
        connection.settimeout(max(seconds, 0.1))


def complete(
    messages: list[dict], timeout: float = TIMEOUT_SECONDS, max_tokens: int = MAX_TOKENS, think: bool = False
) -> dict:
    """The model's answer to ``messages``, a JSON object of ``max_tokens`` at most, waited for ``timeout`` seconds;
    raises UnavailableError. ``think``: it reasons before it answers, in tokens that count and are paid for."""
    key = settings.ASSISTANT_LLM_API_KEY
    if not key:
        raise UnavailableError(UnavailableError.NO_KEY)
    payload = {
        "model": DEFAULT_LLM_MODEL,
        "messages": messages,
        "response_format": {"type": "json_object"},
        # The provider thinks by default. A turn of the event assistant is a question and a few fields, and
        # thinking would multiply its tokens and its wait.
        "thinking": {"type": "enabled" if think else "disabled"},
        "max_tokens": max_tokens,
        "temperature": 0.3,
        "stream": False,
    }
    request = urllib.request.Request(
        f"{settings.ASSISTANT_LLM_BASE_URL.rstrip('/')}/chat/completions",
        data=json.dumps(payload).encode(),
        method="POST",
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
    )
    try:
        until = time.monotonic() + timeout
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = json.loads(_whole(response, until).decode())
    except urllib.error.HTTPError as exc:
        raise UnavailableError(_REASONS.get(exc.code, UnavailableError.BUSY)) from None
    except (OSError, http.client.HTTPException, ValueError) as exc:
        raise UnavailableError(UnavailableError.BUSY, spent=not isinstance(exc, urllib.error.URLError)) from None
    usage = body.get("usage") or {}
    logger.info(
        "assistant: %s tokens in, %s of them cached, %s out",
        usage.get("prompt_tokens"),
        usage.get("prompt_cache_hit_tokens"),
        usage.get("completion_tokens"),
    )
    try:
        choice = body["choices"][0]
        if choice.get("finish_reason") == "length":
            raise UnavailableError(UnavailableError.TOO_LONG, spent=True)
        answer = json.loads(choice["message"]["content"])
    except (KeyError, IndexError, TypeError, ValueError, AttributeError):
        raise UnavailableError(UnavailableError.BAD_ANSWER, spent=True) from None
    if not isinstance(answer, dict):
        raise UnavailableError(UnavailableError.BAD_ANSWER, spent=True)
    return answer
