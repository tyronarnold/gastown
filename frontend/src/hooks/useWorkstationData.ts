import { useCallback, useEffect, useRef, useState } from "react";
import { type ApiClient, ApiError } from "@/lib/api";
import type { ChatActions, Portfolio, PortfolioSnapshot, WatchlistEntry } from "@/lib/types";

export interface WorkstationData {
  /** Last `GET /api/portfolio`; `null` until loaded. */
  portfolio: Portfolio | null;
  /** Last `GET /api/portfolio/history`, ascending. */
  snapshots: PortfolioSnapshot[];
  /** Last `GET /api/watchlist`, in added order; `null` until loaded. */
  watchlist: WatchlistEntry[] | null;
  /** Most recent load failure, for display; cleared by the next success. */
  loadError: string | null;
  /** Re-fetch `/api/portfolio` and `/api/portfolio/history` (after a trade). */
  refreshPortfolio: () => Promise<void>;
  /** Re-fetch `/api/watchlist` (after a watchlist change). */
  refreshWatchlist: () => Promise<void>;
  /**
   * Apply the §10 re-fetch rules for a chat response: portfolio + history
   * when `actions` is non-null, and the watchlist too when it lists
   * watchlist changes (or trades, since buying auto-adds to the watchlist).
   */
  handleChatActions: (actions: ChatActions | null) => Promise<void>;
}

function message(err: unknown): string {
  if (err instanceof ApiError) return err.detail;
  return err instanceof Error ? err.message : String(err);
}

/**
 * Server state for the workstation (planning/PLAN.md §10 Data Flow). On mount
 * it loads the portfolio, its history and the watchlist; the returned
 * `refresh*` functions implement the re-fetch rules. Live prices are not
 * here: they come from the SSE store and are combined in the components.
 */
export function useWorkstationData(api: ApiClient): WorkstationData {
  const [portfolio, setPortfolio] = useState<Portfolio | null>(null);
  const [snapshots, setSnapshots] = useState<PortfolioSnapshot[]>([]);
  const [watchlist, setWatchlist] = useState<WatchlistEntry[] | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);

  // Responses can land out of order (e.g. two quick trades); keep the newest.
  const portfolioSeq = useRef(0);
  const watchlistSeq = useRef(0);
  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);

  // State is only set in promise callbacks, never synchronously, so these
  // are safe to start from an effect.
  const refreshPortfolio = useCallback((): Promise<void> => {
    const seq = ++portfolioSeq.current;
    const current = () => mounted.current && seq === portfolioSeq.current;
    return Promise.all([api.getPortfolio(), api.getPortfolioHistory()]).then(
      ([p, h]) => {
        if (!current()) return;
        setPortfolio(p);
        setSnapshots(h.snapshots);
        setLoadError(null);
      },
      (err: unknown) => {
        if (current()) setLoadError(message(err));
      },
    );
  }, [api]);

  const refreshWatchlist = useCallback((): Promise<void> => {
    const seq = ++watchlistSeq.current;
    const current = () => mounted.current && seq === watchlistSeq.current;
    return api.getWatchlist().then(
      (w) => {
        if (!current()) return;
        setWatchlist(w.tickers);
        setLoadError(null);
      },
      (err: unknown) => {
        if (current()) setLoadError(message(err));
      },
    );
  }, [api]);

  const handleChatActions = useCallback(
    async (actions: ChatActions | null) => {
      if (!actions) return;
      const tasks: Promise<void>[] = [refreshPortfolio()];
      if (actions.watchlist_changes.length > 0 || actions.trades.length > 0) {
        tasks.push(refreshWatchlist());
      }
      await Promise.all(tasks);
    },
    [refreshPortfolio, refreshWatchlist],
  );

  useEffect(() => {
    void refreshPortfolio();
    void refreshWatchlist();
  }, [refreshPortfolio, refreshWatchlist]);

  return {
    portfolio,
    snapshots,
    watchlist,
    loadError,
    refreshPortfolio,
    refreshWatchlist,
    handleChatActions,
  };
}
