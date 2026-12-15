"""Both sources conform to MarketDataSource, and the factory picks correctly."""

import inspect
from collections.abc import AsyncIterator, Callable

import pytest

from app.market import (
    MarketDataSource,
    MassiveDataSource,
    PriceCache,
    SimulatorDataSource,
    create_market_data_source,
)


class FakeSnapshotClient:
    def get_snapshot_all(self, market_type: object, tickers: object = None) -> list[object]:
        return []


ABSTRACT_METHODS = {"start", "stop", "add_ticker", "remove_ticker", "get_tickers"}
ASYNC_METHODS = {"start", "stop", "add_ticker", "remove_ticker"}


def make_simulator(cache: PriceCache) -> MarketDataSource:
    return SimulatorDataSource(cache, interval=10.0)


def make_massive(cache: PriceCache) -> MarketDataSource:
    return MassiveDataSource(cache, api_key="k", poll_seconds=10.0, client=FakeSnapshotClient())


SOURCES: list[Callable[[PriceCache], MarketDataSource]] = [make_simulator, make_massive]


def test_interface_declares_the_contract() -> None:
    assert MarketDataSource.__abstractmethods__ == frozenset(ABSTRACT_METHODS)
    with pytest.raises(TypeError):
        MarketDataSource()  # type: ignore[abstract]


@pytest.mark.parametrize("cls", [SimulatorDataSource, MassiveDataSource])
def test_implementations_are_concrete_and_match_signatures(cls: type) -> None:
    assert issubclass(cls, MarketDataSource)
    assert not getattr(cls, "__abstractmethods__", frozenset())
    for name in ABSTRACT_METHODS:
        method = getattr(cls, name)
        assert inspect.iscoroutinefunction(method) == (name in ASYNC_METHODS), name
        assert list(inspect.signature(method).parameters) == list(
            inspect.signature(getattr(MarketDataSource, name)).parameters
        ), name


@pytest.fixture(params=SOURCES, ids=["simulator", "massive"])
async def source(request: pytest.FixtureRequest) -> AsyncIterator[MarketDataSource]:
    src = request.param(PriceCache())
    yield src
    await src.stop()


async def test_lifecycle_tracks_ticker_set(source: MarketDataSource) -> None:
    await source.start(["aapl", "MSFT"])
    assert source.get_tickers() == ["AAPL", "MSFT"]
    await source.add_ticker("TSLA")
    await source.add_ticker("tsla")
    assert source.get_tickers() == ["AAPL", "MSFT", "TSLA"]
    await source.remove_ticker("MSFT")
    await source.remove_ticker("NOTTRACKED")
    assert source.get_tickers() == ["AAPL", "TSLA"]
    await source.stop()
    await source.stop()


@pytest.mark.parametrize(
    ("env", "expected"),
    [
        ({}, SimulatorDataSource),
        ({"MASSIVE_API_KEY": ""}, SimulatorDataSource),
        ({"MASSIVE_API_KEY": "   "}, SimulatorDataSource),
        ({"MASSIVE_API_KEY": "abc123"}, MassiveDataSource),
    ],
)
def test_factory_selects_source_from_env(
    monkeypatch: pytest.MonkeyPatch, env: dict[str, str], expected: type
) -> None:
    monkeypatch.delenv("MASSIVE_API_KEY", raising=False)
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    assert type(create_market_data_source(PriceCache())) is expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [(None, 15.0), ("", 15.0), ("5", 5.0), ("2.5", 2.5), ("abc", 15.0), ("0", 15.0), ("-3", 15.0)],
)
def test_factory_reads_poll_seconds(
    monkeypatch: pytest.MonkeyPatch, raw: str | None, expected: float
) -> None:
    monkeypatch.setenv("MASSIVE_API_KEY", "abc123")
    if raw is None:
        monkeypatch.delenv("MASSIVE_POLL_SECONDS", raising=False)
    else:
        monkeypatch.setenv("MASSIVE_POLL_SECONDS", raw)
    source = create_market_data_source(PriceCache())
    assert isinstance(source, MassiveDataSource)
    assert source.poll_seconds == expected
