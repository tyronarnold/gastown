import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { READY_STATE } from "./connectionStatus";
import {
  applyPriceEvent,
  createPriceStore,
  type EventSourceLike,
  INITIAL_PRICE_STATE,
  parsePriceEvent,
  type PriceState,
} from "./priceStore";
import { priceMap, priceUpdate } from "./testing/fixtures";

class FakeEventSource implements EventSourceLike {
  readyState: number = READY_STATE.CONNECTING;
  onopen: ((ev: Event) => void) | null = null;
  onerror: ((ev: Event) => void) | null = null;
  onmessage: ((ev: MessageEvent) => void) | null = null;
  closed = false;

  constructor(readonly url: string) {}

  open() {
    this.readyState = READY_STATE.OPEN;
    this.onopen?.(new Event("open"));
  }

  error(readyState: number) {
    this.readyState = readyState;
    this.onerror?.(new Event("error"));
  }

  message(data: string) {
    this.onmessage?.(new MessageEvent("message", { data }));
  }

  close() {
    this.closed = true;
    this.readyState = READY_STATE.CLOSED;
  }
}

describe("parsePriceEvent", () => {
  it("parses a price map", () => {
    const map = priceMap(priceUpdate("AAPL", 190.52, 1), priceUpdate("GOOGL", 175, 1));
    expect(parsePriceEvent(JSON.stringify(map))).toEqual(map);
  });

  it("rejects non-JSON and non-object payloads", () => {
    expect(parsePriceEvent("not json")).toBeNull();
    expect(parsePriceEvent("[1,2]")).toBeNull();
    expect(parsePriceEvent("null")).toBeNull();
    expect(parsePriceEvent("42")).toBeNull();
  });

  it("drops malformed entries but keeps valid ones", () => {
    const payload = {
      AAPL: priceUpdate("AAPL", 190, 1),
      BAD: { ticker: "BAD", price: "190" },
      NAN: { ticker: "NAN", price: null, timestamp: 1 },
    };
    expect(Object.keys(parsePriceEvent(JSON.stringify(payload)) ?? {})).toEqual(["AAPL"]);
  });

  it("accepts an empty map (nothing tracked has a price)", () => {
    expect(parsePriceEvent("{}")).toEqual({});
  });
});

describe("applyPriceEvent", () => {
  it("replaces latest prices and starts history", () => {
    const event = priceMap(priceUpdate("AAPL", 190, 1), priceUpdate("MSFT", 410, 1));
    const state = applyPriceEvent(INITIAL_PRICE_STATE, event);
    expect(state.prices).toBe(event);
    expect(state.history).toEqual({
      AAPL: [{ time: 1, price: 190 }],
      MSFT: [{ time: 1, price: 410 }],
    });
  });

  it("appends a point only when the ticker's timestamp advances", () => {
    let state = applyPriceEvent(
      INITIAL_PRICE_STATE,
      priceMap(priceUpdate("AAPL", 190, 1), priceUpdate("MSFT", 410, 1)),
    );
    const msftBefore = state.history.MSFT;
    state = applyPriceEvent(
      state,
      priceMap(priceUpdate("AAPL", 191, 1.5), priceUpdate("MSFT", 410, 1)),
    );
    expect(state.history.AAPL).toEqual([
      { time: 1, price: 190 },
      { time: 1.5, price: 191 },
    ]);
    // Unchanged ticker: same array instance (cheap memoization for sparklines).
    expect(state.history.MSFT).toBe(msftBefore);
  });

  it("ignores out-of-order timestamps", () => {
    let state = applyPriceEvent(INITIAL_PRICE_STATE, priceMap(priceUpdate("AAPL", 190, 5)));
    state = applyPriceEvent(state, priceMap(priceUpdate("AAPL", 189, 4)));
    expect(state.history.AAPL).toEqual([{ time: 5, price: 190 }]);
    expect(state.prices.AAPL.price).toBe(189);
  });

  it("caps per-ticker history, keeping the newest points", () => {
    let state: PriceState = INITIAL_PRICE_STATE;
    for (let t = 1; t <= 12; t++) {
      state = applyPriceEvent(state, priceMap(priceUpdate("AAPL", 100 + t, t)), 5);
    }
    expect(state.history.AAPL.map((p) => p.time)).toEqual([8, 9, 10, 11, 12]);
  });

  it("caps at 1000 points by default", () => {
    let state: PriceState = INITIAL_PRICE_STATE;
    for (let t = 1; t <= 1005; t++) {
      state = applyPriceEvent(state, priceMap(priceUpdate("AAPL", 100, t)));
    }
    expect(state.history.AAPL).toHaveLength(1000);
    expect(state.history.AAPL[0].time).toBe(6);
  });

  it("drops tickers that are no longer streamed", () => {
    let state = applyPriceEvent(
      INITIAL_PRICE_STATE,
      priceMap(priceUpdate("AAPL", 190, 1), priceUpdate("PYPL", 60, 1)),
    );
    state = applyPriceEvent(state, priceMap(priceUpdate("AAPL", 191, 2)));
    expect(Object.keys(state.prices)).toEqual(["AAPL"]);
    expect(Object.keys(state.history)).toEqual(["AAPL"]);
  });

  it("does not mutate the previous state", () => {
    const first = applyPriceEvent(INITIAL_PRICE_STATE, priceMap(priceUpdate("AAPL", 190, 1)));
    const snapshot = structuredClone(first);
    applyPriceEvent(first, priceMap(priceUpdate("AAPL", 191, 2)));
    expect(first).toEqual(snapshot);
  });
});

describe("createPriceStore", () => {
  let sources: FakeEventSource[];
  const factory = (url: string) => {
    const es = new FakeEventSource(url);
    sources.push(es);
    return es;
  };

  beforeEach(() => {
    sources = [];
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("connects to /api/stream/prices and tracks status transitions", () => {
    const store = createPriceStore({ createEventSource: factory });
    const statuses: string[] = [];
    store.subscribe(() => statuses.push(store.getSnapshot().status));

    store.connect();
    expect(sources).toHaveLength(1);
    expect(sources[0].url).toBe("/api/stream/prices");
    expect(store.getSnapshot().status).toBe("reconnecting");

    sources[0].open();
    sources[0].error(READY_STATE.CONNECTING);
    sources[0].open();
    expect(statuses).toEqual(["connected", "reconnecting", "connected"]);
  });

  it("folds messages into state and notifies subscribers", () => {
    const store = createPriceStore({ createEventSource: factory, historyCap: 2 });
    const listener = vi.fn();
    store.subscribe(listener);
    store.connect();
    sources[0].open();

    for (let t = 1; t <= 3; t++) {
      sources[0].message(JSON.stringify(priceMap(priceUpdate("AAPL", 190 + t, t))));
    }
    const state = store.getSnapshot();
    expect(state.prices.AAPL.price).toBe(193);
    expect(state.history.AAPL.map((p) => p.time)).toEqual([2, 3]);
    expect(listener).toHaveBeenCalledTimes(4); // open + 3 messages
  });

  it("ignores malformed messages", () => {
    const store = createPriceStore({ createEventSource: factory });
    store.connect();
    sources[0].open();
    const before = store.getSnapshot();
    sources[0].message("garbage");
    expect(store.getSnapshot()).toBe(before);
  });

  it("goes red when the browser gives up, then reopens after the delay", () => {
    const store = createPriceStore({ createEventSource: factory, reconnectDelayMs: 1000 });
    store.connect();
    sources[0].open();
    sources[0].error(READY_STATE.CLOSED);

    expect(store.getSnapshot().status).toBe("disconnected");
    expect(sources[0].closed).toBe(true);

    vi.advanceTimersByTime(999);
    expect(sources).toHaveLength(1);
    vi.advanceTimersByTime(1);
    expect(sources).toHaveLength(2);
    expect(store.getSnapshot().status).toBe("reconnecting");

    sources[1].open();
    expect(store.getSnapshot().status).toBe("connected");
  });

  it("does not reopen when reconnectDelayMs is null", () => {
    const store = createPriceStore({ createEventSource: factory, reconnectDelayMs: null });
    store.connect();
    sources[0].error(READY_STATE.CLOSED);
    vi.advanceTimersByTime(60_000);
    expect(sources).toHaveLength(1);
    expect(store.getSnapshot().status).toBe("disconnected");
  });

  it("disconnect closes the source, cancels reconnects, and ignores stale events", () => {
    const store = createPriceStore({ createEventSource: factory, reconnectDelayMs: 1000 });
    store.connect();
    const first = sources[0];
    first.error(READY_STATE.CLOSED);
    store.disconnect();
    vi.advanceTimersByTime(5000);
    expect(sources).toHaveLength(1);

    store.connect();
    expect(sources).toHaveLength(2);
    store.disconnect();
    expect(sources[1].closed).toBe(true);
    expect(store.getSnapshot().status).toBe("disconnected");

    // Late events from a closed source must not touch state.
    const before = store.getSnapshot();
    sources[1].message(JSON.stringify(priceMap(priceUpdate("AAPL", 190, 1))));
    sources[1].onopen?.(new Event("open"));
    expect(store.getSnapshot()).toBe(before);
  });

  it("connect is idempotent while connected", () => {
    const store = createPriceStore({ createEventSource: factory });
    store.connect();
    store.connect();
    expect(sources).toHaveLength(1);
  });

  it("unsubscribe stops notifications", () => {
    const store = createPriceStore({ createEventSource: factory });
    const listener = vi.fn();
    const unsubscribe = store.subscribe(listener);
    unsubscribe();
    store.connect();
    sources[0].open();
    expect(listener).not.toHaveBeenCalled();
  });

  it("serves a stable initial snapshot for server rendering", () => {
    const store = createPriceStore({ createEventSource: factory });
    expect(store.getServerSnapshot()).toBe(INITIAL_PRICE_STATE);
    expect(store.getSnapshot()).toBe(INITIAL_PRICE_STATE);
  });
});
