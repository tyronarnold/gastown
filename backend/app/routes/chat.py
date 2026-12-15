"""Chat endpoints (PLAN.md §8). The flow lives in ``app.services.chat``."""

from typing import Annotated

from fastapi import APIRouter, Query
from pydantic import BaseModel

from app.dependencies import DatabaseDep, MarketSourceDep, PriceCacheDep
from app.services.chat import DEFAULT_CHAT_HISTORY_LIMIT, get_chat_history, send_chat_message

router = APIRouter(prefix="/api/chat", tags=["chat"])

MAX_CHAT_HISTORY_LIMIT = 1000


class ChatRequest(BaseModel):
    # Emptiness and length are checked in the service (400 with a clear detail).
    message: str


@router.post("")
async def chat(
    body: ChatRequest, db: DatabaseDep, cache: PriceCacheDep, source: MarketSourceDep
) -> dict:
    return await send_chat_message(db, cache, source, body.message)


@router.get("/history")
async def history(
    db: DatabaseDep,
    limit: Annotated[int, Query(ge=1, le=MAX_CHAT_HISTORY_LIMIT)] = DEFAULT_CHAT_HISTORY_LIMIT,
) -> dict:
    return {"messages": get_chat_history(db, limit)}
