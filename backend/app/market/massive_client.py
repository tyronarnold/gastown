"""Real market data from the Massive (formerly Polygon.io) REST API (PLAN.md §6).

One snapshot request per poll covers every tracked ticker:
``RESTClient.get_snapshot_all("stocks", tickers=[...])``. The ``massive``
client is synchronous, so each request runs in a worker thread and never
blocks the event loop.
"""

import asyncio
import logging
import time
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from app.market.cache import PriceCache, normalize_ticker
from app.market.interface import MarketDataSource

logger = logging.getLogger(__name__)

DEFAULT_POLL_SECONDS = 15.0


class SnapshotClient(Protocol):
    """The slice of ``massive.RESTClient`` this module uses (mockable in tests)."""

    def get_snapshot_all(self, market_type: Any, tickers: Any = None) -> Any: ...


@dataclass(frozen=True, slots=True)
class SnapshotQuote:
    """What one ticker snapshot contributes to the cache."""

    ticker: str
    price: float
    previous_close: float | None
    timestamp: float


def _positive(value: Any) -> float | None:
    """``value`` as a float if it is a positive number, else ``None``."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return float(value) if value > 0 else None


def _to_unix_seconds(value: Any) -> float | None:
    """Massive timestamps are nanoseconds (trades, ``updated``) or milliseconds (bars)."""
    raw = _positive(value)
    if raw is None:
        return None
    if raw > 1e17:  # nanoseconds
        return raw / 1e9
    if raw > 1e14:  # microseconds
        return raw / 1e6
    if raw > 1e11:  # milliseconds
        return raw / 1e3
    return raw


def parse_snapshot(snapshot: Any) -> SnapshotQuote | None:
    """Turn a ``massive`` ``TickerSnapshot`` into a ``SnapshotQuote``.

    Price: the last trade, else the latest minute bar close, else today's close.
    Previous close: ``snapshot.prev_day.close`` (``None`` when absent, e.g. a
    newly listed ticker; the cache then falls back to the first price seen).
    Returns ``None`` when the snapshot has no ticker or no usable price.
    """
    ticker = getattr(snapshot, "ticker", None)
    if not ticker:
        return None

    last_trade = getattr(snapshot, "last_trade", None)
    minute = getattr(snapshot, "min", None)
    day = getattr(snapshot, "day", None)
    prev_day = getattr(snapshot, "prev_day", None)

    price = (
        _positive(getattr(last_trade, "price", None))
        or _positive(getattr(minute, "close", None))
        or _positive(getattr(day, "close", None))
    )
    if price is None:
        return None

    timestamp = (
        _to_unix_seconds(getattr(last_trade, "sip_timestamp", None))
        or _to_unix_seconds(getattr(snapshot, "updated", None))
        or time.time()
    )
    return SnapshotQuote(
        ticker=normalize_ticker(ticker),
        price=price,
        previous_close=_positive(getattr(prev_day, "close", None)),
        timestamp=timestamp,
    )


class MassiveDataSource(MarketDataSource):
    """Polls Massive every ``poll_seconds`` and writes prices into the cache.

    * A newly added ticker has no price until the next poll.
    * Tickers Massive does not recognize are absent from the response and so
      never receive a price; no extra request is made to validate them.
    * A failed poll is logged and retried at the next interval.
    """

    def __init__(
        self,
        cache: PriceCache,
        api_key: str,
        poll_seconds: float = DEFAULT_POLL_SECONDS,
        client: SnapshotClient | None = None,
    ) -> None:
        if client is None:
            from massive import RESTClient

            client = RESTClient(api_key=api_key)
        self._cache = cache
        self._client = client
        self.poll_seconds = poll_seconds
        self._tickers: set[str] = set()
        self._task: asyncio.Task[None] | None = None

    async def start(self, tickers: Iterable[str]) -> None:
        self._tickers.update(normalize_ticker(t) for t in tickers)
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._run(), name="massive-poller")

    async def stop(self) -> None:
        task, self._task = self._task, None
        if task is not None:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass

    async def add_ticker(self, ticker: str) -> None:
        self._tickers.add(normalize_ticker(ticker))

    async def remove_ticker(self, ticker: str) -> None:
        ticker = normalize_ticker(ticker)
        self._tickers.discard(ticker)
        self._cache.remove(ticker)

    def get_tickers(self) -> list[str]:
        return sorted(self._tickers)

    def _fetch(self, tickers: Sequence[str]) -> list[Any]:
        """Blocking snapshot request; runs in a worker thread."""
        return list(self._client.get_snapshot_all("stocks", tickers=list(tickers)))

    async def poll_once(self) -> int:
        """Fetch one snapshot of every tracked ticker; return how many were priced."""
        tickers = self.get_tickers()
        if not tickers:
            return 0
        snapshots = await asyncio.to_thread(self._fetch, tickers)
        priced = 0
        for snapshot in snapshots:
            quote = parse_snapshot(snapshot)
            # Skip unparseable entries and tickers removed while the request ran.
            if quote is None or quote.ticker not in self._tickers:
                continue
            self._cache.update(
                quote.ticker,
                quote.price,
                reference_price=quote.previous_close,
                timestamp=quote.timestamp,
            )
            priced += 1
        return priced

    async def _run(self) -> None:
        while True:
            try:
                await self.poll_once()
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("Massive snapshot poll failed; retrying next interval")
            await asyncio.sleep(self.poll_seconds)
