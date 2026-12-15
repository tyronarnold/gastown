"""The LLM call: LiteLLM -> OpenRouter -> Cerebras, with structured output (PLAN.md §9).

Async ``litellm.acompletion`` so the event loop (and SSE price streaming) never
blocks while the model responds; 30-second timeout. Every failure mode (no
API key, timeout, HTTP/network error, a reply that does not match
``LLMResponse``) is raised as ``LLMError`` so the chat service has one thing to
catch.
"""

import asyncio
import json
import logging
import os
from collections.abc import Sequence

import litellm
from pydantic import ValidationError

from app.llm.prompt import build_messages
from app.llm.schema import LLMResponse

logger = logging.getLogger(__name__)

MODEL = "openrouter/anthropic/claude-haiku-5.5"
TIMEOUT_SECONDS = 30.0
# litellm enforces TIMEOUT_SECONDS itself; asyncio.wait_for at this bound is the backstop.
BACKSTOP_SECONDS = TIMEOUT_SECONDS + 1
# OpenRouter provider routing: run the model on Cerebras (fast inference), as in
# the project's ``cerebras`` skill.
EXTRA_BODY = {"provider": {"order": ["cerebras"]}}
REASONING_EFFORT = "low"


class LLMError(Exception):
    """The LLM could not produce a usable reply. ``str(error)`` is for the server log."""


class MissingAPIKeyError(LLMError):
    """``OPENROUTER_API_KEY`` is unset and ``LLM_MOCK`` is not ``true``."""


def is_mock_mode() -> bool:
    return os.environ.get("LLM_MOCK", "").strip().lower() == "true"


def api_key() -> str | None:
    return os.environ.get("OPENROUTER_API_KEY", "").strip() or None


def parse_response(content: str | None) -> LLMResponse:
    """Validate the model's JSON text against ``LLMResponse``; ``LLMError`` if it doesn't fit."""
    if not content or not content.strip():
        raise LLMError("LLM returned an empty response")
    text = _strip_code_fence(content.strip())
    try:
        return LLMResponse.model_validate_json(text)
    except ValidationError as error:
        raise LLMError(f"LLM response does not match the schema: {error}") from error


def _strip_code_fence(text: str) -> str:
    """Tolerate a reply wrapped in a ```json ... ``` fence."""
    if text.startswith("```") and text.endswith("```"):
        text = text[3:-3]
        if text.lower().startswith("json"):
            text = text[4:]
    return text.strip()


async def request_completion(
    user_message: str, portfolio_context: dict, history: Sequence[dict]
) -> LLMResponse:
    """Ask the model for a structured reply; raises ``LLMError`` on any failure."""
    key = api_key()
    if key is None:
        raise MissingAPIKeyError("OPENROUTER_API_KEY is not set")

    messages = build_messages(user_message, portfolio_context, history)
    try:
        response = await asyncio.wait_for(
            litellm.acompletion(
                model=MODEL,
                messages=messages,
                response_format=LLMResponse,
                reasoning_effort=REASONING_EFFORT,
                extra_body=EXTRA_BODY,
                api_key=key,
                timeout=TIMEOUT_SECONDS,
            ),
            timeout=BACKSTOP_SECONDS,
        )
    except TimeoutError as error:
        raise LLMError(f"LLM call timed out after {TIMEOUT_SECONDS:.0f}s") from error
    except Exception as error:  # litellm raises many types: HTTP, network, auth, timeout
        raise LLMError(f"LLM call failed: {type(error).__name__}: {error}") from error

    try:
        content = response.choices[0].message.content
    except (AttributeError, IndexError, TypeError) as error:
        raise LLMError(f"LLM response has no message content: {error}") from error
    if not isinstance(content, str):
        # Some providers return already-parsed JSON objects.
        content = json.dumps(content) if content is not None else None
    return parse_response(content)
