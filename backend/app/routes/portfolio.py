"""Portfolio endpoints (PLAN.md §8). The logic lives in ``app.services``."""

from typing import Annotated

from fastapi import APIRouter, Query
from pydantic import BaseModel

from app.dependencies import DatabaseDep, MarketSourceDep, PriceCacheDep
from app.services import DEFAULT_HISTORY_LIMIT, execute_trade, get_history, get_portfolio

router = APIRouter(prefix="/api/portfolio", tags=["portfolio"])

MAX_HISTORY_LIMIT = 10_000


class TradeRequest(BaseModel):
    # Plain types on purpose: ticker format, side and quantity rules are
    # validated once, in ``execute_trade``, shared with the LLM path.
    ticker: str
    side: str
    quantity: float


@router.get("")
async def read_portfolio(db: DatabaseDep, cache: PriceCacheDep) -> dict:
    return get_portfolio(db, cache)


@router.post("/trade")
async def trade(
    body: TradeRequest, db: DatabaseDep, cache: PriceCacheDep, source: MarketSourceDep
) -> dict:
    return await execute_trade(db, cache, source, body.ticker, body.side, body.quantity)


@router.get("/history")
async def history(
    db: DatabaseDep,
    limit: Annotated[int, Query(ge=1, le=MAX_HISTORY_LIMIT)] = DEFAULT_HISTORY_LIMIT,
) -> dict:
    return {"snapshots": get_history(db, limit)}
