"""``execute_trade``: the one implementation of the trade rules (PLAN.md §8).

Used by ``POST /api/portfolio/trade`` and by the LLM's auto-execution.

* ``side`` is ``"buy"`` or ``"sell"``; ``quantity`` > 0, rounded to 4 decimals.
* Fill price = current cache price; none -> 409 ``Price not yet available``.
* Buying an unwatched ticker adds it to the watchlist first (so it is tracked).
* Buy: ``quantity × price`` must not exceed cash (compared in cents); the new
  ``avg_cost`` is the weighted average of the old and new lots.
* Sell: ``quantity`` must not exceed the holding (1e-6 tolerance); ``avg_cost``
  is unchanged; a remainder below 1e-6 deletes the position row. Selling an
  unwatched position to zero stops tracking the ticker.
* Cash is rounded to cents. Cash, position, trade row and portfolio snapshot
  are written in one SQLite transaction.
"""

import math
import sqlite3

from app.db import DEFAULT_USER_ID, Database, new_id, utc_now_iso
from app.market import MarketDataSource, PriceCache
from app.services.errors import InvalidInputError, PriceUnavailableError
from app.services.portfolio import compute_portfolio, insert_snapshot, read_cash
from app.services.tickers import validate_ticker
from app.services.watchlist import add_to_watchlist, is_watched

SIDES = ("buy", "sell")
QUANTITY_DECIMALS = 4
QUANTITY_EPSILON = 1e-6


def validate_side(side: object) -> str:
    normalized = side.strip().lower() if isinstance(side, str) else side
    if normalized not in SIDES:
        raise InvalidInputError("Side must be 'buy' or 'sell'")
    return normalized


def validate_quantity(quantity: object) -> float:
    """A finite number > 0, rounded to 4 decimals (and still > 0 after rounding)."""
    if isinstance(quantity, bool) or not isinstance(quantity, int | float):
        raise InvalidInputError("Quantity must be a number")
    value = float(quantity)
    if not math.isfinite(value):
        raise InvalidInputError("Quantity must be a finite number")
    rounded = round(value, QUANTITY_DECIMALS)
    if rounded <= 0:
        raise InvalidInputError("Quantity must be greater than 0")
    return rounded


def _fmt_qty(quantity: float) -> str:
    return f"{quantity:.4f}".rstrip("0").rstrip(".")


async def execute_trade(
    db: Database,
    cache: PriceCache,
    source: MarketDataSource,
    ticker: str,
    side: str,
    quantity: float,
    user_id: str = DEFAULT_USER_ID,
) -> dict:
    """Execute a market order; returns ``{"trade": {...}, "portfolio": {...}}``.

    Raises ``InvalidInputError`` (400) or ``PriceUnavailableError`` (409).
    """
    ticker = validate_ticker(ticker)
    side = validate_side(side)
    quantity = validate_quantity(quantity)

    if side == "buy":
        with db.read() as conn:
            watched = is_watched(conn, ticker, user_id)
        if not watched:
            await add_to_watchlist(db, source, ticker, user_id)

    # Everything from reading the price to committing is synchronous, so no
    # other coroutine can move the price or the balances in between.
    with db.transaction() as conn:
        if side == "buy":
            price = _require_price(cache, ticker)
            _apply_buy(conn, ticker, quantity, price, user_id)
        else:
            held = _held_quantity(conn, ticker, user_id)
            if quantity > held + QUANTITY_EPSILON:
                raise InvalidInputError(
                    f"Insufficient shares: cannot sell {_fmt_qty(quantity)} {ticker}, "
                    f"holding {_fmt_qty(held)}"
                )
            price = _require_price(cache, ticker)
            _apply_sell(conn, ticker, quantity, price, held, user_id)

        trade = {
            "id": new_id(),
            "ticker": ticker,
            "side": side,
            "quantity": quantity,
            "price": price,
            "executed_at": utc_now_iso(),
        }
        conn.execute(
            "INSERT INTO trades (id, user_id, ticker, side, quantity, price, executed_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                trade["id"],
                user_id,
                ticker,
                side,
                quantity,
                price,
                trade["executed_at"],
            ),
        )
        portfolio = compute_portfolio(conn, cache, user_id)
        insert_snapshot(conn, portfolio["total_value"], user_id)
        stop_tracking = side == "sell" and not (
            is_watched(conn, ticker, user_id) or _held_quantity(conn, ticker, user_id) > 0
        )

    if stop_tracking:
        await source.remove_ticker(ticker)
        # The ticker left the cache; the reported portfolio never included it
        # (the position row is gone), so it needs no recomputation.
    return {"trade": trade, "portfolio": portfolio}


def _require_price(cache: PriceCache, ticker: str) -> float:
    price = cache.get_price(ticker)
    if price is None:
        raise PriceUnavailableError(f"Price not yet available for {ticker}")
    return price


def _held_quantity(conn: sqlite3.Connection, ticker: str, user_id: str) -> float:
    row = conn.execute(
        "SELECT quantity FROM positions WHERE user_id = ? AND ticker = ?", (user_id, ticker)
    ).fetchone()
    return 0.0 if row is None else float(row["quantity"])


def _set_cash(conn: sqlite3.Connection, cash: float, user_id: str) -> None:
    conn.execute(
        "UPDATE users_profile SET cash_balance = ? WHERE id = ?",
        (round(cash, 2) + 0.0, user_id),
    )


def _apply_buy(
    conn: sqlite3.Connection, ticker: str, quantity: float, price: float, user_id: str
) -> None:
    cash = read_cash(conn, user_id)
    cost = quantity * price
    if round(cost, 2) > round(cash, 2):
        raise InvalidInputError(
            f"Insufficient cash: buying {_fmt_qty(quantity)} {ticker} costs "
            f"${cost:,.2f}, cash is ${cash:,.2f}"
        )
    _set_cash(conn, max(cash - cost, 0.0), user_id)

    row = conn.execute(
        "SELECT quantity, avg_cost FROM positions WHERE user_id = ? AND ticker = ?",
        (user_id, ticker),
    ).fetchone()
    old_qty = 0.0 if row is None else float(row["quantity"])
    old_avg = 0.0 if row is None else float(row["avg_cost"])
    new_qty = old_qty + quantity
    new_avg = (old_qty * old_avg + quantity * price) / new_qty
    conn.execute(
        "INSERT INTO positions (user_id, ticker, quantity, avg_cost, updated_at) "
        "VALUES (?, ?, ?, ?, ?) "
        "ON CONFLICT (user_id, ticker) DO UPDATE SET "
        "quantity = excluded.quantity, avg_cost = excluded.avg_cost, "
        "updated_at = excluded.updated_at",
        (user_id, ticker, round(new_qty, 8), new_avg, utc_now_iso()),
    )


def _apply_sell(
    conn: sqlite3.Connection,
    ticker: str,
    quantity: float,
    price: float,
    held: float,
    user_id: str,
) -> None:
    cash = read_cash(conn, user_id)
    _set_cash(conn, cash + quantity * price, user_id)
    remaining = held - quantity
    if remaining < QUANTITY_EPSILON:
        conn.execute("DELETE FROM positions WHERE user_id = ? AND ticker = ?", (user_id, ticker))
    else:
        conn.execute(
            "UPDATE positions SET quantity = ?, updated_at = ? WHERE user_id = ? AND ticker = ?",
            (round(remaining, 8), utc_now_iso(), user_id, ticker),
        )
