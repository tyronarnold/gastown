"use client";

import { type FormEvent, type KeyboardEvent, useEffect, useId, useRef, useState } from "react";
import { ApiError } from "@/lib/api";
import { type ChatEntry, actionLines, formatChatTime, mergeHistory, normalizeMessage } from "@/lib/chat";
import { Panel } from "./Panel";
import { useWorkstation } from "./WorkstationContext";

function errorText(err: unknown): string {
  if (err instanceof ApiError) return err.detail;
  return err instanceof Error ? err.message : String(err);
}

interface ChatPanelProps {
  /** Start collapsed. Default: expanded. */
  defaultCollapsed?: boolean;
}

/**
 * The AI chat sidebar (planning/PLAN.md §10): restores the stored
 * conversation on load, sends messages to `POST /api/chat`, shows each
 * reply's actions inline (executed → confirmation, failed → error), and
 * re-fetches portfolio / watchlist after any reply with actions.
 *
 * E2E hooks: `chat-panel` (`data-collapsed`), `chat-toggle`, `chat-messages`,
 * `chat-message` (`data-role`), `chat-action` (`data-kind`, `data-status`,
 * `data-ticker`), `chat-loading`, `chat-input`, `chat-send`,
 * `chat-send-error`, `chat-history-error`, `chat-empty`.
 */
export function ChatPanel({ defaultCollapsed = false }: ChatPanelProps) {
  const { api, handleChatActions } = useWorkstation();
  const [collapsed, setCollapsed] = useState(defaultCollapsed);
  const [entries, setEntries] = useState<ChatEntry[]>([]);
  const [historyLoaded, setHistoryLoaded] = useState(false);
  const [historyError, setHistoryError] = useState<string | null>(null);
  const [draft, setDraft] = useState("");
  const [pending, setPending] = useState(false);

  const bodyId = useId();
  const localSeq = useRef(0);
  const mounted = useRef(true);
  const scroller = useRef<HTMLDivElement>(null);

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);

  // §10: restore the conversation on page load. State is only set in the
  // promise callbacks, never synchronously in the effect.
  useEffect(() => {
    let cancelled = false;
    api.getChatHistory().then(
      (history) => {
        if (cancelled) return;
        setEntries((local) => mergeHistory(history.messages, local));
        setHistoryError(null);
        setHistoryLoaded(true);
      },
      (err: unknown) => {
        if (cancelled) return;
        setHistoryError(`Could not load chat history: ${errorText(err)}`);
        setHistoryLoaded(true);
      },
    );
    return () => {
      cancelled = true;
    };
  }, [api]);

  // Keep the newest message (or the thinking indicator) in view.
  useEffect(() => {
    const el = scroller.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [entries, pending, collapsed]);

  async function send() {
    const text = normalizeMessage(draft);
    if (!text || pending) return;

    const local: ChatEntry = {
      id: `local-${++localSeq.current}`,
      role: "user",
      content: text,
      actions: null,
      created_at: new Date().toISOString(),
    };
    setEntries((prev) => [...prev, local]);
    setDraft("");
    setPending(true);

    try {
      const reply = await api.sendChatMessage(text);
      if (!mounted.current) return;
      setEntries((prev) => [...prev, reply]);
      // §10: re-fetch what the actions touched; the panel need not wait.
      void handleChatActions(reply.actions);
    } catch (err) {
      if (!mounted.current) return;
      const reason = errorText(err);
      setEntries((prev) => prev.map((m) => (m.id === local.id ? { ...m, sendError: reason } : m)));
      // Give the text back so it can be retried, unless the user typed anew.
      setDraft((current) => (current ? current : text));
    } finally {
      if (mounted.current) setPending(false);
    }
  }

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    void send();
  }

  // Enter sends; Shift+Enter inserts a newline; never mid-IME-composition.
  function onKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      void send();
    }
  }

  const toggle = (
    <button
      type="button"
      data-testid="chat-toggle"
      aria-expanded={!collapsed}
      aria-controls={bodyId}
      aria-label={collapsed ? "Expand AI assistant" : "Collapse AI assistant"}
      title={collapsed ? "Expand AI assistant" : "Collapse AI assistant"}
      onClick={() => setCollapsed((c) => !c)}
      className="rounded-sm px-1 font-mono text-xs text-muted hover:bg-bg hover:text-text"
    >
      {collapsed ? "«" : "»"}
    </button>
  );

  if (collapsed) {
    return (
      <div
        data-testid="chat-panel"
        data-collapsed="true"
        className="flex shrink-0 items-center justify-between gap-2 border border-border bg-surface-2 px-2 py-1 lg:h-full lg:w-9 lg:flex-col lg:justify-start lg:px-0 lg:py-2"
      >
        {toggle}
        <span className="font-mono text-[11px] font-semibold uppercase tracking-wider text-accent lg:[writing-mode:vertical-rl]">
          AI Assistant
        </span>
        {pending ? (
          <span data-testid="chat-loading" role="status" className="animate-pulse font-mono text-[11px] text-primary">
            …
          </span>
        ) : null}
      </div>
    );
  }

  const canSend = !pending && normalizeMessage(draft) !== null;

  return (
    <div
      data-testid="chat-panel"
      data-collapsed="false"
      className="flex min-h-[360px] flex-1 flex-col lg:min-h-0 lg:w-[360px]"
    >
      <Panel title="AI Assistant" actions={toggle} className="flex-1" bodyClassName="flex flex-col">
        <div id={bodyId} className="flex min-h-0 flex-1 flex-col">
          <div
            ref={scroller}
            data-testid="chat-messages"
            role="log"
            aria-live="polite"
            aria-label="Conversation"
            className="min-h-0 flex-1 space-y-3 overflow-y-auto px-2 py-2"
          >
            {historyError ? (
              <p data-testid="chat-history-error" role="alert" className="font-mono text-xs text-down">
                {historyError}
              </p>
            ) : null}

            {!historyLoaded && entries.length === 0 ? (
              <p className="font-mono text-xs text-muted">Loading conversation…</p>
            ) : null}

            {historyLoaded && !historyError && entries.length === 0 && !pending ? (
              <p data-testid="chat-empty" className="font-mono text-xs leading-relaxed text-muted">
                Ask FinAlly about your portfolio, or tell it to trade: &ldquo;buy 5 AAPL&rdquo;, &ldquo;add
                PYPL to my watchlist&rdquo;.
              </p>
            ) : null}

            {entries.map((entry) => (
              <ChatBubble key={entry.id} entry={entry} />
            ))}

            {pending ? (
              <p data-testid="chat-loading" role="status" className="animate-pulse font-mono text-xs text-primary">
                FinAlly is thinking…
              </p>
            ) : null}
          </div>

          <form onSubmit={onSubmit} className="flex shrink-0 items-end gap-1 border-t border-border p-1.5">
            <textarea
              data-testid="chat-input"
              aria-label="Message the AI assistant"
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              onKeyDown={onKeyDown}
              placeholder="Ask FinAlly…"
              rows={2}
              maxLength={2000}
              className="min-w-0 flex-1 resize-none rounded-sm border border-border bg-bg px-2 py-1 font-mono text-xs placeholder:text-muted focus:border-primary focus:outline-none"
            />
            <button
              type="submit"
              data-testid="chat-send"
              disabled={!canSend}
              className="rounded-sm bg-secondary px-3 py-1.5 text-xs font-semibold text-text hover:brightness-125 disabled:opacity-50 disabled:hover:brightness-100"
            >
              Send
            </button>
          </form>
        </div>
      </Panel>
    </div>
  );
}

function ChatBubble({ entry }: { entry: ChatEntry }) {
  const isUser = entry.role === "user";
  const lines = actionLines(entry.actions);
  const time = formatChatTime(entry.created_at);

  return (
    <article data-testid="chat-message" data-role={entry.role} className={isUser ? "pl-6" : "pr-2"}>
      <header className="mb-0.5 flex items-baseline gap-2 font-mono text-[10px] uppercase tracking-wider">
        <span className={isUser ? "text-primary" : "text-accent"}>{isUser ? "You" : "FinAlly"}</span>
        {time ? <time className="text-muted">{time}</time> : null}
      </header>
      <div
        className={`whitespace-pre-wrap break-words rounded-sm border px-2 py-1.5 text-xs leading-relaxed ${
          isUser ? "border-primary/30 bg-primary/10" : "border-border bg-surface-2"
        }`}
      >
        {entry.content}
      </div>
      {lines.length ? (
        <ul className="mt-1 space-y-0.5">
          {lines.map((line) => (
            <li
              key={line.key}
              data-testid="chat-action"
              data-kind={line.kind}
              data-status={line.status}
              data-ticker={line.ticker}
              className={`flex gap-1.5 rounded-sm px-2 py-0.5 font-mono text-[11px] ${
                line.status === "executed" ? "bg-up/10 text-up" : "bg-down/10 text-down"
              }`}
            >
              <span aria-hidden>{line.status === "executed" ? "✓" : "✗"}</span>
              <span>{line.text}</span>
            </li>
          ))}
        </ul>
      ) : null}
      {entry.sendError ? (
        <p data-testid="chat-send-error" role="alert" className="mt-1 font-mono text-[11px] text-down">
          Not sent: {entry.sendError}
        </p>
      ) : null}
    </article>
  );
}
