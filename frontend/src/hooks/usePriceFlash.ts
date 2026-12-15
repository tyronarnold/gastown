import { useEffect, useState } from "react";
import {
  createFlasher,
  FLASH_HOLD_MS,
  type FlashDirection,
  flashClassName,
} from "@/lib/flash";

/**
 * Class names for a price cell: flashes green/red when `price` moves, then
 * fades back (see lib/flash.ts). The first price and unchanged prices do not
 * flash. `holdMs` is read on first render only.
 */
export function usePriceFlash(
  price: number | null | undefined,
  holdMs: number = FLASH_HOLD_MS,
): string {
  const [direction, setDirection] = useState<FlashDirection | null>(null);
  const [flasher] = useState(() => createFlasher(setDirection, holdMs));

  useEffect(() => {
    flasher.update(price);
  }, [flasher, price]);

  useEffect(() => () => flasher.dispose(), [flasher]);

  return flashClassName(direction);
}
