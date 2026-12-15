"""In-memory price cache: the single meeting point of writers and readers.

Exactly one background task (the simulator or the Massive poller) writes to the
cache; the SSE stream, portfolio valuation and trade execution read from it.
"""

import threading
import time

from app.market.models import PriceUpdate


def normalize_ticker(ticker: str) -> str:
    """Canonical ticker form used as the cache/source key: stripped, upper case."""
    return ticker.strip().upper()


class PriceCache:
    """Latest price, previous price, reference price and timestamp per ticker.

    ``version`` increases by one on every write (``update`` or a ``remove``
    that dropped an entry), so readers such as the SSE loop can cheaply tell
    whether anything changed since they last looked.
    """

    def __init__(self) -> None:
        self._prices: dict[str, PriceUpdate] = {}
        self._version = 0
        self._lock = threading.Lock()

    @property
    def version(self) -> int:
        return self._version

    def update(
        self,
        ticker: str,
        price: float,
        reference_price: float | None = None,
        timestamp: float | None = None,
    ) -> PriceUpdate:
        """Record a new price for ``ticker`` and return the resulting state.

        Reference price rules (PLAN.md §6):

        * ``reference_price`` given -> it is stored (Massive: previous close).
        * omitted -> the stored reference is kept, or, for a ticker the cache
          has not seen yet, the first price becomes the reference.

        The first update for a ticker sets ``previous_price`` equal to ``price``
        (direction ``flat``).
        """
        ticker = normalize_ticker(ticker)
        price = round(float(price), 2)
        ts = time.time() if timestamp is None else float(timestamp)
        with self._lock:
            prior = self._prices.get(ticker)
            if prior is None:
                previous = price
                reference = price if reference_price is None else float(reference_price)
            else:
                previous = prior.price
                reference = (
                    prior.reference_price if reference_price is None else float(reference_price)
                )
            entry = PriceUpdate(
                ticker=ticker,
                price=price,
                previous_price=previous,
                reference_price=round(reference, 2),
                timestamp=round(ts, 3),
            )
            self._prices[ticker] = entry
            self._version += 1
            return entry

    def remove(self, ticker: str) -> None:
        """Forget ``ticker``; if it is re-added its reference price starts afresh."""
        with self._lock:
            if self._prices.pop(normalize_ticker(ticker), None) is not None:
                self._version += 1

    def get(self, ticker: str) -> PriceUpdate | None:
        return self._prices.get(normalize_ticker(ticker))

    def get_price(self, ticker: str) -> float | None:
        entry = self.get(ticker)
        return None if entry is None else entry.price

    def get_all(self) -> dict[str, PriceUpdate]:
        """A snapshot copy of every cached ticker."""
        with self._lock:
            return dict(self._prices)

    def to_dict(self) -> dict[str, dict[str, str | float]]:
        """The full ``/api/stream/prices`` event payload: ticker -> price object."""
        return {ticker: entry.to_dict() for ticker, entry in self.get_all().items()}

    def __contains__(self, ticker: object) -> bool:
        return isinstance(ticker, str) and normalize_ticker(ticker) in self._prices

    def __len__(self) -> int:
        return len(self._prices)
