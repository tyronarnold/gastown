"""Ticker normalization shared by every route and the LLM path (PLAN.md §8)."""

import re

from app.services.errors import InvalidInputError

TICKER_PATTERN = re.compile(r"^[A-Z][A-Z.]{0,5}$")
INVALID_TICKER_MESSAGE = "Invalid ticker format"


def validate_ticker(raw: object) -> str:
    """Trim and uppercase ``raw``; it must then match ``^[A-Z][A-Z.]{0,5}$``.

    Returns the canonical ticker (e.g. ``" brk.b "`` -> ``"BRK.B"``); anything
    else, including non-strings, raises ``InvalidInputError`` (400).
    """
    if not isinstance(raw, str):
        raise InvalidInputError(INVALID_TICKER_MESSAGE)
    ticker = raw.strip().upper()
    if not TICKER_PATTERN.fullmatch(ticker):
        raise InvalidInputError(INVALID_TICKER_MESSAGE)
    return ticker
