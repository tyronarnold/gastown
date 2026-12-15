"""Database schema, seed data and initialization (planning/PLAN.md §7).

Typical startup use (wired in by the app lifespan)::

    path = init_db()          # honors $DB_PATH, default <project root>/db/finally.db
    db = Database(path)
    with db.transaction() as conn:
        conn.execute(...)
"""

from app.db.connection import (
    DEFAULT_DB_PATH,
    Database,
    connect,
    new_id,
    resolve_db_path,
    utc_now_iso,
)
from app.db.init import init_db
from app.db.schema import (
    DEFAULT_CASH_BALANCE,
    DEFAULT_USER_ID,
    DEFAULT_WATCHLIST,
    SCHEMA_SQL,
    TABLES,
)

__all__ = [
    "DEFAULT_CASH_BALANCE",
    "DEFAULT_DB_PATH",
    "DEFAULT_USER_ID",
    "DEFAULT_WATCHLIST",
    "SCHEMA_SQL",
    "TABLES",
    "Database",
    "connect",
    "init_db",
    "new_id",
    "resolve_db_path",
    "utc_now_iso",
]
