"""Portfolio valuation and snapshots (PLAN.md §7, §8).

Valuation uses the live price cache; a position with no price yet is valued at
its average cost and reported with ``current_price: null``. Every money value
in a response is rounded to 2 decimals; unrealized P&L percent is versus
average cost, in percent.
"""

import asyncio
import logging
import sqlite3

from app.db import DEFAULT_USER_ID, Database, new_id, utc_now_iso
from app.market import PriceCache

logger = logging.getLogger(__name__)

SNAPSHOT_INTERVAL_SECONDS = 30.0
DEFAULT_HISTORY_LIMIT = 500


def _money(value: float) -> float:
    # ``+ 0.0`` turns a rounded -0.0 into 0.0.
    return round(value, 2) + 0.0


def read_cash(conn: sqlite3.Connection, user_id: str = DEFAULT_USER_ID) -> float:
    row = conn.execute("SELECT cash_balance FROM users_profile WHERE id = ?", (user_id,)).fetchone()
    if row is None:
        raise LookupError(f"No user profile {user_id!r}")
    return float(row["cash_balance"])


def compute_portfolio(
    conn: sqlite3.Connection, cache: PriceCache, user_id: str = DEFAULT_USER_ID
) -> dict:
    """The ``GET /api/portfolio`` body, from the rows visible on ``conn``.

    Takes a connection so a trade can value the portfolio inside its own
    transaction, before committing.
    """
    cash = read_cash(conn, user_id)
    rows = conn.execute(
        "SELECT ticker, quantity, avg_cost FROM positions "
        "WHERE user_id = ? AND quantity > 0 ORDER BY ticker",
        (user_id,),
    ).fetchall()

    positions = []
    positions_value = 0.0
    unrealized_total = 0.0
    for row in rows:
        quantity = float(row["quantity"])
        avg_cost = float(row["avg_cost"])
        price = cache.get_price(row["ticker"])
        mark = avg_cost if price is None else price
        market_value = quantity * mark
        unrealized = (mark - avg_cost) * quantity
        percent = (mark - avg_cost) / avg_cost * 100 if avg_cost else 0.0
        positions_value += market_value
        unrealized_total += unrealized
        positions.append(
            {
                "ticker": row["ticker"],
                "quantity": quantity,
                "avg_cost": _money(avg_cost),
                "current_price": price,
                "market_value": _money(market_value),
                "unrealized_pnl": _money(unrealized),
                "unrealized_pnl_percent": _money(percent),
            }
        )

    return {
        "cash_balance": _money(cash),
        "positions_value": _money(positions_value),
        "total_value": _money(cash + positions_value),
        "unrealized_pnl": _money(unrealized_total),
        "positions": positions,
    }


def get_portfolio(db: Database, cache: PriceCache, user_id: str = DEFAULT_USER_ID) -> dict:
    """Current cash, positions, total value and unrealized P&L."""
    with db.read() as conn:
        return compute_portfolio(conn, cache, user_id)


def insert_snapshot(
    conn: sqlite3.Connection, total_value: float, user_id: str = DEFAULT_USER_ID
) -> dict:
    """Append one ``portfolio_snapshots`` row on ``conn`` (caller owns the transaction)."""
    snapshot = {"total_value": _money(total_value), "recorded_at": utc_now_iso()}
    conn.execute(
        "INSERT INTO portfolio_snapshots (id, user_id, total_value, recorded_at) "
        "VALUES (?, ?, ?, ?)",
        (new_id(), user_id, snapshot["total_value"], snapshot["recorded_at"]),
    )
    return snapshot


def record_snapshot(db: Database, cache: PriceCache, user_id: str = DEFAULT_USER_ID) -> dict:
    """Value the portfolio now and store a snapshot; returns ``{total_value, recorded_at}``."""
    with db.transaction() as conn:
        total = compute_portfolio(conn, cache, user_id)["total_value"]
        return insert_snapshot(conn, total, user_id)


def get_history(
    db: Database, limit: int = DEFAULT_HISTORY_LIMIT, user_id: str = DEFAULT_USER_ID
) -> list[dict]:
    """The most recent ``limit`` snapshots, in ascending time order."""
    rows = db.fetchall(
        "SELECT total_value, recorded_at FROM portfolio_snapshots WHERE user_id = ? "
        "ORDER BY recorded_at DESC, rowid DESC LIMIT ?",
        (user_id, limit),
    )
    return [
        {"total_value": _money(row["total_value"]), "recorded_at": row["recorded_at"]}
        for row in reversed(rows)
    ]


async def snapshot_loop(
    db: Database,
    cache: PriceCache,
    interval: float = SNAPSHOT_INTERVAL_SECONDS,
    user_id: str = DEFAULT_USER_ID,
) -> None:
    """Record a snapshot every ``interval`` seconds until cancelled."""
    while True:
        await asyncio.sleep(interval)
        try:
            record_snapshot(db, cache, user_id)
        except Exception:  # one failed snapshot must not stop the loop
            logger.exception("Portfolio snapshot failed")
