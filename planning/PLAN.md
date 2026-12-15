# FinAlly — AI Trading Workstation

## Project Specification

## 1. Vision

FinAlly (Finance Ally) is a visually stunning AI-powered trading workstation that streams live market data, lets users trade a simulated portfolio, and integrates an LLM chat assistant that can analyze positions and execute trades on the user's behalf. It looks and feels like a modern Bloomberg terminal with an AI copilot.

This is the capstone project for an agentic AI coding course. It is built entirely by Coding Agents demonstrating how orchestrated AI agents can produce a production-quality full-stack application. Agents interact through files in `planning/`.

## 2. User Experience

### First Launch

The user runs a single Docker command (or a provided start script). A browser opens to `http://localhost:8000`. No login, no signup. They immediately see:

- A watchlist of 12 default tickers with live-updating prices in a grid
- $10,000 in virtual cash
- A dark, data-rich trading terminal aesthetic
- An AI chat panel ready to assist

### What the User Can Do

- **Watch prices stream** — prices flash green (uptick) or red (downtick) with subtle CSS animations that fade
- **View sparkline mini-charts** — price action beside each ticker in the watchlist, accumulated on the frontend from the SSE stream since page load (sparklines fill in progressively)
- **Click a ticker** to see a larger detailed chart in the main chart area (also accumulated from SSE since page load — there is no backend price history)
- **Buy and sell shares** — market orders only, instant fill at current price, no fees, no confirmation dialog
- **Monitor their portfolio** — a heatmap (treemap) showing positions sized by weight and colored by P&L, plus a P&L chart tracking total portfolio value over time
- **View a positions table** — ticker, quantity, average cost, current price, unrealized P&L, % change
- **Chat with the AI assistant** — ask about their portfolio, get analysis, and have the AI execute trades and manage the watchlist through natural language. Chat history survives a page reload.
- **Manage the watchlist** — add/remove tickers manually or via the AI chat

### Visual Design

- **Dark theme**: backgrounds around `#0d1117` or `#1a1a2e`, muted gray borders, no pure black
- **Price flash animations**: brief green/red background highlight on price change, fading over ~500ms via CSS transitions
- **Connection status indicator**: a small colored dot (green = connected, yellow = reconnecting, red = disconnected) visible in the header
- **Professional, data-dense layout**: inspired by Bloomberg/trading terminals — every pixel earns its place
- **Responsive but desktop-first**: optimized for wide screens, functional on tablet

### Color Scheme

- Accent Yellow: `#ecad0a`
- Blue Primary: `#209dd7`
- Purple Secondary: `#753991` (submit buttons)

## 3. Architecture Overview

### Single Container, Single Port

```
┌─────────────────────────────────────────────────┐
│  Docker Container (port 8000)                   │
│                                                 │
│  FastAPI (Python/uv)                            │
│  ├── /api/*          REST endpoints             │
│  ├── /api/stream/*   SSE streaming              │
│  └── /*              Static file serving        │
│                      (Next.js export)           │
│                                                 │
│  SQLite database (volume-mounted)               │
│  Background tasks: market data sim/poller,      │
│                    portfolio snapshots          │
└─────────────────────────────────────────────────┘
```

- **Frontend**: Next.js with TypeScript, built as a static export (`output: 'export'`), served by FastAPI as static files
- **Backend**: FastAPI (Python), managed as a `uv` project
- **Database**: SQLite, single file at `db/finally.db`, volume-mounted for persistence
- **Real-time data**: Server-Sent Events (SSE) — simpler than WebSockets, one-way server→client push, works everywhere
- **AI integration**: LiteLLM → OpenRouter (Cerebras for fast inference), with structured outputs for trade execution
- **Market data**: Environment-variable driven — simulator by default, real data via Massive API if key provided

### Why These Choices

| Decision                | Rationale                                                                                     |
| ----------------------- | --------------------------------------------------------------------------------------------- |
| SSE over WebSockets     | One-way push is all we need; simpler, no bidirectional complexity, universal browser support  |
| Static Next.js export   | Single origin, no CORS issues, one port, one container, simple deployment                     |
| SQLite over Postgres    | No auth = no multi-user = no need for a database server; self-contained, zero config          |
| Single Docker container | Students run one command; no docker-compose for production, no service orchestration          |
| uv for Python           | Fast, modern Python project management; reproducible lockfile; what students should learn     |
| Market orders only      | Eliminates order book, limit order logic, partial fills — dramatically simpler portfolio math |

### Backend Startup (FastAPI lifespan)

Everything is initialized once at startup, in this order — there is no lazy per-request initialization:

1. Initialize the database (create schema and seed if missing — see §7)
2. Compute the **tracked ticker set** = watchlist tickers ∪ tickers with open positions
3. Create the `PriceCache` and start the market data source with the tracked set
4. Record an initial portfolio snapshot, then start the 30-second snapshot loop
5. Register API routers, then mount the static frontend **last** (so it cannot shadow `/api/*`)

On shutdown, stop the snapshot loop and the market data source.

### Shared Services (one code path each)

Routes and the LLM chat flow both call the same service functions, so validation exists in exactly one place:

- `execute_trade(ticker, side, quantity)` — used by `POST /api/portfolio/trade` and by LLM auto-execution
- `add_to_watchlist(ticker)` / `remove_from_watchlist(ticker)` — used by the watchlist routes and by LLM watchlist changes; these also keep the market data source's tracked set in sync (see §6)

---

## 4. Directory Structure

```
finally/
├── frontend/                 # Next.js TypeScript project (static export)
├── backend/                  # FastAPI uv project (Python)
│   └── app/
│       ├── market/           # Market data subsystem (complete)
│       └── db/               # Schema definitions, seed data, init logic
├── planning/                 # Project-wide documentation for agents
│   ├── PLAN.md               # This document
│   └── ...                   # Additional agent reference docs
├── scripts/
│   ├── start_mac.sh          # Launch Docker container (macOS/Linux)
│   ├── stop_mac.sh           # Stop Docker container (macOS/Linux)
│   ├── start_windows.ps1     # Launch Docker container (Windows PowerShell)
│   └── stop_windows.ps1      # Stop Docker container (Windows PowerShell)
├── test/                     # Playwright E2E tests + docker-compose.test.yml
├── db/                       # Volume mount target (SQLite file lives here at runtime)
│   └── .gitkeep              # Directory exists in repo; finally.db is gitignored
├── Dockerfile                # Multi-stage build (Node → Python)
├── .env                      # Environment variables (gitignored, .env.example committed)
└── .gitignore
```

There is no top-level `docker-compose.yml`: the Dockerfile plus the start/stop scripts are the one supported way to run the app. Compose is used only for E2E tests, in `test/`.

### Key Boundaries

- **`frontend/`** is a self-contained Next.js project. It knows nothing about Python. It talks to the backend via the `/api/*` endpoints and `/api/stream/*` SSE endpoints defined in §6 and §8. Internal structure is up to the Frontend Engineer agent.
- **`backend/`** is a self-contained uv project with its own `pyproject.toml`. It owns all server logic including database initialization, schema, seed data, API routes, SSE streaming, market data, and LLM integration. Internal structure is up to the Backend/Market Data agents.
- **`backend/app/db/`** contains schema SQL definitions and seed logic. It lives inside the `app` package (not at `backend/db/`) so that it does not collide with the `/app/db` volume mount in the container.
- **`db/`** at the top level is the runtime volume mount point. The SQLite file (`db/finally.db`) is created here by the backend and persists across container restarts via Docker volume.
- **`planning/`** contains project-wide documentation, including this plan. All agents reference files here as the shared contract.
- **`test/`** contains Playwright E2E tests and supporting infrastructure (e.g., `docker-compose.test.yml`). Unit tests live within `frontend/` and `backend/` respectively, following each framework's conventions.
- **`scripts/`** contains start/stop scripts that wrap Docker commands.

---

## 5. Environment Variables

```bash
# OpenRouter API key for LLM chat functionality.
# The app starts and streams prices without it; chat replies with a friendly
# "no API key configured" message until it is set (or LLM_MOCK=true).
OPENROUTER_API_KEY=

# Optional: Massive (Polygon.io) API key for real market data
# If not set, the built-in market simulator is used (recommended for most users)
MASSIVE_API_KEY=

# Optional: Massive poll interval in seconds (free tier: 15; paid tiers: 2-15)
MASSIVE_POLL_SECONDS=15

# Optional: Set to "true" for deterministic mock LLM responses (testing)
LLM_MOCK=false
```

### Behavior

- If `MASSIVE_API_KEY` is set and non-empty → backend uses Massive REST API for market data, polling every `MASSIVE_POLL_SECONDS`
- If `MASSIVE_API_KEY` is absent or empty → backend uses the built-in market simulator
- If `LLM_MOCK=true` → backend returns deterministic mock LLM responses (see §9)
- **In Docker**, variables come from `docker run --env-file .env`; no `.env` file exists inside the container.
- **In local development**, the backend calls `python-dotenv`'s `load_dotenv(find_dotenv())` at startup, which finds the project-root `.env` by searching upward. In the container this is a harmless no-op.
- `DB_PATH` (optional) overrides the SQLite location. The Dockerfile sets `DB_PATH=/app/db/finally.db`; when unset (local dev), the default is `<project root>/db/finally.db`.

---

## 6. Market Data

The market data subsystem is complete (`backend/app/market/`; see `planning/MARKET_INTERFACE.md`, `planning/MARKET_SIMULATOR.md` and `planning/MASSIVE_API.md`). This section is the contract; the small follow-up changes it requires are listed at the end.

### Two Implementations, One Interface

Both the simulator and the Massive client implement the same abstract interface. The backend selects which to use based on the environment variable. All downstream code (SSE streaming, price cache, frontend) is agnostic to the source.

### Simulator (Default)

- Generates prices using geometric Brownian motion (GBM) with configurable drift and volatility per ticker
- Updates at ~500ms intervals
- Correlated moves across tickers (e.g., tech stocks move together)
- Occasional random "events" — sudden 2-5% moves on a ticker for drama
- Starts from realistic seed prices (e.g., AAPL ~$190, GOOGL ~$175, etc.); unknown tickers get a random seed between $50 and $300
- A newly added ticker has a price immediately
- Runs as an in-process background task — no external dependencies

### Massive API (Optional)

- REST API polling (not WebSocket) — simpler, works on all tiers
- One snapshot call per poll covers all tracked tickers, every `MASSIVE_POLL_SECONDS` (default 15)
- Parses REST response into the same format as the simulator
- A newly added ticker has **no price until the next poll** (up to one interval). Tickers that Massive doesn't recognize simply never receive a price; the UI shows `—` for them. No extra API call is made to validate tickers.

### Tracked Tickers

The market data source tracks **watchlist ∪ open positions**, not just the watchlist, so that every held position can always be valued:

- Adding a ticker to the watchlist → `source.add_ticker()` (no-op if already tracked)
- Removing a ticker from the watchlist → `source.remove_ticker()` **only if no position is held**; otherwise it disappears from the watchlist UI but keeps streaming
- Buying a ticker not on the watchlist → it is auto-added to the watchlist first (see §8, trades)
- Selling a position to zero for a ticker not on the watchlist → `source.remove_ticker()`

### Shared Price Cache

- A single background task (simulator or Massive poller) writes to an in-memory price cache
- The cache holds the latest price, previous price, **reference price**, and timestamp for each ticker
- The **reference price** is the baseline for the watchlist's "change %" column:
  - **Massive mode**: the previous trading day's close from the snapshot (`snap.prev_day.close` in the `massive` client — confirm the attribute name against the package), passed to the cache on every poll
  - **Simulator mode** (no concept of a trading day): the first price the cache sees for the ticker since the backend started or the ticker was re-added
  - If Massive's snapshot has no previous close (e.g. a newly listed ticker), fall back to the simulator rule
- SSE streams read from this cache and push updates to connected clients
- This architecture supports future multi-user scenarios without changes to the data layer

### SSE Streaming

- Endpoint: `GET /api/stream/prices`
- Long-lived SSE connection; client uses native `EventSource` API
- The first message is `retry: 1000` (browser reconnects after 1s on disconnect)
- Every ~500ms, if any price changed (cache version bumped), the server sends **one `data:` event containing a map of every tracked ticker**. The first data event is sent immediately on connect, so the client has all prices at once.
- Event payload:

```json
{
  "AAPL": {
    "ticker": "AAPL",
    "price": 190.52,
    "previous_price": 190.41,
    "reference_price": 189.97,
    "timestamp": 1764950400.123,
    "change": 0.11,
    "change_percent": 0.0578,
    "day_change_percent": 0.2895,
    "direction": "up"
  },
  "GOOGL": { "...": "..." }
}
```

- `change`/`change_percent`/`direction` are tick-to-tick (drive the flash animation). `day_change_percent` is measured from `reference_price` (drives the watchlist "change %" column). `timestamp` is Unix seconds.
- A ticker missing from the map has no price yet.
- Client handles reconnection automatically (EventSource has built-in retry)

### Follow-up Changes to the Market Data Module

1. `PriceCache.update()` accepts an optional `reference_price`; when omitted, the cache keeps the stored value, or records the first price seen. `PriceUpdate` gains `reference_price` and a `day_change_percent` property, both included in `to_dict()`. `MassiveDataSource` passes the snapshot's previous close.
2. `create_market_data_source()` reads `MASSIVE_POLL_SECONDS` (default 15)
3. Move `rich` from core dependencies to the `dev` extra (only `market_data_demo.py` uses it)

---

## 7. Database

### SQLite, Initialized at Startup

During the FastAPI lifespan startup (§3), the backend opens the SQLite file at `DB_PATH`. If the file doesn't exist or tables are missing, it creates the schema (`CREATE TABLE IF NOT EXISTS`) and seeds default data. This means:

- No separate migration step
- No manual database setup
- Fresh Docker volumes start with a clean, seeded database automatically

### Schema

Every table except `users_profile` includes a `user_id` column defaulting to `"default"`; `users_profile` is keyed by its own `id`, which plays the same role. This is hardcoded for now (single-user) but enables future multi-user support without schema migration.

**users_profile** — User state (cash balance)

- `id` TEXT PRIMARY KEY (default: `"default"`)
- `cash_balance` REAL (default: `10000.0`)
- `created_at` TEXT (ISO timestamp)

**watchlist** — Tickers the user is watching

- `user_id` TEXT (default: `"default"`)
- `ticker` TEXT
- `added_at` TEXT (ISO timestamp)
- PRIMARY KEY `(user_id, ticker)`

**positions** — Current holdings (one row per ticker per user)

- `user_id` TEXT (default: `"default"`)
- `ticker` TEXT
- `quantity` REAL (fractional shares supported)
- `avg_cost` REAL
- `updated_at` TEXT (ISO timestamp)
- PRIMARY KEY `(user_id, ticker)`

The composite primary keys make upserts a single `INSERT ... ON CONFLICT(user_id, ticker) DO UPDATE`.

**trades** — Trade history (append-only audit log; not exposed via the API)

- `id` TEXT PRIMARY KEY (UUID)
- `user_id` TEXT (default: `"default"`)
- `ticker` TEXT
- `side` TEXT (`"buy"` or `"sell"`)
- `quantity` REAL (fractional shares supported)
- `price` REAL
- `executed_at` TEXT (ISO timestamp)

**portfolio_snapshots** — Portfolio value over time (for P&L chart). Recorded once at startup, every 30 seconds by a background task, and immediately after each trade execution.

- `id` TEXT PRIMARY KEY (UUID)
- `user_id` TEXT (default: `"default"`)
- `total_value` REAL
- `recorded_at` TEXT (ISO timestamp)

**chat_messages** — Conversation history with LLM

- `id` TEXT PRIMARY KEY (UUID)
- `user_id` TEXT (default: `"default"`)
- `role` TEXT (`"user"` or `"assistant"`)
- `content` TEXT
- `actions` TEXT (JSON — executed trade and watchlist results, in the `actions` shape from §8; null for user messages)
- `created_at` TEXT (ISO timestamp)

### Default Seed Data

- One user profile: `id="default"`, `cash_balance=10000.0`
- Twelve watchlist entries: AAPL, GOOGL, MSFT, AMZN, TSLA, NVDA, META, JPM, V, NFLX, ANT, COHU

---

## 8. API Endpoints

This section is the frontend/backend contract. All timestamps are ISO 8601 strings except in the SSE stream (Unix seconds). All money values are rounded to 2 decimals.

### Conventions

- **Errors** use FastAPI's default shape: `{"detail": "Human-readable message"}`
  - `400` — invalid input or failed validation (bad ticker format, quantity ≤ 0, insufficient cash/shares)
  - `404` — resource not found (e.g., removing a ticker that isn't on the watchlist)
  - `409` — no price available yet for the ticker (Massive mode, just added)
- **Ticker normalization**: every ticker input is trimmed and uppercased, then must match `^[A-Z][A-Z.]{0,5}$` (e.g. `AAPL`, `BRK.B`). Anything else → 400.

### Market Data

| Method | Path                 | Description                                         |
| ------ | -------------------- | --------------------------------------------------- |
| GET    | `/api/stream/prices` | SSE stream of live price updates (format in §6)     |

### Portfolio

| Method | Path                     | Description                                                  |
| ------ | ------------------------ | ------------------------------------------------------------ |
| GET    | `/api/portfolio`         | Current positions, cash balance, total value, unrealized P&L |
| POST   | `/api/portfolio/trade`   | Execute a market order                                       |
| GET    | `/api/portfolio/history` | Portfolio value snapshots over time (for P&L chart)          |

**`GET /api/portfolio`** → `200`

```json
{
  "cash_balance": 8095.0,
  "positions_value": 1912.4,
  "total_value": 10007.4,
  "unrealized_pnl": 7.4,
  "positions": [
    {
      "ticker": "AAPL",
      "quantity": 10,
      "avg_cost": 190.5,
      "current_price": 191.24,
      "market_value": 1912.4,
      "unrealized_pnl": 7.4,
      "unrealized_pnl_percent": 0.39
    }
  ]
}
```

If a position has no live price yet, `current_price` is `null` and the position is valued at `avg_cost`.

**`POST /api/portfolio/trade`** — body `{"ticker": "AAPL", "side": "buy", "quantity": 10}` → `200`

```json
{
  "trade": { "id": "uuid", "ticker": "AAPL", "side": "buy", "quantity": 10, "price": 190.5, "executed_at": "2026-12-05T14:30:00Z" },
  "portfolio": { "...": "same shape as GET /api/portfolio" }
}
```

Trade rules (implemented once in `execute_trade()`, shared with the LLM):

- `side` is `"buy"` or `"sell"`; `quantity` must be > 0 and is rounded to 4 decimal places
- Fill price = current cache price. If the cache has no price for the ticker → 409 `"Price not yet available for XYZ"`
- Buying a ticker that isn't on the watchlist auto-adds it to the watchlist first. In simulator mode it then has a price immediately; in Massive mode the trade returns 409 until the next poll.
- **Buy**: requires `quantity × price ≤ cash`. New `avg_cost` = weighted average of the old and new lots.
- **Sell**: requires `quantity ≤ held quantity` (with a 1e-6 tolerance). `avg_cost` is unchanged. If the remaining quantity is below 1e-6, the position row is deleted.
- Cash is rounded to cents after each trade
- Updating cash, upserting the position, appending to `trades`, and recording a portfolio snapshot all happen in **one SQLite transaction**

**`GET /api/portfolio/history?limit=500`** → `200`

```json
{ "snapshots": [{ "total_value": 10000.0, "recorded_at": "2026-12-05T14:30:00Z" }] }
```

Returns the most recent `limit` snapshots (default 500), in ascending time order.

### Watchlist

| Method | Path                      | Description                     |
| ------ | ------------------------- | ------------------------------- |
| GET    | `/api/watchlist`          | Current watchlist tickers       |
| POST   | `/api/watchlist`          | Add a ticker: `{ticker}`        |
| DELETE | `/api/watchlist/{ticker}` | Remove a ticker                 |

- **`GET /api/watchlist`** → `200` `{"tickers": [{"ticker": "AAPL", "added_at": "..."}]}` in the order they were added. Prices are not included; they come from the SSE stream, which sends every price on connect.
- **`POST /api/watchlist`** → `200` `{"ticker": "PYPL", "added_at": "..."}`. Idempotent: adding a ticker that is already present returns the existing entry.
- **`DELETE /api/watchlist/{ticker}`** → `204`; `404` if the ticker is not on the watchlist. Stops price tracking only if no position is held (§6).

### Chat

| Method | Path                | Description                                                     |
| ------ | ------------------- | --------------------------------------------------------------- |
| POST   | `/api/chat`         | Send a message, receive the assistant reply + executed actions |
| GET    | `/api/chat/history` | Stored conversation, for restoring the chat panel on page load  |

**`POST /api/chat`** — body `{"message": "Buy 5 NVDA"}` → `200`

```json
{
  "id": "uuid",
  "role": "assistant",
  "content": "Bought 5 NVDA at $875.20. NVDA is now 12% of your portfolio.",
  "actions": {
    "trades": [
      { "ticker": "NVDA", "side": "buy", "quantity": 5, "status": "executed", "price": 875.2, "error": null }
    ],
    "watchlist_changes": [
      { "ticker": "PYPL", "action": "add", "status": "failed", "error": "Invalid ticker format" }
    ]
  },
  "created_at": "2026-12-05T14:30:00Z"
}
```

`status` is `"executed"` or `"failed"`; `price` is set only when executed, and `error` only when failed. `actions` is `null` if the LLM requested no actions. LLM failures still return `200` with an explanatory `content` and `actions: null` (see §9).

**`GET /api/chat/history?limit=50`** → `200` `{"messages": [{"id", "role", "content", "actions", "created_at"}]}` — the most recent `limit` messages (default 50), in ascending time order.

### System

| Method | Path          | Description                                                   |
| ------ | ------------- | ------------------------------------------------------------- |
| GET    | `/api/health` | Health check (for Docker/deployment): `200` `{"status": "ok"}` |

---

## 9. LLM Integration

When writing code to make calls to LLMs, use the `cerebras` skill to use LiteLLM via OpenRouter to the `openrouter/anthropic/claude-haiku-5.5` model with Cerebras as the inference provider (this pairing has been used successfully in a previous project). Structured Outputs should be used to interpret the results.

Use the async `litellm.acompletion()` rather than the skill snippet's synchronous `completion()`: a blocking call inside FastAPI would freeze the event loop, stalling SSE price streaming for every client while the LLM responds. Set a 30-second timeout.

There is an OPENROUTER_API_KEY in the .env file in the project root.

### How It Works

When the user sends a chat message, the backend:

1. Loads the user's current portfolio context (cash, positions with P&L, watchlist with live prices, total portfolio value)
2. Loads the **20 most recent** messages from the `chat_messages` table
3. Constructs a prompt with a system message, portfolio context, conversation history, and the user's new message
4. Calls the LLM via LiteLLM → OpenRouter, requesting structured output (Pydantic model of the schema below)
5. Parses the complete structured JSON response
6. Auto-executes trades and then watchlist changes, sequentially, through the shared `execute_trade()` / watchlist service functions (§3). Each trade is its own transaction; one failure doesn't roll back the others.
7. If any action failed, the backend **appends a deterministic note to the message**, one line per failure (e.g. `Note: could not buy 50 TSLA: insufficient cash ($1,234.56 available).`). There is no second LLM call.
8. Stores the user message and the assistant message (with the action results in `actions`) in `chat_messages`
9. Returns the response shape from §8 (no token-by-token streaming — Cerebras inference is fast enough that a loading indicator is sufficient)

### Structured Output Schema

The LLM is instructed to respond with JSON matching this schema:

```json
{
  "message": "Your conversational response to the user",
  "trades": [{ "ticker": "AAPL", "side": "buy", "quantity": 10 }],
  "watchlist_changes": [{ "ticker": "PYPL", "action": "add" }]
}
```

- `message` (required): The conversational text shown to the user
- `trades` (optional, default empty): Array of trades to auto-execute, validated exactly like manual trades
- `watchlist_changes` (optional, default empty): Array of `add`/`remove` watchlist modifications

### Auto-Execution

Trades specified by the LLM execute automatically — no confirmation dialog. This is a deliberate design choice:

- It's a simulated environment with fake money, so the stakes are zero
- It creates an impressive, fluid demo experience
- It demonstrates agentic AI capabilities — the core theme of the course

The LLM writes its message before knowing whether its trades will succeed, so the system prompt tells it to phrase trade intentions neutrally ("Placing an order for 10 AAPL…"). The backend's appended failure note (step 7) tells the user about anything that failed.

### Failure Handling

If the LLM call fails (timeout, network/HTTP error, response that doesn't match the schema) or `OPENROUTER_API_KEY` is missing while `LLM_MOCK` is not `true`:

- Return `200` with a friendly assistant `content` (e.g. "I couldn't reach the AI service just now — please try again.") and `actions: null`
- Execute nothing, and store nothing from the failed exchange
- Log the underlying error server-side

### System Prompt Guidance

The LLM should be prompted as "FinAlly, an AI trading assistant" with instructions to:

- Analyze portfolio composition, risk concentration, and P&L
- Suggest trades with reasoning
- Execute trades when the user asks or agrees
- Manage the watchlist proactively
- Be concise and data-driven in responses
- Always respond with valid structured JSON

### LLM Mock Mode

When `LLM_MOCK=true`, the backend skips OpenRouter and builds the structured response deterministically from the user's message (case-insensitive regexes, first match wins):

| User message contains          | Mock response                                                         |
| ------------------------------ | --------------------------------------------------------------------- |
| `buy <qty> <TICKER>`           | trade `{ticker, side: "buy", quantity}`; message `Mock: buying <qty> <TICKER>.`   |
| `sell <qty> <TICKER>`          | trade `{ticker, side: "sell", quantity}`; message `Mock: selling <qty> <TICKER>.` |
| `add <TICKER>` / `watch <TICKER>` | watchlist change `add`; message `Mock: adding <TICKER> to your watchlist.`     |
| `remove <TICKER>`              | watchlist change `remove`; message `Mock: removing <TICKER> from your watchlist.` |
| anything else                  | no actions; message `Mock: this is FinAlly in mock mode.`             |

Mock responses then go through the normal execution, failure-note, and storage path (steps 6–9). This enables:

- Fast, free, reproducible E2E tests
- Development without an API key
- CI/CD pipelines

---

## 10. Frontend Design

### Layout

The frontend is a single-page application with a dense, terminal-inspired layout. The specific component architecture and layout system is up to the Frontend Engineer, but the UI should include these elements:

- **Watchlist panel** — grid/table of watched tickers with: ticker symbol, current price (flashing green/red on change), day change % (`day_change_percent` from SSE — versus previous close with Massive, versus first price seen with the simulator), and a sparkline mini-chart (accumulated from SSE since page load). Tickers with no price yet show `—`.
- **Main chart area** — larger chart for the currently selected ticker, with at minimum price over time, accumulated from SSE since page load. Clicking a ticker in the watchlist selects it here.
- **Portfolio heatmap** — treemap visualization where each rectangle is a position, sized by market value, colored by `unrealized_pnl_percent` (green = profit, red = loss, intensity scaled and clamped at ±10%)
- **P&L chart** — line chart showing total portfolio value over time, from `GET /api/portfolio/history`
- **Positions table** — tabular view of all positions: ticker, quantity, avg cost, current price, unrealized P&L, % change (`unrealized_pnl_percent`, versus avg cost)
- **Trade bar** — simple input area: ticker field, quantity field, buy button, sell button. Market orders, instant fill. API errors (`detail`) shown inline.
- **AI chat panel** — docked/collapsible sidebar. Loads `GET /api/chat/history` on page load. Message input, scrolling conversation history, loading indicator while waiting for LLM response. Each entry in `actions` is shown inline as a confirmation (executed) or error (failed).
- **Header** — portfolio total value (updating live), connection status indicator, cash balance

### Data Flow

- On load: fetch `/api/portfolio`, `/api/portfolio/history`, `/api/watchlist`, `/api/chat/history`, and open the SSE stream
- Live values are **computed on the client**: market value, P&L, the heatmap, and the header total are `cash + Σ(quantity × latest SSE price)`, recomputed on each SSE event (no polling)
- Re-fetch `/api/portfolio` and `/api/portfolio/history` after every trade, and after any chat response whose `actions` is non-null. Re-fetch `/api/watchlist` after watchlist changes (manual or via chat).
- Connection status comes from `EventSource` events: `open` → green; `error` with `readyState === CONNECTING` → yellow; `readyState === CLOSED` → red

### Technical Notes

- Use `EventSource` for SSE connection to `/api/stream/prices`
- Charting: **Lightweight Charts** (canvas) for the main chart and the P&L chart. Sparklines are a plain inline SVG `<polyline>` — no library. The heatmap is a small hand-written treemap (slice-and-dice or squarified) rendered as absolutely positioned `<div>`s — no extra charting dependency for one treemap.
- Cap per-ticker accumulated price history in memory (e.g. last 1,000 points) to bound memory on long sessions
- Price flash effect: on receiving a new price, briefly apply a CSS class with background color transition, then remove it
- All API calls go to the same origin (`/api/*`) — no CORS configuration needed
- Tailwind CSS for styling with a custom dark theme

---

## 11. Docker & Deployment

### Multi-Stage Dockerfile

```
Stage 1: Node 20 slim
  - Copy frontend/
  - npm ci && npm run build (produces static export in out/)

Stage 2: Python 3.12 slim
  - Install uv
  - WORKDIR /app; copy backend/ into /app
  - uv sync --frozen --no-dev (production dependencies only, from lockfile)
  - Copy frontend out/ into /app/static
  - ENV DB_PATH=/app/db/finally.db
  - Expose port 8000
  - CMD: uvicorn app.main:app --host 0.0.0.0 --port 8000
```

FastAPI registers all API routers first, then mounts `StaticFiles(directory="static", html=True)` at `/`, so `/api/*` is never shadowed and `/` serves `index.html`.

### Docker Volume

The SQLite database persists via a named Docker volume:

```bash
docker run -v finally-data:/app/db -p 8000:8000 --env-file .env finally
```

The volume is mounted at `/app/db`, which holds only the database file (schema code lives in `/app/app/db/`, so the two don't collide). The backend writes `finally.db` to this path.

### Start/Stop Scripts

**`scripts/start_mac.sh`** (macOS/Linux):

- If `.env` is missing, copies `.env.example` to `.env` and prints a warning that chat needs `OPENROUTER_API_KEY`
- Builds the Docker image if not already built (or if `--build` flag passed)
- Removes any existing `finally` container, then runs a new one with the volume mount, port mapping, and `--env-file .env`
- Prints the URL to access the app
- Optionally opens the browser

**`scripts/stop_mac.sh`** (macOS/Linux):

- Stops and removes the running container (no error if it isn't running)
- Does NOT remove the volume (data persists)

**`scripts/start_windows.ps1`** / **`scripts/stop_windows.ps1`**: PowerShell equivalents for Windows.

All scripts should be idempotent — safe to run multiple times.

### Optional Cloud Deployment

The container is designed to deploy to AWS App Runner, Render, or any container platform. A Terraform configuration for App Runner may be provided in a `deploy/` directory as a stretch goal, but is not part of the core build.

---

## 12. Testing Strategy

### Unit Tests (within `frontend/` and `backend/`)

**Backend (pytest)**:

- Market data: simulator generates valid prices, GBM math is correct, Massive API response parsing works, both implementations conform to the abstract interface, `reference_price` is set from Massive's previous close or else from the first update (existing 73 tests plus the §6 follow-ups)
- Portfolio: trade execution logic, weighted avg cost, P&L calculations, edge cases (selling more than owned, buying with insufficient cash, selling at a loss, selling the full position deletes the row, no price → 409, buying an unwatched ticker auto-adds it)
- Tracked tickers: removing a held ticker from the watchlist keeps it streaming; selling an unwatched position to zero stops tracking it
- LLM: structured output parsing handles all valid schemas, graceful handling of malformed responses and timeouts, failure notes appended for failed actions, every mock-mode rule
- API routes: correct status codes, response shapes (as in §8), error handling

**Frontend (React Testing Library or similar)** — limited to pure logic plus a smoke render; component flows are covered by E2E:

- Portfolio calculations (market value, P&L, total value from live prices)
- Treemap layout function
- Price flash direction / class toggling
- Connection status mapping (`EventSource` `readyState` → green/yellow/red)
- One smoke render of the full page with mock data

### E2E Tests (in `test/`)

**Infrastructure**: A separate `docker-compose.test.yml` in `test/` that spins up the app container plus a Playwright container. This keeps browser dependencies out of the production image.

**Environment**: Tests run with `LLM_MOCK=true` and the simulator (no `MASSIVE_API_KEY`) for speed and determinism.

**Key Scenarios**:

- Fresh start: default watchlist appears, $10k balance shown, prices are streaming, P&L chart has at least the startup snapshot
- Add and remove a ticker from the watchlist
- Buy shares: cash decreases, position appears, portfolio updates
- Sell shares: cash increases, position updates or disappears
- Portfolio visualization: heatmap renders with correct colors, P&L chart has data points
- AI chat (mocked): send `buy 1 AAPL`, receive a response, the executed trade appears inline and in the positions table; reload the page and the conversation is still there
- SSE resilience: `context.setOffline(true)` → status dot leaves green within 5s; `context.setOffline(false)` → back to green within 10s. **If this proves flaky (Chromium may not drop an open EventSource when going offline), drop the test** rather than adding heavier infrastructure; the connection-status logic is still covered by frontend unit tests.
