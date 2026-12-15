/**
 * Pure logic for the AI chat panel (planning/PLAN.md §8 Chat, §10).
 */
import { formatPrice, formatQuantity } from "./format";
import type { ActionStatus, ChatActions, ChatMessage, TradeAction, WatchlistChangeAction } from "./types";

/** One `actions` entry, ready to show inline under the assistant reply. */
export interface ActionLine {
  /** Stable within one message: `trade-0`, `watchlist-1`, ... */
  key: string;
  kind: "trade" | "watchlist";
  /** `executed` renders as a confirmation, `failed` as an error. */
  status: ActionStatus;
  ticker: string;
  text: string;
}

function capitalize(word: string): string {
  return word.charAt(0).toUpperCase() + word.slice(1);
}

/** `Bought 5 NVDA @ 875.20` / `Buy 5 NVDA failed: Insufficient cash`. */
export function describeTrade(trade: TradeAction): string {
  const what = `${formatQuantity(trade.quantity)} ${trade.ticker}`;
  if (trade.status === "executed") {
    const verb = trade.side === "buy" ? "Bought" : "Sold";
    return trade.price === null ? `${verb} ${what}` : `${verb} ${what} @ ${formatPrice(trade.price)}`;
  }
  return `${capitalize(trade.side)} ${what} failed: ${trade.error || "unknown error"}`;
}

/** `Added PYPL to watchlist` / `Remove PYPL from watchlist failed: ...`. */
export function describeWatchlistChange(change: WatchlistChangeAction): string {
  const target = change.action === "add" ? `${change.ticker} to watchlist` : `${change.ticker} from watchlist`;
  if (change.status === "executed") {
    return `${change.action === "add" ? "Added" : "Removed"} ${target}`;
  }
  return `${capitalize(change.action)} ${target} failed: ${change.error || "unknown error"}`;
}

/** Every action of a reply, trades first, in the order the backend sent them. */
export function actionLines(actions: ChatActions | null): ActionLine[] {
  if (!actions) return [];
  return [
    ...actions.trades.map(
      (trade, i): ActionLine => ({
        key: `trade-${i}`,
        kind: "trade",
        status: trade.status,
        ticker: trade.ticker,
        text: describeTrade(trade),
      }),
    ),
    ...actions.watchlist_changes.map(
      (change, i): ActionLine => ({
        key: `watchlist-${i}`,
        kind: "watchlist",
        status: change.status,
        ticker: change.ticker,
        text: describeWatchlistChange(change),
      }),
    ),
  ];
}

/** A message shown in the panel: a stored one, or a local one not yet stored. */
export interface ChatEntry extends ChatMessage {
  /** Local (optimistic) user message whose POST failed: the reason. */
  sendError?: string;
}

/**
 * Combine the stored history with messages added locally before it arrived
 * (the user can type while `GET /api/chat/history` is in flight). History
 * comes first; local entries it already contains are dropped.
 */
export function mergeHistory(history: ChatMessage[], local: ChatEntry[]): ChatEntry[] {
  const stored = new Set(history.map((m) => m.id));
  return [...history, ...local.filter((m) => !stored.has(m.id))];
}

/** Trimmed message text, or `null` when there is nothing to send. */
export function normalizeMessage(text: string): string | null {
  const trimmed = text.trim();
  return trimmed ? trimmed : null;
}

/** `14:30` in the viewer's local time; empty for an unparsable timestamp. */
export function formatChatTime(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  return date.toLocaleTimeString("en-US", { hour: "2-digit", minute: "2-digit", hour12: false });
}
