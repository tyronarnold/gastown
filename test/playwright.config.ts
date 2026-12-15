import { defineConfig, devices } from "@playwright/test";

/**
 * FinAlly E2E suite (planning/PLAN.md §12). See README.md for how to run it.
 *
 * The app is a single user with one SQLite database, so the specs share state
 * and run serially, in file order (`01-…` first). `01-fresh-start` asserts the
 * untouched seed state and must run against a fresh database; every later spec
 * asserts relative changes only.
 */
const baseURL = process.env.BASE_URL ?? "http://localhost:8000";

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  workers: 1,
  // A retry would rerun against state the failed attempt changed.
  retries: 0,
  forbidOnly: !!process.env.CI,
  timeout: 60_000,
  expect: { timeout: 10_000 },
  reporter: [["list"], ["html", { open: "never", outputFolder: "playwright-report" }]],
  outputDir: "test-results",
  use: {
    baseURL,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    viewport: { width: 1600, height: 1000 },
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"], viewport: { width: 1600, height: 1000 } } }],
});
