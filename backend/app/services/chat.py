"""The chat flow behind ``POST /api/chat`` and ``GET /api/chat/history`` (PLAN.md §8, §9).

``send_chat_message``:

1. builds the portfolio context and loads the 20 most recent messages;
2. gets a structured reply from the LLM (or from the mock table when
   ``LLM_MOCK=true``);
3. executes the trades, then the watchlist changes, one at a time through the
   shared services: each is its own transaction and one failure does not undo
   the others;
4. appends one deterministic ``Note: could not ...`` line per failed action
   (no second LLM call);
5. stores the user message and the assistant reply (with ``actions``) and
   returns the reply in the §8 shape.

If the LLM fails (no API key, timeout, HTTP error, reply not matching the
schema) nothing is executed or stored: the caller gets a friendly assistant
reply with ``actions: null`` and the error is logged.
"""

import json
import logging

from app.db import DEFAULT_USER_ID, Database, new_id, utc_now_iso
from app.llm import (
    LLMError,
    LLMResponse,
    MissingAPIKeyError,
    TradeRequest,
    WatchlistChangeRequest,
    is_mock_mode,
    mock_response,
    request_completion,
)
from app.llm.mock import format_quantity
from app.market import MarketDataSource, PriceCache
from app.services.errors import InvalidInputError, ServiceError
from app.services.portfolio import compute_portfolio
from app.services.trading import execute_trade
from app.services.watchlist import add_to_watchlist, list_watchlist, remove_from_watchlist

logger = logging.getLogger(__name__)

CONTEXT_MESSAGES = 20
DEFAULT_CHAT_HISTORY_LIMIT = 50
MAX_MESSAGE_LENGTH = 4000

LLM_UNAVAILABLE_MESSAGE = "I couldn't reach the AI service just now — please try again."
NO_API_KEY_MESSAGE = (
    "AI chat isn't set up yet: no API key is configured. Add OPENROUTER_API_KEY to "
    "the .env file and restart FinAlly (or set LLM_MOCK=true for mock replies)."
)
UNEXPECTED_ERROR = "Unexpected error"


# --- history ------------------------------------------------------------------


def _row_to_message(row) -> dict:
    return {
        "id": row["id"],
        "role": row["role"],
        "content": row["content"],
        "actions": json.loads(row["actions"]) if row["actions"] else None,
        "created_at": row["created_at"],
    }


def get_chat_history(
    db: Database, limit: int = DEFAULT_CHAT_HISTORY_LIMIT, user_id: str = DEFAULT_USER_ID
) -> list[dict]:
    """The most recent ``limit`` messages, in ascending time order."""
    rows = db.fetchall(
        "SELECT id, role, content, actions, created_at FROM chat_messages WHERE user_id = ? "
        "ORDER BY created_at DESC, rowid DESC LIMIT ?",
        (user_id, limit),
    )
    return [_row_to_message(row) for row in reversed(rows)]


# --- prompt context -----------------------------------------------------------


def build_portfolio_context(
    db: Database, cache: PriceCache, user_id: str = DEFAULT_USER_ID
) -> dict:
    """Cash, positions with P&L and weight, total value, and the watchlist with live prices."""
    with db.read() as conn:
        portfolio = compute_portfolio(conn, cache, user_id)
    total = portfolio["total_value"]
    positions = [
        {
            **position,
            "weight_percent": round(position["market_value"] / total * 100, 2) if total else 0.0,
        }
        for position in portfolio["positions"]
    ]
    watchlist = []
    for entry in list_watchlist(db, user_id):
        update = cache.get(entry["ticker"])
        watchlist.append(
            {
                "ticker": entry["ticker"],
                "price": None if update is None else update.price,
                "day_change_percent": None if update is None else update.day_change_percent,
            }
        )
    return {**portfolio, "positions": positions, "watchlist": watchlist}


# --- execution ----------------------------------------------------------------


def _error_text(error: Exception) -> str:
    return str(error) if isinstance(error, ServiceError) else UNEXPECTED_ERROR


def _display_ticker(ticker: str) -> str:
    return ticker.strip().upper()


async def _run_trade(
    db: Database,
    cache: PriceCache,
    source: MarketDataSource,
    request: TradeRequest,
    user_id: str,
) -> dict:
    record = {
        "ticker": _display_ticker(request.ticker),
        "side": request.side,
        "quantity": request.quantity,
        "status": "failed",
        "price": None,
        "error": None,
    }
    try:
        result = await execute_trade(
            db, cache, source, request.ticker, request.side, request.quantity, user_id
        )
    except Exception as error:
        if not isinstance(error, ServiceError):
            logger.exception("LLM trade %s failed unexpectedly", request)
        record["error"] = _error_text(error)
        return record
    trade = result["trade"]
    record.update(
        ticker=trade["ticker"],
        quantity=trade["quantity"],
        status="executed",
        price=trade["price"],
    )
    return record


async def _run_watchlist_change(
    db: Database, source: MarketDataSource, request: WatchlistChangeRequest, user_id: str
) -> dict:
    record = {
        "ticker": _display_ticker(request.ticker),
        "action": request.action,
        "status": "failed",
        "error": None,
    }
    try:
        if request.action == "add":
            entry = await add_to_watchlist(db, source, request.ticker, user_id)
            record["ticker"] = entry["ticker"]
        else:
            await remove_from_watchlist(db, source, request.ticker, user_id)
    except Exception as error:
        if not isinstance(error, ServiceError):
            logger.exception("LLM watchlist change %s failed unexpectedly", request)
        record["error"] = _error_text(error)
        return record
    record["status"] = "executed"
    return record


async def execute_actions(
    db: Database,
    cache: PriceCache,
    source: MarketDataSource,
    reply: LLMResponse,
    user_id: str = DEFAULT_USER_ID,
) -> dict | None:
    """Run the reply's trades, then its watchlist changes, sequentially.

    Returns the §8 ``actions`` object, or ``None`` when the reply requested none.
    """
    if not reply.trades and not reply.watchlist_changes:
        return None
    trades = [await _run_trade(db, cache, source, t, user_id) for t in reply.trades]
    changes = [
        await _run_watchlist_change(db, source, c, user_id) for c in reply.watchlist_changes
    ]
    return {"trades": trades, "watchlist_changes": changes}


# --- failure notes ------------------------------------------------------------


def _note_reason(error: str) -> str:
    """``Insufficient cash: ...`` -> ``insufficient cash: ....`` (sentence-style, one period).

    The first letter is lowered only when it starts an ordinary word, so a
    leading ticker (``PYPL is not on the watchlist``) keeps its case.
    """
    reason = error.strip().rstrip(".") or UNEXPECTED_ERROR
    if len(reason) > 1 and reason[0].isupper() and reason[1].islower():
        reason = reason[0].lower() + reason[1:]
    return reason + "."


def failure_notes(actions: dict | None) -> list[str]:
    """One ``Note: could not ...`` line per failed action, trades first."""
    if actions is None:
        return []
    notes = []
    for trade in actions["trades"]:
        if trade["status"] == "failed":
            what = f"{trade['side']} {format_quantity(trade['quantity'])} {trade['ticker']}"
            notes.append(f"Note: could not {what}: {_note_reason(trade['error'])}")
    for change in actions["watchlist_changes"]:
        if change["status"] == "failed":
            if change["action"] == "add":
                what = f"add {change['ticker']} to your watchlist"
            else:
                what = f"remove {change['ticker']} from your watchlist"
            notes.append(f"Note: could not {what}: {_note_reason(change['error'])}")
    return notes


def compose_content(message: str, notes: list[str]) -> str:
    """The LLM's message, then the failure notes after a blank line."""
    message = message.strip()
    if not notes:
        return message
    block = "\n".join(notes)
    return f"{message}\n\n{block}" if message else block


# --- the chat turn ------------------------------------------------------------


def validate_message(message: object) -> str:
    if not isinstance(message, str) or not message.strip():
        raise InvalidInputError("Message must not be empty")
    message = message.strip()
    if len(message) > MAX_MESSAGE_LENGTH:
        raise InvalidInputError(f"Message must be at most {MAX_MESSAGE_LENGTH} characters")
    return message


def _assistant_message(content: str, actions: dict | None) -> dict:
    return {
        "id": new_id(),
        "role": "assistant",
        "content": content,
        "actions": actions,
        "created_at": utc_now_iso(),
    }


async def _get_reply(
    db: Database, cache: PriceCache, message: str, user_id: str
) -> LLMResponse:
    if is_mock_mode():
        return mock_response(message)
    context = build_portfolio_context(db, cache, user_id)
    history = get_chat_history(db, CONTEXT_MESSAGES, user_id)
    return await request_completion(message, context, history)


async def send_chat_message(
    db: Database,
    cache: PriceCache,
    source: MarketDataSource,
    message: str,
    user_id: str = DEFAULT_USER_ID,
) -> dict:
    """One chat turn; returns the assistant message in the §8 shape.

    Raises ``InvalidInputError`` (400) only for an empty or oversized message;
    LLM failures are answered, not raised.
    """
    message = validate_message(message)
    user_created_at = utc_now_iso()

    try:
        reply = await _get_reply(db, cache, message, user_id)
    except MissingAPIKeyError as error:
        logger.error("Chat unavailable: %s", error)
        return _assistant_message(NO_API_KEY_MESSAGE, None)
    except LLMError as error:
        logger.error("Chat LLM call failed: %s", error)
        return _assistant_message(LLM_UNAVAILABLE_MESSAGE, None)

    actions = await execute_actions(db, cache, source, reply, user_id)
    assistant = _assistant_message(
        compose_content(reply.message, failure_notes(actions)), actions
    )

    with db.transaction() as conn:
        conn.execute(
            "INSERT INTO chat_messages (id, user_id, role, content, actions, created_at) "
            "VALUES (?, ?, 'user', ?, NULL, ?)",
            (new_id(), user_id, message, user_created_at),
        )
        conn.execute(
            "INSERT INTO chat_messages (id, user_id, role, content, actions, created_at) "
            "VALUES (?, ?, 'assistant', ?, ?, ?)",
            (
                assistant["id"],
                user_id,
                assistant["content"],
                None if actions is None else json.dumps(actions),
                assistant["created_at"],
            ),
        )
    return assistant
