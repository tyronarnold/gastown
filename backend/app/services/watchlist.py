"""Watchlist services, shared by the watchlist routes and the LLM (PLAN.md §3, §6, §8).

Both keep the market data source's tracked set (watchlist ∪ open positions)
in sync: adding always tracks the ticker; removing stops tracking it only when
no position is held.
"""

import sqlite3

from app.db import DEFAULT_USER_ID, Database, utc_now_iso
from app.market import MarketDataSource
from app.services.errors import NotFoundError
from app.services.tickers import validate_ticker


def list_watchlist(db: Database, user_id: str = DEFAULT_USER_ID) -> list[dict[str, str]]:
    """Watchlist entries in the order they were added."""
    rows = db.fetchall(
        "SELECT ticker, added_at FROM watchlist WHERE user_id = ? ORDER BY added_at, rowid",
        (user_id,),
    )
    return [{"ticker": row["ticker"], "added_at": row["added_at"]} for row in rows]


def is_watched(conn: sqlite3.Connection, ticker: str, user_id: str = DEFAULT_USER_ID) -> bool:
    row = conn.execute(
        "SELECT 1 FROM watchlist WHERE user_id = ? AND ticker = ?", (user_id, ticker)
    ).fetchone()
    return row is not None


def has_position(conn: sqlite3.Connection, ticker: str, user_id: str = DEFAULT_USER_ID) -> bool:
    row = conn.execute(
        "SELECT 1 FROM positions WHERE user_id = ? AND ticker = ? AND quantity > 0",
        (user_id, ticker),
    ).fetchone()
    return row is not None


async def add_to_watchlist(
    db: Database,
    source: MarketDataSource,
    ticker: str,
    user_id: str = DEFAULT_USER_ID,
) -> dict[str, str]:
    """Add ``ticker`` (validated) and start tracking it. Idempotent.

    Adding a ticker already present returns the existing entry unchanged.
    """
    ticker = validate_ticker(ticker)
    with db.transaction() as conn:
        conn.execute(
            "INSERT INTO watchlist (user_id, ticker, added_at) VALUES (?, ?, ?) "
            "ON CONFLICT (user_id, ticker) DO NOTHING",
            (user_id, ticker, utc_now_iso()),
        )
        row = conn.execute(
            "SELECT ticker, added_at FROM watchlist WHERE user_id = ? AND ticker = ?",
            (user_id, ticker),
        ).fetchone()
    # No-op when already tracked (e.g. held, or already on the watchlist).
    await source.add_ticker(ticker)
    return {"ticker": row["ticker"], "added_at": row["added_at"]}


async def remove_from_watchlist(
    db: Database,
    source: MarketDataSource,
    ticker: str,
    user_id: str = DEFAULT_USER_ID,
) -> None:
    """Remove ``ticker``; stop tracking it only if no position is held.

    Raises ``NotFoundError`` (404) when it is not on the watchlist.
    """
    ticker = validate_ticker(ticker)
    with db.transaction() as conn:
        deleted = conn.execute(
            "DELETE FROM watchlist WHERE user_id = ? AND ticker = ?", (user_id, ticker)
        ).rowcount
        held = has_position(conn, ticker, user_id)
    if not deleted:
        raise NotFoundError(f"{ticker} is not on the watchlist")
    if not held:
        await source.remove_ticker(ticker)
