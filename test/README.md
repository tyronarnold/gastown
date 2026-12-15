# FinAlly E2E tests

Playwright tests that drive the real app in a browser (planning/PLAN.md §12).
They run against the production image with `LLM_MOCK=true` and the built-in
market simulator (no `MASSIVE_API_KEY`), so they are fast, free, and offline.

## Run with Docker (recommended)

From the repository root:

```bash
docker compose -f test/docker-compose.test.yml up --build --abort-on-container-exit --exit-code-from playwright
docker compose -f test/docker-compose.test.yml down -v
```

(or `npm run docker` / `npm run docker:down` from `test/`).

The app service is called `finally-app`, not `app`: `.app` is an HSTS-preloaded
TLD, and Chromium forces the bare host `app` to HTTPS, so `http://app:8000` fails
with `ERR_SSL_PROTOCOL_ERROR`. The Playwright container runs as root, so it
gives `playwright-report/` and `test-results/` back to `HOST_UID`/`HOST_GID`
(default 1000) when it finishes. If your IDs differ, export them before `up`.

This builds the app image from the root `Dockerfile`, starts it with a
throwaway database (`tmpfs` on `/app/db`), waits for `/api/health`, then runs
the suite in the official Playwright image. The command exits with the test
run's exit code. The HTML report lands in `test/playwright-report/`
(`npx playwright show-report`) and failure traces and screenshots in
`test/test-results/`. On Linux these are owned by root, since the Playwright
container runs as root.

## Run locally against an app you started

Useful while iterating. The suite needs a **fresh database**: `01-fresh-start`
asserts the seed state ($10,000 cash, no positions, no chat history).

```bash
# 1. The app: the static frontend served by the backend, mock LLM, fresh DB
cd frontend && npm run build && rm -rf ../backend/static && cp -r out ../backend/static
cd ../backend && DB_PATH=/tmp/finally-e2e.db LLM_MOCK=true MASSIVE_API_KEY= \
  uv run uvicorn app.main:app --port 8000      # rm /tmp/finally-e2e.db* first

# 2. The tests, in another shell
cd test && npm ci && npx playwright install chromium
BASE_URL=http://localhost:8000 npx playwright test
```

`BASE_URL` defaults to `http://localhost:8000`. If Chromium fails to start
with a missing `libnss3.so` / `libnspr4.so` / `libasound.so.2`, install them
with `npx playwright install-deps chromium` (needs sudo).

`npm run typecheck` type-checks the specs.

## Scenarios

The app has one user and one database, so the specs share state. They run
serially, one worker, in file order, with no retries. Only `01` assumes a
fresh database; the rest assert relative changes (cash before → after).

| Spec                                | Covers                                                                                             |
| ----------------------------------- | -------------------------------------------------------------------------------------------------- |
| `01-fresh-start.spec.ts`            | 12 default tickers, $10k cash = total, no positions, SSE connected, prices moving, startup snapshot in the P&L chart, empty chat |
| `02-watchlist.spec.ts`              | Add `PYPL` (row, selection, streaming, persists on reload), remove it (gone after reload), invalid ticker rejected |
| `03-trading.spec.ts`                | Buy `NVDA`: cash drops by the fill, position appears and persists. Sell `MSFT` partially, then fully: cash rises, row goes. Overselling is rejected |
| `04-portfolio-visualization.spec.ts`| Heatmap tiles colored per the ±10% P&L scale, sized by market value; P&L chart has ≥ 2 points after trades |
| `05-chat.spec.ts`                   | Mocked `buy 1 AAPL`: reply, executed action inline, position in the table, conversation and actions restored on reload; a failed chat trade is shown as failed |

Each spec uses its own tickers so they don't interfere.

### Not covered: SSE resilience

The §12 scenario (`context.setOffline(true)` → status dot leaves green within
5s) was tried and dropped, as the plan allows. Chromium does not drop an
already-open `EventSource` when Playwright switches the context offline, so
the dot stays green and the test can never pass. The connection-status mapping
is covered by the frontend unit tests (`frontend/src/lib/connectionStatus.test.ts`).

## Writing tests

Select elements by their `data-testid` (the components document theirs, e.g.
`ChatPanel.tsx`). Shared steps live in `e2e/helpers.ts`: `openApp`,
`waitForPrice` (trades return 409 until a ticker has a price), `trade`,
`readMoney`, `positionQuantity`.
