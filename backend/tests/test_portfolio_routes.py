"""Portfolio and watchlist routes: status codes and response shapes (PLAN.md §8)."""

import pytest
from fastapi.testclient import TestClient

from app.db import DEFAULT_WATCHLIST
from app.main import create_app

POSITION_KEYS = {
    "ticker",
    "quantity",
    "avg_cost",
    "current_price",
    "market_value",
    "unrealized_pnl",
    "unrealized_pnl_percent",
}
PORTFOLIO_KEYS = {"cash_balance", "positions_value", "total_value", "unrealized_pnl", "positions"}


@pytest.fixture
def app():
    return create_app(static_dir=None)


@pytest.fixture
def client(app):
    with TestClient(app) as test_client:
        # Freeze the simulator (no ticks) so prices are set by the test only.
        # add_ticker still prices a new ticker immediately, as in simulator mode.
        source = app.state.market_source
        task, source._task = source._task, None
        task.cancel()
        yield test_client


@pytest.fixture
def cache(app, client):
    return app.state.price_cache


def buy(client, ticker="AAPL", quantity=10):
    return client.post(
        "/api/portfolio/trade", json={"ticker": ticker, "side": "buy", "quantity": quantity}
    )


# --- GET /api/portfolio -----------------------------------------------------


def test_get_portfolio_fresh(client) -> None:
    response = client.get("/api/portfolio")
    assert response.status_code == 200
    assert response.json() == {
        "cash_balance": 10000.0,
        "positions_value": 0.0,
        "total_value": 10000.0,
        "unrealized_pnl": 0.0,
        "positions": [],
    }


def test_get_portfolio_with_position(client, cache) -> None:
    cache.update("AAPL", 190.5)
    buy(client)
    cache.update("AAPL", 191.24)
    body = client.get("/api/portfolio").json()
    assert set(body) == PORTFOLIO_KEYS
    assert body["total_value"] == 10007.4
    assert set(body["positions"][0]) == POSITION_KEYS
    assert body["positions"][0]["current_price"] == 191.24


# --- POST /api/portfolio/trade ----------------------------------------------


def test_trade_response_shape(client, cache) -> None:
    cache.update("AAPL", 190.5)
    response = buy(client, " aapl ")
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"trade", "portfolio"}
    assert set(body["trade"]) == {"id", "ticker", "side", "quantity", "price", "executed_at"}
    assert body["trade"]["ticker"] == "AAPL"
    assert body["trade"]["price"] == 190.5
    assert body["trade"]["quantity"] == 10
    assert set(body["portfolio"]) == PORTFOLIO_KEYS
    assert body["portfolio"]["cash_balance"] == 8095.0


def test_sell_route(client, cache) -> None:
    cache.update("AAPL", 100.0)
    buy(client, quantity=2)
    response = client.post(
        "/api/portfolio/trade", json={"ticker": "AAPL", "side": "sell", "quantity": 2}
    )
    assert response.status_code == 200
    assert response.json()["portfolio"]["positions"] == []


@pytest.mark.parametrize(
    ("payload", "fragment"),
    [
        ({"ticker": "AAPL", "side": "buy", "quantity": 0}, "Quantity"),
        ({"ticker": "AAPL", "side": "buy", "quantity": -3}, "Quantity"),
        ({"ticker": "AAPL", "side": "short", "quantity": 1}, "Side"),
        ({"ticker": "AAPL!", "side": "buy", "quantity": 1}, "Invalid ticker format"),
        ({"ticker": "AAPL", "side": "buy", "quantity": 1_000_000}, "Insufficient cash"),
        ({"ticker": "AAPL", "side": "sell", "quantity": 1}, "Insufficient shares"),
        ({"ticker": "AAPL", "side": "buy"}, "quantity"),
        ({"ticker": "AAPL", "side": "buy", "quantity": "lots"}, "quantity"),
    ],
)
def test_trade_400s(client, payload, fragment) -> None:
    response = client.post("/api/portfolio/trade", json=payload)
    assert response.status_code == 400
    detail = response.json()["detail"]
    assert isinstance(detail, str)
    assert fragment in detail


def test_trade_without_price_is_409(client, cache) -> None:
    cache.remove("AAPL")
    response = buy(client)
    assert response.status_code == 409
    assert response.json() == {"detail": "Price not yet available for AAPL"}


def test_buy_unwatched_ticker_auto_adds(client, app) -> None:
    response = buy(client, "PYPL", 1)
    assert response.status_code == 200
    tickers = [e["ticker"] for e in client.get("/api/watchlist").json()["tickers"]]
    assert tickers[-1] == "PYPL"
    assert "PYPL" in app.state.market_source.get_tickers()


# --- GET /api/portfolio/history ---------------------------------------------


def test_history_has_startup_and_trade_snapshots(client, cache) -> None:
    cache.update("AAPL", 100.0)
    buy(client, quantity=1)
    response = client.get("/api/portfolio/history")
    assert response.status_code == 200
    snapshots = response.json()["snapshots"]
    assert len(snapshots) == 2  # startup + after the trade
    assert set(snapshots[0]) == {"total_value", "recorded_at"}
    assert [s["total_value"] for s in snapshots] == [10000.0, 10000.0]
    assert snapshots[0]["recorded_at"] <= snapshots[1]["recorded_at"]


def test_history_limit(client, cache) -> None:
    cache.update("AAPL", 100.0)
    for _ in range(3):
        buy(client, quantity=1)
    snapshots = client.get("/api/portfolio/history?limit=2").json()["snapshots"]
    assert len(snapshots) == 2


@pytest.mark.parametrize("limit", ["0", "-1", "abc"])
def test_history_bad_limit_is_400(client, limit) -> None:
    response = client.get(f"/api/portfolio/history?limit={limit}")
    assert response.status_code == 400
    assert isinstance(response.json()["detail"], str)


# --- watchlist --------------------------------------------------------------


def test_get_watchlist(client) -> None:
    response = client.get("/api/watchlist")
    assert response.status_code == 200
    entries = response.json()["tickers"]
    assert [e["ticker"] for e in entries] == list(DEFAULT_WATCHLIST)
    assert all(set(e) == {"ticker", "added_at"} for e in entries)


def test_post_watchlist_adds_and_tracks(client, app) -> None:
    response = client.post("/api/watchlist", json={"ticker": "pypl"})
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"ticker", "added_at"}
    assert body["ticker"] == "PYPL"
    assert "PYPL" in app.state.market_source.get_tickers()
    assert "PYPL" in app.state.price_cache  # simulator: priced at once

    again = client.post("/api/watchlist", json={"ticker": "PYPL"})
    assert again.status_code == 200
    assert again.json() == body


@pytest.mark.parametrize("payload", [{"ticker": "TOOLONGX"}, {"ticker": "12"}, {}])
def test_post_watchlist_invalid_is_400(client, payload) -> None:
    response = client.post("/api/watchlist", json=payload)
    assert response.status_code == 400
    assert isinstance(response.json()["detail"], str)


def test_delete_watchlist(client, app) -> None:
    response = client.delete("/api/watchlist/nflx")
    assert response.status_code == 204
    assert response.content == b""
    tickers = [e["ticker"] for e in client.get("/api/watchlist").json()["tickers"]]
    assert "NFLX" not in tickers
    assert "NFLX" not in app.state.market_source.get_tickers()


def test_delete_missing_is_404(client) -> None:
    response = client.delete("/api/watchlist/PYPL")
    assert response.status_code == 404
    assert response.json() == {"detail": "PYPL is not on the watchlist"}


def test_delete_invalid_is_400(client) -> None:
    assert client.delete("/api/watchlist/bad!").status_code == 400


def test_delete_held_ticker_keeps_streaming(client, app, cache) -> None:
    cache.update("AAPL", 100.0)
    buy(client, quantity=1)
    assert client.delete("/api/watchlist/AAPL").status_code == 204
    assert "AAPL" in app.state.market_source.get_tickers()
    assert "AAPL" in cache
