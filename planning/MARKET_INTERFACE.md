# Market Data Interface

The contract between `backend/app/market/` and the rest of the backend (lifespan wiring, SSE, portfolio, trades, watchlist, LLM). PLAN.md §6 is the product-level spec. This file describes the code that implements it.

Everything listed here can be imported from `app.market`:

```python
from app.market import (
    PriceCache, PriceUpdate, MarketDataSource,
    SimulatorDataSource, MassiveDataSource, GBMSimulator,
    create_market_data_source, normalize_ticker, parse_snapshot, DEFAULT_TICKERS,
)
```

## Module layout

| File | Contents |
|------|----------|
| `models.py` | `PriceUpdate`, the frozen per-ticker price record and its SSE dict |
| `cache.py` | `PriceCache` and `normalize_ticker()` |
| `interface.py` | `MarketDataSource`, the abstract base class |
| `simulator.py` | `GBMSimulator` (the pure engine) and `SimulatorDataSource` (the asyncio task). See `MARKET_SIMULATOR.md` |
| `massive_client.py` | `MassiveDataSource`, `parse_snapshot()`, `SnapshotQuote`. See `MASSIVE_API.md` |
| `factory.py` | `create_market_data_source(cache)` |
| `backend/market_data_demo.py` | Live `rich` table for development (needs the `dev` group) |

## Startup and shutdown (PLAN.md §3)

```python
cache = PriceCache()
source = create_market_data_source(cache)    # returned unstarted
await source.start(tracked_tickers)          # watchlist ∪ open positions
...
await source.stop()                          # in lifespan shutdown
```

Keep `cache` and `source` on `app.state` so routes and services can reach them.

## `MarketDataSource`

```python
class MarketDataSource(ABC):
    async def start(self, tickers: Iterable[str]) -> None
    async def stop(self) -> None                     # idempotent
    async def add_ticker(self, ticker: str) -> None  # no-op if already tracked
    async def remove_ticker(self, ticker: str) -> None  # also removes it from the cache; no-op if untracked
    def get_tickers(self) -> list[str]               # sorted, upper case
```

- Tickers are case-insensitive. Every method normalizes them with `normalize_ticker()` (strip whitespace, then upper case).
- Each `start()` launches one asyncio background task, and that task is the only writer to the cache.
- Pricing after `add_ticker()` depends on the source:
  - **Simulator**: the ticker is priced in the cache before `add_ticker()` returns.
  - **Massive**: the ticker has no price until the next poll, and a ticker Massive doesn't know never gets one.
- `remove_ticker()` deletes the cache entry. If the ticker is added again later, it starts a new reference price.
- Tracked-set policy (watchlist ∪ positions) is the caller's job. See PLAN.md §6 "Tracked Tickers". The source does what it is told.

## `PriceCache`

| Member | Meaning |
|--------|---------|
| `update(ticker, price, reference_price=None, timestamp=None) -> PriceUpdate` | Records a price. Prices are rounded to cents. `timestamp` defaults to `time.time()` |
| `remove(ticker)` | Deletes the entry. Bumps `version` only if the entry existed |
| `get(ticker) -> PriceUpdate \| None` | `None` means there is no price yet. Trades must answer 409 in that case |
| `get_price(ticker) -> float \| None` | Shorthand for `get(t).price` |
| `get_all() -> dict[str, PriceUpdate]` | A snapshot copy of every entry |
| `to_dict() -> dict[str, dict]` | The complete SSE `data:` payload |
| `version: int` | Increases by one on every write. The SSE loop sends an event only when this value has changed |
| `ticker in cache`, `len(cache)` | Membership test and entry count |

**Reference price rules:**

1. If `reference_price` is given, it is stored. Massive passes the previous day's close.
2. If it is omitted, the stored value is kept.
3. If it is omitted and the ticker has no stored value (first update, or first after `remove()`), the first price becomes the reference.

The first update for a ticker also sets `previous_price = price`, so its direction is `flat`.

The cache is guarded by a `threading.Lock`, so a write from a worker thread is safe. In practice both sources write from the event loop.

## `PriceUpdate` and the SSE payload

`PriceUpdate(ticker, price, previous_price, reference_price, timestamp)` is a frozen dataclass. These properties are derived from its fields:

| Property | Formula | Rounding |
|----------|---------|----------|
| `change` | `price - previous_price` | 4 dp |
| `change_percent` | `change / previous_price * 100` | 4 dp, 0 when the base is 0 |
| `direction` | `"up"`, `"down"` or `"flat"`, comparing `price` with `previous_price` | |
| `day_change_percent` | `(price - reference_price) / reference_price * 100` | 4 dp, 0 when the base is 0 |

`to_dict()` gives exactly the per-ticker object of PLAN.md §6:

```json
{"ticker": "AAPL", "price": 190.52, "previous_price": 190.41, "reference_price": 189.97,
 "timestamp": 1764950400.123, "change": 0.11, "change_percent": 0.0578,
 "day_change_percent": 0.2895, "direction": "up"}
```

`timestamp` is in Unix seconds, rounded to 3 dp. A sketch of the SSE endpoint (task gt-f8b.4):

```python
yield "retry: 1000\n\n"
last = -1
while not await request.is_disconnected():
    if cache.version != last:
        last = cache.version
        yield f"data: {json.dumps(cache.to_dict())}\n\n"
    await asyncio.sleep(0.5)
```

## `create_market_data_source(cache)`

| Environment | Result |
|-------------|--------|
| `MASSIVE_API_KEY` is non-empty after stripping whitespace | `MassiveDataSource`, polling every `MASSIVE_POLL_SECONDS` |
| `MASSIVE_API_KEY` is unset, empty or whitespace | `SimulatorDataSource` (ticks every 500 ms) |
| `MASSIVE_POLL_SECONDS` is unset, not a number, or ≤ 0 | 15 seconds. A bad value is also logged |

The factory reads `os.environ`. Loading `.env` is the job of `app/main.py`.

## Tests

`backend/tests/market/`:

- `test_price_cache.py`: reference rules, version counter, payload shape, thread safety
- `test_simulator.py`: GBM statistics, correlation, events, seeds, the async source
- `test_massive.py`: parsing real `massive` `TickerSnapshot` models built from wire-format dicts, and polling against a fake client
- `test_interface.py`: both sources conform to the ABC, shared lifecycle behaviour, factory selection
