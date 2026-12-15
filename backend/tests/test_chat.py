"""Chat flow and routes: execution, failure notes, storage, failures (PLAN.md §8, §9, §12)."""

import json
from types import SimpleNamespace

import litellm
import pytest
from fastapi.testclient import TestClient

from app.db import DEFAULT_WATCHLIST, Database, init_db, new_id
from app.llm import LLMResponse, TradeRequest, WatchlistChangeRequest
from app.main import create_app, load_tracked_tickers
from app.market import PriceCache
from app.services import InvalidInputError, execute_trade, get_portfolio, list_watchlist
from app.services.chat import (
    CONTEXT_MESSAGES,
    LLM_UNAVAILABLE_MESSAGE,
    NO_API_KEY_MESSAGE,
    build_portfolio_context,
    compose_content,
    execute_actions,
    failure_notes,
    get_chat_history,
    send_chat_message,
)
from tests.services_support import FakeSource

MESSAGE_KEYS = {"id", "role", "content", "actions", "created_at"}


def completion(payload):
    content = payload if isinstance(payload, str) else json.dumps(payload)
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])


@pytest.fixture
def mock_mode(monkeypatch):
    monkeypatch.setenv("LLM_MOCK", "true")


@pytest.fixture
def live_mode(monkeypatch):
    """Real-LLM path with ``litellm.acompletion`` faked: set ``.reply``/``.error``."""
    monkeypatch.setenv("LLM_MOCK", "false")
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")

    class Fake:
        reply = completion({"message": "ok"})
        error: Exception | None = None

        def __init__(self) -> None:
            self.calls: list[dict] = []

        async def __call__(self, **kwargs):
            self.calls.append(kwargs)
            if self.error is not None:
                raise self.error
            return self.reply

    fake = Fake()
    monkeypatch.setattr(litellm, "acompletion", fake)
    return fake


# --- service level (real DB, controllable source) ---------------------------------


@pytest.fixture
def db():
    database = Database(init_db())
    yield database
    database.close()


@pytest.fixture
def cache():
    return PriceCache()


@pytest.fixture
async def source(db, cache):
    fake = FakeSource(cache)
    await fake.start(load_tracked_tickers(db))
    for ticker in DEFAULT_WATCHLIST:
        cache.update(ticker, 100.0)
    return fake


def stored_messages(db):
    return [
        dict(row)
        for row in db.fetchall("SELECT role, content, actions FROM chat_messages ORDER BY rowid")
    ]


async def test_mock_buy_executes_and_stores(mock_mode, db, cache, source) -> None:
    reply = await send_chat_message(db, cache, source, "buy 5 NVDA")
    assert set(reply) == MESSAGE_KEYS
    assert reply["role"] == "assistant"
    assert reply["content"] == "Mock: buying 5 NVDA."
    assert reply["actions"] == {
        "trades": [
            {
                "ticker": "NVDA",
                "side": "buy",
                "quantity": 5.0,
                "status": "executed",
                "price": 100.0,
                "error": None,
            }
        ],
        "watchlist_changes": [],
    }
    assert get_portfolio(db, cache)["cash_balance"] == 9500.0
    assert stored_messages(db) == [
        {"role": "user", "content": "buy 5 NVDA", "actions": None},
        {
            "role": "assistant",
            "content": "Mock: buying 5 NVDA.",
            "actions": json.dumps(reply["actions"]),
        },
    ]


async def test_mock_no_actions_stores_null_actions(mock_mode, db, cache, source) -> None:
    reply = await send_chat_message(db, cache, source, "  how is my portfolio?  ")
    assert reply["content"] == "Mock: this is FinAlly in mock mode."
    assert reply["actions"] is None
    assert stored_messages(db) == [
        {"role": "user", "content": "how is my portfolio?", "actions": None},
        {"role": "assistant", "content": "Mock: this is FinAlly in mock mode.", "actions": None},
    ]


async def test_mock_add_and_remove_watchlist(mock_mode, db, cache, source) -> None:
    added = await send_chat_message(db, cache, source, "watch pypl")
    assert added["actions"]["watchlist_changes"] == [
        {"ticker": "PYPL", "action": "add", "status": "executed", "error": None}
    ]
    assert "PYPL" in source.tickers
    removed = await send_chat_message(db, cache, source, "remove PYPL")
    assert removed["actions"]["watchlist_changes"][0]["status"] == "executed"
    assert "PYPL" not in [entry["ticker"] for entry in list_watchlist(db)]
    assert "PYPL" not in source.tickers


@pytest.mark.parametrize(
    ("message", "content", "error"),
    [
        (
            "buy 1000 AAPL",
            (
                "Mock: buying 1000 AAPL.\n\nNote: could not buy 1000 AAPL: insufficient cash: "
                "buying 1000 AAPL costs $100,000.00, cash is $10,000.00."
            ),
            "Insufficient cash: buying 1000 AAPL costs $100,000.00, cash is $10,000.00",
        ),
        (
            "sell 5 TSLA",
            (
                "Mock: selling 5 TSLA.\n\nNote: could not sell 5 TSLA: insufficient shares: "
                "cannot sell 5 TSLA, holding 0."
            ),
            "Insufficient shares: cannot sell 5 TSLA, holding 0",
        ),
        (
            "buy 0 AAPL",
            "Mock: buying 0 AAPL.\n\nNote: could not buy 0 AAPL: quantity must be greater than 0.",
            "Quantity must be greater than 0",
        ),
        (
            "buy 1 TOOLONGX",
            "Mock: buying 1 TOOLONGX.\n\nNote: could not buy 1 TOOLONGX: invalid ticker format.",
            "Invalid ticker format",
        ),
    ],
)
async def test_mock_failed_trade_note(mock_mode, db, cache, source, message, content, error):
    reply = await send_chat_message(db, cache, source, message)
    assert reply["content"] == content
    [trade] = reply["actions"]["trades"]
    assert trade["status"] == "failed"
    assert trade["price"] is None
    assert trade["error"] == error
    assert get_portfolio(db, cache)["cash_balance"] == 10000.0
    # The note is part of the stored reply too.
    assert stored_messages(db)[1]["content"] == content


@pytest.mark.parametrize(
    ("message", "content"),
    [
        (
            "remove PYPL",
            (
                "Mock: removing PYPL from your watchlist.\n\n"
                "Note: could not remove PYPL from your watchlist: PYPL is not on the watchlist."
            ),
        ),
        (
            "add TOOLONGX",
            (
                "Mock: adding TOOLONGX to your watchlist.\n\n"
                "Note: could not add TOOLONGX to your watchlist: invalid ticker format."
            ),
        ),
    ],
)
async def test_mock_failed_watchlist_note(mock_mode, db, cache, source, message, content):
    reply = await send_chat_message(db, cache, source, message)
    assert reply["content"] == content
    [change] = reply["actions"]["watchlist_changes"]
    assert change["status"] == "failed"
    assert change["error"]


async def test_price_unavailable_fails_the_trade(mock_mode, db, cache, source) -> None:
    source.auto_price = None  # Massive mode: a new ticker has no price yet
    reply = await send_chat_message(db, cache, source, "buy 1 PYPL")
    [trade] = reply["actions"]["trades"]
    assert trade["status"] == "failed"
    assert trade["error"] == "Price not yet available for PYPL"
    assert reply["content"].endswith(
        "Note: could not buy 1 PYPL: price not yet available for PYPL."
    )


async def test_actions_run_trades_then_watchlist_sequentially(db, cache, source) -> None:
    reply = LLMResponse(
        message="Placing orders.",
        trades=[
            TradeRequest(ticker="aapl", side="buy", quantity=10),
            TradeRequest(ticker="AAPL", side="buy", quantity=1000),  # fails: cash
            TradeRequest(ticker="AAPL", side="sell", quantity=4),  # still runs
        ],
        watchlist_changes=[
            WatchlistChangeRequest(ticker="PYPL", action="add"),
            WatchlistChangeRequest(ticker="ZZZZ", action="remove"),  # fails: 404
        ],
    )
    actions = await execute_actions(db, cache, source, reply)
    assert [(t["ticker"], t["quantity"], t["status"]) for t in actions["trades"]] == [
        ("AAPL", 10.0, "executed"),
        ("AAPL", 1000.0, "failed"),
        ("AAPL", 4.0, "executed"),
    ]
    assert [(c["ticker"], c["status"]) for c in actions["watchlist_changes"]] == [
        ("PYPL", "executed"),
        ("ZZZZ", "failed"),
    ]
    # One failure did not roll back the others.
    assert get_portfolio(db, cache)["positions"][0]["quantity"] == 6.0
    assert failure_notes(actions) == [
        (
            "Note: could not buy 1000 AAPL: insufficient cash: buying 1000 AAPL costs "
            "$100,000.00, cash is $9,000.00."
        ),
        "Note: could not remove ZZZZ from your watchlist: ZZZZ is not on the watchlist.",
    ]


async def test_unexpected_service_error_is_contained(db, cache, source, monkeypatch) -> None:
    async def boom(*args, **kwargs):
        raise RuntimeError("database exploded")

    monkeypatch.setattr("app.services.chat.execute_trade", boom)
    reply = LLMResponse(
        message="m",
        trades=[TradeRequest(ticker="AAPL", side="buy", quantity=1)],
        watchlist_changes=[WatchlistChangeRequest(ticker="PYPL", action="add")],
    )
    actions = await execute_actions(db, cache, source, reply)
    assert actions["trades"][0]["error"] == "Unexpected error"
    assert actions["watchlist_changes"][0]["status"] == "executed"


def test_compose_content() -> None:
    assert compose_content("Hi. ", []) == "Hi."
    assert compose_content("Hi.", ["Note: a.", "Note: b."]) == "Hi.\n\nNote: a.\nNote: b."
    assert compose_content("", ["Note: a."]) == "Note: a."


def test_failure_notes_none() -> None:
    assert failure_notes(None) == []
    assert failure_notes({"trades": [], "watchlist_changes": []}) == []


async def test_empty_message_rejected(mock_mode, db, cache, source) -> None:
    with pytest.raises(InvalidInputError):
        await send_chat_message(db, cache, source, "   ")
    with pytest.raises(InvalidInputError):
        await send_chat_message(db, cache, source, "x" * 4001)
    assert stored_messages(db) == []


# --- live path with litellm faked ---------------------------------------------------


async def test_live_reply_executes_and_stores(live_mode, db, cache, source) -> None:
    live_mode.reply = completion(
        {
            "message": "Placing an order for 2 MSFT and adding PYPL.",
            "trades": [{"ticker": "MSFT", "side": "buy", "quantity": 2}],
            "watchlist_changes": [{"ticker": "PYPL", "action": "add"}],
        }
    )
    reply = await send_chat_message(db, cache, source, "get me 2 msft and watch paypal")
    assert reply["content"] == "Placing an order for 2 MSFT and adding PYPL."
    assert reply["actions"]["trades"][0]["status"] == "executed"
    assert reply["actions"]["watchlist_changes"][0]["status"] == "executed"
    assert len(stored_messages(db)) == 2


async def test_live_prompt_has_context_and_last_20_messages(live_mode, db, cache, source):
    with db.transaction() as conn:
        for i in range(25):
            conn.execute(
                "INSERT INTO chat_messages (id, role, content, created_at) VALUES (?, ?, ?, ?)",
                (
                    new_id(),
                    "user" if i % 2 == 0 else "assistant",
                    f"m{i}",
                    f"2026-01-01T00:00:{i:02d}",
                ),
            )
    await send_chat_message(db, cache, source, "what now?")
    messages = live_mode.calls[0]["messages"]
    assert messages[0]["role"] == "system"
    # The live context sits after the history, right before the new message.
    context = messages[-2]["content"]
    assert context.startswith("Live portfolio and watchlist as of ")
    assert '"cash_balance": 10000.0' in context
    assert '"watchlist"' in context
    history = messages[1:-2]
    assert len(history) == CONTEXT_MESSAGES
    # Each history message carries its stored time (naive timestamps are read as UTC).
    assert [m["content"] for m in history] == [f"[00:00:{i:02d}Z] m{i}" for i in range(5, 25)]
    assert messages[-1] == {"role": "user", "content": "what now?"}


@pytest.mark.parametrize(
    "setup",
    [
        lambda fake: setattr(fake, "reply", completion("this is not json")),
        lambda fake: setattr(fake, "reply", completion({"trades": []})),
        lambda fake: setattr(
            fake, "error", litellm.Timeout(message="t", model="m", llm_provider="openrouter")
        ),
        lambda fake: setattr(fake, "error", ConnectionError("no network")),
    ],
    ids=["malformed", "schema-mismatch", "timeout", "network"],
)
async def test_live_failure_is_friendly_and_stores_nothing(
    live_mode, db, cache, source, setup, caplog
) -> None:
    setup(live_mode)
    reply = await send_chat_message(db, cache, source, "buy 5 NVDA")
    assert set(reply) == MESSAGE_KEYS
    assert reply["role"] == "assistant"
    assert reply["content"] == LLM_UNAVAILABLE_MESSAGE
    assert reply["actions"] is None
    assert stored_messages(db) == []
    assert get_portfolio(db, cache)["cash_balance"] == 10000.0
    assert any("Chat LLM call failed" in record.message for record in caplog.records)


async def test_missing_api_key_is_friendly(monkeypatch, db, cache, source, caplog) -> None:
    monkeypatch.delenv("LLM_MOCK", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    reply = await send_chat_message(db, cache, source, "buy 5 NVDA")
    assert reply["content"] == NO_API_KEY_MESSAGE
    assert reply["actions"] is None
    assert stored_messages(db) == []
    assert any("OPENROUTER_API_KEY" in record.message for record in caplog.records)


async def test_portfolio_context(db, cache, source) -> None:
    cache.update("AAPL", 200.0)
    await execute_trade(db, cache, source, "AAPL", "buy", 10)
    context = build_portfolio_context(db, cache)
    assert context["cash_balance"] == 8000.0
    assert context["total_value"] == 10000.0
    assert context["positions"][0]["ticker"] == "AAPL"
    assert context["positions"][0]["weight_percent"] == 20.0
    assert {"ticker": "AAPL", "price": 200.0} == {
        k: v for k, v in context["watchlist"][0].items() if k != "day_change_percent"
    }
    assert len(context["watchlist"]) == len(DEFAULT_WATCHLIST)


def test_history_ascending_and_limited(db) -> None:
    with db.transaction() as conn:
        for i in range(5):
            conn.execute(
                "INSERT INTO chat_messages (id, role, content, actions, created_at) "
                "VALUES (?, 'assistant', ?, ?, ?)",
                (
                    new_id(),
                    f"m{i}",
                    json.dumps({"trades": [], "watchlist_changes": []}) if i == 4 else None,
                    f"2026-01-01T00:00:0{i}",
                ),
            )
    messages = get_chat_history(db, limit=3)
    assert [m["content"] for m in messages] == ["m2", "m3", "m4"]
    assert messages[0]["actions"] is None
    assert messages[2]["actions"] == {"trades": [], "watchlist_changes": []}


# --- routes ---------------------------------------------------------------------------


@pytest.fixture
def app():
    return create_app(static_dir=None)


@pytest.fixture
def client(app):
    with TestClient(app) as test_client:
        source = app.state.market_source
        task, source._task = source._task, None
        task.cancel()
        yield test_client


def test_post_chat_route_shape(mock_mode, app, client) -> None:
    app.state.price_cache.update("AAPL", 190.5)
    response = client.post("/api/chat", json={"message": "buy 1 AAPL"})
    assert response.status_code == 200
    body = response.json()
    assert set(body) == MESSAGE_KEYS
    assert body["role"] == "assistant"
    assert body["actions"]["trades"] == [
        {
            "ticker": "AAPL",
            "side": "buy",
            "quantity": 1.0,
            "status": "executed",
            "price": 190.5,
            "error": None,
        }
    ]
    assert body["actions"]["watchlist_changes"] == []
    positions = client.get("/api/portfolio").json()["positions"]
    assert positions[0]["ticker"] == "AAPL"


def test_history_route_restores_conversation(mock_mode, client) -> None:
    assert client.get("/api/chat/history").json() == {"messages": []}
    client.post("/api/chat", json={"message": "hello"})
    client.post("/api/chat", json={"message": "add PYPL"})
    response = client.get("/api/chat/history")
    assert response.status_code == 200
    messages = response.json()["messages"]
    assert [(m["role"], m["content"]) for m in messages] == [
        ("user", "hello"),
        ("assistant", "Mock: this is FinAlly in mock mode."),
        ("user", "add PYPL"),
        ("assistant", "Mock: adding PYPL to your watchlist."),
    ]
    assert all(set(m) == MESSAGE_KEYS for m in messages)
    assert messages[0]["actions"] is None
    assert messages[3]["actions"]["watchlist_changes"][0]["status"] == "executed"
    last_two = client.get("/api/chat/history", params={"limit": 2}).json()["messages"]
    assert [m["role"] for m in last_two] == ["user", "assistant"]
    assert last_two[0]["content"] == "add PYPL"


@pytest.mark.parametrize("limit", [0, -1, 1001, "abc"])
def test_history_route_bad_limit(client, limit) -> None:
    response = client.get("/api/chat/history", params={"limit": limit})
    assert response.status_code == 400
    assert isinstance(response.json()["detail"], str)


@pytest.mark.parametrize("body", [{}, {"message": 5}, {"message": ""}, {"message": "   "}])
def test_post_chat_bad_body(mock_mode, client, body) -> None:
    response = client.post("/api/chat", json=body)
    assert response.status_code == 400
    assert isinstance(response.json()["detail"], str)


def test_post_chat_llm_failure_is_200(live_mode, client) -> None:
    live_mode.error = ConnectionError("down")
    response = client.post("/api/chat", json={"message": "hi"})
    assert response.status_code == 200
    body = response.json()
    assert body["content"] == LLM_UNAVAILABLE_MESSAGE
    assert body["actions"] is None
    assert client.get("/api/chat/history").json() == {"messages": []}


def test_post_chat_without_key_is_200(monkeypatch, client) -> None:
    monkeypatch.delenv("LLM_MOCK", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    response = client.post("/api/chat", json={"message": "hi"})
    assert response.status_code == 200
    assert response.json()["content"] == NO_API_KEY_MESSAGE
