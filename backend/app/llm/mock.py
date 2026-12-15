"""Deterministic replies for ``LLM_MOCK=true`` (PLAN.md §9 "LLM Mock Mode").

Case-insensitive regexes, first match wins, in table order: buy, sell,
add/watch, remove, anything else. The reply then goes through the normal
execution, failure-note and storage path, so tickers and quantities are only
captured here, never validated: ``buy 0 AAPL`` yields a trade that fails.
"""

import re

from app.llm.schema import LLMResponse, TradeRequest, WatchlistChangeRequest

# A ticker word: letters, optionally one ".X" class suffix (BRK.B). A sentence's
# trailing period is not captured ("buy 5 AAPL." -> AAPL).
_TICKER = r"([a-z]+(?:\.[a-z]+)?)"
_QUANTITY = r"(\d+(?:\.\d+)?|\.\d+)"

_BUY = re.compile(rf"\bbuy\s+{_QUANTITY}\s+{_TICKER}\b", re.IGNORECASE)
_SELL = re.compile(rf"\bsell\s+{_QUANTITY}\s+{_TICKER}\b", re.IGNORECASE)
_ADD = re.compile(rf"\b(?:add|watch)\s+{_TICKER}\b", re.IGNORECASE)
_REMOVE = re.compile(rf"\bremove\s+{_TICKER}\b", re.IGNORECASE)

FALLBACK_MESSAGE = "Mock: this is FinAlly in mock mode."


def format_quantity(quantity: float) -> str:
    """``5.0`` -> ``5``, ``0.5`` -> ``0.5``: at most 4 decimals, no trailing zeros."""
    return f"{quantity:.4f}".rstrip("0").rstrip(".")


def mock_response(message: str) -> LLMResponse:
    """The mock-mode structured reply for the user's ``message``."""
    for pattern, side, verb in ((_BUY, "buy", "buying"), (_SELL, "sell", "selling")):
        match = pattern.search(message)
        if match:
            quantity = float(match.group(1))
            ticker = match.group(2).upper()
            return LLMResponse(
                message=f"Mock: {verb} {format_quantity(quantity)} {ticker}.",
                trades=[TradeRequest(ticker=ticker, side=side, quantity=quantity)],
            )

    match = _ADD.search(message)
    if match:
        ticker = match.group(1).upper()
        return LLMResponse(
            message=f"Mock: adding {ticker} to your watchlist.",
            watchlist_changes=[WatchlistChangeRequest(ticker=ticker, action="add")],
        )

    match = _REMOVE.search(message)
    if match:
        ticker = match.group(1).upper()
        return LLMResponse(
            message=f"Mock: removing {ticker} from your watchlist.",
            watchlist_changes=[WatchlistChangeRequest(ticker=ticker, action="remove")],
        )

    return LLMResponse(message=FALLBACK_MESSAGE)
