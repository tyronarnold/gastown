import { expect, test } from "@playwright/test";
import { expectedHeatmapRgb, openApp, trade, waitForPrice } from "./helpers";

test("heatmap renders P&L colors and the P&L chart has data points", async ({ page }) => {
  await openApp(page);
  // Tiles animate background-color; without transitions the computed color is
  // the one for the current P&L, not a frame mid-way from the previous one.
  await page.addStyleTag({ content: "*, *::before, *::after { transition: none !important; }" });
  await waitForPrice(page, "TSLA");
  await waitForPrice(page, "JPM");
  await trade(page, "buy", "TSLA", 2);
  await trade(page, "buy", "JPM", 4);

  const tiles = page.locator('[data-testid^="heatmap-tile-"]');
  await expect(page.getByTestId("heatmap-tile-TSLA")).toBeVisible();
  await expect(page.getByTestId("heatmap-tile-JPM")).toBeVisible();

  // Let prices drift off the fill so the colors are not all neutral gray.
  await page.waitForTimeout(3_000);

  // Read each tile's P&L and painted color in one go (both move with prices).
  const painted = await tiles.evaluateAll((els) =>
    els.map((el) => ({
      ticker: el.getAttribute("data-testid")!.replace("heatmap-tile-", ""),
      pnl: Number(el.getAttribute("data-pnl-percent")),
      color: getComputedStyle(el).backgroundColor,
      width: el.getBoundingClientRect().width,
      height: el.getBoundingClientRect().height,
    })),
  );
  expect(painted.length).toBeGreaterThanOrEqual(2);
  for (const tile of painted) {
    expect(Number.isFinite(tile.pnl), `${tile.ticker} P&L%`).toBe(true);
    expect(tile.width * tile.height, `${tile.ticker} area`).toBeGreaterThan(0);
    const rgb = tile.color.match(/\d+/g)!.slice(0, 3).map(Number);
    const want = expectedHeatmapRgb(tile.pnl);
    for (let i = 0; i < 3; i++) {
      expect(Math.abs(rgb[i] - want[i]), `${tile.ticker} ${tile.color} vs rgb(${want}) at ${tile.pnl}%`).toBeLessThanOrEqual(1);
    }
    // Profit is greener than red, loss redder than green.
    if (tile.pnl > 0.5) expect(rgb[1]).toBeGreaterThan(rgb[0]);
    if (tile.pnl < -0.5) expect(rgb[0]).toBeGreaterThan(rgb[1]);
  }

  // Area follows market value: the larger holding has the larger tile.
  const values = await page.evaluate(async () => {
    const res = await fetch("/api/portfolio");
    const body = (await res.json()) as { positions: { ticker: string; market_value: number }[] };
    return Object.fromEntries(body.positions.map((p) => [p.ticker, p.market_value]));
  });
  const area = Object.fromEntries(painted.map((t) => [t.ticker, t.width * t.height]));
  const [big, small] = values.TSLA > values.JPM ? ["TSLA", "JPM"] : ["JPM", "TSLA"];
  if (Math.abs(values.TSLA - values.JPM) / Math.max(values.TSLA, values.JPM) > 0.2) {
    expect(area[big]).toBeGreaterThan(area[small]);
  }

  // Every trade records a snapshot, so the P&L chart has the startup point plus more.
  await expect
    .poll(async () => Number(await page.getByTestId("pnl-chart-canvas").getAttribute("data-points")))
    .toBeGreaterThanOrEqual(2);
  await expect(page.getByTestId("pnl-chart-canvas").locator("canvas").first()).toBeVisible();
});
