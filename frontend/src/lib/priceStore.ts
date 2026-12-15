/**
 * Live price store fed by the SSE stream (planning/PLAN.md §6, §10).
 *
 * `applyPriceEvent` is the pure reducer; `createPriceStore` wires it to an
 * `EventSource` and exposes `subscribe`/`getSnapshot` for React's
 * `useSyncExternalStore`. The store knows nothing about React.
 */
import {
  type ConnectionStatus,
  READY_STATE,
  statusForEvent,
  statusFromReadyState,
} from "./connectionStatus";
import type { PriceMap, PriceUpdate } from "./types";

export const PRICE_STREAM_URL = "/api/stream/prices";

/** Per-ticker history cap (points), to bound memory on long sessions. */
export const DEFAULT_HISTORY_CAP = 1000;

export interface PricePoint {
  /** Unix seconds (fractional), from the SSE `timestamp`. */
  time: number;
  price: number;
}

export interface PriceState {
  /** Latest update per ticker. A ticker missing here has no price yet. */
  prices: PriceMap;
  /** Prices accumulated since page load, oldest first, capped per ticker. */
  history: Record<string, PricePoint[]>;
  status: ConnectionStatus;
}

export const INITIAL_PRICE_STATE: PriceState = Object.freeze({
  prices: {},
  history: {},
  status: "reconnecting",
}) as PriceState;

function isPriceUpdate(value: unknown): value is PriceUpdate {
  if (!value || typeof value !== "object") return false;
  const v = value as Partial<PriceUpdate>;
  return (
    typeof v.ticker === "string" &&
    typeof v.price === "number" &&
    Number.isFinite(v.price) &&
    typeof v.timestamp === "number"
  );
}

/** Parse one SSE `data:` payload; `null` if it is not a price map. */
export function parsePriceEvent(data: string): PriceMap | null {
  let parsed: unknown;
  try {
    parsed = JSON.parse(data);
  } catch {
    return null;
  }
  if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) return null;
  const prices: PriceMap = {};
  for (const [ticker, update] of Object.entries(parsed)) {
    if (isPriceUpdate(update)) prices[ticker] = update;
  }
  return prices;
}

/**
 * Fold one SSE event into the state.
 *
 * Each event carries every tracked ticker, so it replaces `prices` outright
 * and history for tickers no longer streamed is dropped. A point is appended
 * only when a ticker's timestamp advances (unchanged tickers are re-sent on
 * every event). History arrays that did not change keep their identity.
 */
export function applyPriceEvent(
  state: PriceState,
  event: PriceMap,
  historyCap: number = DEFAULT_HISTORY_CAP,
): PriceState {
  const history: Record<string, PricePoint[]> = {};
  for (const [ticker, update] of Object.entries(event)) {
    const points = state.history[ticker] ?? [];
    const last = points[points.length - 1];
    if (last && update.timestamp <= last.time) {
      history[ticker] = points;
      continue;
    }
    const next = [...points, { time: update.timestamp, price: update.price }];
    history[ticker] = next.length > historyCap ? next.slice(next.length - historyCap) : next;
  }
  return { ...state, prices: event, history };
}

export function withStatus(state: PriceState, status: ConnectionStatus): PriceState {
  return state.status === status ? state : { ...state, status };
}

/** The subset of `EventSource` the store uses (injectable for tests). */
export interface EventSourceLike {
  readonly readyState: number;
  onopen: ((ev: Event) => void) | null;
  onerror: ((ev: Event) => void) | null;
  onmessage: ((ev: MessageEvent) => void) | null;
  close(): void;
}

export type EventSourceFactory = (url: string) => EventSourceLike;

export interface PriceStoreOptions {
  url?: string;
  historyCap?: number;
  /** Default: `new EventSource(url)`. */
  createEventSource?: EventSourceFactory;
  /**
   * When the browser gives up (`readyState === CLOSED`, e.g. the server
   * answered with a non-SSE error), open a fresh connection after this many
   * ms. `null` disables it. Default 5000.
   */
  reconnectDelayMs?: number | null;
}

export interface PriceStore {
  subscribe(listener: () => void): () => void;
  getSnapshot(): PriceState;
  /** Stable initial state, for server rendering / static export. */
  getServerSnapshot(): PriceState;
  /** Open the stream. No-op if already connected. */
  connect(): void;
  /** Close the stream and cancel any pending reconnect. */
  disconnect(): void;
}

export function createPriceStore(options: PriceStoreOptions = {}): PriceStore {
  const url = options.url ?? PRICE_STREAM_URL;
  const historyCap = options.historyCap ?? DEFAULT_HISTORY_CAP;
  const reconnectDelayMs =
    options.reconnectDelayMs === undefined ? 5000 : options.reconnectDelayMs;
  const createEventSource =
    options.createEventSource ?? ((u: string) => new EventSource(u) as EventSourceLike);

  let state = INITIAL_PRICE_STATE;
  let source: EventSourceLike | null = null;
  let reconnectTimer: ReturnType<typeof setTimeout> | null = null;
  const listeners = new Set<() => void>();

  function setState(next: PriceState) {
    if (next === state) return;
    state = next;
    for (const listener of listeners) listener();
  }

  function clearReconnect() {
    if (reconnectTimer !== null) {
      clearTimeout(reconnectTimer);
      reconnectTimer = null;
    }
  }

  function open() {
    const es = createEventSource(url);
    source = es;
    setState(withStatus(state, statusFromReadyState(es.readyState)));

    es.onopen = () => {
      if (source !== es) return;
      setState(withStatus(state, statusForEvent("open", es.readyState)));
    };
    es.onerror = () => {
      if (source !== es) return;
      const status = statusForEvent("error", es.readyState);
      setState(withStatus(state, status));
      if (es.readyState === READY_STATE.CLOSED) {
        es.close();
        source = null;
        if (reconnectDelayMs !== null) {
          clearReconnect();
          reconnectTimer = setTimeout(() => {
            reconnectTimer = null;
            if (source === null) open();
          }, reconnectDelayMs);
        }
      }
    };
    es.onmessage = (ev: MessageEvent) => {
      if (source !== es) return;
      const event = typeof ev.data === "string" ? parsePriceEvent(ev.data) : null;
      if (!event) return;
      // A message proves the connection is open even if `open` was missed.
      setState(withStatus(applyPriceEvent(state, event, historyCap), "connected"));
    };
  }

  return {
    subscribe(listener) {
      listeners.add(listener);
      return () => {
        listeners.delete(listener);
      };
    },
    getSnapshot: () => state,
    getServerSnapshot: () => INITIAL_PRICE_STATE,
    connect() {
      if (source !== null || reconnectTimer !== null) return;
      open();
    },
    disconnect() {
      clearReconnect();
      if (source !== null) {
        source.close();
        source = null;
      }
      setState(withStatus(state, "disconnected"));
    },
  };
}
