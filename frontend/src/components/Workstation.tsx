"use client";

import { type ReactNode, useCallback, useMemo, useState } from "react";
import { usePriceStream } from "@/hooks/usePriceStream";
import { useWorkstationData } from "@/hooks/useWorkstationData";
import { type ApiClient, ApiError, api as defaultApi } from "@/lib/api";
import { priceHistoryToLineData, snapshotsToLineData } from "@/lib/chartData";
import { formatPercent, formatPrice, trendClass } from "@/lib/format";
import { computeLivePortfolio } from "@/lib/portfolio";
import type { PriceStoreOptions } from "@/lib/priceStore";
import type { TradeSide } from "@/lib/types";
import { Header } from "./Header";
import { Heatmap } from "./Heatmap";
import { Panel } from "./Panel";
import { PositionsTable } from "./PositionsTable";
import { TimeSeriesChart } from "./TimeSeriesChart";
import { TradeBar } from "./TradeBar";
import { Watchlist } from "./Watchlist";
import { WorkstationContext, type WorkstationContextValue } from "./WorkstationContext";

const PRICE_COLOR = "#209dd7"; // blue primary
const PNL_COLOR = "#ecad0a"; // accent yellow

interface WorkstationProps {
  /** API client. Default: same-origin client. */
  api?: ApiClient;
  /** SSE store options (tests inject a fake `EventSource`). Read once. */
  priceStreamOptions?: PriceStoreOptions;
  /**
   * Docked right-side panel (the AI chat). It can reach the API and the
   * re-fetch hooks through `useWorkstation()`.
   */
  chatPanel?: ReactNode;
}

function errorText(err: unknown): string {
  if (err instanceof ApiError) return err.detail;
  return err instanceof Error ? err.message : String(err);
}

/**
 * The trading terminal (planning/PLAN.md §10): header, watchlist, main chart,
 * heatmap, P&L chart, positions, trade bar, and a docked slot for the chat.
 * Live values are computed on the client from the SSE prices on every event.
 */
export function Workstation({ api = defaultApi, priceStreamOptions, chatPanel }: WorkstationProps) {
  const priceState = usePriceStream(priceStreamOptions);
  const data = useWorkstationData(api);
  const { portfolio, snapshots, watchlist, refreshPortfolio, refreshWatchlist, handleChatActions } = data;
  const [selected, setSelected] = useState<string | null>(null);

  const live = useMemo(
    () => (portfolio ? computeLivePortfolio(portfolio, priceState.prices) : null),
    [portfolio, priceState.prices],
  );

  // The selection falls back to the first watchlist ticker, and drops a
  // ticker that is neither watched nor streaming any more.
  const activeTicker = useMemo(() => {
    if (selected && (watchlist?.some((w) => w.ticker === selected) || selected in priceState.prices)) {
      return selected;
    }
    return watchlist?.[0]?.ticker ?? null;
  }, [selected, watchlist, priceState.prices]);

  const activeHistory = activeTicker ? priceState.history[activeTicker] : undefined;
  const priceData = useMemo(() => priceHistoryToLineData(activeHistory), [activeHistory]);
  const pnlData = useMemo(() => snapshotsToLineData(snapshots), [snapshots]);
  const activeUpdate = activeTicker ? priceState.prices[activeTicker] : undefined;

  const addTicker = useCallback(
    async (ticker: string) => {
      try {
        await api.addToWatchlist(ticker);
        setSelected(ticker);
        await refreshWatchlist();
        return null;
      } catch (err) {
        return errorText(err);
      }
    },
    [api, refreshWatchlist],
  );

  const removeTicker = useCallback(
    async (ticker: string) => {
      try {
        await api.removeFromWatchlist(ticker);
        await refreshWatchlist();
        return null;
      } catch (err) {
        return errorText(err);
      }
    },
    [api, refreshWatchlist],
  );

  const trade = useCallback(
    async (ticker: string, side: TradeSide, quantity: number) => {
      let result;
      try {
        result = await api.executeTrade({ ticker, side, quantity });
      } catch (err) {
        throw new Error(errorText(err));
      }
      // §10: re-fetch portfolio + history after every trade; a buy can also
      // auto-add the ticker to the watchlist.
      await Promise.all([refreshPortfolio(), refreshWatchlist()]);
      return result.trade;
    },
    [api, refreshPortfolio, refreshWatchlist],
  );

  const context = useMemo<WorkstationContextValue>(
    () => ({ api, refreshPortfolio, refreshWatchlist, handleChatActions }),
    [api, refreshPortfolio, refreshWatchlist, handleChatActions],
  );

  return (
    <WorkstationContext.Provider value={context}>
      <div className="flex min-h-screen flex-col lg:h-screen lg:min-h-0">
        <Header
          totalValue={live?.total_value ?? null}
          cash={live?.cash_balance ?? null}
          unrealizedPnl={live?.unrealized_pnl ?? null}
          status={priceState.status}
        />
        {data.loadError ? (
          <div
            data-testid="load-error"
            role="alert"
            className="shrink-0 border-b border-down/40 bg-down/10 px-3 py-1 font-mono text-xs text-down"
          >
            {data.loadError}
          </div>
        ) : null}

        <div className="flex min-h-0 flex-1 flex-col gap-1 p-1 lg:flex-row">
          <div className="flex h-[420px] shrink-0 flex-col lg:h-auto lg:w-[340px]">
            <Watchlist
              entries={watchlist}
              prices={priceState.prices}
              history={priceState.history}
              selected={activeTicker}
              onSelect={setSelected}
              onAdd={addTicker}
              onRemove={removeTicker}
            />
          </div>

          <main className="flex min-h-0 min-w-0 flex-1 flex-col gap-1">
            <Panel
              testId="main-chart"
              title={activeTicker ? `${activeTicker} · Price` : "Price"}
              actions={
                activeTicker ? (
                  <span className="font-mono">
                    <span data-testid="main-chart-price" className="text-text">
                      {formatPrice(activeUpdate?.price)}
                    </span>{" "}
                    <span className={trendClass(activeUpdate?.day_change_percent)}>
                      {formatPercent(activeUpdate?.day_change_percent)}
                    </span>
                  </span>
                ) : null
              }
              className="min-h-[260px] flex-[3]"
            >
              <TimeSeriesChart
                testId="main-chart-canvas"
                data={priceData}
                color={PRICE_COLOR}
                fitKey={activeTicker ?? undefined}
                emptyText={activeTicker ? `Waiting for ${activeTicker} prices…` : "Select a ticker"}
              />
            </Panel>

            <div className="grid min-h-[220px] flex-[2] grid-cols-1 gap-1 md:grid-cols-2">
              <Panel title="Portfolio Heatmap" testId="heatmap-panel" className="min-h-[200px]">
                <Heatmap positions={live?.positions ?? []} onSelect={setSelected} />
              </Panel>
              <Panel title="Portfolio Value" testId="pnl-chart" className="min-h-[200px]">
                <TimeSeriesChart
                  testId="pnl-chart-canvas"
                  data={pnlData}
                  color={PNL_COLOR}
                  variant="area"
                  emptyText="No portfolio history yet"
                />
              </Panel>
            </div>

            <Panel
              title="Positions"
              testId="positions-panel"
              actions={live ? <span>{live.positions.length}</span> : null}
              className="min-h-[160px] flex-[2]"
            >
              <PositionsTable positions={live?.positions ?? null} onSelect={setSelected} />
            </Panel>

            <TradeBar defaultTicker={activeTicker} onTrade={trade} />
          </main>

          <aside
            data-testid="chat-panel-slot"
            className="flex min-h-[360px] shrink-0 flex-col lg:min-h-0 lg:w-[360px]"
          >
            {chatPanel ?? (
              <Panel title="AI Assistant" className="flex-1">
                <div className="flex h-full items-center justify-center p-4 text-center font-mono text-xs text-muted">
                  Chat panel coming online.
                </div>
              </Panel>
            )}
          </aside>
        </div>
      </div>
    </WorkstationContext.Provider>
  );
}
