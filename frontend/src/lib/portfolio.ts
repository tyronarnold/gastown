/**
 * Live portfolio valuation on the client (planning/PLAN.md §10 Data Flow).
 *
 * Positions and cash come from `GET /api/portfolio`; prices come from the
 * latest SSE event. Recomputed on every SSE event:
 *   market value = quantity × price
 *   total value  = cash + Σ market value
 * A position with no price (neither live nor from the server) is valued at
 * `avg_cost`, matching the backend rule (§8).
 */
import type { Portfolio, Position, PriceMap } from "./types";

/** Round to cents (2 decimals), as the API does for money and percents. */
export function round2(value: number): number {
  return Math.round((value + Number.EPSILON) * 100) / 100;
}

/** The price to value a position at: live SSE price, else the server's, else `null`. */
export function latestPrice(position: Position, prices: PriceMap): number | null {
  return prices[position.ticker]?.price ?? position.current_price ?? null;
}

/** Revalue one position at `price` (`null` → valued at avg cost). */
export function valuePosition(position: Position, price: number | null): Position {
  const valuationPrice = price ?? position.avg_cost;
  const costBasis = position.quantity * position.avg_cost;
  const marketValue = position.quantity * valuationPrice;
  const pnl = marketValue - costBasis;
  const pnlPercent =
    position.avg_cost > 0 ? ((valuationPrice - position.avg_cost) / position.avg_cost) * 100 : 0;
  return {
    ...position,
    current_price: price,
    market_value: round2(marketValue),
    unrealized_pnl: round2(pnl),
    unrealized_pnl_percent: round2(pnlPercent),
  };
}

/** The portfolio revalued at the latest live prices. Same shape as `GET /api/portfolio`. */
export function computeLivePortfolio(portfolio: Portfolio, prices: PriceMap): Portfolio {
  let positionsValue = 0;
  let unrealizedPnl = 0;
  const positions = portfolio.positions.map((position) => {
    const price = latestPrice(position, prices);
    const valued = valuePosition(position, price);
    const valuationPrice = price ?? position.avg_cost;
    // Sum unrounded values so totals do not accumulate per-position rounding.
    positionsValue += position.quantity * valuationPrice;
    unrealizedPnl += position.quantity * (valuationPrice - position.avg_cost);
    return valued;
  });
  return {
    cash_balance: portfolio.cash_balance,
    positions_value: round2(positionsValue),
    total_value: round2(portfolio.cash_balance + positionsValue),
    unrealized_pnl: round2(unrealizedPnl),
    positions,
  };
}
