/**
 * Sparkline geometry (planning/PLAN.md §10): the watchlist draws each
 * ticker's price history since page load as an inline SVG `<polyline>`.
 */

/** Pad the vertical range so the line never touches the box edge. */
const PADDING = 1;

/**
 * `points` attribute for a polyline drawing `prices` (oldest first) across a
 * `width` × `height` box. X is evenly spaced by index; Y is scaled to the
 * min/max of the series (a flat series is drawn through the middle). Returns
 * `""` when there are fewer than two prices to connect.
 */
export function sparklinePoints(prices: readonly number[], width: number, height: number): string {
  const values = prices.filter((p) => Number.isFinite(p));
  if (values.length < 2 || !(width > 0) || !(height > 0)) return "";

  let min = Infinity;
  let max = -Infinity;
  for (const v of values) {
    if (v < min) min = v;
    if (v > max) max = v;
  }
  const range = max - min;
  const usable = Math.max(0, height - PADDING * 2);
  const step = width / (values.length - 1);

  return values
    .map((v, i) => {
      const x = i * step;
      const y = range === 0 ? height / 2 : PADDING + (1 - (v - min) / range) * usable;
      return `${round(x)},${round(y)}`;
    })
    .join(" ");
}

/** Overall direction of a series: last versus first price. */
export function sparklineTrend(prices: readonly number[]): "up" | "down" | "flat" {
  if (prices.length < 2) return "flat";
  const first = prices[0];
  const last = prices[prices.length - 1];
  if (last > first) return "up";
  if (last < first) return "down";
  return "flat";
}

function round(n: number): number {
  return Math.round(n * 100) / 100;
}
