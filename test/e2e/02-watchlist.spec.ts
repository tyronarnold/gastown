import { expect, test } from "@playwright/test";
import { openApp, waitForPrice } from "./helpers";

const rows = '[data-testid^="watchlist-row-"]';

test("add and remove a ticker from the watchlist", async ({ page }) => {
  await openApp(page);
  const before = await page.locator(rows).count();

  // Add: the row appears, is selected, and starts streaming.
  await page.getByTestId("watchlist-add-input").fill("pypl");
  await page.getByTestId("watchlist-add-button").click();
  await expect(page.getByTestId("watchlist-row-PYPL")).toBeVisible();
  await expect(page.locator(rows)).toHaveCount(before + 1);
  await expect(page.getByTestId("watchlist-add-input")).toHaveValue("");
  await expect(page.getByTestId("watchlist-error")).toHaveCount(0);
  await waitForPrice(page, "PYPL");
  await expect(page.getByTestId("watchlist-row-PYPL")).toHaveAttribute("aria-selected", "true");
  await expect(page.getByTestId("main-chart")).toContainText("PYPL");

  // It persists across a reload.
  await page.reload();
  await expect(page.getByTestId("watchlist-row-PYPL")).toBeVisible();

  // Remove: the row goes, and stays gone after a reload.
  await page.getByTestId("watchlist-remove-PYPL").click();
  await expect(page.getByTestId("watchlist-row-PYPL")).toHaveCount(0);
  await expect(page.locator(rows)).toHaveCount(before);
  await page.reload();
  await expect(page.getByTestId("watchlist-row-AAPL")).toBeVisible();
  await expect(page.getByTestId("watchlist-row-PYPL")).toHaveCount(0);
});

test("an invalid ticker is rejected inline", async ({ page }) => {
  await openApp(page);
  const before = await page.locator(rows).count();
  await page.getByTestId("watchlist-add-input").fill("12$");
  await page.getByTestId("watchlist-add-button").click();
  await expect(page.getByTestId("watchlist-error")).toContainText("Invalid ticker");
  await expect(page.locator(rows)).toHaveCount(before);
});
