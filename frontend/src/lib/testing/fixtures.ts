/** Test fixtures shared by unit tests. Not imported by app code. */
import type { Position, PriceMap, PriceUpdate } from "../types";

export function priceUpdate(
  ticker: string,
  price: number,
  timestamp: number,
  overrides: Partial<PriceUpdate> = {},
): PriceUpdate {
  return {
    ticker,
    price,
    previous_price: price,
    reference_price: price,
    timestamp,
    change: 0,
    change_percent: 0,
    day_change_percent: 0,
    direction: "flat",
    ...overrides,
  };
}

export function priceMap(...updates: PriceUpdate[]): PriceMap {
  return Object.fromEntries(updates.map((u) => [u.ticker, u]));
}

export function position(overrides: Partial<Position> & Pick<Position, "ticker">): Position {
  return {
    quantity: 1,
    avg_cost: 100,
    current_price: null,
    market_value: 100,
    unrealized_pnl: 0,
    unrealized_pnl_percent: 0,
    ...overrides,
  };
}
