"""Price data model shared by every market data source and the SSE stream."""

from dataclasses import dataclass
from typing import Literal

Direction = Literal["up", "down", "flat"]


def _pct(numerator: float, denominator: float) -> float:
    """Percentage ``numerator / denominator * 100``, 0.0 for a zero denominator."""
    if denominator == 0:
        return 0.0
    return round(numerator / denominator * 100, 4)


@dataclass(frozen=True, slots=True)
class PriceUpdate:
    """The cached state of one ticker at one moment.

    ``change`` / ``change_percent`` / ``direction`` are tick-to-tick (they drive
    the UI flash animation). ``day_change_percent`` is measured from
    ``reference_price`` (it drives the watchlist "change %" column).
    """

    ticker: str
    price: float
    previous_price: float
    reference_price: float
    timestamp: float  # Unix seconds

    @property
    def change(self) -> float:
        return round(self.price - self.previous_price, 4)

    @property
    def change_percent(self) -> float:
        return _pct(self.price - self.previous_price, self.previous_price)

    @property
    def direction(self) -> Direction:
        if self.price > self.previous_price:
            return "up"
        if self.price < self.previous_price:
            return "down"
        return "flat"

    @property
    def day_change_percent(self) -> float:
        return _pct(self.price - self.reference_price, self.reference_price)

    def to_dict(self) -> dict[str, str | float]:
        """The per-ticker object of the ``/api/stream/prices`` payload (PLAN.md §6)."""
        return {
            "ticker": self.ticker,
            "price": self.price,
            "previous_price": self.previous_price,
            "reference_price": self.reference_price,
            "timestamp": self.timestamp,
            "change": self.change,
            "change_percent": self.change_percent,
            "day_change_percent": self.day_change_percent,
            "direction": self.direction,
        }
