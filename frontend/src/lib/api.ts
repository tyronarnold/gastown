/**
 * Typed client for the FinAlly REST API (planning/PLAN.md §8).
 *
 * All calls go to the same origin (`/api/*`). Non-2xx responses throw an
 * `ApiError` whose `detail` is the backend's human-readable message, ready to
 * show inline in the UI.
 */
import type {
  ChatHistory,
  ChatMessage,
  HealthStatus,
  Portfolio,
  PortfolioHistory,
  TradeRequest,
  TradeResponse,
  Watchlist,
  WatchlistEntry,
} from "./types";

export class ApiError extends Error {
  /** HTTP status; 0 when the request never got a response (network failure). */
  readonly status: number;
  /** Human-readable message suitable for display. */
  readonly detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

export interface ApiClientOptions {
  /** Prefix for every path. Default `""` (same origin). */
  baseUrl?: string;
  /** Fetch implementation. Default: the global `fetch`, looked up per call. */
  fetch?: typeof fetch;
}

/**
 * Extract a display message from an error response body.
 *
 * FastAPI uses `{"detail": "message"}`, and `{"detail": [{"msg": ...}, ...]}`
 * for request validation errors (422).
 */
export function extractErrorDetail(body: unknown, fallback: string): string {
  if (body && typeof body === "object" && "detail" in body) {
    const detail = (body as { detail: unknown }).detail;
    if (typeof detail === "string" && detail.trim()) return detail;
    if (Array.isArray(detail)) {
      const messages = detail
        .map((item) =>
          item && typeof item === "object" && "msg" in item
            ? String((item as { msg: unknown }).msg)
            : typeof item === "string"
              ? item
              : "",
        )
        .filter(Boolean);
      if (messages.length) return messages.join("; ");
    }
  }
  return fallback;
}

async function errorFromResponse(res: Response): Promise<ApiError> {
  const fallback = res.statusText
    ? `${res.status} ${res.statusText}`
    : `Request failed with status ${res.status}`;
  let body: unknown = null;
  try {
    body = await res.json();
  } catch {
    // Not JSON (e.g. a proxy error page): fall back to the status line.
  }
  return new ApiError(res.status, extractErrorDetail(body, fallback));
}

function withQuery(path: string, params: Record<string, number | undefined>): string {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined) query.set(key, String(value));
  }
  const qs = query.toString();
  return qs ? `${path}?${qs}` : path;
}

export function createApiClient(options: ApiClientOptions = {}) {
  const baseUrl = options.baseUrl ?? "";

  async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
    const doFetch = options.fetch ?? globalThis.fetch;
    const init: RequestInit = { method, headers: { Accept: "application/json" } };
    if (body !== undefined) {
      init.headers = { ...init.headers, "Content-Type": "application/json" };
      init.body = JSON.stringify(body);
    }

    let res: Response;
    try {
      res = await doFetch(`${baseUrl}${path}`, init);
    } catch (err) {
      const reason = err instanceof Error ? err.message : String(err);
      throw new ApiError(0, `Network error: ${reason}`);
    }

    if (!res.ok) throw await errorFromResponse(res);
    if (res.status === 204) return undefined as T;
    return (await res.json()) as T;
  }

  return {
    // Portfolio
    getPortfolio: () => request<Portfolio>("GET", "/api/portfolio"),
    executeTrade: (trade: TradeRequest) =>
      request<TradeResponse>("POST", "/api/portfolio/trade", trade),
    getPortfolioHistory: (limit?: number) =>
      request<PortfolioHistory>("GET", withQuery("/api/portfolio/history", { limit })),

    // Watchlist
    getWatchlist: () => request<Watchlist>("GET", "/api/watchlist"),
    addToWatchlist: (ticker: string) =>
      request<WatchlistEntry>("POST", "/api/watchlist", { ticker }),
    removeFromWatchlist: (ticker: string) =>
      request<void>("DELETE", `/api/watchlist/${encodeURIComponent(ticker)}`),

    // Chat
    sendChatMessage: (message: string) =>
      request<ChatMessage>("POST", "/api/chat", { message }),
    getChatHistory: (limit?: number) =>
      request<ChatHistory>("GET", withQuery("/api/chat/history", { limit })),

    // System
    getHealth: () => request<HealthStatus>("GET", "/api/health"),
  };
}

export type ApiClient = ReturnType<typeof createApiClient>;

/** Same-origin client used by the app. */
export const api: ApiClient = createApiClient();
