"""Built-in market simulator: correlated geometric Brownian motion (PLAN.md §6).

``GBMSimulator`` is the pure, synchronous price engine (easy to test with a
seeded RNG). ``SimulatorDataSource`` wraps it in an asyncio background task
that writes a new price for every tracked ticker into the ``PriceCache`` about
every 500 ms.

Each tick, every price follows

    S(t + dt) = S(t) * exp((mu - sigma**2 / 2) * dt + sigma * sqrt(dt) * Z)

where ``Z`` is a standard normal shock built from a one-factor-per-level model
so that tickers move together:

    Z = MARKET_LOADING * Z_market + SECTOR_LOADING * Z_sector + IDIO_LOADING * eps

(tickers without a sector use the market factor and their own noise only).
Occasionally a ticker also jumps 2-5 % up or down: an "event" for drama.
"""

import asyncio
import logging
import math
import random
from collections.abc import Iterable
from dataclasses import dataclass

from app.market.cache import PriceCache, normalize_ticker
from app.market.interface import MarketDataSource

logger = logging.getLogger(__name__)

# Seconds in a trading year (252 sessions of 6.5 hours).
TRADING_SECONDS_PER_YEAR = 252 * 6.5 * 3600
# Simulated market time runs this many times faster than wall-clock time, so a
# 500 ms tick moves prices by a visible amount (a few cents on a $190 stock).
TIME_ACCELERATION = 50.0
DEFAULT_TICK_SECONDS = 0.5
DEFAULT_DT = DEFAULT_TICK_SECONDS * TIME_ACCELERATION / TRADING_SECONDS_PER_YEAR

# Factor loadings. Squares sum to 1, so each shock Z is standard normal and the
# correlation is 0.5 within a sector and 0.25 across sectors.
MARKET_LOADING = 0.5
SECTOR_LOADING = 0.5
IDIO_LOADING = math.sqrt(1 - MARKET_LOADING**2 - SECTOR_LOADING**2)
NO_SECTOR_IDIO_LOADING = math.sqrt(1 - MARKET_LOADING**2)

# Per ticker, per tick. With 12 tickers at 2 ticks/s: one event every ~40 s.
EVENT_PROBABILITY = 0.001
EVENT_MIN_MOVE = 0.02
EVENT_MAX_MOVE = 0.05

UNKNOWN_SEED_RANGE = (50.0, 300.0)
UNKNOWN_DRIFT = 0.05
UNKNOWN_VOLATILITY = 0.30


@dataclass(frozen=True, slots=True)
class TickerProfile:
    """Simulation parameters for one ticker."""

    seed_price: float
    drift: float  # annualized mu
    volatility: float  # annualized sigma
    sector: str | None = None


# Realistic seed prices and parameters for the default watchlist.
DEFAULT_PROFILES: dict[str, TickerProfile] = {
    "AAPL": TickerProfile(190.00, 0.08, 0.25, "tech"),
    "GOOGL": TickerProfile(175.00, 0.09, 0.28, "tech"),
    "MSFT": TickerProfile(420.00, 0.08, 0.24, "tech"),
    "AMZN": TickerProfile(185.00, 0.10, 0.30, "tech"),
    "META": TickerProfile(500.00, 0.10, 0.35, "tech"),
    "NFLX": TickerProfile(650.00, 0.10, 0.38, "tech"),
    "ANT": TickerProfile(150.00, 0.15, 0.50, "tech"),
    "NVDA": TickerProfile(130.00, 0.15, 0.50, "semis"),
    "COHU": TickerProfile(22.00, 0.05, 0.45, "semis"),
    "TSLA": TickerProfile(250.00, 0.10, 0.60, "auto"),
    "JPM": TickerProfile(200.00, 0.06, 0.20, "finance"),
    "V": TickerProfile(280.00, 0.07, 0.18, "finance"),
}


class GBMSimulator:
    """Synchronous correlated-GBM price engine. Holds full-precision prices."""

    def __init__(
        self,
        rng: random.Random | None = None,
        dt: float = DEFAULT_DT,
        event_probability: float = EVENT_PROBABILITY,
        profiles: dict[str, TickerProfile] | None = None,
    ) -> None:
        self._rng = rng or random.Random()
        self.dt = dt
        self.event_probability = event_probability
        self._known_profiles = DEFAULT_PROFILES if profiles is None else profiles
        self._profiles: dict[str, TickerProfile] = {}
        self._prices: dict[str, float] = {}

    @property
    def tickers(self) -> list[str]:
        return sorted(self._prices)

    @property
    def prices(self) -> dict[str, float]:
        return dict(self._prices)

    def profile(self, ticker: str) -> TickerProfile | None:
        return self._profiles.get(normalize_ticker(ticker))

    def add(self, ticker: str) -> float:
        """Track ``ticker`` and return its (seed or current) price."""
        ticker = normalize_ticker(ticker)
        if ticker not in self._prices:
            profile = self._known_profiles.get(ticker)
            if profile is None:
                profile = TickerProfile(
                    seed_price=round(self._rng.uniform(*UNKNOWN_SEED_RANGE), 2),
                    drift=UNKNOWN_DRIFT,
                    volatility=UNKNOWN_VOLATILITY,
                )
            self._profiles[ticker] = profile
            self._prices[ticker] = profile.seed_price
        return self._prices[ticker]

    def remove(self, ticker: str) -> None:
        ticker = normalize_ticker(ticker)
        self._prices.pop(ticker, None)
        self._profiles.pop(ticker, None)

    def step(self) -> dict[str, float]:
        """Advance every tracked ticker by one tick and return the new prices."""
        gauss = self._rng.gauss
        market_shock = gauss(0.0, 1.0)
        sector_shocks: dict[str, float] = {}
        sqrt_dt = math.sqrt(self.dt)

        for ticker, price in self._prices.items():
            profile = self._profiles[ticker]
            if profile.sector is None:
                z = MARKET_LOADING * market_shock + NO_SECTOR_IDIO_LOADING * gauss(0.0, 1.0)
            else:
                if profile.sector not in sector_shocks:
                    sector_shocks[profile.sector] = gauss(0.0, 1.0)
                z = (
                    MARKET_LOADING * market_shock
                    + SECTOR_LOADING * sector_shocks[profile.sector]
                    + IDIO_LOADING * gauss(0.0, 1.0)
                )
            sigma = profile.volatility
            log_return = (profile.drift - sigma * sigma / 2) * self.dt + sigma * sqrt_dt * z
            new_price = price * math.exp(log_return)

            if self._rng.random() < self.event_probability:
                move = self._rng.uniform(EVENT_MIN_MOVE, EVENT_MAX_MOVE)
                new_price *= 1 + move if self._rng.random() < 0.5 else 1 - move

            self._prices[ticker] = new_price
        return dict(self._prices)


class SimulatorDataSource(MarketDataSource):
    """Runs a ``GBMSimulator`` as an asyncio background task feeding the cache."""

    def __init__(
        self,
        cache: PriceCache,
        interval: float = DEFAULT_TICK_SECONDS,
        simulator: GBMSimulator | None = None,
    ) -> None:
        self._cache = cache
        self._interval = interval
        self._sim = simulator or GBMSimulator()
        self._task: asyncio.Task[None] | None = None

    async def start(self, tickers: Iterable[str]) -> None:
        for ticker in tickers:
            await self.add_ticker(ticker)
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._run(), name="market-simulator")

    async def stop(self) -> None:
        task, self._task = self._task, None
        if task is not None:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass

    async def add_ticker(self, ticker: str) -> None:
        ticker = normalize_ticker(ticker)
        if ticker in self._sim.prices:
            return
        # Priced immediately: the seed goes into the cache right away.
        self._cache.update(ticker, self._sim.add(ticker))

    async def remove_ticker(self, ticker: str) -> None:
        ticker = normalize_ticker(ticker)
        self._sim.remove(ticker)
        self._cache.remove(ticker)

    def get_tickers(self) -> list[str]:
        return self._sim.tickers

    def tick(self) -> None:
        """Advance the simulation one step and publish the prices to the cache."""
        for ticker, price in self._sim.step().items():
            self._cache.update(ticker, price)

    async def _run(self) -> None:
        while True:
            await asyncio.sleep(self._interval)
            try:
                self.tick()
            except Exception:  # keep streaming even if one tick blows up
                logger.exception("Market simulator tick failed")
