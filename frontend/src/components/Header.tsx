"use client";

import { usePriceFlash } from "@/hooks/usePriceFlash";
import { type ConnectionStatus, STATUS_COLOR, STATUS_LABEL } from "@/lib/connectionStatus";
import { formatMoney, formatSignedMoney, trendClass } from "@/lib/format";

const DOT_CLASS: Record<"green" | "yellow" | "red", string> = {
  green: "bg-up shadow-[0_0_6px_var(--color-up)]",
  yellow: "bg-accent",
  red: "bg-down",
};

interface HeaderProps {
  /** Live total value (cash + Σ quantity × latest price); `null` until loaded. */
  totalValue: number | null;
  cash: number | null;
  unrealizedPnl: number | null;
  status: ConnectionStatus;
}

export function Header({ totalValue, cash, unrealizedPnl, status }: HeaderProps) {
  const flash = usePriceFlash(totalValue);
  const color = STATUS_COLOR[status];

  return (
    <header
      data-testid="app-header"
      className="flex h-11 shrink-0 items-center gap-6 border-b border-border bg-surface px-3 font-mono text-sm"
    >
      <h1 className="text-base font-semibold tracking-tight">
        Fin<span className="text-accent">Ally</span>
      </h1>

      <dl className="flex items-baseline gap-5">
        <div className="flex items-baseline gap-2">
          <dt className="text-[11px] uppercase tracking-wider text-muted">Total</dt>
          <dd data-testid="total-value" className={`rounded px-1 text-base font-semibold ${flash}`}>
            {formatMoney(totalValue)}
          </dd>
        </div>
        <div className="flex items-baseline gap-2">
          <dt className="text-[11px] uppercase tracking-wider text-muted">Cash</dt>
          <dd data-testid="cash-balance">{formatMoney(cash)}</dd>
        </div>
        <div className="flex items-baseline gap-2">
          <dt className="text-[11px] uppercase tracking-wider text-muted">Unrl P&amp;L</dt>
          <dd data-testid="unrealized-pnl" className={trendClass(unrealizedPnl)}>
            {formatSignedMoney(unrealizedPnl)}
          </dd>
        </div>
      </dl>

      <div
        data-testid="connection-status"
        data-status={status}
        data-color={color}
        role="status"
        aria-label={`Price stream: ${STATUS_LABEL[status]}`}
        title={STATUS_LABEL[status]}
        className="ml-auto flex items-center gap-2 text-[11px] uppercase tracking-wider text-muted"
      >
        <span aria-hidden className={`inline-block h-2 w-2 rounded-full ${DOT_CLASS[color]}`} />
        {STATUS_LABEL[status]}
      </div>
    </header>
  );
}
