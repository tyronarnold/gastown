"""Shared services: trade rules, portfolio valuation, watchlist and tracked set (PLAN.md §6, §8)."""

import asyncio

import pytest

from app.db import DEFAULT_WATCHLIST, Database, init_db
from app.main import load_tracked_tickers
from app.market import PriceCache
from app.services import (
    InvalidInputError,
    NotFoundError,
    PriceUnavailableError,
    add_to_watchlist,
    execute_trade,
    get_history,
    get_portfolio,
    list_watchlist,
    record_snapshot,
    remove_from_watchlist,
    snapshot_loop,
    validate_ticker,
)
from tests.services_support import FakeSource


@pytest.fixture
def db():
    database = Database(init_db())
    yield database
    database.close()


@pytest.fixture
def cache():
    return PriceCache()


@pytest.fixture
async def source(db, cache):
    fake = FakeSource(cache)
    await fake.start(load_tracked_tickers(db))
    for ticker in DEFAULT_WATCHLIST:
        cache.update(ticker, 100.0)
    fake.added.clear()
    return fake


async def trade(db, cache, source, ticker, side, quantity):
    return await execute_trade(db, cache, source, ticker, side, quantity)


def cash(db) -> float:
    return db.fetchone("SELECT cash_balance FROM users_profile")["cash_balance"]


def position(db, ticker):
    return db.fetchone("SELECT quantity, avg_cost FROM positions WHERE ticker = ?", (ticker,))


def count(db, table) -> int:
    return db.fetchone(f"SELECT COUNT(*) AS n FROM {table}")["n"]


# --- ticker normalization -------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("AAPL", "AAPL"), ("  aapl ", "AAPL"), ("brk.b", "BRK.B"), ("V", "V"), ("ABCDEF", "ABCDEF")],
)
def test_validate_ticker_normalizes(raw, expected) -> None:
    assert validate_ticker(raw) == expected


@pytest.mark.parametrize(
    "raw", ["", "   ", "ABCDEFG", "1AAPL", ".AAPL", "AA-PL", "AA PL", "AA\nPL", "ÄAPL", None, 5]
)
def test_validate_ticker_rejects(raw) -> None:
    with pytest.raises(InvalidInputError, match="Invalid ticker format") as info:
        validate_ticker(raw)
    assert info.value.status_code == 400


# --- buys -----------------------------------------------------------------


async def test_buy_debits_cash_and_opens_position(db, cache, source) -> None:
    cache.update("AAPL", 190.5)
    result = await trade(db, cache, source, "aapl", "buy", 10)

    assert result["trade"]["ticker"] == "AAPL"
    assert result["trade"]["side"] == "buy"
    assert result["trade"]["quantity"] == 10
    assert result["trade"]["price"] == 190.5
    assert cash(db) == 8095.0
    assert dict(position(db, "AAPL")) == {"quantity": 10, "avg_cost": 190.5}
    assert result["portfolio"]["cash_balance"] == 8095.0
    assert result["portfolio"]["total_value"] == 10000.0
    assert count(db, "trades") == 1


async def test_buy_weighted_average_cost(db, cache, source) -> None:
    cache.update("AAPL", 100.0)
    await trade(db, cache, source, "AAPL", "buy", 10)
    cache.update("AAPL", 130.0)
    await trade(db, cache, source, "AAPL", "buy", 5)

    row = position(db, "AAPL")
    assert row["quantity"] == 15
    assert row["avg_cost"] == pytest.approx((10 * 100 + 5 * 130) / 15)
    assert cash(db) == 10000 - 1000 - 650


async def test_quantity_rounded_to_four_decimals(db, cache, source) -> None:
    cache.update("AAPL", 100.0)
    result = await trade(db, cache, source, "AAPL", "buy", 1.234567)
    assert result["trade"]["quantity"] == 1.2346
    assert position(db, "AAPL")["quantity"] == 1.2346
    assert cash(db) == round(10000 - 123.46, 2)


@pytest.mark.parametrize("quantity", [0, -1, 0.00004, float("nan"), float("inf"), "5", True])
async def test_bad_quantity_is_400(db, cache, source, quantity) -> None:
    with pytest.raises(InvalidInputError):
        await trade(db, cache, source, "AAPL", "buy", quantity)
    assert count(db, "trades") == 0


async def test_bad_side_is_400(db, cache, source) -> None:
    with pytest.raises(InvalidInputError, match="Side"):
        await trade(db, cache, source, "AAPL", "hold", 1)


async def test_bad_ticker_is_400_and_not_added(db, cache, source) -> None:
    with pytest.raises(InvalidInputError, match="Invalid ticker format"):
        await trade(db, cache, source, "NOT VALID", "buy", 1)
    assert len(list_watchlist(db)) == len(DEFAULT_WATCHLIST)


async def test_buy_insufficient_cash_is_400_and_changes_nothing(db, cache, source) -> None:
    cache.update("AAPL", 1000.0)
    with pytest.raises(InvalidInputError, match="Insufficient cash"):
        await trade(db, cache, source, "AAPL", "buy", 10.01)
    assert cash(db) == 10000.0
    assert position(db, "AAPL") is None
    assert count(db, "trades") == 0
    assert count(db, "portfolio_snapshots") == 0


async def test_buy_exactly_all_cash(db, cache, source) -> None:
    cache.update("AAPL", 1000.0)
    await trade(db, cache, source, "AAPL", "buy", 10)
    assert cash(db) == 0.0


async def test_cash_rounded_to_cents(db, cache, source) -> None:
    cache.update("AAPL", 33.33)
    await trade(db, cache, source, "AAPL", "buy", 0.3333)  # 11.108889
    assert cash(db) == round(10000 - 11.108889, 2)


# --- sells ----------------------------------------------------------------


async def test_partial_sell_keeps_avg_cost_and_credits_cash(db, cache, source) -> None:
    cache.update("AAPL", 100.0)
    await trade(db, cache, source, "AAPL", "buy", 10)
    cache.update("AAPL", 120.0)
    result = await trade(db, cache, source, "AAPL", "sell", 4)

    assert dict(position(db, "AAPL")) == {"quantity": 6, "avg_cost": 100.0}
    assert cash(db) == 10000 - 1000 + 480
    assert result["trade"]["price"] == 120.0


async def test_sell_at_a_loss(db, cache, source) -> None:
    cache.update("AAPL", 100.0)
    await trade(db, cache, source, "AAPL", "buy", 10)
    cache.update("AAPL", 80.0)
    result = await trade(db, cache, source, "AAPL", "sell", 5)

    assert cash(db) == 9400.0
    held = result["portfolio"]["positions"][0]
    assert held["unrealized_pnl"] == -100.0
    assert held["unrealized_pnl_percent"] == -20.0
    assert result["portfolio"]["total_value"] == 9800.0


async def test_selling_full_position_deletes_row(db, cache, source) -> None:
    cache.update("AAPL", 100.0)
    await trade(db, cache, source, "AAPL", "buy", 2.5)
    result = await trade(db, cache, source, "AAPL", "sell", 2.5)
    assert position(db, "AAPL") is None
    assert result["portfolio"]["positions"] == []
    assert cash(db) == 10000.0


async def test_sell_within_tolerance_deletes_row(db, cache, source) -> None:
    cache.update("AAPL", 100.0)
    with db.transaction() as conn:  # a holding with float noise
        conn.execute(
            "INSERT INTO positions (user_id, ticker, quantity, avg_cost, updated_at) "
            "VALUES ('default', 'AAPL', 2.0000004, 100.0, 'x')"
        )
    await trade(db, cache, source, "AAPL", "sell", 2)
    assert position(db, "AAPL") is None


async def test_selling_more_than_owned_is_400(db, cache, source) -> None:
    cache.update("AAPL", 100.0)
    await trade(db, cache, source, "AAPL", "buy", 1)
    with pytest.raises(InvalidInputError, match="Insufficient shares"):
        await trade(db, cache, source, "AAPL", "sell", 1.0001)
    assert position(db, "AAPL")["quantity"] == 1


async def test_selling_unowned_is_400(db, cache, source) -> None:
    with pytest.raises(InvalidInputError, match="Insufficient shares"):
        await trade(db, cache, source, "MSFT", "sell", 1)


# --- prices, auto-add and the tracked set ---------------------------------


async def test_no_price_is_409(db, cache, source) -> None:
    cache.remove("AAPL")
    with pytest.raises(PriceUnavailableError, match="Price not yet available for AAPL") as info:
        await trade(db, cache, source, "AAPL", "buy", 1)
    assert info.value.status_code == 409
    assert cash(db) == 10000.0
    assert count(db, "trades") == 0


async def test_buying_unwatched_ticker_auto_adds_it(db, cache, source) -> None:
    result = await trade(db, cache, source, "PYPL", "buy", 1)  # simulator: priced on add
    assert "PYPL" in [entry["ticker"] for entry in list_watchlist(db)]
    assert "PYPL" in source.tickers
    assert result["trade"]["price"] == 100.0


async def test_buying_unwatched_ticker_in_massive_mode_409_until_priced(db, cache) -> None:
    massive = FakeSource(cache, auto_price=None)
    await massive.start(load_tracked_tickers(db))
    with pytest.raises(PriceUnavailableError):
        await execute_trade(db, cache, massive, "PYPL", "buy", 1)
    # It was still added to the watchlist and is tracked, awaiting the next poll.
    assert "PYPL" in [entry["ticker"] for entry in list_watchlist(db)]
    assert "PYPL" in massive.tickers

    cache.update("PYPL", 70.0)  # the next poll
    result = await execute_trade(db, cache, massive, "PYPL", "buy", 1)
    assert result["trade"]["price"] == 70.0


async def test_selling_unwatched_position_to_zero_stops_tracking(db, cache, source) -> None:
    await trade(db, cache, source, "PYPL", "buy", 3)  # auto-added
    await remove_from_watchlist(db, source, "PYPL")
    assert "PYPL" in source.tickers  # held: keeps streaming
    assert "PYPL" in cache

    await trade(db, cache, source, "PYPL", "sell", 1)
    assert "PYPL" in source.tickers  # still held

    await trade(db, cache, source, "PYPL", "sell", 2)
    assert "PYPL" not in source.tickers
    assert "PYPL" not in cache
    assert load_tracked_tickers(db) == sorted(source.tickers)


async def test_selling_watched_position_to_zero_keeps_tracking(db, cache, source) -> None:
    await trade(db, cache, source, "AAPL", "buy", 1)
    await trade(db, cache, source, "AAPL", "sell", 1)
    assert "AAPL" in source.tickers
    assert source.removed == []


async def test_trade_writes_snapshot_in_same_transaction(db, cache, source) -> None:
    cache.update("AAPL", 100.0)
    cache.update("MSFT", 50.0)
    await trade(db, cache, source, "MSFT", "buy", 10)
    cache.update("MSFT", 60.0)
    await trade(db, cache, source, "AAPL", "buy", 1)

    history = get_history(db)
    assert [s["total_value"] for s in history] == [10000.0, 10100.0]
    assert count(db, "trades") == 2


async def test_failure_mid_transaction_rolls_everything_back(db, cache, source, monkeypatch):
    from app.services import trading

    def boom(*args, **kwargs):
        raise RuntimeError("disk full")

    monkeypatch.setattr(trading, "insert_snapshot", boom)
    with pytest.raises(RuntimeError):
        await trade(db, cache, source, "AAPL", "buy", 1)
    assert cash(db) == 10000.0
    assert position(db, "AAPL") is None
    assert count(db, "trades") == 0


# --- portfolio valuation --------------------------------------------------


async def test_portfolio_valuation_and_rounding(db, cache, source) -> None:
    cache.update("AAPL", 190.5)
    await trade(db, cache, source, "AAPL", "buy", 10)
    cache.update("AAPL", 191.24)

    portfolio = get_portfolio(db, cache)
    assert portfolio == {
        "cash_balance": 8095.0,
        "positions_value": 1912.4,
        "total_value": 10007.4,
        "unrealized_pnl": 7.4,
        "positions": [
            {
                "ticker": "AAPL",
                "quantity": 10.0,
                "avg_cost": 190.5,
                "current_price": 191.24,
                "market_value": 1912.4,
                "unrealized_pnl": 7.4,
                "unrealized_pnl_percent": 0.39,
            }
        ],
    }


async def test_position_without_price_valued_at_avg_cost(db, cache, source) -> None:
    cache.update("AAPL", 150.0)
    await trade(db, cache, source, "AAPL", "buy", 2)
    cache.remove("AAPL")

    portfolio = get_portfolio(db, cache)
    held = portfolio["positions"][0]
    assert held["current_price"] is None
    assert held["market_value"] == 300.0
    assert held["unrealized_pnl"] == 0.0
    assert held["unrealized_pnl_percent"] == 0.0
    assert portfolio["total_value"] == 10000.0


def test_fresh_portfolio(db, cache) -> None:
    assert get_portfolio(db, cache) == {
        "cash_balance": 10000.0,
        "positions_value": 0.0,
        "total_value": 10000.0,
        "unrealized_pnl": 0.0,
        "positions": [],
    }


# --- watchlist ------------------------------------------------------------


async def test_add_to_watchlist_tracks_and_is_idempotent(db, cache, source) -> None:
    first = await add_to_watchlist(db, source, " pypl ")
    again = await add_to_watchlist(db, source, "PYPL")
    assert first == again
    assert first["ticker"] == "PYPL"
    assert [e["ticker"] for e in list_watchlist(db)][-1] == "PYPL"
    assert [e["ticker"] for e in list_watchlist(db)].count("PYPL") == 1
    assert "PYPL" in source.tickers and "PYPL" in cache


def test_watchlist_in_added_order(db) -> None:
    assert [e["ticker"] for e in list_watchlist(db)] == list(DEFAULT_WATCHLIST)


async def test_remove_unheld_ticker_stops_tracking(db, cache, source) -> None:
    await remove_from_watchlist(db, source, "nflx")
    assert "NFLX" not in [e["ticker"] for e in list_watchlist(db)]
    assert "NFLX" not in source.tickers
    assert "NFLX" not in cache


async def test_remove_held_ticker_keeps_streaming(db, cache, source) -> None:
    await trade(db, cache, source, "AAPL", "buy", 1)
    await remove_from_watchlist(db, source, "AAPL")
    assert "AAPL" not in [e["ticker"] for e in list_watchlist(db)]
    assert "AAPL" in source.tickers
    assert source.removed == []
    assert load_tracked_tickers(db) == sorted(source.tickers)


async def test_remove_missing_ticker_is_404(db, cache, source) -> None:
    with pytest.raises(NotFoundError, match="PYPL is not on the watchlist") as info:
        await remove_from_watchlist(db, source, "PYPL")
    assert info.value.status_code == 404
    assert source.removed == []


async def test_remove_invalid_ticker_is_400(db, cache, source) -> None:
    with pytest.raises(InvalidInputError):
        await remove_from_watchlist(db, source, "bad ticker")


# --- snapshots ------------------------------------------------------------


def test_history_limit_and_order(db, cache) -> None:
    for value in (10000.0, 10001.0, 10002.0):
        with db.transaction() as conn:
            conn.execute("UPDATE users_profile SET cash_balance = ?", (value,))
        record_snapshot(db, cache)

    assert [s["total_value"] for s in get_history(db)] == [10000.0, 10001.0, 10002.0]
    assert [s["total_value"] for s in get_history(db, limit=2)] == [10001.0, 10002.0]


async def test_snapshot_loop_records_periodically(db, cache) -> None:
    task = asyncio.create_task(snapshot_loop(db, cache, interval=0.01))
    try:
        for _ in range(200):
            await asyncio.sleep(0.01)
            if count(db, "portfolio_snapshots") >= 2:
                break
    finally:
        task.cancel()
    assert count(db, "portfolio_snapshots") >= 2
