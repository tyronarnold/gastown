import { describe, expect, it } from "vitest";
import {
  actionLines,
  describeTrade,
  describeWatchlistChange,
  formatChatTime,
  mergeHistory,
  normalizeMessage,
} from "./chat";
import type { ChatMessage, TradeAction, WatchlistChangeAction } from "./types";

function trade(overrides: Partial<TradeAction> = {}): TradeAction {
  return {
    ticker: "NVDA",
    side: "buy",
    quantity: 5,
    status: "executed",
    price: 875.2,
    error: null,
    ...overrides,
  };
}

function change(overrides: Partial<WatchlistChangeAction> = {}): WatchlistChangeAction {
  return { ticker: "PYPL", action: "add", status: "executed", error: null, ...overrides };
}

function message(id: string, overrides: Partial<ChatMessage> = {}): ChatMessage {
  return {
    id,
    role: "user",
    content: id,
    actions: null,
    created_at: "2026-12-05T14:30:00Z",
    ...overrides,
  };
}

describe("describeTrade", () => {
  it("confirms executed buys and sells with the fill price", () => {
    expect(describeTrade(trade())).toBe("Bought 5 NVDA @ 875.20");
    expect(describeTrade(trade({ side: "sell", quantity: 0.5, price: 1234.5 }))).toBe(
      "Sold 0.5 NVDA @ 1,234.50",
    );
  });

  it("omits the price when an executed trade has none", () => {
    expect(describeTrade(trade({ price: null }))).toBe("Bought 5 NVDA");
  });

  it("reports failures with the backend's error", () => {
    expect(
      describeTrade(trade({ status: "failed", price: null, error: "Insufficient cash" })),
    ).toBe("Buy 5 NVDA failed: Insufficient cash");
    expect(describeTrade(trade({ side: "sell", status: "failed", price: null, error: null }))).toBe(
      "Sell 5 NVDA failed: unknown error",
    );
  });
});

describe("describeWatchlistChange", () => {
  it("confirms executed adds and removes", () => {
    expect(describeWatchlistChange(change())).toBe("Added PYPL to watchlist");
    expect(describeWatchlistChange(change({ action: "remove" }))).toBe("Removed PYPL from watchlist");
  });

  it("reports failures with the backend's error", () => {
    expect(
      describeWatchlistChange(change({ status: "failed", error: "Invalid ticker format" })),
    ).toBe("Add PYPL to watchlist failed: Invalid ticker format");
    expect(describeWatchlistChange(change({ action: "remove", status: "failed", error: "" }))).toBe(
      "Remove PYPL from watchlist failed: unknown error",
    );
  });
});

describe("actionLines", () => {
  it("is empty for null actions", () => {
    expect(actionLines(null)).toEqual([]);
  });

  it("lists trades then watchlist changes, with status and stable keys", () => {
    const lines = actionLines({
      trades: [trade(), trade({ ticker: "TSLA", status: "failed", price: null, error: "No price" })],
      watchlist_changes: [change({ status: "failed", error: "Invalid ticker format" })],
    });
    expect(lines).toEqual([
      { key: "trade-0", kind: "trade", status: "executed", ticker: "NVDA", text: "Bought 5 NVDA @ 875.20" },
      { key: "trade-1", kind: "trade", status: "failed", ticker: "TSLA", text: "Buy 5 TSLA failed: No price" },
      {
        key: "watchlist-0",
        kind: "watchlist",
        status: "failed",
        ticker: "PYPL",
        text: "Add PYPL to watchlist failed: Invalid ticker format",
      },
    ]);
  });
});

describe("mergeHistory", () => {
  it("puts history first and keeps local messages it lacks", () => {
    const merged = mergeHistory([message("a"), message("b")], [message("local-1")]);
    expect(merged.map((m) => m.id)).toEqual(["a", "b", "local-1"]);
  });

  it("drops local entries the history already holds", () => {
    const merged = mergeHistory([message("a"), message("b")], [message("b"), message("local-1")]);
    expect(merged.map((m) => m.id)).toEqual(["a", "b", "local-1"]);
  });

  it("handles an empty history", () => {
    expect(mergeHistory([], [])).toEqual([]);
  });
});

describe("normalizeMessage", () => {
  it("trims, and rejects blank input", () => {
    expect(normalizeMessage("  buy 5 AAPL \n")).toBe("buy 5 AAPL");
    expect(normalizeMessage("   \n\t")).toBeNull();
    expect(normalizeMessage("")).toBeNull();
  });
});

describe("formatChatTime", () => {
  it("formats a valid timestamp as HH:MM", () => {
    expect(formatChatTime("2026-12-05T14:30:00Z")).toMatch(/^\d{2}:\d{2}$/);
  });

  it("is empty for an invalid timestamp", () => {
    expect(formatChatTime("not a date")).toBe("");
  });
});
