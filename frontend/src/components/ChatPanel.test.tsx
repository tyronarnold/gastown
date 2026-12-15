import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { type ApiClient, ApiError } from "@/lib/api";
import type { ChatActions, ChatMessage } from "@/lib/types";
import { ChatPanel } from "./ChatPanel";
import { WorkstationContext, type WorkstationContextValue } from "./WorkstationContext";

const ACTIONS: ChatActions = {
  trades: [{ ticker: "AAPL", side: "buy", quantity: 1, status: "executed", price: 190.5, error: null }],
  watchlist_changes: [
    { ticker: "PYPL", action: "add", status: "failed", error: "Invalid ticker format" },
  ],
};

function msg(id: string, role: ChatMessage["role"], content: string, actions: ChatActions | null = null): ChatMessage {
  return { id, role, content, actions, created_at: "2026-12-05T14:30:00Z" };
}

function setup(api: Partial<ApiClient>) {
  const handleChatActions = vi.fn(async () => {});
  const value: WorkstationContextValue = {
    api: { getChatHistory: vi.fn(async () => ({ messages: [] })), ...api } as ApiClient,
    refreshPortfolio: vi.fn(async () => {}),
    refreshWatchlist: vi.fn(async () => {}),
    handleChatActions,
  };
  render(
    <WorkstationContext.Provider value={value}>
      <ChatPanel />
    </WorkstationContext.Provider>,
  );
  return { api: value.api, handleChatActions };
}

describe("ChatPanel", () => {
  it("restores the stored conversation, with actions inline", async () => {
    setup({
      getChatHistory: vi.fn(async () => ({
        messages: [msg("1", "user", "buy 1 AAPL"), msg("2", "assistant", "Mock: buying 1 AAPL.", ACTIONS)],
      })),
    });

    const messages = await screen.findAllByTestId("chat-message");
    expect(messages.map((m) => m.dataset.role)).toEqual(["user", "assistant"]);
    expect(messages[1]).toHaveTextContent("Mock: buying 1 AAPL.");

    const actions = within(messages[1]).getAllByTestId("chat-action");
    expect(actions[0]).toHaveAttribute("data-status", "executed");
    expect(actions[0]).toHaveTextContent("Bought 1 AAPL @ 190.50");
    expect(actions[1]).toHaveAttribute("data-status", "failed");
    expect(actions[1]).toHaveTextContent("Add PYPL to watchlist failed: Invalid ticker format");
  });

  it("sends a message, shows the loading indicator, then the reply, and re-fetches", async () => {
    let resolve!: (reply: ChatMessage) => void;
    const sendChatMessage = vi.fn(() => new Promise<ChatMessage>((r) => (resolve = r)));
    const { handleChatActions } = setup({ sendChatMessage });
    expect(await screen.findByTestId("chat-empty")).toBeInTheDocument();

    const input = screen.getByTestId("chat-input");
    expect(screen.getByTestId("chat-send")).toBeDisabled();
    fireEvent.change(input, { target: { value: "  buy 1 AAPL " } });
    fireEvent.keyDown(input, { key: "Enter" });

    expect(sendChatMessage).toHaveBeenCalledWith("buy 1 AAPL");
    expect(input).toHaveValue("");
    expect(screen.getByTestId("chat-loading")).toBeInTheDocument();
    expect(screen.getByTestId("chat-message")).toHaveTextContent("buy 1 AAPL");

    resolve(msg("r1", "assistant", "Mock: buying 1 AAPL.", ACTIONS));
    await waitFor(() => expect(screen.queryByTestId("chat-loading")).not.toBeInTheDocument());
    expect(screen.getAllByTestId("chat-message")).toHaveLength(2);
    expect(screen.getAllByTestId("chat-action")).toHaveLength(2);
    expect(handleChatActions).toHaveBeenCalledWith(ACTIONS);
  });

  it("Shift+Enter does not send", async () => {
    const sendChatMessage = vi.fn();
    setup({ sendChatMessage });
    const input = await screen.findByTestId("chat-input");
    fireEvent.change(input, { target: { value: "hello" } });
    fireEvent.keyDown(input, { key: "Enter", shiftKey: true });
    expect(sendChatMessage).not.toHaveBeenCalled();
  });

  it("marks a message that failed to send and gives the text back", async () => {
    const sendChatMessage = vi.fn(async () => {
      throw new ApiError(0, "Network error: offline");
    });
    const { handleChatActions } = setup({ sendChatMessage });
    const input = await screen.findByTestId("chat-input");
    fireEvent.change(input, { target: { value: "hello" } });
    fireEvent.click(screen.getByTestId("chat-send"));

    expect(await screen.findByTestId("chat-send-error")).toHaveTextContent("Not sent: Network error: offline");
    expect(input).toHaveValue("hello");
    expect(handleChatActions).not.toHaveBeenCalled();
  });

  it("shows a history load error", async () => {
    setup({
      getChatHistory: vi.fn(async () => {
        throw new ApiError(500, "boom");
      }),
    });
    expect(await screen.findByTestId("chat-history-error")).toHaveTextContent("boom");
  });

  it("collapses and expands", async () => {
    setup({});
    await screen.findByTestId("chat-empty");
    const panel = screen.getByTestId("chat-panel");
    expect(panel).toHaveAttribute("data-collapsed", "false");

    fireEvent.click(screen.getByTestId("chat-toggle"));
    expect(screen.getByTestId("chat-panel")).toHaveAttribute("data-collapsed", "true");
    expect(screen.queryByTestId("chat-input")).not.toBeInTheDocument();

    fireEvent.click(screen.getByTestId("chat-toggle"));
    expect(screen.getByTestId("chat-panel")).toHaveAttribute("data-collapsed", "false");
    expect(screen.getByTestId("chat-empty")).toBeInTheDocument();
  });
});
