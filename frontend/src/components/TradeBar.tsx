"use client";

import { type FormEvent, useState } from "react";
import { formatPrice, formatQuantity } from "@/lib/format";
import { parseTicker } from "@/lib/ticker";
import type { Trade, TradeSide } from "@/lib/types";

interface TradeBarProps {
  /** Prefills the ticker field when it changes (the selected ticker). */
  defaultTicker: string | null;
  /** Resolves to the filled trade, or throws an error whose message is shown inline. */
  onTrade: (ticker: string, side: TradeSide, quantity: number) => Promise<Trade>;
}

type Feedback = { kind: "error" | "ok"; text: string } | null;

/** Market order entry: ticker, quantity, buy/sell. No confirmation dialog (§2). */
export function TradeBar({ defaultTicker, onTrade }: TradeBarProps) {
  const [ticker, setTicker] = useState(defaultTicker ?? "");
  const [quantity, setQuantity] = useState("");
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState<Feedback>(null);

  // Follow the selection; the user can still type over it.
  const [followed, setFollowed] = useState(defaultTicker);
  if (defaultTicker !== followed) {
    setFollowed(defaultTicker);
    if (defaultTicker) setTicker(defaultTicker);
  }

  async function submit(side: TradeSide) {
    const symbol = parseTicker(ticker);
    if (!symbol) {
      setFeedback({ kind: "error", text: ticker.trim() ? `Invalid ticker: ${ticker.trim()}` : "Enter a ticker" });
      return;
    }
    const qty = Number(quantity);
    if (!quantity.trim() || !Number.isFinite(qty) || qty <= 0) {
      setFeedback({ kind: "error", text: "Quantity must be greater than 0" });
      return;
    }
    setBusy(true);
    setFeedback(null);
    try {
      const trade = await onTrade(symbol, side, qty);
      setFeedback({
        kind: "ok",
        text: `${trade.side === "buy" ? "Bought" : "Sold"} ${formatQuantity(trade.quantity)} ${trade.ticker} @ ${formatPrice(trade.price)}`,
      });
    } catch (err) {
      setFeedback({ kind: "error", text: err instanceof Error ? err.message : String(err) });
    } finally {
      setBusy(false);
    }
  }

  // Enter must not place an order (there is no confirmation step): orders go
  // only through the explicit Buy / Sell buttons.
  function onSubmit(e: FormEvent) {
    e.preventDefault();
  }

  const input =
    "rounded-sm border border-border bg-bg px-2 py-1 font-mono text-xs focus:border-primary focus:outline-none";

  return (
    <form
      data-testid="trade-bar"
      onSubmit={onSubmit}
      className="flex shrink-0 flex-wrap items-center gap-2 border border-border bg-surface px-2 py-1.5"
    >
      <span className="font-mono text-[11px] font-semibold uppercase tracking-wider text-accent">Trade</span>
      <input
        data-testid="trade-ticker"
        aria-label="Ticker"
        value={ticker}
        onChange={(e) => setTicker(e.target.value.toUpperCase())}
        placeholder="Ticker"
        maxLength={6}
        autoComplete="off"
        spellCheck={false}
        className={`${input} w-24 uppercase placeholder:normal-case placeholder:text-muted`}
      />
      <input
        data-testid="trade-quantity"
        aria-label="Quantity"
        value={quantity}
        onChange={(e) => setQuantity(e.target.value)}
        placeholder="Qty"
        inputMode="decimal"
        type="number"
        min="0"
        step="any"
        className={`${input} w-24 placeholder:text-muted`}
      />
      <button
        type="button"
        data-testid="trade-buy"
        disabled={busy}
        onClick={() => void submit("buy")}
        className="rounded-sm bg-up/85 px-3 py-1 text-xs font-semibold text-bg hover:bg-up disabled:opacity-50"
      >
        Buy
      </button>
      <button
        type="button"
        data-testid="trade-sell"
        disabled={busy}
        onClick={() => void submit("sell")}
        className="rounded-sm bg-down/85 px-3 py-1 text-xs font-semibold text-bg hover:bg-down disabled:opacity-50"
      >
        Sell
      </button>
      {feedback ? (
        <span
          data-testid={feedback.kind === "error" ? "trade-error" : "trade-confirmation"}
          role={feedback.kind === "error" ? "alert" : "status"}
          className={`font-mono text-xs ${feedback.kind === "error" ? "text-down" : "text-up"}`}
        >
          {feedback.text}
        </span>
      ) : null}
    </form>
  );
}
