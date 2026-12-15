/**
 * Display formatting for the terminal UI. Every formatter returns `—` for a
 * missing or non-finite value (planning/PLAN.md §10: tickers with no price
 * yet show `—`).
 */

export const MISSING = "—";

function isNumber(value: number | null | undefined): value is number {
  return typeof value === "number" && Number.isFinite(value);
}

const moneyFormat = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

const priceFormat = new Intl.NumberFormat("en-US", {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

const quantityFormat = new Intl.NumberFormat("en-US", {
  minimumFractionDigits: 0,
  maximumFractionDigits: 4,
});

/** `$10,000.00` */
export function formatMoney(value: number | null | undefined): string {
  return isNumber(value) ? moneyFormat.format(value) : MISSING;
}

/** Signed money: `+$7.40`, `-$3.10`, `$0.00`. */
export function formatSignedMoney(value: number | null | undefined): string {
  if (!isNumber(value)) return MISSING;
  const rounded = Math.round(value * 100) / 100;
  if (rounded === 0) return moneyFormat.format(0);
  return `${rounded > 0 ? "+" : "-"}${moneyFormat.format(Math.abs(rounded))}`;
}

/** A share price without currency symbol: `190.52`. */
export function formatPrice(value: number | null | undefined): string {
  return isNumber(value) ? priceFormat.format(value) : MISSING;
}

/** Signed percent from percent units (0.39 → `+0.39%`). */
export function formatPercent(value: number | null | undefined): string {
  if (!isNumber(value)) return MISSING;
  const rounded = Math.round(value * 100) / 100;
  if (rounded === 0) return "0.00%";
  return `${rounded > 0 ? "+" : ""}${rounded.toFixed(2)}%`;
}

/** Share quantity, up to 4 decimals (the backend's rounding): `10`, `0.5`. */
export function formatQuantity(value: number | null | undefined): string {
  return isNumber(value) ? quantityFormat.format(value) : MISSING;
}

/** Tailwind text color class for a signed value: up, down, or muted at zero / missing. */
export function trendClass(value: number | null | undefined): string {
  if (!isNumber(value) || Math.round(value * 100) === 0) return "text-muted";
  return value > 0 ? "text-up" : "text-down";
}
