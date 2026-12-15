"""The one interface every market data source implements (PLAN.md §6)."""

from abc import ABC, abstractmethod
from collections.abc import Iterable


class MarketDataSource(ABC):
    """A background producer of prices that writes into a ``PriceCache``.

    Lifecycle: ``start()`` once at app startup with the tracked ticker set
    (watchlist ∪ open positions), ``stop()`` once at shutdown. In between,
    ``add_ticker`` / ``remove_ticker`` keep the tracked set in sync.
    Tickers are case-insensitive; implementations normalize them to upper case.
    """

    @abstractmethod
    async def start(self, tickers: Iterable[str]) -> None:
        """Begin tracking ``tickers`` and launch the background task."""

    @abstractmethod
    async def stop(self) -> None:
        """Stop the background task. Safe to call more than once."""

    @abstractmethod
    async def add_ticker(self, ticker: str) -> None:
        """Start tracking ``ticker``. A no-op if it is already tracked."""

    @abstractmethod
    async def remove_ticker(self, ticker: str) -> None:
        """Stop tracking ``ticker`` and drop it from the cache. No-op if untracked."""

    @abstractmethod
    def get_tickers(self) -> list[str]:
        """The currently tracked tickers, sorted."""
