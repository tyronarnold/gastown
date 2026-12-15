import { expect, type Locator, type Page } from "@playwright/test";

/** `$10,000.00` / `+$7.40` / `-$3.10` → number. Throws on `—` (not loaded). */
export function parseMoney(text: string | null): number {
  const cleaned = (text ?? "").replace(/[$,+\s]/g, "");
  const value = Number(cleaned);
  if (!cleaned || !Number.isFinite(value)) throw new Error(`Not a money value: ${JSON.stringify(text)}`);
  return value;
}

/** Numeric value of a money cell, once it has loaded (polls past `—`). */
export async function readMoney(locator: Locator): Promise<number> {
  let value = NaN;
  await expect
    .poll(async () => {
      try {
        value = parseMoney(await locator.textContent());
        return true;
      } catch {
        return false;
      }
    })
    .toBe(true);
  return value;
}

/** Open the terminal and wait until the watchlist has loaded and SSE is connected. */
export async function openApp(page: Page): Promise<void> {
  await page.goto("/");
  await expect(page.getByTestId("app-header")).toBeVisible();
  await expect(page.getByTestId("connection-status")).toHaveAttribute("data-status", "connected", {
    timeout: 15_000,
  });
  await expect(page.getByTestId("watchlist-row-AAPL")).toBeVisible();
  await readMoney(page.getByTestId("cash-balance"));
}

/** Wait until `ticker` has a streamed price in the watchlist (trades need one). */
export async function waitForPrice(page: Page, ticker: string): Promise<void> {
  await expect(page.getByTestId(`watchlist-price-${ticker}`)).toHaveText(/^\d[\d,]*\.\d{2}$/, {
    timeout: 15_000,
  });
}

/** Place a market order through the trade bar and wait for the fill confirmation. */
export async function trade(page: Page, side: "buy" | "sell", ticker: string, quantity: number): Promise<void> {
  const bar = page.getByTestId("trade-bar");
  await bar.getByTestId("trade-ticker").fill(ticker);
  await bar.getByTestId("trade-quantity").fill(String(quantity));
  await bar.getByTestId(side === "buy" ? "trade-buy" : "trade-sell").click();
  await expect(bar.getByTestId("trade-confirmation")).toHaveText(
    new RegExp(`^${side === "buy" ? "Bought" : "Sold"} ${quantity} ${ticker} @ `),
  );
}

/** Current quantity in the positions table, or 0 when there is no row. */
export async function positionQuantity(page: Page, ticker: string): Promise<number> {
  const cell = page.getByTestId(`position-qty-${ticker}`);
  if ((await cell.count()) === 0) return 0;
  return Number((await cell.textContent())?.replace(/,/g, ""));
}

/**
 * Expected heatmap tile color for a P&L percent: a mirror of
 * frontend/src/lib/heatmap.ts (neutral gray at 0%, linear to full green / red
 * at ±10%, clamped). Kept independent so the E2E check is not circular.
 */
export function expectedHeatmapRgb(pnlPercent: number): [number, number, number] {
  const neutral = [0x30, 0x36, 0x3d];
  const up = [0x3f, 0xb9, 0x50];
  const down = [0xf8, 0x51, 0x49];
  const t = Math.max(-10, Math.min(10, pnlPercent)) / 10;
  const target = t >= 0 ? up : down;
  return [0, 1, 2].map((i) => Math.round(neutral[i] + (target[i] - neutral[i]) * Math.abs(t))) as [
    number,
    number,
    number,
  ];
}
