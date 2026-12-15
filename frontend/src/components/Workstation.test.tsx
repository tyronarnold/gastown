import { act, render, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { ApiClient } from "@/lib/api";
import { READY_STATE } from "@/lib/connectionStatus";
import type { EventSourceLike } from "@/lib/priceStore";
import { priceMap, priceUpdate } from "@/lib/testing/fixtures";
import type { Portfolio } from "@/lib/types";
import { Workstation } from "./Workstation";

// Lightweight Charts draws on canvas, which jsdom lacks.
vi.mock("lightweight-charts", () => {
  const series = { setData: vi.fn() };
  const chart = {
    addSeries: vi.fn(() => series),
    timeScale: vi.fn(() => ({ fitContent: vi.fn() })),
    remove: vi.fn(),
  };
  return {
    createChart: vi.fn(() => chart),
    LineSeries: { type: "Line" },
    AreaSeries: { type: "Area" },
    ColorType: { Solid: "solid" },
  };
});

class FakeEventSource implements EventSourceLike {
  readyState: number = READY_STATE.CONNECTING;
  onopen: ((ev: Event) => void) | null = null;
  onerror: ((ev: Event) => void) | null = null;
  onmessage: ((ev: MessageEvent) => void) | null = null;
  close() {
    this.readyState = READY_STATE.CLOSED;
  }
}

const PORTFOLIO: Portfolio = {
  cash_balance: 8095,
  positions_value: 1905,
  total_value: 10000,
  unrealized_pnl: 0,
  positions: [
    {
      ticker: "AAPL",
      quantity: 10,
      avg_cost: 190.5,
      current_price: null,
      market_value: 1905,
      unrealized_pnl: 0,
      unrealized_pnl_percent: 0,
    },
  ],
};

function mockApi(): ApiClient {
  return {
    getPortfolio: vi.fn(async () => PORTFOLIO),
    getPortfolioHistory: vi.fn(async () => ({
      snapshots: [{ total_value: 10000, recorded_at: "2026-12-05T14:30:00Z" }],
    })),
    getWatchlist: vi.fn(async () => ({
      tickers: [
        { ticker: "AAPL", added_at: "2026-12-05T14:00:00Z" },
        { ticker: "GOOGL", added_at: "2026-12-05T14:00:00Z" },
      ],
    })),
    executeTrade: vi.fn(),
    addToWatchlist: vi.fn(),
    removeFromWatchlist: vi.fn(),
    sendChatMessage: vi.fn(),
    getChatHistory: vi.fn(async () => ({ messages: [] })),
    getHealth: vi.fn(async () => ({ status: "ok" as const })),
  };
}

describe("Workstation smoke render", () => {
  it("renders every pane from mock API data and live SSE prices", async () => {
    const sources: FakeEventSource[] = [];
    const createEventSource = () => {
      const es = new FakeEventSource();
      sources.push(es);
      return es;
    };

    render(<Workstation api={mockApi()} priceStreamOptions={{ createEventSource }} />);

    // Loaded state: header, watchlist (no prices yet → —), positions, heatmap.
    expect(await screen.findByTestId("watchlist-row-GOOGL")).toBeInTheDocument();
    expect(screen.getByTestId("watchlist-price-AAPL")).toHaveTextContent("—");
    expect(screen.getByTestId("total-value")).toHaveTextContent("$10,000.00");
    expect(screen.getByTestId("cash-balance")).toHaveTextContent("$8,095.00");
    expect(screen.getByTestId("position-row-AAPL")).toBeInTheDocument();
    expect(screen.getByTestId("heatmap-tile-AAPL")).toBeInTheDocument();
    expect(screen.getByTestId("pnl-chart-canvas")).toHaveAttribute("data-points", "1");
    expect(within(screen.getByTestId("chat-panel-slot")).getByTestId("chat-panel")).toBeInTheDocument();
    expect(await screen.findByTestId("chat-empty")).toBeInTheDocument();
    expect(screen.getByTestId("trade-ticker")).toHaveValue("AAPL");
    expect(screen.getByTestId("connection-status")).toHaveAttribute("data-status", "reconnecting");

    // Live SSE event: prices fill in and the client revalues the portfolio.
    const es = sources[sources.length - 1];
    act(() => {
      es.readyState = READY_STATE.OPEN;
      es.onopen?.(new Event("open"));
      es.onmessage?.(
        new MessageEvent("message", {
          data: JSON.stringify(
            priceMap(
              priceUpdate("AAPL", 200.5, 1, { day_change_percent: 1.25 }),
              priceUpdate("GOOGL", 175.25, 1),
            ),
          ),
        }),
      );
    });

    expect(screen.getByTestId("connection-status")).toHaveAttribute("data-status", "connected");
    expect(screen.getByTestId("watchlist-price-AAPL")).toHaveTextContent("200.50");
    expect(screen.getByTestId("watchlist-change-AAPL")).toHaveTextContent("+1.25%");
    // 8095 + 10 × 200.50
    expect(screen.getByTestId("total-value")).toHaveTextContent("$10,100.00");
    const row = screen.getByTestId("position-row-AAPL");
    expect(within(row).getByTestId("position-pnl-AAPL")).toHaveTextContent("+$100.00");
    await waitFor(() =>
      expect(screen.getByTestId("main-chart-canvas")).toHaveAttribute("data-points", "1"),
    );
  });
});
