/**
 * SSE connection status (planning/PLAN.md §10 Data Flow):
 * `open` → green; `error` with `readyState === CONNECTING` → yellow;
 * `readyState === CLOSED` → red.
 */
export type ConnectionStatus = "connected" | "reconnecting" | "disconnected";

/** `EventSource.readyState` values (constants, so this works without a DOM). */
export const READY_STATE = {
  CONNECTING: 0,
  OPEN: 1,
  CLOSED: 2,
} as const;

export function statusFromReadyState(readyState: number): ConnectionStatus {
  switch (readyState) {
    case READY_STATE.OPEN:
      return "connected";
    case READY_STATE.CONNECTING:
      return "reconnecting";
    default:
      return "disconnected";
  }
}

/** Status after an `EventSource` event, given the source's `readyState` at that moment. */
export function statusForEvent(type: "open" | "error", readyState: number): ConnectionStatus {
  return type === "open" ? "connected" : statusFromReadyState(readyState);
}

export const STATUS_COLOR: Record<ConnectionStatus, "green" | "yellow" | "red"> = {
  connected: "green",
  reconnecting: "yellow",
  disconnected: "red",
};

export const STATUS_LABEL: Record<ConnectionStatus, string> = {
  connected: "Connected",
  reconnecting: "Reconnecting",
  disconnected: "Disconnected",
};
