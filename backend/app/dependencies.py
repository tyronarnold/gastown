"""Access to the shared services the lifespan puts on ``app.state``.

Routes declare what they need with these helpers instead of importing globals,
so tests can swap the services on a fresh app::

    @router.get("/example")
    async def example(cache: PriceCacheDep, db: DatabaseDep) -> ...
"""

from typing import Annotated

from fastapi import Depends, Request

from app.db import Database
from app.market import MarketDataSource, PriceCache


def get_price_cache(request: Request) -> PriceCache:
    return request.app.state.price_cache


def get_market_source(request: Request) -> MarketDataSource:
    return request.app.state.market_source


def get_db(request: Request) -> Database:
    return request.app.state.db


PriceCacheDep = Annotated[PriceCache, Depends(get_price_cache)]
MarketSourceDep = Annotated[MarketDataSource, Depends(get_market_source)]
DatabaseDep = Annotated[Database, Depends(get_db)]
