"""``GET /api/stream/prices`` (PLAN.md §6 SSE Streaming)."""

import asyncio
import json
import socket
import threading
import time

import httpx
import pytest
import uvicorn

from app.db import DEFAULT_WATCHLIST
from app.main import create_app
from app.market import PriceCache
from app.routes.stream import price_events

PRICE_KEYS = {
    "ticker",
    "price",
    "previous_price",
    "reference_price",
    "timestamp",
    "change",
    "change_percent",
    "day_change_percent",
    "direction",
}


def _parse_data(event: str) -> dict:
    assert event.startswith("data: ") and event.endswith("\n\n"), event
    return json.loads(event[len("data: ") :])


async def _never_disconnected() -> bool:
    return False


# --- the event generator -----------------------------------------------------


async def test_first_messages_are_retry_then_full_map() -> None:
    cache = PriceCache()
    cache.update("AAPL", 190.0)
    cache.update("MSFT", 410.0)
    events = price_events(cache, _never_disconnected, interval=0.01)

    assert await anext(events) == "retry: 1000\n\n"
    payload = _parse_data(await anext(events))
    assert set(payload) == {"AAPL", "MSFT"}
    assert set(payload["AAPL"]) == PRICE_KEYS
    assert payload["AAPL"]["ticker"] == "AAPL"
    assert payload["AAPL"]["price"] == 190.0
    assert payload["AAPL"]["direction"] == "flat"
    await events.aclose()


async def test_first_data_event_sent_even_when_cache_empty() -> None:
    events = price_events(PriceCache(), _never_disconnected, interval=0.01)
    await anext(events)
    assert _parse_data(await anext(events)) == {}
    await events.aclose()


async def test_sends_full_map_only_when_version_changes() -> None:
    cache = PriceCache()
    cache.update("AAPL", 190.0)
    cache.update("MSFT", 410.0)
    events = price_events(cache, _never_disconnected, interval=0.01)
    await anext(events)
    await anext(events)

    # Nothing changed: no event within several intervals.
    pending = asyncio.ensure_future(anext(events))
    done, _ = await asyncio.wait({pending}, timeout=0.1)
    assert not done

    cache.update("AAPL", 191.0)
    payload = _parse_data(await asyncio.wait_for(pending, 1))
    assert set(payload) == {"AAPL", "MSFT"}  # the full map, not just the change
    assert payload["AAPL"]["price"] == 191.0
    assert payload["AAPL"]["direction"] == "up"
    await events.aclose()


async def test_removed_ticker_disappears_from_next_event() -> None:
    cache = PriceCache()
    cache.update("AAPL", 190.0)
    cache.update("MSFT", 410.0)
    events = price_events(cache, _never_disconnected, interval=0.01)
    await anext(events)
    await anext(events)
    cache.remove("MSFT")
    assert set(_parse_data(await asyncio.wait_for(anext(events), 1))) == {"AAPL"}
    await events.aclose()


async def test_stops_when_client_disconnects() -> None:
    cache = PriceCache()
    cache.update("AAPL", 190.0)
    gone = False

    async def is_disconnected() -> bool:
        return gone

    events = price_events(cache, is_disconnected, interval=0.01)
    await anext(events)
    await anext(events)
    gone = True
    cache.update("AAPL", 191.0)
    with pytest.raises(StopAsyncIteration):
        await asyncio.wait_for(anext(events), 1)


# --- the endpoint at the ASGI level -------------------------------------------


@pytest.mark.parametrize("with_static", [False, True])
async def test_endpoint_streams_and_ends_on_disconnect(tmp_path, with_static) -> None:
    """Drives the ASGI app directly (TestClient buffers whole bodies, so it
    cannot read an endless stream). With a static dir that holds a file at
    api/stream/prices, the API route must still win."""
    static = None
    if with_static:
        static = tmp_path / "static"
        (static / "api" / "stream").mkdir(parents=True)
        (static / "index.html").write_text("index")
        (static / "api" / "stream" / "prices").write_text("shadowed")
    cache = PriceCache()
    cache.update("AAPL", 190.0)
    app = create_app(static_dir=static)
    app.state.price_cache = cache  # no lifespan: inject the service directly

    disconnected = asyncio.Event()
    request_sent = False

    async def receive() -> dict:
        nonlocal request_sent
        if not request_sent:
            request_sent = True
            return {"type": "http.request", "body": b"", "more_body": False}
        await disconnected.wait()
        return {"type": "http.disconnect"}

    start: asyncio.Future[dict] = asyncio.get_running_loop().create_future()
    bodies: asyncio.Queue[bytes] = asyncio.Queue()

    async def send(message: dict) -> None:
        if message["type"] == "http.response.start":
            start.set_result(message)
        elif message.get("body"):
            await bodies.put(message["body"])

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": "/api/stream/prices",
        "raw_path": b"/api/stream/prices",
        "query_string": b"",
        "root_path": "",
        "headers": [(b"host", b"testserver"), (b"accept", b"text/event-stream")],
        "client": ("127.0.0.1", 12345),
        "server": ("testserver", 80),
    }
    task = asyncio.create_task(app(scope, receive, send))

    response = await asyncio.wait_for(start, 2)
    headers = dict(response["headers"])
    assert response["status"] == 200
    assert headers[b"content-type"].startswith(b"text/event-stream")
    assert headers[b"cache-control"] == b"no-cache"
    assert await asyncio.wait_for(bodies.get(), 2) == b"retry: 1000\n\n"
    first = _parse_data((await asyncio.wait_for(bodies.get(), 2)).decode())
    assert set(first) == {"AAPL"}

    cache.update("AAPL", 189.0)
    update = _parse_data((await asyncio.wait_for(bodies.get(), 2)).decode())
    assert update["AAPL"]["direction"] == "down"

    disconnected.set()
    await asyncio.wait_for(task, 2)  # the response ends once the client is gone


# --- end to end over a real socket ---------------------------------------------


@pytest.fixture
def live_server():
    """Run the real app (lifespan included) with uvicorn on a free local port."""
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    config = uvicorn.Config(create_app(static_dir=None), log_level="warning", lifespan="on")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started:
        assert time.monotonic() < deadline, "uvicorn did not start"
        time.sleep(0.02)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(10)
    sock.close()


def test_live_stream_first_event_has_every_tracked_ticker(live_server) -> None:
    with httpx.Client(base_url=live_server, timeout=5) as client:
        assert client.get("/api/health").json() == {"status": "ok"}
        with client.stream("GET", "/api/stream/prices") as response:
            assert response.status_code == 200
            assert response.headers["content-type"].startswith("text/event-stream")
            lines = response.iter_lines()
            assert next(lines) == "retry: 1000"
            assert next(lines) == ""
            data = next(lines)
            assert data.startswith("data: ")
            payload = json.loads(data[len("data: ") :])
            assert set(payload) == set(DEFAULT_WATCHLIST)
            for ticker, entry in payload.items():
                assert set(entry) == PRICE_KEYS
                assert entry["ticker"] == ticker
                assert entry["price"] > 0
            assert next(lines) == ""
            # The simulator ticks every ~500ms, so a second full map follows.
            second = next(lines)
            assert set(json.loads(second[len("data: ") :])) == set(DEFAULT_WATCHLIST)
