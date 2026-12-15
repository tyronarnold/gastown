"""LLM integration (PLAN.md §9): structured-output schema, prompt, client and mock mode.

The chat flow itself (execution, failure notes, storage) is ``app.services.chat``.
"""

from app.llm.client import (
    MODEL,
    TIMEOUT_SECONDS,
    LLMError,
    MissingAPIKeyError,
    is_mock_mode,
    parse_response,
    request_completion,
)
from app.llm.mock import mock_response
from app.llm.prompt import SYSTEM_PROMPT, build_messages
from app.llm.schema import LLMResponse, TradeRequest, WatchlistChangeRequest

__all__ = [
    "MODEL",
    "SYSTEM_PROMPT",
    "TIMEOUT_SECONDS",
    "LLMError",
    "LLMResponse",
    "MissingAPIKeyError",
    "TradeRequest",
    "WatchlistChangeRequest",
    "build_messages",
    "is_mock_mode",
    "mock_response",
    "parse_response",
    "request_completion",
]
