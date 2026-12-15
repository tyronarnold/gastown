"use client";

import { createContext, useContext } from "react";
import type { ApiClient } from "@/lib/api";
import type { ChatActions } from "@/lib/types";

/**
 * What a docked panel (the AI chat) needs from the workstation: the API
 * client and the §10 re-fetch hooks to call after a chat response.
 */
export interface WorkstationContextValue {
  api: ApiClient;
  refreshPortfolio: () => Promise<void>;
  refreshWatchlist: () => Promise<void>;
  /** Call with a chat response's `actions`; re-fetches what they touched. */
  handleChatActions: (actions: ChatActions | null) => Promise<void>;
}

export const WorkstationContext = createContext<WorkstationContextValue | null>(null);

export function useWorkstation(): WorkstationContextValue {
  const value = useContext(WorkstationContext);
  if (!value) throw new Error("useWorkstation must be used inside <Workstation>");
  return value;
}
