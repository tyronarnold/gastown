import asyncio
import math
import random
import statistics

import pytest

from app.market import DEFAULT_TICKERS, GBMSimulator, PriceCache, SimulatorDataSource
from app.market.simulator import (
    DEFAULT_PROFILES,
    DEFAULT_TICK_SECONDS,
    EVENT_MAX_MOVE,
    EVENT_MIN_MOVE,
    IDIO_LOADING,
    MARKET_LOADING,
    SECTOR_LOADING,
    TickerProfile,
)

TICKS_PER_WALL_MINUTE = int(60 / DEFAULT_TICK_SECONDS)


def test_default_tickers_all_have_profiles() -> None:
    assert len(DEFAULT_TICKERS) == 12
    assert set(DEFAULT_TICKERS) == set(DEFAULT_PROFILES)


def test_factor_loadings_give_unit_variance() -> None:
    assert MARKET_LOADING**2 + SECTOR_LOADING**2 + IDIO_LOADING**2 == pytest.approx(1.0)


def test_known_tickers_start_at_seed_prices() -> None:
    sim = GBMSimulator(rng=random.Random(1))
    assert sim.add("AAPL") == DEFAULT_PROFILES["AAPL"].seed_price
    assert sim.add("googl") == DEFAULT_PROFILES["GOOGL"].seed_price
    assert sim.tickers == ["AAPL", "GOOGL"]


def test_unknown_ticker_gets_seed_between_50_and_300() -> None:
    for seed in range(50):
        sim = GBMSimulator(rng=random.Random(seed))
        price = sim.add("ZZZZ")
        assert 50.0 <= price <= 300.0
        profile = sim.profile("ZZZZ")
        assert profile is not None and profile.sector is None


def test_unknown_ticker_seed_is_stable_across_simulators() -> None:
    for ticker in ("GLM", "PYPL", "ZZZZ", "BRK.B"):
        first = GBMSimulator(rng=random.Random(1)).add(ticker)
        second = GBMSimulator(rng=random.Random(2)).add(ticker.lower())
        assert first == second
        assert 50.0 <= first <= 300.0
    seeds = {GBMSimulator().add(t) for t in ("GLM", "PYPL", "ZZZZ", "UBER", "SHOP")}
    assert len(seeds) == 5  # derived from the symbol, not one constant


def test_add_is_idempotent() -> None:
    sim = GBMSimulator(rng=random.Random(1))
    sim.add("AAPL")
    sim.step()
    current = sim.prices["AAPL"]
    assert sim.add("AAPL") == current


def test_remove_stops_tracking() -> None:
    sim = GBMSimulator(rng=random.Random(1))
    sim.add("AAPL")
    sim.add("MSFT")
    sim.remove("aapl")
    sim.remove("NOPE")  # no-op
    assert set(sim.step()) == {"MSFT"}


def test_prices_stay_positive_and_finite_over_many_steps() -> None:
    sim = GBMSimulator(rng=random.Random(42), event_probability=0.05)
    for ticker in DEFAULT_TICKERS:
        sim.add(ticker)
    sim.add("UNKN")
    for _ in range(5000):
        prices = sim.step()
    assert all(p > 0 and math.isfinite(p) for p in prices.values())


def test_tick_moves_are_small_without_events() -> None:
    sim = GBMSimulator(rng=random.Random(3), event_probability=0.0)
    for ticker in DEFAULT_TICKERS:
        sim.add(ticker)
    before = sim.prices
    after = sim.step()
    for ticker in DEFAULT_TICKERS:
        assert abs(after[ticker] / before[ticker] - 1) < 0.01
    assert after != before


def test_gbm_log_returns_have_expected_mean_and_volatility() -> None:
    """With one ticker and no events, log returns are N((mu - s^2/2) dt, s^2 dt)."""
    dt = 0.01
    profile = TickerProfile(seed_price=100.0, drift=0.1, volatility=0.3)
    sim = GBMSimulator(
        rng=random.Random(7),
        dt=dt,
        event_probability=0.0,
        profiles={"X": profile},
        reversion_rate=0.0,
    )
    sim.add("X")
    returns = []
    prev = 100.0
    for _ in range(20000):
        price = sim.step()["X"]
        returns.append(math.log(price / prev))
        prev = price

    expected_mean = (profile.drift - profile.volatility**2 / 2) * dt
    expected_std = profile.volatility * math.sqrt(dt)
    assert statistics.fmean(returns) == pytest.approx(expected_mean, abs=4 * expected_std / 141)
    assert statistics.stdev(returns) == pytest.approx(expected_std, rel=0.03)


def _correlation(a: list[float], b: list[float]) -> float:
    return statistics.correlation(a, b)


def test_same_sector_moves_are_more_correlated_than_cross_sector() -> None:
    sim = GBMSimulator(rng=random.Random(11), event_probability=0.0)
    for ticker in ("AAPL", "MSFT", "JPM"):
        sim.add(ticker)
    series: dict[str, list[float]] = {"AAPL": [], "MSFT": [], "JPM": []}
    prev = sim.prices
    for _ in range(8000):
        now = sim.step()
        for t, values in series.items():
            values.append(math.log(now[t] / prev[t]))
        prev = now

    same_sector = _correlation(series["AAPL"], series["MSFT"])
    cross_sector = _correlation(series["AAPL"], series["JPM"])
    assert same_sector == pytest.approx(0.5, abs=0.06)
    assert cross_sector == pytest.approx(0.25, abs=0.06)


def test_events_jump_two_to_five_percent() -> None:
    sim = GBMSimulator(rng=random.Random(5), dt=0.0, event_probability=1.0)
    sim.add("AAPL")
    prev = sim.prices["AAPL"]
    for _ in range(200):
        price = sim.step()["AAPL"]
        move = abs(price / prev - 1)
        assert EVENT_MIN_MOVE - 1e-12 <= move <= EVENT_MAX_MOVE + 1e-12
        prev = price


def test_prices_stay_anchored_over_eight_wall_hours() -> None:
    """Hours of uptime must not drift prices to absurd levels (gt-4cs)."""
    sim = GBMSimulator(rng=random.Random(2026))
    for ticker in DEFAULT_TICKERS:
        sim.add(ticker)
    for _ in range(8 * 60 * TICKS_PER_WALL_MINUTE):  # 57,600 ticks of 500 ms
        prices = sim.step()

    deviations = {t: abs(prices[t] / DEFAULT_PROFILES[t].seed_price - 1) for t in DEFAULT_TICKERS}
    assert all(d <= 0.20 for d in deviations.values()), deviations
    assert statistics.median(deviations.values()) < 0.08, deviations


def test_event_jump_decays_within_ten_wall_minutes() -> None:
    profile = TickerProfile(seed_price=100.0, drift=0.0, volatility=0.0)
    sim = GBMSimulator(rng=random.Random(9), event_probability=1.0, profiles={"X": profile})
    sim.add("X")
    jumped = sim.step()["X"]
    jump = jumped / 100.0 - 1
    assert EVENT_MIN_MOVE - 1e-9 <= abs(jump) <= EVENT_MAX_MOVE + 1e-9

    sim.event_probability = 0.0
    for _ in range(10 * TICKS_PER_WALL_MINUTE):
        price = sim.step()["X"]
    remaining = price / 100.0 - 1
    assert remaining * jump > 0  # still on the same side, just smaller
    assert abs(remaining) < 0.5 * abs(jump)


def test_tick_moves_stay_visible() -> None:
    """Mean reversion must not flatten tick-to-tick motion (cents on AAPL)."""
    sim = GBMSimulator(rng=random.Random(4), event_probability=0.0)
    sim.add("AAPL")
    prev = sim.prices["AAPL"]
    moves = []
    for _ in range(2000):
        price = sim.step()["AAPL"]
        moves.append(abs(price - prev))
        prev = price
    assert 0.03 < statistics.fmean(moves) < 0.5


async def test_source_prices_tickers_immediately_on_start_and_add() -> None:
    cache = PriceCache()
    source = SimulatorDataSource(cache, interval=10.0, simulator=GBMSimulator(random.Random(1)))
    await source.start(["aapl", "MSFT"])
    try:
        assert cache.get_price("AAPL") == DEFAULT_PROFILES["AAPL"].seed_price
        assert cache.get_price("MSFT") == DEFAULT_PROFILES["MSFT"].seed_price
        await source.add_ticker("PYPL")
        assert cache.get_price("PYPL") is not None
        assert source.get_tickers() == ["AAPL", "MSFT", "PYPL"]
    finally:
        await source.stop()


async def test_source_add_existing_ticker_is_noop() -> None:
    cache = PriceCache()
    source = SimulatorDataSource(cache, interval=10.0)
    await source.start(["AAPL"])
    try:
        version = cache.version
        await source.add_ticker("aapl")
        assert cache.version == version
    finally:
        await source.stop()


async def test_source_remove_drops_from_cache() -> None:
    cache = PriceCache()
    source = SimulatorDataSource(cache, interval=10.0)
    await source.start(["AAPL", "MSFT"])
    try:
        await source.remove_ticker("AAPL")
        assert "AAPL" not in cache
        assert source.get_tickers() == ["MSFT"]
        source.tick()
        assert "AAPL" not in cache
    finally:
        await source.stop()


async def test_background_task_keeps_updating_cache() -> None:
    cache = PriceCache()
    source = SimulatorDataSource(cache, interval=0.01)
    await source.start(DEFAULT_TICKERS)
    target = cache.version + 3 * len(DEFAULT_TICKERS)
    deadline = asyncio.get_running_loop().time() + 2.0
    while cache.version < target:
        assert asyncio.get_running_loop().time() < deadline, "simulator did not tick"
        await asyncio.sleep(0.005)
    await source.stop()
    stopped_version = cache.version
    await asyncio.sleep(0.05)
    assert cache.version == stopped_version
    await source.stop()  # idempotent
