import { describe, expect, it } from "vitest";
import {
  READY_STATE,
  STATUS_COLOR,
  statusForEvent,
  statusFromReadyState,
} from "./connectionStatus";

describe("connection status mapping", () => {
  it("matches the browser EventSource readyState constants", () => {
    expect(READY_STATE).toEqual({ CONNECTING: 0, OPEN: 1, CLOSED: 2 });
  });

  it("maps readyState to status", () => {
    expect(statusFromReadyState(READY_STATE.OPEN)).toBe("connected");
    expect(statusFromReadyState(READY_STATE.CONNECTING)).toBe("reconnecting");
    expect(statusFromReadyState(READY_STATE.CLOSED)).toBe("disconnected");
  });

  it("open → green", () => {
    expect(STATUS_COLOR[statusForEvent("open", READY_STATE.OPEN)]).toBe("green");
  });

  it("error while CONNECTING (browser retrying) → yellow", () => {
    expect(STATUS_COLOR[statusForEvent("error", READY_STATE.CONNECTING)]).toBe("yellow");
  });

  it("error with CLOSED (browser gave up) → red", () => {
    expect(STATUS_COLOR[statusForEvent("error", READY_STATE.CLOSED)]).toBe("red");
  });
});
