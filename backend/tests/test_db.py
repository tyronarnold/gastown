import sqlite3
from datetime import datetime

import pytest

from app.db import (
    DEFAULT_DB_PATH,
    DEFAULT_WATCHLIST,
    TABLES,
    Database,
    init_db,
    new_id,
    resolve_db_path,
    utc_now_iso,
)


@pytest.fixture
def db_path(tmp_path, monkeypatch):
    path = tmp_path / "nested" / "dir" / "test.db"
    monkeypatch.setenv("DB_PATH", str(path))
    return path


def _open(path):
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    return conn


def _dump(path):
    conn = _open(path)
    try:
        return {
            table: [
                tuple(r) for r in conn.execute(f"SELECT * FROM {table} ORDER BY 1, 2")
            ]
            for table in TABLES
        }
    finally:
        conn.close()


def test_fresh_init_creates_schema_and_seed(db_path):
    assert not db_path.parent.exists()

    returned = init_db()

    assert returned == db_path
    assert db_path.exists()
    conn = _open(db_path)
    try:
        tables = {
            r["name"]
            for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
        assert set(TABLES) <= tables

        users = conn.execute("SELECT * FROM users_profile").fetchall()
        assert [(u["id"], u["cash_balance"]) for u in users] == [("default", 10000.0)]
        datetime.fromisoformat(users[0]["created_at"])

        rows = conn.execute("SELECT user_id, ticker FROM watchlist").fetchall()
        assert sorted(r["ticker"] for r in rows) == sorted(DEFAULT_WATCHLIST)
        assert len(DEFAULT_WATCHLIST) == 12
        assert {r["user_id"] for r in rows} == {"default"}

        for table in ("positions", "trades", "portfolio_snapshots", "chat_messages"):
            assert conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 0
    finally:
        conn.close()


def test_second_init_is_noop(db_path):
    init_db()
    before = _dump(db_path)
    init_db()
    assert _dump(db_path) == before


def test_init_does_not_reseed_removed_tickers_or_reset_cash(db_path):
    init_db()
    conn = _open(db_path)
    with conn:
        conn.execute("DELETE FROM watchlist WHERE ticker = 'AAPL'")
        conn.execute("UPDATE users_profile SET cash_balance = 42.0")
    conn.close()

    init_db()

    conn = _open(db_path)
    try:
        tickers = {r[0] for r in conn.execute("SELECT ticker FROM watchlist")}
        assert "AAPL" not in tickers
        assert len(tickers) == 11
        assert (
            conn.execute("SELECT cash_balance FROM users_profile").fetchone()[0] == 42.0
        )
    finally:
        conn.close()


def test_explicit_path_overrides_env(tmp_path, db_path):
    other = tmp_path / "explicit.db"
    assert init_db(other) == other
    assert other.exists()
    assert not db_path.exists()


def test_resolve_db_path_default(monkeypatch):
    monkeypatch.delenv("DB_PATH", raising=False)
    assert resolve_db_path() == DEFAULT_DB_PATH
    assert DEFAULT_DB_PATH.parent.name == "db"
    assert (DEFAULT_DB_PATH.parent.parent / "backend").is_dir()
    monkeypatch.setenv("DB_PATH", "  ")
    assert resolve_db_path() == DEFAULT_DB_PATH


def test_schema_defaults_and_composite_keys(db_path):
    init_db()
    db = Database()
    try:
        now = utc_now_iso()
        with db.transaction() as conn:
            conn.execute(
                "INSERT INTO positions (ticker, quantity, avg_cost, updated_at) "
                "VALUES ('AAPL', 1.5, 190.0, ?)",
                (now,),
            )
            conn.execute(
                "INSERT INTO positions (ticker, quantity, avg_cost, updated_at) "
                "VALUES ('AAPL', 2.0, 195.0, ?) "
                "ON CONFLICT(user_id, ticker) DO UPDATE SET "
                "quantity = excluded.quantity, avg_cost = excluded.avg_cost",
                (now,),
            )
        row = db.fetchone("SELECT * FROM positions")
        assert (row["user_id"], row["quantity"], row["avg_cost"]) == (
            "default",
            2.0,
            195.0,
        )

        with pytest.raises(sqlite3.IntegrityError), db.transaction() as conn:
            conn.execute(
                "INSERT INTO watchlist (ticker, added_at) VALUES ('MSFT', ?)", (now,)
            )
        with pytest.raises(sqlite3.IntegrityError), db.transaction() as conn:
            conn.execute(
                "INSERT INTO trades (id, ticker, side, quantity, price, executed_at) "
                "VALUES (?, 'AAPL', 'hold', 1, 1, ?)",
                (new_id(), now),
            )
    finally:
        db.close()


def test_transaction_rolls_back_on_error(db_path):
    init_db()
    db = Database()
    try:
        with pytest.raises(RuntimeError), db.transaction() as conn:
            conn.execute("UPDATE users_profile SET cash_balance = 0")
            with db.transaction() as inner:  # nested joins the outer transaction
                inner.execute("DELETE FROM watchlist")
            raise RuntimeError("boom")
        assert db.fetchone("SELECT cash_balance FROM users_profile")[0] == 10000.0
        assert len(db.fetchall("SELECT * FROM watchlist")) == 12
    finally:
        db.close()


async def test_database_usable_from_async_and_threads(db_path):
    import asyncio

    init_db()
    db = Database()
    try:

        def insert_snapshot(value: float) -> None:
            with db.transaction() as conn:
                conn.execute(
                    "INSERT INTO portfolio_snapshots (id, total_value, recorded_at) "
                    "VALUES (?, ?, ?)",
                    (new_id(), value, utc_now_iso()),
                )

        await asyncio.gather(
            *(asyncio.to_thread(insert_snapshot, float(i)) for i in range(20))
        )
        insert_snapshot(99.0)
        assert db.fetchone("SELECT COUNT(*) FROM portfolio_snapshots")[0] == 21
    finally:
        db.close()
