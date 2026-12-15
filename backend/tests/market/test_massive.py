import asyncio
import threading
from collections.abc import Callable
from typing import Any

import pytest
from massive.rest.models import TickerSnapshot

from app.market import MassiveDataSource, PriceCache, parse_snapshot
from app.market.massive_client import _to_unix_seconds


def snapshot_dict(
    ticker: str,
    last: float | None = 190.52,
    prev_close: float | None = 189.97,
    minute_close: float | None = None,
    day_close: float | None = None,
    sip_ns: int | None = 1_764_950_400_123_000_000,
) -> dict[str, Any]:
    """A raw ``/v2/snapshot/.../tickers`` entry in Massive's wire format."""
    d: dict[str, Any] = {"ticker": ticker, "updated": 1_764_950_399_000_000_000}
    if last is not None:
        d["lastTrade"] = {"T": ticker, "p": last, "s": 100, "t": sip_ns}
    if prev_close is not None:
        d["prevDay"] = {"o": 188.0, "h": 191.0, "l": 187.5, "c": prev_close, "v": 1e7}
    if minute_close is not None:
        d["min"] = {"c": minute_close, "t": 1_764_950_340_000}
    d["day"] = {"o": 189.0, "c": day_close or 0, "v": 5e6}
    return d


def snap(ticker: str, **kwargs: Any) -> TickerSnapshot:
    return TickerSnapshot.from_dict(snapshot_dict(ticker, **kwargs))


class FakeClient:
    """Stands in for ``massive.RESTClient``; records each call and its thread."""

    def __init__(self, snapshots: list[TickerSnapshot] | None = None) -> None:
        self.snapshots = snapshots or []
        self.calls: list[tuple[Any, list[str]]] = []
        self.threads: list[int] = []
        self.error: Exception | None = None
        self.filter_requested = True

    def get_snapshot_all(self, market_type: Any, tickers: Any = None) -> list[TickerSnapshot]:
        self.calls.append((market_type, list(tickers)))
        self.threads.append(threading.get_ident())
        if self.error is not None:
            raise self.error
        requested = set(tickers)
        return [s for s in self.snapshots if not self.filter_requested or s.ticker in requested]


async def wait_until(condition: Callable[[], bool], timeout: float = 2.0) -> None:
    deadline = asyncio.get_running_loop().time() + timeout
    while not condition():
        if asyncio.get_running_loop().time() > deadline:
            raise AssertionError("condition not met in time")
        await asyncio.sleep(0.005)


# --- parsing -----------------------------------------------------------------


def test_parse_snapshot_uses_last_trade_and_previous_close() -> None:
    quote = parse_snapshot(snap("AAPL"))
    assert quote is not None
    assert quote.ticker == "AAPL"
    assert quote.price == 190.52
    assert quote.previous_close == 189.97
    assert quote.timestamp == pytest.approx(1_764_950_400.123)


def test_parse_snapshot_falls_back_to_minute_then_day_close() -> None:
    minute = parse_snapshot(snap("AAPL", last=None, minute_close=191.0, day_close=192.0))
    assert minute is not None and minute.price == 191.0
    day = parse_snapshot(snap("AAPL", last=None, day_close=192.0))
    assert day is not None and day.price == 192.0


def test_parse_snapshot_without_previous_close() -> None:
    quote = parse_snapshot(snap("NEWCO", prev_close=None))
    assert quote is not None and quote.previous_close is None


def test_parse_snapshot_without_any_price_is_none() -> None:
    assert parse_snapshot(snap("AAPL", last=None)) is None
    assert parse_snapshot(TickerSnapshot.from_dict({})) is None


def test_parse_snapshot_timestamp_falls_back_to_updated() -> None:
    quote = parse_snapshot(snap("AAPL", sip_ns=None))
    assert quote is not None
    assert quote.timestamp == pytest.approx(1_764_950_399.0)


def test_parse_snapshot_normalizes_ticker() -> None:
    quote = parse_snapshot(snap("aapl"))
    assert quote is not None and quote.ticker == "AAPL"


@pytest.mark.parametrize(
    ("raw", "seconds"),
    [
        (1_764_950_400_123_000_000, 1_764_950_400.123),  # ns
        (1_764_950_400_123_000, 1_764_950_400.123),  # us
        (1_764_950_400_123, 1_764_950_400.123),  # ms
        (1_764_950_400, 1_764_950_400.0),  # s
    ],
)
def test_timestamp_units(raw: int, seconds: float) -> None:
    assert _to_unix_seconds(raw) == pytest.approx(seconds)


def test_timestamp_rejects_non_numbers() -> None:
    assert _to_unix_seconds(None) is None
    assert _to_unix_seconds(0) is None
    assert _to_unix_seconds("123") is None


# --- polling -----------------------------------------------------------------


async def test_poll_once_writes_prices_with_previous_close_reference() -> None:
    cache = PriceCache()
    client = FakeClient([snap("AAPL"), snap("MSFT", last=420.0, prev_close=415.0)])
    source = MassiveDataSource(cache, api_key="k", client=client)
    await source.add_ticker("AAPL")
    await source.add_ticker("msft")

    assert await source.poll_once() == 2
    assert client.calls == [("stocks", ["AAPL", "MSFT"])]
    aapl = cache.get("AAPL")
    assert aapl is not None
    assert aapl.price == 190.52
    assert aapl.reference_price == 189.97
    assert aapl.day_change_percent == pytest.approx(0.2895, abs=1e-4)
    assert cache.get("MSFT").reference_price == 415.0  # type: ignore[union-attr]


async def test_poll_runs_client_off_the_event_loop_thread() -> None:
    client = FakeClient([snap("AAPL")])
    source = MassiveDataSource(PriceCache(), api_key="k", client=client)
    await source.add_ticker("AAPL")
    await source.poll_once()
    assert client.threads and client.threads[0] != threading.get_ident()


async def test_missing_previous_close_falls_back_to_first_seen_price() -> None:
    cache = PriceCache()
    client = FakeClient([snap("NEWCO", last=10.0, prev_close=None)])
    source = MassiveDataSource(cache, api_key="k", client=client)
    await source.add_ticker("NEWCO")
    await source.poll_once()
    client.snapshots = [snap("NEWCO", last=11.0, prev_close=None)]
    await source.poll_once()
    entry = cache.get("NEWCO")
    assert entry is not None
    assert entry.reference_price == 10.0
    assert entry.previous_price == 10.0
    assert entry.price == 11.0


async def test_new_ticker_has_no_price_until_next_poll() -> None:
    cache = PriceCache()
    client = FakeClient([snap("AAPL"), snap("TSLA", last=250.0)])
    source = MassiveDataSource(cache, api_key="k", client=client)
    await source.add_ticker("AAPL")
    await source.poll_once()
    await source.add_ticker("TSLA")
    assert "TSLA" not in cache
    assert len(client.calls) == 1  # no validation request
    await source.poll_once()
    assert cache.get_price("TSLA") == 250.0


async def test_unknown_ticker_is_never_priced() -> None:
    cache = PriceCache()
    client = FakeClient([snap("AAPL")])
    source = MassiveDataSource(cache, api_key="k", client=client)
    await source.add_ticker("AAPL")
    await source.add_ticker("NOTREAL")
    assert await source.poll_once() == 1
    assert "NOTREAL" not in cache
    assert source.get_tickers() == ["AAPL", "NOTREAL"]


async def test_remove_ticker_drops_price_and_ignores_in_flight_results() -> None:
    cache = PriceCache()
    client = FakeClient([snap("AAPL"), snap("MSFT", last=420.0)])
    source = MassiveDataSource(cache, api_key="k", client=client)
    await source.add_ticker("AAPL")
    await source.add_ticker("MSFT")
    await source.poll_once()
    await source.remove_ticker("aapl")
    assert "AAPL" not in cache
    assert source.get_tickers() == ["MSFT"]

    # A response that still contains a removed ticker must not re-add it.
    client.filter_requested = False
    await source.poll_once()
    assert "AAPL" not in cache


async def test_poll_with_no_tickers_makes_no_request() -> None:
    client = FakeClient()
    source = MassiveDataSource(PriceCache(), api_key="k", client=client)
    assert await source.poll_once() == 0
    assert client.calls == []


async def test_background_loop_polls_immediately_and_survives_errors() -> None:
    cache = PriceCache()
    client = FakeClient([snap("AAPL")])
    client.error = RuntimeError("boom")
    source = MassiveDataSource(cache, api_key="k", poll_seconds=0.02, client=client)
    await source.start(["AAPL"])
    try:
        await wait_until(lambda: len(client.calls) >= 1)  # first poll right away
        assert "AAPL" not in cache
        client.error = None
        await wait_until(lambda: "AAPL" in cache)
        assert cache.get_price("AAPL") == 190.52
    finally:
        await source.stop()
    calls = len(client.calls)
    await asyncio.sleep(0.05)
    assert len(client.calls) == calls


def test_default_client_is_massive_rest_client() -> None:
    from massive import RESTClient

    source = MassiveDataSource(PriceCache(), api_key="test-key")
    assert isinstance(source._client, RESTClient)
