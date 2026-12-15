import { act, renderHook } from "@testing-library/react";
import { StrictMode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { READY_STATE } from "@/lib/connectionStatus";
import type { EventSourceLike } from "@/lib/priceStore";
import { priceMap, priceUpdate } from "@/lib/testing/fixtures";
import { usePriceFlash } from "./usePriceFlash";
import { usePriceStream } from "./usePriceStream";

class FakeEventSource implements EventSourceLike {
  readyState: number = READY_STATE.CONNECTING;
  onopen: ((ev: Event) => void) | null = null;
  onerror: ((ev: Event) => void) | null = null;
  onmessage: ((ev: MessageEvent) => void) | null = null;
  closed = false;
  close() {
    this.closed = true;
    this.readyState = READY_STATE.CLOSED;
  }
}

describe("usePriceStream", () => {
  it("opens the stream on mount, exposes live state, and closes on unmount", () => {
    const sources: FakeEventSource[] = [];
    const createEventSource = () => {
      const es = new FakeEventSource();
      sources.push(es);
      return es;
    };
    const { result, unmount } = renderHook(() => usePriceStream({ createEventSource }), {
      wrapper: StrictMode,
    });

    // StrictMode mounts twice; exactly one source stays live.
    const live = sources.filter((s) => !s.closed);
    expect(live).toHaveLength(1);
    expect(result.current.status).toBe("reconnecting");

    act(() => {
      live[0].readyState = READY_STATE.OPEN;
      live[0].onopen?.(new Event("open"));
    });
    expect(result.current.status).toBe("connected");

    act(() => {
      live[0].onmessage?.(
        new MessageEvent("message", {
          data: JSON.stringify(priceMap(priceUpdate("AAPL", 190.5, 1))),
        }),
      );
    });
    expect(result.current.prices.AAPL.price).toBe(190.5);
    expect(result.current.history.AAPL).toEqual([{ time: 1, price: 190.5 }]);

    unmount();
    expect(sources.every((s) => s.closed)).toBe(true);
  });
});

describe("usePriceFlash", () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it("flashes on price moves and clears after the hold time", () => {
    const { result, rerender } = renderHook(({ price }) => usePriceFlash(price, 100), {
      initialProps: { price: 100 as number | null },
    });
    expect(result.current).toBe("price-flash");

    rerender({ price: 101 });
    expect(result.current).toBe("price-flash price-flash-up");

    act(() => vi.advanceTimersByTime(100));
    expect(result.current).toBe("price-flash");

    rerender({ price: 99 });
    expect(result.current).toBe("price-flash price-flash-down");
  });

  it("does not flash on the first price or an unchanged price", () => {
    const { result, rerender } = renderHook(({ price }) => usePriceFlash(price), {
      initialProps: { price: null as number | null },
    });
    rerender({ price: 100 });
    expect(result.current).toBe("price-flash");
    rerender({ price: 100 });
    expect(result.current).toBe("price-flash");
  });
});
