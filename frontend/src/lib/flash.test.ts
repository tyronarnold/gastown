import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createFlasher, FLASH_HOLD_MS, flashClassName, flashDirection } from "./flash";

describe("flashDirection", () => {
  it("is up / down on a move", () => {
    expect(flashDirection(100, 100.01)).toBe("up");
    expect(flashDirection(100, 99.99)).toBe("down");
  });

  it("is null when nothing moved or there is no previous price", () => {
    expect(flashDirection(100, 100)).toBeNull();
    expect(flashDirection(undefined, 100)).toBeNull();
    expect(flashDirection(null, 100)).toBeNull();
    expect(flashDirection(100, null)).toBeNull();
    expect(flashDirection(Number.NaN, 100)).toBeNull();
  });
});

describe("flashClassName", () => {
  it("always includes the base class, plus the direction class while flashing", () => {
    expect(flashClassName(null)).toBe("price-flash");
    expect(flashClassName("up")).toBe("price-flash price-flash-up");
    expect(flashClassName("down")).toBe("price-flash price-flash-down");
  });
});

describe("createFlasher", () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it("applies the class, then removes it after the hold time", () => {
    const onChange = vi.fn();
    const flasher = createFlasher(onChange);
    flasher.trigger("up");
    expect(flasher.direction).toBe("up");
    expect(onChange).toHaveBeenLastCalledWith("up");

    vi.advanceTimersByTime(FLASH_HOLD_MS - 1);
    expect(flasher.direction).toBe("up");
    vi.advanceTimersByTime(1);
    expect(flasher.direction).toBeNull();
    expect(onChange.mock.calls).toEqual([["up"], [null]]);
  });

  it("a new move restarts the timer and switches direction", () => {
    const onChange = vi.fn();
    const flasher = createFlasher(onChange, 100);
    flasher.trigger("up");
    vi.advanceTimersByTime(80);
    flasher.trigger("down");
    vi.advanceTimersByTime(80);
    expect(flasher.direction).toBe("down");
    vi.advanceTimersByTime(20);
    expect(flasher.direction).toBeNull();
    expect(onChange.mock.calls).toEqual([["up"], ["down"], [null]]);
  });

  it("update flashes on price moves only", () => {
    const onChange = vi.fn();
    const flasher = createFlasher(onChange, 100);
    flasher.update(100); // first price: no flash
    expect(onChange).not.toHaveBeenCalled();
    flasher.update(100); // unchanged
    expect(onChange).not.toHaveBeenCalled();
    flasher.update(101);
    expect(flasher.direction).toBe("up");
    vi.advanceTimersByTime(100);
    flasher.update(99);
    expect(flasher.direction).toBe("down");
  });

  it("dispose cancels the pending clear", () => {
    const onChange = vi.fn();
    const flasher = createFlasher(onChange, 100);
    flasher.trigger("up");
    flasher.dispose();
    vi.advanceTimersByTime(1000);
    expect(onChange.mock.calls).toEqual([["up"]]);
  });
});
