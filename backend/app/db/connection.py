"""SQLite connection helper for use from async FastAPI code.

Choice: the stdlib ``sqlite3`` module (no extra dependency) rather than
``aiosqlite``. Every query this app runs is a sub-millisecond operation on a
small local file, so running them directly on the event loop is cheaper than
hopping to a worker thread per call.

``Database`` owns one connection opened with ``check_same_thread=False`` so it
can be shared by the event loop and any ``asyncio.to_thread`` / background
workers. Access is serialized by a re-entrant lock: hold it only for the
duration of a ``with db.transaction():`` block, and never ``await`` inside that
block (the lock is a thread lock, not an asyncio lock).

The connection runs in autocommit mode (``isolation_level=None``); the
``transaction()`` context manager issues ``BEGIN IMMEDIATE`` / ``COMMIT`` and
rolls back on any exception.
"""

from __future__ import annotations

import os
import sqlite3
import threading
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

# backend/app/db/connection.py -> parents[3] is the project root.
PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_DB_PATH = PROJECT_ROOT / "db" / "finally.db"


def resolve_db_path(db_path: str | os.PathLike[str] | None = None) -> Path:
    """Return the SQLite path: explicit argument, else ``$DB_PATH``, else the default."""
    if db_path is None:
        env_value = os.environ.get("DB_PATH", "").strip()
        db_path = env_value or DEFAULT_DB_PATH
    return Path(db_path).expanduser()


def utc_now_iso() -> str:
    """Current UTC time as an ISO 8601 string (the format used in every table)."""
    return datetime.now(UTC).isoformat()


def new_id() -> str:
    """A new UUID4 string for ``id`` primary keys."""
    return str(uuid.uuid4())


def connect(db_path: str | os.PathLike[str] | None = None) -> sqlite3.Connection:
    """Open a configured connection, creating the parent directory if needed."""
    path = resolve_db_path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 5000")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


class Database:
    """A shared SQLite connection with a lock-guarded transaction context manager."""

    def __init__(self, db_path: str | os.PathLike[str] | None = None) -> None:
        self.path = resolve_db_path(db_path)
        self._conn = connect(self.path)
        self._lock = threading.RLock()

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Run a block atomically: commit on success, roll back on exception.

        Nested use on the same thread joins the outer transaction.
        """
        with self._lock:
            if self._conn.in_transaction:
                yield self._conn
                return
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                yield self._conn
            except BaseException:
                self._conn.execute("ROLLBACK")
                raise
            else:
                self._conn.execute("COMMIT")

    @contextmanager
    def read(self) -> Iterator[sqlite3.Connection]:
        """Hold the lock for several reads that must see one consistent state.

        No transaction is opened; inside a ``transaction()`` block on the same
        thread this simply yields the same connection.
        """
        with self._lock:
            yield self._conn

    def fetchone(self, sql: str, params: tuple | dict = ()) -> sqlite3.Row | None:
        with self._lock:
            return self._conn.execute(sql, params).fetchone()

    def fetchall(self, sql: str, params: tuple | dict = ()) -> list[sqlite3.Row]:
        with self._lock:
            return self._conn.execute(sql, params).fetchall()

    def close(self) -> None:
        with self._lock:
            self._conn.close()
