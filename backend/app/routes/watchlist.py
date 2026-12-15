"""Watchlist endpoints (PLAN.md §8). The logic lives in ``app.services``."""

from fastapi import APIRouter, Response
from pydantic import BaseModel

from app.dependencies import DatabaseDep, MarketSourceDep
from app.services import add_to_watchlist, list_watchlist, remove_from_watchlist

router = APIRouter(prefix="/api/watchlist", tags=["watchlist"])


class WatchlistAddRequest(BaseModel):
    ticker: str


@router.get("")
async def read_watchlist(db: DatabaseDep) -> dict:
    return {"tickers": list_watchlist(db)}


@router.post("")
async def add_ticker(body: WatchlistAddRequest, db: DatabaseDep, source: MarketSourceDep) -> dict:
    return await add_to_watchlist(db, source, body.ticker)


@router.delete("/{ticker}", status_code=204)
async def remove_ticker(ticker: str, db: DatabaseDep, source: MarketSourceDep) -> Response:
    await remove_from_watchlist(db, source, ticker)
    return Response(status_code=204)
