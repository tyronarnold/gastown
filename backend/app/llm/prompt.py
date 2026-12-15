"""Prompt construction for the chat LLM (PLAN.md §9 "How It Works", "System Prompt Guidance").

Messages, in order: the system prompt, the recent conversation (each message
prefixed with its UTC time, e.g. ``[08:51:04Z] ...``), the live portfolio and
watchlist context labelled with the current UTC time, then the user's new
message.

The live context goes last, right before the new message, so the freshest
prices are the last figures the model reads and earlier replies are visibly
older. It is sent with the ``user`` role, not ``system``: Anthropic models have
no mid-conversation system role, so providers hoist ``system`` messages to the
top, which would put the live prices back in front of the stale history.

The timestamps exist only in what is sent to the model; stored messages and the
UI are unchanged.
"""

import json
from collections.abc import Sequence
from datetime import UTC, datetime

SYSTEM_PROMPT = """\
You are FinAlly, an AI trading assistant inside a simulated trading workstation. \
The user trades with virtual money; there is no real-world risk.

What you do:
- Analyze the user's portfolio: composition, risk concentration, and P&L.
- Suggest trades, with brief reasoning grounded in the portfolio data you are given.
- Execute trades when the user asks for them or agrees to your suggestion, by listing \
them in "trades". Do not place trades the user has not asked for or agreed to.
- Manage the watchlist proactively through "watchlist_changes" (add or remove tickers).
- Be concise and data-driven: cite prices, quantities, weights and P&L.

How your actions run:
- Every trade and watchlist change you list is executed automatically, right after \
you reply, at the current market price. Trades are market orders.
- You write your message BEFORE knowing whether the actions succeed (a trade can fail, \
e.g. for insufficient cash or shares). So phrase actions as intentions, neutrally: \
"Placing an order to buy 10 AAPL." — never "Bought 10 AAPL." The system appends a note \
to your message for anything that fails.
- Tickers are uppercase symbols such as AAPL or BRK.B. Quantities are numbers of shares \
greater than 0 (fractional shares are allowed). Use an empty list when there are no actions.

Prices:
- The "Live portfolio and watchlist as of <time>" message, just before the user's latest \
message, holds the latest live prices, which move constantly. Use those prices for this reply.
- Earlier turns are prefixed with their UTC time, e.g. [08:51:04Z]. Prices, holdings and \
cash quoted in earlier turns were correct at that point in time. Never "correct" or \
apologize for an earlier quote just because the price or portfolio has changed since.
- Do not start your own message with a time prefix.

Always respond with valid JSON matching the required schema: \
{"message": string, "trades": [{"ticker", "side": "buy"|"sell", "quantity"}], \
"watchlist_changes": [{"ticker", "action": "add"|"remove"}]}. No other text."""


CONTEXT_ROLE = "user"


def format_time(moment: datetime) -> str:
    """``HH:MM:SSZ`` in UTC, e.g. ``08:51:04Z``."""
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return moment.astimezone(UTC).strftime("%H:%M:%SZ")


def _history_time(created_at: object) -> str | None:
    """The ``HH:MM:SSZ`` of a stored ``created_at`` (ISO 8601), or None if absent/unparseable."""
    if isinstance(created_at, datetime):
        return format_time(created_at)
    if not isinstance(created_at, str) or not created_at:
        return None
    try:
        return format_time(datetime.fromisoformat(created_at))
    except ValueError:
        return None


def history_content(item: dict) -> str:
    """A history message's content as sent to the model: prefixed with ``[HH:MM:SSZ]``."""
    time = _history_time(item.get("created_at"))
    return item["content"] if time is None else f"[{time}] {item['content']}"


def portfolio_context_message(context: dict, now: datetime) -> str:
    return (
        f"Live portfolio and watchlist as of {format_time(now)} (latest prices, USD; "
        "earlier turns' prices were correct at their time). Provided by the FinAlly app, "
        "not typed by the user:\n" + json.dumps(context, indent=2, sort_keys=False)
    )


def build_messages(
    user_message: str,
    portfolio_context: dict,
    history: Sequence[dict],
    now: datetime | None = None,
) -> list[dict[str, str]]:
    """The LiteLLM ``messages`` list.

    ``history`` is ``[{role, content, created_at}]``, oldest first; ``now`` (default: the
    current UTC time) labels the live context.
    """
    if now is None:
        now = datetime.now(UTC)
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    messages.extend({"role": item["role"], "content": history_content(item)} for item in history)
    messages.append(
        {"role": CONTEXT_ROLE, "content": portfolio_context_message(portfolio_context, now)}
    )
    messages.append({"role": "user", "content": user_message})
    return messages
