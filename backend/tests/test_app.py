"""App lifespan wiring and static mount (PLAN.md §3, §11)."""

import os
import sqlite3

import pytest
from fastapi.testclient import TestClient

from app.db import DEFAULT_WATCHLIST, Database, init_db, utc_now_iso
from app.main import create_app, load_tracked_tickers
from app.market import PriceCache, SimulatorDataSource


def _add_position(ticker: str, quantity: float = 5) -> None:
    db = Database(init_db())
    try:
        with db.transaction() as conn:
            conn.execute(
                "INSERT INTO positions (user_id, ticker, quantity, avg_cost, updated_at) "
                "VALUES ('default', ?, ?, 100.0, ?)",
                (ticker, quantity, utc_now_iso()),
            )
    finally:
        db.close()


def _remove_from_watchlist(ticker: str) -> None:
    db = Database(init_db())
    try:
        with db.transaction() as conn:
            conn.execute("DELETE FROM watchlist WHERE ticker = ?", (ticker,))
    finally:
        db.close()


def test_lifespan_initializes_db_and_shared_services() -> None:
    app = create_app(static_dir=None)
    with TestClient(app):
        assert isinstance(app.state.db, Database)
        assert str(app.state.db.path) == os.environ["DB_PATH"]
        assert isinstance(app.state.price_cache, PriceCache)
        assert isinstance(app.state.market_source, SimulatorDataSource)
        task = app.state.snapshot_task
        assert task is not None and not task.done()
        assert app.state.market_source.get_tickers() == sorted(DEFAULT_WATCHLIST)
        # The simulator prices every tracked ticker right away.
        assert set(app.state.price_cache.get_all()) == set(DEFAULT_WATCHLIST)


def test_tracked_set_is_watchlist_union_open_positions() -> None:
    _add_position("PLTR")  # held, not watched
    _remove_from_watchlist("AAPL")
    _add_position("AAPL")  # held, removed from the watchlist: must keep streaming
    _remove_from_watchlist("NFLX")  # neither held nor watched
    _add_position("ZERO", quantity=0)  # not an open position

    expected = sorted((set(DEFAULT_WATCHLIST) - {"NFLX"}) | {"PLTR"})
    app = create_app(static_dir=None)
    with TestClient(app):
        assert load_tracked_tickers(app.state.db) == expected
        assert app.state.market_source.get_tickers() == expected


def test_startup_records_initial_snapshot() -> None:
    app = create_app(static_dir=None)
    with TestClient(app) as client:
        snapshots = client.get("/api/portfolio/history").json()["snapshots"]
    assert len(snapshots) == 1
    assert snapshots[0]["total_value"] == 10000.0


def test_shutdown_stops_source_and_snapshots_and_closes_db() -> None:
    app = create_app(static_dir=None)
    with TestClient(app):
        source = app.state.market_source
        db = app.state.db
        snapshot_task = app.state.snapshot_task
        assert source._task is not None and not source._task.done()
    assert source._task is None
    assert snapshot_task.cancelled()
    with pytest.raises(sqlite3.ProgrammingError, match="closed"):
        db.fetchone("SELECT 1")


def test_health_works_with_static_mounted(tmp_path) -> None:
    static = tmp_path / "static"
    static.mkdir()
    (static / "index.html").write_text("<h1>FinAlly</h1>")
    with TestClient(create_app(static_dir=static)) as client:
        response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_static_mount_serves_index_and_does_not_shadow_api(tmp_path) -> None:
    static = tmp_path / "static"
    (static / "api" / "stream").mkdir(parents=True)
    (static / "index.html").write_text("<h1>FinAlly</h1>")
    # Files that would win if the static mount were registered before the API.
    # (/api/stream/prices against this layout is covered in test_stream.py.)
    (static / "api" / "health").write_text("shadowed")
    (static / "api" / "stream" / "prices").write_text("shadowed")

    app = create_app(static_dir=static)
    assert app.router.routes[-1].name == "static"  # mounted last
    with TestClient(app) as client:
        index = client.get("/")
        health = client.get("/api/health")

    assert index.status_code == 200
    assert "FinAlly" in index.text
    assert health.json() == {"status": "ok"}


def test_no_static_dir_means_no_mount(tmp_path) -> None:
    app = create_app(static_dir=tmp_path / "missing")
    assert all(getattr(r, "name", None) != "static" for r in app.router.routes)
    with TestClient(app) as client:
        assert client.get("/").status_code == 404
        assert client.get("/api/health").status_code == 200
