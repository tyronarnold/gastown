import { describe, expect, it } from "vitest";
import { computeLivePortfolio, latestPrice, round2, valuePosition } from "./portfolio";
import { position, priceMap, priceUpdate } from "./testing/fixtures";
import type { Portfolio } from "./types";

describe("round2", () => {
  it("rounds to cents", () => {
    expect(round2(1.005)).toBe(1.01);
    expect(round2(0.388)).toBe(0.39);
    expect(round2(-7.404)).toBe(-7.4);
  });
});

describe("latestPrice", () => {
  const pos = position({ ticker: "AAPL", current_price: 190 });

  it("prefers the live SSE price", () => {
    expect(latestPrice(pos, priceMap(priceUpdate("AAPL", 191.24, 1)))).toBe(191.24);
  });

  it("falls back to the server price, then null", () => {
    expect(latestPrice(pos, {})).toBe(190);
    expect(latestPrice({ ...pos, current_price: null }, {})).toBeNull();
  });
});

describe("valuePosition", () => {
  it("matches the §8 example (10 AAPL @ 190.50, now 191.24)", () => {
    const valued = valuePosition(position({ ticker: "AAPL", quantity: 10, avg_cost: 190.5 }), 191.24);
    expect(valued).toMatchObject({
      current_price: 191.24,
      market_value: 1912.4,
      unrealized_pnl: 7.4,
      unrealized_pnl_percent: 0.39,
    });
  });

  it("values a loss", () => {
    const valued = valuePosition(position({ ticker: "X", quantity: 4, avg_cost: 50 }), 45);
    expect(valued).toMatchObject({ market_value: 180, unrealized_pnl: -20, unrealized_pnl_percent: -10 });
  });

  it("values at avg cost when there is no price", () => {
    const valued = valuePosition(position({ ticker: "X", quantity: 3, avg_cost: 20 }), null);
    expect(valued).toMatchObject({
      current_price: null,
      market_value: 60,
      unrealized_pnl: 0,
      unrealized_pnl_percent: 0,
    });
  });

  it("handles fractional quantities", () => {
    const valued = valuePosition(position({ ticker: "X", quantity: 0.5, avg_cost: 100 }), 110);
    expect(valued).toMatchObject({ market_value: 55, unrealized_pnl: 5, unrealized_pnl_percent: 10 });
  });
});

describe("computeLivePortfolio", () => {
  const portfolio: Portfolio = {
    cash_balance: 8095,
    positions_value: 1912.4,
    total_value: 10007.4,
    unrealized_pnl: 7.4,
    positions: [
      position({ ticker: "AAPL", quantity: 10, avg_cost: 190.5, current_price: 191.24 }),
      position({ ticker: "NVDA", quantity: 2, avg_cost: 800, current_price: null }),
    ],
  };

  it("total = cash + Σ(quantity × latest price)", () => {
    const live = computeLivePortfolio(
      portfolio,
      priceMap(priceUpdate("AAPL", 200, 1), priceUpdate("NVDA", 850, 1)),
    );
    expect(live.positions_value).toBe(10 * 200 + 2 * 850);
    expect(live.total_value).toBe(8095 + 3700);
    expect(live.unrealized_pnl).toBe(10 * 9.5 + 2 * 50);
    expect(live.cash_balance).toBe(8095);
    expect(live.positions.map((p) => p.current_price)).toEqual([200, 850]);
  });

  it("uses the server price or avg cost for tickers missing from the stream", () => {
    const live = computeLivePortfolio(portfolio, {});
    // AAPL at the server's 191.24, NVDA (no price) at its 800 avg cost.
    expect(live.positions_value).toBe(1912.4 + 1600);
    expect(live.total_value).toBe(8095 + 1912.4 + 1600);
    expect(live.unrealized_pnl).toBe(7.4);
    expect(live.positions[1].current_price).toBeNull();
  });

  it("recomputes on every event without mutating its input", () => {
    const before = structuredClone(portfolio);
    const a = computeLivePortfolio(portfolio, priceMap(priceUpdate("AAPL", 190, 1)));
    const b = computeLivePortfolio(portfolio, priceMap(priceUpdate("AAPL", 192, 2)));
    expect(b.total_value - a.total_value).toBeCloseTo(20, 6);
    expect(portfolio).toEqual(before);
  });

  it("is just cash with no positions", () => {
    const live = computeLivePortfolio(
      { cash_balance: 10000, positions_value: 0, total_value: 10000, unrealized_pnl: 0, positions: [] },
      priceMap(priceUpdate("AAPL", 190, 1)),
    );
    expect(live).toEqual({
      cash_balance: 10000,
      positions_value: 0,
      total_value: 10000,
      unrealized_pnl: 0,
      positions: [],
    });
  });

  it("rounds totals from unrounded sums", () => {
    const live = computeLivePortfolio(
      {
        cash_balance: 0,
        positions_value: 0,
        total_value: 0,
        unrealized_pnl: 0,
        positions: [
          position({ ticker: "A", quantity: 1, avg_cost: 1 }),
          position({ ticker: "B", quantity: 1, avg_cost: 1 }),
          position({ ticker: "C", quantity: 1, avg_cost: 1 }),
        ],
      },
      priceMap(priceUpdate("A", 1.004, 1), priceUpdate("B", 1.004, 1), priceUpdate("C", 1.004, 1)),
    );
    // Per-position values round to 1.00 each, but the true total is 3.012.
    expect(live.positions.map((p) => p.market_value)).toEqual([1, 1, 1]);
    expect(live.positions_value).toBe(3.01);
  });
});
