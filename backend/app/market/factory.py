"""Choose the market data source from the environment (PLAN.md §5)."""

import logging
import os

from app.market.cache import PriceCache
from app.market.interface import MarketDataSource
from app.market.massive_client import DEFAULT_POLL_SECONDS, MassiveDataSource
from app.market.simulator import SimulatorDataSource

logger = logging.getLogger(__name__)


def _poll_seconds() -> float:
    raw = os.getenv("MASSIVE_POLL_SECONDS", "").strip()
    if not raw:
        return DEFAULT_POLL_SECONDS
    try:
        value = float(raw)
    except ValueError:
        logger.warning("Invalid MASSIVE_POLL_SECONDS=%r; using %s", raw, DEFAULT_POLL_SECONDS)
        return DEFAULT_POLL_SECONDS
    if value <= 0:
        logger.warning("MASSIVE_POLL_SECONDS must be > 0; using %s", DEFAULT_POLL_SECONDS)
        return DEFAULT_POLL_SECONDS
    return value


def create_market_data_source(cache: PriceCache) -> MarketDataSource:
    """``MASSIVE_API_KEY`` non-empty -> Massive poller, otherwise the simulator.

    The source is returned unstarted; call ``await source.start(tickers)``.
    """
    api_key = os.getenv("MASSIVE_API_KEY", "").strip()
    if api_key:
        poll_seconds = _poll_seconds()
        logger.info("Market data: Massive REST API, polling every %ss", poll_seconds)
        return MassiveDataSource(cache, api_key=api_key, poll_seconds=poll_seconds)
    logger.info("Market data: built-in simulator")
    return SimulatorDataSource(cache)
