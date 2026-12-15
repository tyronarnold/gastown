"use client";

import { type FormEvent, memo, useCallback, useMemo, useState } from "react";
import { usePriceFlash } from "@/hooks/usePriceFlash";
import { formatPercent, formatPrice, trendClass } from "@/lib/format";
import type { PricePoint } from "@/lib/priceStore";
import { parseTicker } from "@/lib/ticker";
import type { PriceUpdate, WatchlistEntry } from "@/lib/types";
import { Panel } from "./Panel";
import { Sparkline } from "./Sparkline";

interface WatchlistProps {
  /** `null` while loading. */
  entries: WatchlistEntry[] | null;
  prices: Record<string, PriceUpdate>;
  history: Record<string, PricePoint[]>;
  selected: string | null;
  onSelect: (ticker: string) => void;
  /** Resolves to an error message to show inline, or `null` on success. */
  onAdd: (ticker: string) => Promise<string | null>;
  onRemove: (ticker: string) => Promise<string | null>;
}

export function Watchlist({ entries, prices, history, selected, onSelect, onAdd, onRemove }: WatchlistProps) {
  const [input, setInput] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    const ticker = parseTicker(input);
    if (!ticker) {
      setError(input.trim() ? `Invalid ticker: ${input.trim()}` : "Enter a ticker");
      return;
    }
    setBusy(true);
    const err = await onAdd(ticker);
    setBusy(false);
    setError(err);
    if (!err) setInput("");
  }

  const remove = useCallback(
    async (ticker: string) => {
      setError(await onRemove(ticker));
    },
    [onRemove],
  );

  return (
    <Panel
      title="Watchlist"
      testId="watchlist"
      className="flex-1"
      actions={entries ? <span>{entries.length}</span> : null}
      bodyClassName="flex flex-col"
    >
      <form onSubmit={submit} className="flex shrink-0 gap-1 border-b border-border p-1.5">
        <input
          data-testid="watchlist-add-input"
          aria-label="Ticker to add"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Add ticker"
          maxLength={6}
          autoComplete="off"
          spellCheck={false}
          className="min-w-0 flex-1 rounded-sm border border-border bg-bg px-2 py-1 font-mono text-xs uppercase placeholder:normal-case placeholder:text-muted focus:border-primary focus:outline-none"
        />
        <button
          type="submit"
          data-testid="watchlist-add-button"
          disabled={busy}
          className="rounded-sm bg-primary px-2 py-1 text-xs font-semibold text-bg hover:brightness-110 disabled:opacity-50"
        >
          Add
        </button>
      </form>
      {error ? (
        <p data-testid="watchlist-error" role="alert" className="shrink-0 px-2 py-1 text-xs text-down">
          {error}
        </p>
      ) : null}

      <div className="min-h-0 flex-1 overflow-y-auto">
        <table className="w-full border-collapse font-mono text-xs">
          <thead className="sticky top-0 z-10 bg-surface text-[10px] uppercase tracking-wider text-muted">
            <tr>
              <th className="px-2 py-1 text-left font-normal">Sym</th>
              <th className="px-2 py-1 text-right font-normal">Last</th>
              <th className="px-2 py-1 text-right font-normal">Chg%</th>
              <th className="px-1 py-1 font-normal">
                <span className="sr-only">Trend</span>
              </th>
              <th className="w-5 font-normal">
                <span className="sr-only">Remove</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {entries === null ? (
              <tr>
                <td colSpan={5} className="px-2 py-3 text-center text-muted">
                  Loading…
                </td>
              </tr>
            ) : entries.length === 0 ? (
              <tr>
                <td colSpan={5} className="px-2 py-3 text-center text-muted">
                  No tickers. Add one above.
                </td>
              </tr>
            ) : (
              entries.map(({ ticker }) => (
                <WatchlistRow
                  key={ticker}
                  ticker={ticker}
                  update={prices[ticker]}
                  points={history[ticker]}
                  selected={ticker === selected}
                  onSelect={onSelect}
                  onRemove={remove}
                />
              ))
            )}
          </tbody>
        </table>
      </div>
    </Panel>
  );
}

interface WatchlistRowProps {
  ticker: string;
  update: PriceUpdate | undefined;
  points: PricePoint[] | undefined;
  selected: boolean;
  onSelect: (ticker: string) => void;
  onRemove: (ticker: string) => void;
}

const WatchlistRow = memo(function WatchlistRow({
  ticker,
  update,
  points,
  selected,
  onSelect,
  onRemove,
}: WatchlistRowProps) {
  const price = update?.price ?? null;
  const flash = usePriceFlash(price);
  const prices = useMemo(() => (points ?? []).map((p) => p.price), [points]);

  return (
    <tr
      data-testid={`watchlist-row-${ticker}`}
      aria-selected={selected}
      onClick={() => onSelect(ticker)}
      className={`cursor-pointer border-b border-border/50 hover:bg-surface-2 ${
        selected ? "bg-surface-2 shadow-[inset_2px_0_0_var(--color-accent)]" : ""
      }`}
    >
      <td className="px-2 py-1 font-semibold text-text">{ticker}</td>
      <td data-testid={`watchlist-price-${ticker}`} className={`px-2 py-1 text-right tabular-nums ${flash}`}>
        {formatPrice(price)}
      </td>
      <td
        data-testid={`watchlist-change-${ticker}`}
        className={`px-2 py-1 text-right tabular-nums ${trendClass(update?.day_change_percent)}`}
      >
        {formatPercent(update?.day_change_percent)}
      </td>
      <td className="px-1 py-1">
        <Sparkline prices={prices} testId={`watchlist-sparkline-${ticker}`} />
      </td>
      <td className="pr-1 text-center">
        <button
          type="button"
          data-testid={`watchlist-remove-${ticker}`}
          aria-label={`Remove ${ticker}`}
          title={`Remove ${ticker}`}
          onClick={(e) => {
            e.stopPropagation();
            onRemove(ticker);
          }}
          className="rounded-sm px-1 text-muted hover:bg-down/20 hover:text-down"
        >
          ×
        </button>
      </td>
    </tr>
  );
});
