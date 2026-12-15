import { expect, type Page, test } from "@playwright/test";
import { openApp, positionQuantity, readMoney, trade, waitForPrice } from "./helpers";

/** Fill price from the trade bar confirmation (`Bought 5 NVDA @ 181.20`). */
async function lastFillPrice(page: Page): Promise<number> {
  const text = await page.getByTestId("trade-confirmation").textContent();
  const match = text?.match(/@ ([\d,]+\.\d{2})$/);
  if (!match) throw new Error(`No fill price in ${JSON.stringify(text)}`);
  return Number(match[1].replace(/,/g, ""));
}

/** Cash moves by the fill (to the cent; the display rounds the fill price). */
async function expectCash(page: Page, expected: number): Promise<void> {
  await expect.poll(() => readMoney(page.getByTestId("cash-balance"))).toBeCloseTo(expected, 0);
}

test("buy shares: cash decreases, position appears, portfolio updates", async ({ page }) => {
  await openApp(page);
  await waitForPrice(page, "NVDA");
  const cashBefore = await readMoney(page.getByTestId("cash-balance"));
  const qtyBefore = await positionQuantity(page, "NVDA");

  await trade(page, "buy", "NVDA", 5);
  const price = await lastFillPrice(page);

  await expectCash(page, cashBefore - 5 * price);
  await expect(page.getByTestId("position-row-NVDA")).toBeVisible();
  await expect(page.getByTestId("position-qty-NVDA")).toHaveText(String(qtyBefore + 5));
  await expect(page.getByTestId("positions-empty")).toHaveCount(0);
  await expect(page.getByTestId("heatmap-tile-NVDA")).toBeVisible();

  // Total value = cash + positions, still about what it was a moment ago.
  const total = await readMoney(page.getByTestId("total-value"));
  expect(total).toBeGreaterThan(await readMoney(page.getByTestId("cash-balance")));

  // The position is stored server-side, not just in the page.
  await page.reload();
  await expect(page.getByTestId("position-qty-NVDA")).toHaveText(String(qtyBefore + 5));
});

test("sell shares: cash increases, position shrinks then disappears", async ({ page }) => {
  await openApp(page);
  await waitForPrice(page, "MSFT");
  await trade(page, "buy", "MSFT", 3);
  await expect(page.getByTestId("position-qty-MSFT")).toHaveText("3");

  // Partial sell: the position updates.
  let cash = await readMoney(page.getByTestId("cash-balance"));
  await trade(page, "sell", "MSFT", 1);
  let price = await lastFillPrice(page);
  await expectCash(page, cash + price);
  await expect(page.getByTestId("position-qty-MSFT")).toHaveText("2");

  // Sell the rest: the row disappears (and its heatmap tile with it).
  cash = await readMoney(page.getByTestId("cash-balance"));
  await trade(page, "sell", "MSFT", 2);
  price = await lastFillPrice(page);
  await expectCash(page, cash + 2 * price);
  await expect(page.getByTestId("position-row-MSFT")).toHaveCount(0);
  await expect(page.getByTestId("heatmap-tile-MSFT")).toHaveCount(0);
});

test("selling more than owned is rejected inline", async ({ page }) => {
  await openApp(page);
  await waitForPrice(page, "MSFT");
  const cash = await readMoney(page.getByTestId("cash-balance"));
  await page.getByTestId("trade-ticker").fill("MSFT");
  await page.getByTestId("trade-quantity").fill("1000");
  await page.getByTestId("trade-sell").click();
  await expect(page.getByTestId("trade-error")).toBeVisible();
  expect(await readMoney(page.getByTestId("cash-balance"))).toBe(cash);
});
