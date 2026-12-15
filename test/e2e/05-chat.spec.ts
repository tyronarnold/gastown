import { expect, test } from "@playwright/test";
import { openApp, positionQuantity, waitForPrice } from "./helpers";

test("mocked AI chat: buy 1 AAPL executes inline, updates positions, survives reload", async ({ page }) => {
  await openApp(page);
  await waitForPrice(page, "AAPL");
  const qtyBefore = await positionQuantity(page, "AAPL");

  const panel = page.getByTestId("chat-panel");
  await expect(panel).toHaveAttribute("data-collapsed", "false");
  await page.getByTestId("chat-input").fill("buy 1 AAPL");
  await page.getByTestId("chat-send").click();

  const assistant = panel.locator('[data-testid="chat-message"][data-role="assistant"]').last();
  await expect(assistant).toContainText("Mock: buying 1 AAPL.");
  const action = assistant.getByTestId("chat-action");
  await expect(action).toHaveAttribute("data-kind", "trade");
  await expect(action).toHaveAttribute("data-status", "executed");
  await expect(action).toHaveAttribute("data-ticker", "AAPL");
  await expect(page.getByTestId("chat-input")).toHaveValue("");

  // The panel re-fetches the portfolio after an executed action.
  await expect(page.getByTestId("position-row-AAPL")).toBeVisible();
  await expect(page.getByTestId("position-qty-AAPL")).toHaveText(String(qtyBefore + 1));

  // The conversation is restored from the server on reload.
  await page.reload();
  await expect(page.getByTestId("connection-status")).toHaveAttribute("data-status", "connected");
  const user = panel.locator('[data-testid="chat-message"][data-role="user"]', { hasText: "buy 1 AAPL" });
  await expect(user).toHaveCount(1);
  const restored = panel.locator('[data-testid="chat-message"][data-role="assistant"]', {
    hasText: "Mock: buying 1 AAPL.",
  });
  await expect(restored).toHaveCount(1);
  await expect(restored.getByTestId("chat-action")).toHaveAttribute("data-status", "executed");
  await expect(page.getByTestId("position-qty-AAPL")).toHaveText(String(qtyBefore + 1));
});

test("mocked AI chat: a failed action is shown as an error", async ({ page }) => {
  await openApp(page);
  await page.getByTestId("chat-input").fill("sell 100000 AAPL");
  await page.keyboard.press("Enter");
  const assistant = page.locator('[data-testid="chat-message"][data-role="assistant"]').last();
  await expect(assistant).toContainText("Mock: selling 100000 AAPL.");
  await expect(assistant.getByTestId("chat-action")).toHaveAttribute("data-status", "failed");
});
