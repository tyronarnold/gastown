"""Shared services: one code path each, used by the API routes and the LLM chat flow.

(PLAN.md §3 "Shared Services".) Every service validates its own input and
raises a ``ServiceError`` subclass whose ``status_code`` the routes answer with.
"""

from app.services.errors import (
    InvalidInputError,
    NotFoundError,
    PriceUnavailableError,
    ServiceError,
)
from app.services.portfolio import (
    DEFAULT_HISTORY_LIMIT,
    SNAPSHOT_INTERVAL_SECONDS,
    compute_portfolio,
    get_history,
    get_portfolio,
    record_snapshot,
    snapshot_loop,
)
from app.services.tickers import validate_ticker
from app.services.trading import execute_trade
from app.services.watchlist import add_to_watchlist, list_watchlist, remove_from_watchlist

__all__ = [
    "DEFAULT_HISTORY_LIMIT",
    "SNAPSHOT_INTERVAL_SECONDS",
    "InvalidInputError",
    "NotFoundError",
    "PriceUnavailableError",
    "ServiceError",
    "add_to_watchlist",
    "compute_portfolio",
    "execute_trade",
    "get_history",
    "get_portfolio",
    "list_watchlist",
    "record_snapshot",
    "remove_from_watchlist",
    "snapshot_loop",
    "validate_ticker",
]
