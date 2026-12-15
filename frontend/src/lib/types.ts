/**
 * Frontend/backend contract types (planning/PLAN.md §6 SSE payload, §8 API).
 *
 * Money values arrive rounded to 2 decimals. Percent fields are in percent
 * units (0.39 means 0.39%, not 39%). API timestamps are ISO 8601 strings; the
 * SSE stream uses Unix seconds.
 */

// ---------------------------------------------------------------------------
// SSE: GET /api/stream/prices (§6)
// ---------------------------------------------------------------------------

/** Tick-to-tick direction; drives the price flash. */
export type PriceDirection = "up" | "down" | "flat";

export interface PriceUpdate {
  ticker: string;
  price: number;
  previous_price: number;
  /** Baseline for the day change column (previous close, or first price seen). */
  reference_price: number;
  /** Unix seconds (fractional). */
  timestamp: number;
  /** Tick-to-tick change. */
  change: number;
  /** Tick-to-tick change, in percent. */
  change_percent: number;
  /** Change versus `reference_price`, in percent. */
  day_change_percent: number;
  direction: PriceDirection;
}

/**
 * One SSE data event: every tracked ticker that has a price. A ticker missing
 * from the map has no price yet.
 */
export type PriceMap = Record<string, PriceUpdate>;

// ---------------------------------------------------------------------------
// Portfolio (§8)
// ---------------------------------------------------------------------------

export interface Position {
  ticker: string;
  quantity: number;
  avg_cost: number;
  /** `null` when there is no live price yet; the position is then valued at `avg_cost`. */
  current_price: number | null;
  market_value: number;
  unrealized_pnl: number;
  /** Versus avg cost, in percent. */
  unrealized_pnl_percent: number;
}

/** GET /api/portfolio */
export interface Portfolio {
  cash_balance: number;
  positions_value: number;
  total_value: number;
  unrealized_pnl: number;
  positions: Position[];
}

export type TradeSide = "buy" | "sell";

/** POST /api/portfolio/trade body */
export interface TradeRequest {
  ticker: string;
  side: TradeSide;
  quantity: number;
}

export interface Trade {
  id: string;
  ticker: string;
  side: TradeSide;
  quantity: number;
  price: number;
  /** ISO 8601 */
  executed_at: string;
}

/** POST /api/portfolio/trade */
export interface TradeResponse {
  trade: Trade;
  portfolio: Portfolio;
}

export interface PortfolioSnapshot {
  total_value: number;
  /** ISO 8601 */
  recorded_at: string;
}

/** GET /api/portfolio/history — ascending time order. */
export interface PortfolioHistory {
  snapshots: PortfolioSnapshot[];
}

// ---------------------------------------------------------------------------
// Watchlist (§8)
// ---------------------------------------------------------------------------

export interface WatchlistEntry {
  ticker: string;
  /** ISO 8601 */
  added_at: string;
}

/** GET /api/watchlist — in the order the tickers were added. */
export interface Watchlist {
  tickers: WatchlistEntry[];
}

// ---------------------------------------------------------------------------
// Chat (§8)
// ---------------------------------------------------------------------------

export type ActionStatus = "executed" | "failed";

export interface TradeAction {
  ticker: string;
  side: TradeSide;
  quantity: number;
  status: ActionStatus;
  /** Set only when executed. */
  price: number | null;
  /** Set only when failed. */
  error: string | null;
}

export interface WatchlistChangeAction {
  ticker: string;
  action: "add" | "remove";
  status: ActionStatus;
  /** Set only when failed. */
  error: string | null;
}

export interface ChatActions {
  trades: TradeAction[];
  watchlist_changes: WatchlistChangeAction[];
}

export type ChatRole = "user" | "assistant";

export interface ChatMessage {
  id: string;
  role: ChatRole;
  content: string;
  /** `null` when the LLM requested no actions (and for user messages). */
  actions: ChatActions | null;
  /** ISO 8601 */
  created_at: string;
}

/** GET /api/chat/history — ascending time order. */
export interface ChatHistory {
  messages: ChatMessage[];
}

// ---------------------------------------------------------------------------
// System (§8)
// ---------------------------------------------------------------------------

/** GET /api/health */
export interface HealthStatus {
  status: "ok";
}
