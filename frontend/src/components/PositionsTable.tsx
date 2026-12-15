import { formatMoney, formatPercent, formatPrice, formatQuantity, formatSignedMoney, trendClass } from "@/lib/format";
import type { Position } from "@/lib/types";

interface PositionsTableProps {
  /** Live-valued positions; `null` while loading. */
  positions: Position[] | null;
  onSelect?: (ticker: string) => void;
}

/** Positions per planning/PLAN.md §10: ticker, qty, avg cost, price, unrealized P&L, %. */
export function PositionsTable({ positions, onSelect }: PositionsTableProps) {
  return (
    <div className="absolute inset-0 overflow-auto">
      <table data-testid="positions-table" className="w-full border-collapse font-mono text-xs">
        <thead className="sticky top-0 bg-surface text-[10px] uppercase tracking-wider text-muted">
          <tr>
            <th className="px-2 py-1 text-left font-normal">Sym</th>
            <th className="px-2 py-1 text-right font-normal">Qty</th>
            <th className="px-2 py-1 text-right font-normal">Avg Cost</th>
            <th className="px-2 py-1 text-right font-normal">Last</th>
            <th className="px-2 py-1 text-right font-normal">Mkt Value</th>
            <th className="px-2 py-1 text-right font-normal">Unrl P&amp;L</th>
            <th className="px-2 py-1 text-right font-normal">%</th>
          </tr>
        </thead>
        <tbody>
          {positions === null ? (
            <tr>
              <td colSpan={7} className="px-2 py-3 text-center text-muted">
                Loading…
              </td>
            </tr>
          ) : positions.length === 0 ? (
            <tr>
              <td data-testid="positions-empty" colSpan={7} className="px-2 py-3 text-center text-muted">
                No open positions
              </td>
            </tr>
          ) : (
            positions.map((p) => (
              <tr
                key={p.ticker}
                data-testid={`position-row-${p.ticker}`}
                onClick={() => onSelect?.(p.ticker)}
                className="cursor-pointer border-b border-border/50 tabular-nums hover:bg-surface-2"
              >
                <td className="px-2 py-1 font-semibold">{p.ticker}</td>
                <td data-testid={`position-qty-${p.ticker}`} className="px-2 py-1 text-right">
                  {formatQuantity(p.quantity)}
                </td>
                <td className="px-2 py-1 text-right">{formatPrice(p.avg_cost)}</td>
                <td className="px-2 py-1 text-right">{formatPrice(p.current_price)}</td>
                <td className="px-2 py-1 text-right">{formatMoney(p.market_value)}</td>
                <td
                  data-testid={`position-pnl-${p.ticker}`}
                  className={`px-2 py-1 text-right ${trendClass(p.unrealized_pnl)}`}
                >
                  {formatSignedMoney(p.unrealized_pnl)}
                </td>
                <td className={`px-2 py-1 text-right ${trendClass(p.unrealized_pnl_percent)}`}>
                  {formatPercent(p.unrealized_pnl_percent)}
                </td>
              </tr>
            ))
          )}
        </tbody>
      </table>
    </div>
  );
}
