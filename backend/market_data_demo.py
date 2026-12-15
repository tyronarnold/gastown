"""Live terminal view of the market data subsystem (development aid).

    cd backend && uv run python market_data_demo.py [--seconds N] [TICKER ...]

Uses the same factory as the app: the simulator by default, or Massive when
MASSIVE_API_KEY is set (in the environment or the project-root .env).
Requires the ``dev`` dependency group (``rich``). Ctrl+C to quit.
"""

import argparse
import asyncio
import contextlib

from dotenv import find_dotenv, load_dotenv
from rich.console import Console
from rich.live import Live
from rich.table import Table

from app.market import DEFAULT_TICKERS, PriceCache, create_market_data_source

ARROWS = {"up": "[green]▲[/]", "down": "[red]▼[/]", "flat": "[dim]·[/]"}


def _signed(value: float, suffix: str = "") -> str:
    color = "green" if value > 0 else "red" if value < 0 else "dim"
    return f"[{color}]{value:+.2f}{suffix}[/]"


def render(cache: PriceCache, tickers: list[str], source_name: str) -> Table:
    table = Table(title=f"FinAlly market data — {source_name} (cache v{cache.version})")
    for column in ("Ticker", "Price", "", "Tick Δ", "Day %", "Reference"):
        table.add_column(column, justify="left" if column == "Ticker" else "right")
    for ticker in tickers:
        entry = cache.get(ticker)
        if entry is None:
            table.add_row(ticker, "—", "", "", "", "")
            continue
        table.add_row(
            ticker,
            f"{entry.price:,.2f}",
            ARROWS[entry.direction],
            _signed(entry.change),
            _signed(entry.day_change_percent, "%"),
            f"{entry.reference_price:,.2f}",
        )
    return table


async def main(tickers: list[str], seconds: float | None) -> None:
    cache = PriceCache()
    source = create_market_data_source(cache)
    await source.start(tickers)
    loop = asyncio.get_running_loop()
    deadline = None if seconds is None else loop.time() + seconds
    name = type(source).__name__
    try:
        with Live(render(cache, tickers, name), console=Console(), refresh_per_second=4) as live:
            while deadline is None or loop.time() < deadline:
                await asyncio.sleep(0.25)
                live.update(render(cache, tickers, name))
    finally:
        await source.stop()


if __name__ == "__main__":
    load_dotenv(find_dotenv())
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("tickers", nargs="*", help="tickers to track (default: the watchlist)")
    parser.add_argument("--seconds", type=float, help="exit after this many seconds")
    args = parser.parse_args()
    chosen = [t.upper() for t in args.tickers] or list(DEFAULT_TICKERS)
    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(main(chosen, args.seconds))
