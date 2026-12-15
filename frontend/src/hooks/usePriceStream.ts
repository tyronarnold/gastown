import { useEffect, useState, useSyncExternalStore } from "react";
import {
  createPriceStore,
  type PriceState,
  type PriceStore,
  type PriceStoreOptions,
} from "@/lib/priceStore";

/** Subscribe to an existing price store (e.g. one shared through context). */
export function usePriceState(store: PriceStore): PriceState {
  return useSyncExternalStore(store.subscribe, store.getSnapshot, store.getServerSnapshot);
}

/**
 * Open the SSE price stream for the lifetime of the component and return the
 * live state: latest prices, per-ticker history, connection status.
 *
 * Each call opens its own connection, so call it once near the top of the
 * tree and pass the state down. `options` are read on first render only.
 */
export function usePriceStream(options?: PriceStoreOptions): PriceState {
  const [store] = useState(() => createPriceStore(options));
  useEffect(() => {
    store.connect();
    return () => store.disconnect();
  }, [store]);
  return usePriceState(store);
}
