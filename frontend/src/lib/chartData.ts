/**
 * Data shaping for the Lightweight Charts series (planning/PLAN.md §10): the
 * main price chart (SSE history) and the P&L chart (portfolio snapshots).
 *
 * Lightweight Charts requires whole-second UTC timestamps in strictly
 * ascending order. SSE ticks arrive ~every 500ms and snapshots can share a
 * second, so points are bucketed by second, keeping the latest value.
 */
import type { PricePoint } from "./priceStore";
import type { PortfolioSnapshot } from "./types";

export interface LinePoint {
  /** Whole Unix seconds. */
  time: number;
  value: number;
}

/** Bucket `(time, value)` pairs by whole second (last wins) and sort ascending. */
export function toLineData(points: Iterable<{ time: number; value: number }>): LinePoint[] {
  const bySecond = new Map<number, number>();
  for (const { time, value } of points) {
    if (!Number.isFinite(time) || !Number.isFinite(value)) continue;
    bySecond.set(Math.floor(time), value);
  }
  return [...bySecond.entries()]
    .sort((a, b) => a[0] - b[0])
    .map(([time, value]) => ({ time, value }));
}

/** Main chart series from the SSE price history of one ticker. */
export function priceHistoryToLineData(points: readonly PricePoint[] | undefined): LinePoint[] {
  return toLineData((points ?? []).map((p) => ({ time: p.time, value: p.price })));
}

/** P&L chart series from `GET /api/portfolio/history` (ISO 8601 timestamps). */
export function snapshotsToLineData(snapshots: readonly PortfolioSnapshot[] | undefined): LinePoint[] {
  return toLineData(
    (snapshots ?? []).map((s) => ({
      time: Date.parse(s.recorded_at) / 1000,
      value: s.total_value,
    })),
  );
}
