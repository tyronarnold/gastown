# Massive API (real market data)

[Massive](https://massive.com) is the renamed Polygon.io. The backend uses it in place of the simulator when `MASSIVE_API_KEY` is set. The code is in `backend/app/market/massive_client.py`, and it uses the `massive` Python package (checked against version 2.14).

## The one call

```python
from massive import RESTClient
client = RESTClient(api_key=...)
snapshots = client.get_snapshot_all("stocks", tickers=["AAPL", "MSFT"])
# GET /v2/snapshot/locale/us/markets/stocks/tickers?tickers=AAPL,MSFT
# -> list[massive.rest.models.TickerSnapshot]
```

Each poll makes one request that covers every tracked ticker. Tickers Massive doesn't recognize are simply missing from the response, and no extra request is made to validate tickers.

## Fields used (`TickerSnapshot`)

| Attribute | Wire key | Use |
|-----------|----------|-----|
| `ticker` | `ticker` | Cache key (normalized to upper case) |
| `last_trade.price` | `lastTrade.p` | **Price** (first choice) |
| `min.close` | `min.c` | Price fallback: latest minute bar |
| `day.close` | `day.c` | Price fallback: today's bar (it is 0 before the open, and 0 is ignored) |
| `prev_day.close` | `prevDay.c` | **Reference price**: the previous trading day's close |
| `last_trade.sip_timestamp` | `lastTrade.t` | Timestamp, in nanoseconds |
| `updated` | `updated` | Timestamp fallback, in nanoseconds; `time.time()` if neither timestamp is present |

`parse_snapshot(snapshot) -> SnapshotQuote | None` does this mapping. It returns `None` when the snapshot has no ticker or no positive price, and such entries are skipped. Timestamps in ns, µs, ms or s are recognized by their size and converted to Unix seconds.

If `prev_day.close` is missing (for example a newly listed ticker), `previous_close` is `None`. The cache then falls back to the simulator rule and uses the first price it sees as the reference.

## Polling (`MassiveDataSource`)

`MassiveDataSource(cache, api_key, poll_seconds=15.0, client=None)` behaves as follows:

- `start()` launches the task `massive-poller`. The task polls immediately, then every `poll_seconds`.
- `RESTClient` is synchronous, so each request runs through `asyncio.to_thread` and never blocks the event loop.
- After each poll, it calls `cache.update(ticker, price, reference_price=prev_close, timestamp=ts)` for each priced ticker.
- Results for tickers removed while the request was running are dropped, so a removed ticker never comes back.
- If a poll fails (network, HTTP error, rate limit), the error is logged and the next interval retries.
- `add_ticker()` only adds the ticker to the tracked set. The ticker has no price (UI shows `—`) until the next poll, which is at most one interval away.
- `remove_ticker()` removes the ticker from the set and from the cache.
- `client=` takes any object with `get_snapshot_all(market_type, tickers=...)`. Tests inject a fake here.

## Configuration

| Variable | Default | Notes |
|----------|---------|-------|
| `MASSIVE_API_KEY` | empty | If it is non-empty, Massive is used. Otherwise the simulator is used |
| `MASSIVE_POLL_SECONDS` | 15 | Free tier: 5 requests/min, so 15 s is safe. Paid tiers can use 2–15. A value that is invalid or ≤ 0 falls back to 15 |

## Tests

`backend/tests/market/test_massive.py` builds real `TickerSnapshot` objects with `TickerSnapshot.from_dict()`, starting from dicts in Massive's wire format. So when the package changes its field mapping, these tests fail. A fake client stands in for the network.
