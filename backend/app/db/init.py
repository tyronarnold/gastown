"""Database initialization: create schema and seed defaults (idempotent)."""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path

from app.db.connection import connect, resolve_db_path, utc_now_iso
from app.db.schema import (
    DEFAULT_CASH_BALANCE,
    DEFAULT_USER_ID,
    DEFAULT_WATCHLIST,
    SCHEMA_SQL,
)


def init_db(db_path: str | os.PathLike[str] | None = None) -> Path:
    """Create the schema and seed default data if missing; return the DB path.

    Safe to call on every startup. The default user and the default watchlist
    are seeded together, only when the default user does not exist yet, so a
    user who later removes tickers does not get them back on restart.
    """
    path = resolve_db_path(db_path)
    conn = connect(path)
    try:
        conn.executescript(SCHEMA_SQL)
        _seed(conn)
    finally:
        conn.close()
    return path


def _seed(conn: sqlite3.Connection) -> None:
    conn.execute("BEGIN IMMEDIATE")
    try:
        now = utc_now_iso()
        created = conn.execute(
            "INSERT OR IGNORE INTO users_profile (id, cash_balance, created_at) "
            "VALUES (?, ?, ?)",
            (DEFAULT_USER_ID, DEFAULT_CASH_BALANCE, now),
        ).rowcount
        if created:
            conn.executemany(
                "INSERT OR IGNORE INTO watchlist (user_id, ticker, added_at) "
                "VALUES (?, ?, ?)",
                [(DEFAULT_USER_ID, ticker, now) for ticker in DEFAULT_WATCHLIST],
            )
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    conn.execute("COMMIT")
