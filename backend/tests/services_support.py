"""Helpers for service tests: a real DB and cache plus a controllable source."""

from collections.abc import Iterable

from app.market import MarketDataSource, PriceCache, normalize_ticker


class FakeSource(MarketDataSource):
    """Tracks tickers like a real source.

    ``auto_price`` set: a newly added ticker is priced at once (simulator
    behaviour). ``None``: it gets no price until a test sets one (Massive mode).
    """

    def __init__(self, cache: PriceCache, auto_price: float | None = 100.0) -> None:
        self.cache = cache
        self.auto_price = auto_price
        self.tickers: set[str] = set()
        self.added: list[str] = []
        self.removed: list[str] = []

    async def start(self, tickers: Iterable[str]) -> None:
        for ticker in tickers:
            await self.add_ticker(ticker)

    async def stop(self) -> None:
        pass

    async def add_ticker(self, ticker: str) -> None:
        ticker = normalize_ticker(ticker)
        self.added.append(ticker)
        if ticker in self.tickers:
            return
        self.tickers.add(ticker)
        if self.auto_price is not None and ticker not in self.cache:
            self.cache.update(ticker, self.auto_price)

    async def remove_ticker(self, ticker: str) -> None:
        ticker = normalize_ticker(ticker)
        self.removed.append(ticker)
        self.tickers.discard(ticker)
        self.cache.remove(ticker)

    def get_tickers(self) -> list[str]:
        return sorted(self.tickers)
