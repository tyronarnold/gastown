# Market Simulator

The default market data source, used whenever `MASSIVE_API_KEY` is empty. It is implemented in `backend/app/market/simulator.py` and needs no external services.

## Structure

- **`GBMSimulator`** is a synchronous, deterministic engine (given a seeded `random.Random`). It holds full-precision prices. Its methods are `add(ticker) -> price`, `remove(ticker)`, `step() -> {ticker: price}`, plus `prices`, `tickers` and `profile(ticker)`.
- **`SimulatorDataSource(cache, interval=0.5, simulator=None)`** is the `MarketDataSource`. `start()` seeds every ticker into the cache and launches the task named `market-simulator`. The task sleeps for `interval`, then calls `tick()`, which runs `step()` and writes every price to the cache. If a tick raises, the error is logged and streaming continues.

## Price model

Each tick, for each ticker:

```
S(t+dt) = S(t) · exp((μ − σ²/2)·dt + σ·√dt·Z)
```

`μ` is the annualized drift and `σ` the annualized volatility, both taken from the ticker's `TickerProfile`.

**Time scale:** `dt = tick_seconds × TIME_ACCELERATION / TRADING_SECONDS_PER_YEAR`, where:

- `TRADING_SECONDS_PER_YEAR` = 252 × 6.5 h
- `TIME_ACCELERATION` = 50

Simulated time therefore runs 50× faster than real time. Without that, a 500 ms tick would barely move prices. With σ = 0.25, a tick moves the price by about 0.05%, roughly ±10¢ on a $190 stock.

**Correlation** uses a two-level factor model. Each tick draws one market shock, one shock per sector, and one idiosyncratic shock per ticker:

```
Z = 0.5·Z_market + 0.5·Z_sector + √0.5·ε        (ticker with a sector)
Z = 0.5·Z_market + √0.75·ε                       (no sector, e.g. unknown tickers)
```

The squared loadings sum to 1, so `Z ~ N(0,1)`. The resulting correlations are:

- 0.5 between tickers in the same sector
- 0.25 between tickers in different sectors

`test_simulator.py` measures both.

**Events:** each ticker has a probability of `EVENT_PROBABILITY = 0.001` per tick of an extra jump. The jump is uniform between 2% and 5%, and up or down with equal probability. With 12 tickers at 2 ticks/s, that is about one event every 40 s.

## Seed prices and parameters

| Ticker | Seed | μ | σ | Sector |
|--------|------|---|---|--------|
| AAPL | 190 | 0.08 | 0.25 | tech |
| GOOGL | 175 | 0.09 | 0.28 | tech |
| MSFT | 420 | 0.08 | 0.24 | tech |
| AMZN | 185 | 0.10 | 0.30 | tech |
| META | 500 | 0.10 | 0.35 | tech |
| NFLX | 650 | 0.10 | 0.38 | tech |
| ANT | 150 | 0.15 | 0.50 | tech |
| NVDA | 130 | 0.15 | 0.50 | semis |
| COHU | 22 | 0.05 | 0.45 | semis |
| TSLA | 250 | 0.10 | 0.60 | auto |
| JPM | 200 | 0.06 | 0.20 | finance |
| V | 280 | 0.07 | 0.18 | finance |

Any other ticker gets:

- a seed price drawn uniformly from $50 to $300
- μ = 0.05 and σ = 0.30
- no sector

It is priced immediately, before `add_ticker()` returns.

## Reference price

The simulator has no trading day, so it never passes `reference_price`. The cache therefore uses the first price it sees for the ticker as the reference: the seed at startup, or the price when the ticker is added again. The watchlist's "change %" column shows movement since then.

## Tuning

All tunables are module constants in `simulator.py`:

- `TIME_ACCELERATION`
- the loadings
- the `EVENT_*` constants
- the `UNKNOWN_*` constants
- `DEFAULT_PROFILES`

Tests pass their own `dt`, `event_probability` and `profiles` to `GBMSimulator` instead of patching these constants.

## Try it

```bash
cd backend && uv run python market_data_demo.py            # default watchlist
cd backend && uv run python market_data_demo.py AAPL ZZZZ  # any tickers
```
