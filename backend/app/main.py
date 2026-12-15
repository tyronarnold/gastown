"""FastAPI application entry point.

Run locally with: ``uv run uvicorn app.main:app --reload``

Startup order (PLAN.md §3), all done once in ``lifespan``:

1. ``init_db()``: create the schema and seed defaults if missing
2. tracked ticker set = watchlist ∪ open positions
3. ``PriceCache`` + market data source started with the tracked set
4. portfolio snapshots (``start_snapshot_loop``; filled in by the portfolio task)
5. API routers, then the static frontend mounted at ``/`` last (``create_app``)

Shared services live on ``app.state`` (``db``, ``price_cache``,
``market_source``, ``snapshot_task``); routes reach them via
``app.dependencies``.
"""

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from dotenv import find_dotenv, load_dotenv
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.db import DEFAULT_USER_ID, Database, init_db
from app.market import PriceCache, create_market_data_source
from app.routes import ROUTERS

# Load the project-root .env in local development (find_dotenv searches upward
# from this file). In the container there is no .env, so this is a no-op.
load_dotenv(find_dotenv())

logger = logging.getLogger(__name__)

# The static Next.js export: backend/static locally, /app/static in the container
# (the Dockerfile copies the frontend's out/ there). Resolved from this file, not
# the working directory, so it is found however uvicorn is launched.
STATIC_DIR = Path(__file__).resolve().parents[1] / "static"


def load_tracked_tickers(db: Database, user_id: str = DEFAULT_USER_ID) -> list[str]:
    """Watchlist tickers ∪ tickers with an open position, sorted (PLAN.md §6)."""
    rows = db.fetchall(
        "SELECT ticker FROM watchlist WHERE user_id = ? "
        "UNION SELECT ticker FROM positions WHERE user_id = ? AND quantity > 0 "
        "ORDER BY ticker",
        (user_id, user_id),
    )
    return [row["ticker"] for row in rows]


async def start_snapshot_loop(app: FastAPI) -> asyncio.Task[None] | None:
    """PLACEHOLDER for the portfolio task (gt-f8b.5), PLAN.md §3 step 4.

    It should record an initial portfolio snapshot, then start the 30-second
    snapshot loop and return its task; the lifespan cancels that task on
    shutdown. Until then it does nothing.
    """
    return None


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    db = Database(init_db())
    app.state.db = db
    try:
        tickers = load_tracked_tickers(db)
        cache = PriceCache()
        source = create_market_data_source(cache)
        app.state.price_cache = cache
        app.state.market_source = source
        app.state.snapshot_task = None
        try:
            await source.start(tickers)
            logger.info("Tracking %d tickers: %s", len(tickers), ", ".join(tickers))
            app.state.snapshot_task = await start_snapshot_loop(app)
            try:
                yield
            finally:
                await _cancel(app.state.snapshot_task)
        finally:
            await source.stop()
    finally:
        db.close()


async def _cancel(task: asyncio.Task[None] | None) -> None:
    if task is None:
        return
    task.cancel()
    with suppress(asyncio.CancelledError):
        await task


def create_app(static_dir: Path | None = STATIC_DIR) -> FastAPI:
    """Build the app: API routers first, then static files at ``/`` if present.

    The static mount comes last so it can never shadow ``/api/*``. It is
    skipped when the directory does not exist (local backend-only runs, tests).
    """
    application = FastAPI(title="FinAlly", lifespan=lifespan)
    for router in ROUTERS:
        application.include_router(router)
    if static_dir is not None and static_dir.is_dir():
        application.mount("/", StaticFiles(directory=static_dir, html=True), name="static")
    else:
        logger.info("No static frontend at %s; serving the API only", static_dir)
    return application


app = create_app()
