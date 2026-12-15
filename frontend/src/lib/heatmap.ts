/**
 * Heatmap color scale (planning/PLAN.md §10): positions are colored by
 * `unrealized_pnl_percent` — green for profit, red for loss — with intensity
 * scaled linearly and clamped at ±10%.
 */

export const HEATMAP_CLAMP_PERCENT = 10;

type Rgb = readonly [number, number, number];

/** Matches the theme tokens in globals.css. */
export const HEATMAP_COLORS = {
  neutral: [0x30, 0x36, 0x3d] as Rgb, // --color-border
  up: [0x3f, 0xb9, 0x50] as Rgb, // --color-up
  down: [0xf8, 0x51, 0x49] as Rgb, // --color-down
};

/**
 * Signed intensity in [-1, 1]: pnl percent / 10, clamped. Non-finite input
 * (no data) maps to 0.
 */
export function heatmapIntensity(pnlPercent: number | null | undefined): number {
  if (pnlPercent === null || pnlPercent === undefined || !Number.isFinite(pnlPercent)) return 0;
  const clamped = Math.max(-HEATMAP_CLAMP_PERCENT, Math.min(HEATMAP_CLAMP_PERCENT, pnlPercent));
  return clamped / HEATMAP_CLAMP_PERCENT;
}

function mix(from: Rgb, to: Rgb, t: number): Rgb {
  return [0, 1, 2].map((i) => Math.round(from[i] + (to[i] - from[i]) * t)) as unknown as Rgb;
}

/** `rgb(r, g, b)` for a P&L percent: neutral gray at 0%, full green/red at ±10% and beyond. */
export function heatmapColor(pnlPercent: number | null | undefined): string {
  const intensity = heatmapIntensity(pnlPercent);
  const target = intensity >= 0 ? HEATMAP_COLORS.up : HEATMAP_COLORS.down;
  const [r, g, b] = mix(HEATMAP_COLORS.neutral, target, Math.abs(intensity));
  return `rgb(${r}, ${g}, ${b})`;
}
