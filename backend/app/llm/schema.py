"""The structured output the LLM must return (PLAN.md §9 "Structured Output Schema").

``side`` and ``action`` are enums so the provider's constrained decoding keeps
them valid; ``ticker`` and ``quantity`` stay loose on purpose: they are
validated by the shared services, exactly like manual trades, so a bad ticker
or a zero quantity fails that one action instead of the whole reply.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class TradeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: str = Field(description="Ticker symbol, e.g. AAPL")
    side: Literal["buy", "sell"]
    quantity: float = Field(description="Number of shares (fractional allowed), > 0")


class WatchlistChangeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: str = Field(description="Ticker symbol, e.g. PYPL")
    action: Literal["add", "remove"]


class LLMResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str = Field(description="Your conversational response to the user")
    trades: list[TradeRequest] = Field(
        default_factory=list, description="Trades to execute now; empty if none"
    )
    watchlist_changes: list[WatchlistChangeRequest] = Field(
        default_factory=list, description="Watchlist changes to apply now; empty if none"
    )
