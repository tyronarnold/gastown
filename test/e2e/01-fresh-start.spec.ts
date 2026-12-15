import { expect, test } from "@playwright/test";
import { openApp, readMoney, waitForPrice } from "./helpers";

/**
 * Must run first, against a fresh database (the compose stack gives the app a
 * throwaway /app/db). Every later spec changes state.
 */
const DEFAULT_WATCHLIST = [
  "AAPL", "GOOGL", "MSFT", "AMZN", "TSLA", "NVDA", "META", "JPM", "V", "NFLX", "ANT", "COHU",
];

test("fresh start: default watchlist, $10k cash, streaming prices, startup snapshot", async ({ page }) => {
  await openApp(page);

  // Default watchlist, in full.
  await expect(page.locator('[data-testid^="watchlist-row-"]')).toHaveCount(DEFAULT_WATCHLIST.length);
  for (const ticker of DEFAULT_WATCHLIST) {
    await expect(page.getByTestId(`watchlist-row-${ticker}`)).toBeVisible();
  }

  // $10,000 cash, no positions, so the total is the cash.
  await expect(page.getByTestId("cash-balance")).toHaveText("$10,000.00");
  await expect(page.getByTestId("total-value")).toHaveText("$10,000.00");
  await expect(page.getByTestId("positions-empty")).toBeVisible();
  await expect(page.getByTestId("heatmap")).toContainText("No positions");

  // SSE connected (green dot) and prices actually moving.
  await expect(page.getByTestId("connection-status")).toHaveAttribute("data-color", "green");
  await waitForPrice(page, "AAPL");
  const first = await page.getByTestId("watchlist-price-AAPL").textContent();
  await expect(page.getByTestId("watchlist-price-AAPL")).not.toHaveText(first ?? "", { timeout: 15_000 });

  // The main chart follows the first watchlist ticker and gets points.
  await expect(page.getByTestId("main-chart")).toContainText("AAPL");
  await expect
    .poll(async () => Number(await page.getByTestId("main-chart-canvas").getAttribute("data-points")))
    .toBeGreaterThan(0);

  // The P&L chart has at least the startup snapshot.
  await expect
    .poll(async () => Number(await page.getByTestId("pnl-chart-canvas").getAttribute("data-points")))
    .toBeGreaterThanOrEqual(1);
  expect(await readMoney(page.getByTestId("total-value"))).toBe(10_000);

  // No conversation yet.
  await expect(page.getByTestId("chat-empty")).toBeVisible();
});
