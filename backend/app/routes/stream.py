"""``GET /api/stream/prices``: live prices over Server-Sent Events (PLAN.md §6)."""

import asyncio
import json
from collections.abc import AsyncIterator, Awaitable, Callable

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from app.dependencies import PriceCacheDep
from app.market import PriceCache

router = APIRouter(prefix="/api/stream", tags=["market"])

# How often the stream checks the cache for a new version.
POLL_INTERVAL_SECONDS = 0.5
# Browser EventSource reconnect delay, sent as the first message of the stream.
RETRY_MS = 1000

SSE_HEADERS = {
    "Cache-Control": "no-cache",
    "Connection": "keep-alive",
    # Disable proxy buffering (nginx and similar) so events arrive promptly.
    "X-Accel-Buffering": "no",
}


def format_price_event(cache: PriceCache) -> str:
    """One SSE ``data:`` event holding the map of every tracked ticker's price."""
    return f"data: {json.dumps(cache.to_dict(), separators=(',', ':'))}\n\n"


async def price_events(
    cache: PriceCache,
    is_disconnected: Callable[[], Awaitable[bool]],
    interval: float = POLL_INTERVAL_SECONDS,
) -> AsyncIterator[str]:
    """Yield the SSE stream: ``retry``, the full price map at once, then changes.

    After the first data event, the full map is re-sent every ``interval``
    seconds but only when the cache version moved. Stops when the client is gone.
    """
    yield f"retry: {RETRY_MS}\n\n"
    last_version = cache.version
    yield format_price_event(cache)
    while True:
        await asyncio.sleep(interval)
        if await is_disconnected():
            return
        version = cache.version
        if version != last_version:
            last_version = version
            yield format_price_event(cache)


@router.get("/prices")
async def stream_prices(request: Request, cache: PriceCacheDep) -> StreamingResponse:
    return StreamingResponse(
        price_events(cache, request.is_disconnected),
        media_type="text/event-stream",
        headers=SSE_HEADERS,
    )
