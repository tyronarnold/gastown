"""Market data subsystem: price cache, simulator and Massive poller.

See planning/MARKET_INTERFACE.md for the contract.
"""

from app.market.cache import PriceCache, normalize_ticker
from app.market.factory import create_market_data_source
from app.market.interface import MarketDataSource
from app.market.massive_client import MassiveDataSource, parse_snapshot
from app.market.models import PriceUpdate
from app.market.simulator import GBMSimulator, SimulatorDataSource

# The default watchlist (PLAN.md §7), in display order.
DEFAULT_TICKERS: tuple[str, ...] = (
    "AAPL", "GOOGL", "MSFT", "AMZN", "TSLA", "NVDA",
    "META", "JPM", "V", "NFLX", "ANT", "COHU",
)  # fmt: skip

__all__ = [
    "DEFAULT_TICKERS",
    "GBMSimulator",
    "MarketDataSource",
    "MassiveDataSource",
    "PriceCache",
    "PriceUpdate",
    "SimulatorDataSource",
    "create_market_data_source",
    "normalize_ticker",
    "parse_snapshot",
]
