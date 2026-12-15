import { describe, expect, it, vi } from "vitest";
import { ApiError, createApiClient, extractErrorDetail } from "./api";

function jsonResponse(body: unknown, status = 200, statusText = "OK"): Response {
  return new Response(JSON.stringify(body), {
    status,
    statusText,
    headers: { "Content-Type": "application/json" },
  });
}

function clientWith(response: Response | Error) {
  const fetchMock = vi.fn<typeof fetch>(async () => {
    if (response instanceof Error) throw response;
    return response;
  });
  return { client: createApiClient({ fetch: fetchMock }), fetchMock };
}

describe("extractErrorDetail", () => {
  it("returns a string detail", () => {
    expect(extractErrorDetail({ detail: "Insufficient cash" }, "x")).toBe("Insufficient cash");
  });

  it("joins FastAPI validation error messages", () => {
    const body = {
      detail: [
        { loc: ["body", "quantity"], msg: "Input should be greater than 0", type: "x" },
        { loc: ["body", "side"], msg: "Input should be 'buy' or 'sell'", type: "y" },
      ],
    };
    expect(extractErrorDetail(body, "x")).toBe(
      "Input should be greater than 0; Input should be 'buy' or 'sell'",
    );
  });

  it("falls back when there is no usable detail", () => {
    expect(extractErrorDetail(null, "fallback")).toBe("fallback");
    expect(extractErrorDetail({ error: "nope" }, "fallback")).toBe("fallback");
    expect(extractErrorDetail({ detail: "" }, "fallback")).toBe("fallback");
    expect(extractErrorDetail({ detail: [] }, "fallback")).toBe("fallback");
  });
});

describe("createApiClient", () => {
  it("GETs the portfolio from the same origin", async () => {
    const portfolio = {
      cash_balance: 10000,
      positions_value: 0,
      total_value: 10000,
      unrealized_pnl: 0,
      positions: [],
    };
    const { client, fetchMock } = clientWith(jsonResponse(portfolio));
    await expect(client.getPortfolio()).resolves.toEqual(portfolio);
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("/api/portfolio");
    expect(init?.method).toBe("GET");
    expect(init?.body).toBeUndefined();
  });

  it("POSTs a trade as JSON", async () => {
    const { client, fetchMock } = clientWith(jsonResponse({ trade: {}, portfolio: {} }));
    await client.executeTrade({ ticker: "AAPL", side: "buy", quantity: 10 });
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("/api/portfolio/trade");
    expect(init?.method).toBe("POST");
    expect(JSON.parse(init?.body as string)).toEqual({ ticker: "AAPL", side: "buy", quantity: 10 });
    expect((init?.headers as Record<string, string>)["Content-Type"]).toBe("application/json");
  });

  it("passes limit as a query parameter only when given", async () => {
    const { client, fetchMock } = clientWith(jsonResponse({ snapshots: [] }));
    await client.getPortfolioHistory();
    expect(fetchMock.mock.calls[0][0]).toBe("/api/portfolio/history");

    const second = clientWith(jsonResponse({ messages: [] }));
    await second.client.getChatHistory(20);
    expect(second.fetchMock.mock.calls[0][0]).toBe("/api/chat/history?limit=20");
  });

  it("hits every watchlist and chat endpoint with the right method", async () => {
    const calls: [string, string | undefined, string | undefined][] = [];
    const fetchMock = vi.fn<typeof fetch>(async (url, init) => {
      calls.push([String(url), init?.method, init?.body as string | undefined]);
      return init?.method === "DELETE" ? new Response(null, { status: 204 }) : jsonResponse({});
    });
    const client = createApiClient({ fetch: fetchMock, baseUrl: "http://x" });

    await client.getWatchlist();
    await client.addToWatchlist("PYPL");
    await expect(client.removeFromWatchlist("BRK.B")).resolves.toBeUndefined();
    await client.sendChatMessage("Buy 5 NVDA");
    await client.getHealth();

    expect(calls).toEqual([
      ["http://x/api/watchlist", "GET", undefined],
      ["http://x/api/watchlist", "POST", JSON.stringify({ ticker: "PYPL" })],
      ["http://x/api/watchlist/BRK.B", "DELETE", undefined],
      ["http://x/api/chat", "POST", JSON.stringify({ message: "Buy 5 NVDA" })],
      ["http://x/api/health", "GET", undefined],
    ]);
  });

  it("URL-encodes the ticker on delete", async () => {
    const { client, fetchMock } = clientWith(new Response(null, { status: 204 }));
    await client.removeFromWatchlist("A/B");
    expect(fetchMock.mock.calls[0][0]).toBe("/api/watchlist/A%2FB");
  });

  it("surfaces the backend detail as an ApiError", async () => {
    const { client } = clientWith(
      jsonResponse({ detail: "Price not yet available for XYZ" }, 409, "Conflict"),
    );
    const error = await client
      .executeTrade({ ticker: "XYZ", side: "buy", quantity: 1 })
      .catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({
      status: 409,
      detail: "Price not yet available for XYZ",
      message: "Price not yet available for XYZ",
    });
  });

  it("falls back to the status line for non-JSON error bodies", async () => {
    const { client } = clientWith(
      new Response("<html>Bad Gateway</html>", { status: 502, statusText: "Bad Gateway" }),
    );
    await expect(client.getWatchlist()).rejects.toMatchObject({
      status: 502,
      detail: "502 Bad Gateway",
    });
  });

  it("wraps network failures as status 0", async () => {
    const { client } = clientWith(new TypeError("Failed to fetch"));
    await expect(client.getHealth()).rejects.toMatchObject({
      name: "ApiError",
      status: 0,
      detail: "Network error: Failed to fetch",
    });
  });

  it("uses the global fetch at call time by default", async () => {
    const fetchMock = vi.fn<typeof fetch>(async () => jsonResponse({ status: "ok" }));
    vi.stubGlobal("fetch", fetchMock);
    try {
      await expect(createApiClient().getHealth()).resolves.toEqual({ status: "ok" });
      expect(fetchMock).toHaveBeenCalledOnce();
    } finally {
      vi.unstubAllGlobals();
    }
  });
});
