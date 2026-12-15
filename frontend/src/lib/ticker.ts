/**
 * Ticker normalization, mirroring the backend rule (planning/PLAN.md §8):
 * trim, uppercase, then match `^[A-Z][A-Z.]{0,5}$` (e.g. `AAPL`, `BRK.B`).
 * The backend stays authoritative; this lets the UI reject obvious typos early.
 */
export const TICKER_PATTERN = /^[A-Z][A-Z.]{0,5}$/;

export function normalizeTicker(input: string): string {
  return input.trim().toUpperCase();
}

/** The normalized ticker, or `null` if it is not a valid ticker. */
export function parseTicker(input: string): string | null {
  const ticker = normalizeTicker(input);
  return TICKER_PATTERN.test(ticker) ? ticker : null;
}
