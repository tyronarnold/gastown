"""LLM layer: mock-mode rules, structured-output parsing, the LiteLLM call (PLAN.md §9, §12)."""

import asyncio
import json
import re
from datetime import UTC, datetime
from types import SimpleNamespace

import litellm
import pytest

from app.llm import (
    MODEL,
    SYSTEM_PROMPT,
    LLMError,
    LLMResponse,
    MissingAPIKeyError,
    TradeRequest,
    WatchlistChangeRequest,
    build_messages,
    is_mock_mode,
    mock_response,
    parse_response,
    request_completion,
)
from app.llm import client as llm_client

# --- mock mode ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        (
            "buy 5 NVDA",
            LLMResponse(
                message="Mock: buying 5 NVDA.",
                trades=[TradeRequest(ticker="NVDA", side="buy", quantity=5)],
            ),
        ),
        (
            "Please BUY 0.5 aapl now",
            LLMResponse(
                message="Mock: buying 0.5 AAPL.",
                trades=[TradeRequest(ticker="AAPL", side="buy", quantity=0.5)],
            ),
        ),
        (
            "Buy 10 brk.b.",
            LLMResponse(
                message="Mock: buying 10 BRK.B.",
                trades=[TradeRequest(ticker="BRK.B", side="buy", quantity=10)],
            ),
        ),
        (
            "sell 3 TSLA",
            LLMResponse(
                message="Mock: selling 3 TSLA.",
                trades=[TradeRequest(ticker="TSLA", side="sell", quantity=3)],
            ),
        ),
        (
            "SELL 2.25 msft please",
            LLMResponse(
                message="Mock: selling 2.25 MSFT.",
                trades=[TradeRequest(ticker="MSFT", side="sell", quantity=2.25)],
            ),
        ),
        (
            "add PYPL",
            LLMResponse(
                message="Mock: adding PYPL to your watchlist.",
                watchlist_changes=[WatchlistChangeRequest(ticker="PYPL", action="add")],
            ),
        ),
        (
            "Watch pypl for me",
            LLMResponse(
                message="Mock: adding PYPL to your watchlist.",
                watchlist_changes=[WatchlistChangeRequest(ticker="PYPL", action="add")],
            ),
        ),
        (
            "Remove nflx",
            LLMResponse(
                message="Mock: removing NFLX from your watchlist.",
                watchlist_changes=[WatchlistChangeRequest(ticker="NFLX", action="remove")],
            ),
        ),
        ("hello there", LLMResponse(message="Mock: this is FinAlly in mock mode.")),
        # "buy" needs a quantity; "address" is not "add".
        ("buy NVDA", LLMResponse(message="Mock: this is FinAlly in mock mode.")),
        ("what is my address", LLMResponse(message="Mock: this is FinAlly in mock mode.")),
    ],
)
def test_mock_rules(message, expected) -> None:
    assert mock_response(message) == expected


@pytest.mark.parametrize(
    ("message", "rule"),
    [
        # Table order, not position in the message: buy beats sell beats add beats remove.
        ("sell 2 AAPL then buy 3 MSFT", "Mock: buying 3 MSFT."),
        ("add PYPL and sell 1 AAPL", "Mock: selling 1 AAPL."),
        ("remove TSLA and add PYPL", "Mock: adding PYPL to your watchlist."),
    ],
)
def test_mock_first_rule_in_table_order_wins(message, rule) -> None:
    reply = mock_response(message)
    assert reply.message == rule
    assert len(reply.trades) + len(reply.watchlist_changes) == 1


def test_mock_captures_without_validating() -> None:
    # Validation is the services' job: these become actions that fail.
    assert mock_response("buy 0 AAPL").trades == [
        TradeRequest(ticker="AAPL", side="buy", quantity=0)
    ]
    assert mock_response("add TOOLONGX").watchlist_changes == [
        WatchlistChangeRequest(ticker="TOOLONGX", action="add")
    ]


@pytest.mark.parametrize(
    ("value", "expected"), [("true", True), (" TRUE ", True), ("false", False), ("", False)]
)
def test_is_mock_mode(monkeypatch, value, expected) -> None:
    monkeypatch.setenv("LLM_MOCK", value)
    assert is_mock_mode() is expected


def test_is_mock_mode_unset(monkeypatch) -> None:
    monkeypatch.delenv("LLM_MOCK", raising=False)
    assert is_mock_mode() is False


# --- parsing --------------------------------------------------------------------


def test_parse_full_response() -> None:
    reply = parse_response(
        json.dumps(
            {
                "message": "Placing an order for 10 AAPL.",
                "trades": [{"ticker": "AAPL", "side": "buy", "quantity": 10}],
                "watchlist_changes": [{"ticker": "PYPL", "action": "add"}],
            }
        )
    )
    assert reply.message == "Placing an order for 10 AAPL."
    assert reply.trades == [TradeRequest(ticker="AAPL", side="buy", quantity=10)]
    assert reply.watchlist_changes == [WatchlistChangeRequest(ticker="PYPL", action="add")]


def test_parse_message_only_defaults_to_no_actions() -> None:
    reply = parse_response('{"message": "Your portfolio is 60% tech."}')
    assert reply == LLMResponse(message="Your portfolio is 60% tech.")


def test_parse_empty_action_lists() -> None:
    reply = parse_response('{"message": "ok", "trades": [], "watchlist_changes": []}')
    assert reply.trades == [] and reply.watchlist_changes == []


def test_parse_fractional_and_sell() -> None:
    reply = parse_response(
        '{"message": "m", "trades": [{"ticker": "MSFT", "side": "sell", "quantity": 0.25}]}'
    )
    assert reply.trades[0].quantity == 0.25 and reply.trades[0].side == "sell"


def test_parse_tolerates_code_fence() -> None:
    reply = parse_response('```json\n{"message": "fenced"}\n```')
    assert reply.message == "fenced"


@pytest.mark.parametrize(
    "content",
    [
        None,
        "",
        "   ",
        "not json at all",
        '{"message": "unterminated',
        "[]",
        '{"trades": []}',  # message is required
        '{"message": 42}',
        '{"message": "m", "trades": [{"ticker": "AAPL", "side": "hold", "quantity": 1}]}',
        '{"message": "m", "trades": [{"ticker": "AAPL", "side": "buy"}]}',
        '{"message": "m", "trades": [{"ticker": "AAPL", "side": "buy", "quantity": "ten"}]}',
        '{"message": "m", "watchlist_changes": [{"ticker": "PYPL", "action": "toggle"}]}',
        '{"message": "m", "trades": {"ticker": "AAPL"}}',
        '{"message": "m", "unexpected": true}',
    ],
)
def test_parse_malformed_raises_llm_error(content) -> None:
    with pytest.raises(LLMError):
        parse_response(content)


# --- prompt -----------------------------------------------------------------------


NOW = datetime(2026, 12, 15, 8, 53, 10, 456789, tzinfo=UTC)


def test_build_messages_order() -> None:
    history = [
        {
            "role": "user",
            "content": "hi",
            "id": "1",
            "actions": None,
            "created_at": "2026-12-15T08:51:04.123456+00:00",
        },
        {
            "role": "assistant",
            "content": "hello",
            "id": "2",
            "actions": None,
            "created_at": "2026-12-15T08:51:06.987654+00:00",
        },
    ]
    messages = build_messages("buy 1 AAPL", {"cash_balance": 10000.0}, history, now=NOW)
    # SYSTEM_PROMPT first, then the timestamped history...
    assert messages[0] == {"role": "system", "content": SYSTEM_PROMPT}
    assert messages[1:3] == [
        {"role": "user", "content": "[08:51:04Z] hi"},
        {"role": "assistant", "content": "[08:51:06Z] hello"},
    ]
    # ...then the live context, labelled with the current time, right before the new message.
    context = messages[3]
    assert context["role"] == "user"
    assert context["content"].startswith("Live portfolio and watchlist as of 08:53:10Z")
    assert '"cash_balance": 10000.0' in context["content"]
    assert messages[4] == {"role": "user", "content": "buy 1 AAPL"}
    assert len(messages) == 5


def test_history_items_carry_utc_time_prefixes() -> None:
    history = [
        {"role": "user", "content": "a", "created_at": "2026-12-15T08:51:04+00:00"},
        # Another offset is converted to UTC; a naive timestamp is read as UTC.
        {"role": "assistant", "content": "b", "created_at": "2026-12-15T10:52:05+02:00"},
        {"role": "user", "content": "c", "created_at": "2026-12-15T08:52:06"},
        {"role": "assistant", "content": "d", "created_at": "2026-12-15T08:52:07Z"},
    ]
    contents = [m["content"] for m in build_messages("q", {}, history, now=NOW)[1:-2]]
    assert contents == ["[08:51:04Z] a", "[08:52:05Z] b", "[08:52:06Z] c", "[08:52:07Z] d"]


@pytest.mark.parametrize("created_at", [None, "", "not a time"])
def test_history_without_usable_time_is_sent_unprefixed(created_at) -> None:
    history = [{"role": "user", "content": "earlier", "created_at": created_at}]
    assert build_messages("q", {}, history, now=NOW)[1] == {"role": "user", "content": "earlier"}
    no_key = [{"role": "user", "content": "earlier"}]
    assert build_messages("q", {}, no_key, now=NOW)[1] == {"role": "user", "content": "earlier"}


def test_live_context_comes_last_even_without_history() -> None:
    messages = build_messages("hi", {"cash_balance": 1.0}, [], now=NOW)
    assert [m["role"] for m in messages] == ["system", "user", "user"]
    assert messages[1]["content"].startswith("Live portfolio and watchlist as of 08:53:10Z")
    assert messages[2] == {"role": "user", "content": "hi"}


def test_live_context_defaults_to_the_current_time() -> None:
    context = build_messages("hi", {}, [])[-2]["content"]
    assert re.match(r"Live portfolio and watchlist as of \d\d:\d\d:\d\dZ ", context)


def test_system_prompt_guidance() -> None:
    assert "FinAlly, an AI trading assistant" in SYSTEM_PROMPT
    assert "neutrally" in SYSTEM_PROMPT
    assert "JSON" in SYSTEM_PROMPT


def test_system_prompt_treats_earlier_quotes_as_point_in_time() -> None:
    # Live prices move between turns; the model must not "correct" its own earlier quotes.
    assert "correct at that point in time" in SYSTEM_PROMPT
    assert 'Never "correct" or apologize for an earlier quote' in SYSTEM_PROMPT
    # The prompt names the timestamp prefix on earlier turns and the live context's label.
    assert "[08:51:04Z]" in SYSTEM_PROMPT
    assert '"Live portfolio and watchlist as of <time>"' in SYSTEM_PROMPT
    context_message = build_messages("hi", {}, [], now=NOW)[-2]["content"]
    assert context_message.startswith("Live portfolio and watchlist as of ")


# --- the LiteLLM call -------------------------------------------------------------


def completion(content):
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])


@pytest.fixture
def api_key(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")


@pytest.fixture
def fake_llm(monkeypatch, api_key):
    """Replace ``litellm.acompletion``; set ``.reply`` / ``.error``, read ``.calls``."""

    class Fake:
        reply = completion('{"message": "ok"}')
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


async def test_request_completion_call_parameters(fake_llm) -> None:
    history = [{"role": "user", "content": "earlier"}]
    reply = await request_completion("how am I doing?", {"total_value": 1.0}, history)
    assert reply == LLMResponse(message="ok")
    [call] = fake_llm.calls
    assert call["model"] == MODEL == "openrouter/anthropic/claude-haiku-5.5"
    assert call["response_format"] is LLMResponse
    assert call["extra_body"] == {"provider": {"order": ["cerebras"]}}
    assert call["reasoning_effort"] == "low"
    assert call["timeout"] == 30
    assert call["api_key"] == "test-key"
    messages = call["messages"]
    assert messages[1] == {"role": "user", "content": "earlier"}
    assert messages[-2]["content"].startswith("Live portfolio and watchlist as of ")
    assert messages[-1] == {"role": "user", "content": "how am I doing?"}


async def test_request_completion_without_key(monkeypatch, fake_llm) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "  ")
    with pytest.raises(MissingAPIKeyError):
        await request_completion("hi", {}, [])
    assert fake_llm.calls == []


async def test_request_completion_litellm_timeout(fake_llm) -> None:
    fake_llm.error = litellm.Timeout(message="timed out", model=MODEL, llm_provider="openrouter")
    with pytest.raises(LLMError, match="(?i)time"):
        await request_completion("hi", {}, [])


async def test_request_completion_backstop_timeout(monkeypatch, api_key) -> None:
    async def hang(**kwargs):
        await asyncio.sleep(10)

    monkeypatch.setattr(litellm, "acompletion", hang)
    monkeypatch.setattr(llm_client, "TIMEOUT_SECONDS", 0.01)
    monkeypatch.setattr(llm_client, "BACKSTOP_SECONDS", 0.05)
    with pytest.raises(LLMError, match="timed out"):
        await request_completion("hi", {}, [])


@pytest.mark.parametrize(
    "error",
    [
        ConnectionError("network down"),
        RuntimeError("HTTP 502 from upstream"),
    ],
)
async def test_request_completion_call_errors(fake_llm, error) -> None:
    fake_llm.error = error
    with pytest.raises(LLMError):
        await request_completion("hi", {}, [])


@pytest.mark.parametrize(
    "reply",
    [
        completion("I am not JSON"),
        completion(None),
        SimpleNamespace(choices=[]),
        SimpleNamespace(),
    ],
)
async def test_request_completion_bad_reply(fake_llm, reply) -> None:
    fake_llm.reply = reply
    with pytest.raises(LLMError):
        await request_completion("hi", {}, [])


async def test_request_completion_parsed_dict_content(fake_llm) -> None:
    fake_llm.reply = completion({"message": "already parsed"})
    assert (await request_completion("hi", {}, [])).message == "already parsed"
