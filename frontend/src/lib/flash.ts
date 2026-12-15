/**
 * Price flash (planning/PLAN.md §2, §10): on a new price, briefly apply a
 * green/red CSS class, then remove it so a CSS background transition fades
 * it out over ~500ms.
 *
 * The element always carries `FLASH_BASE_CLASS` (which holds the fade
 * transition); the direction class sets the highlight instantly. Styles live
 * in app/globals.css.
 */

export type FlashDirection = "up" | "down";

/** How long the highlight class stays on before the CSS fade (~500ms) starts. */
export const FLASH_HOLD_MS = 150;

/** Always present on a flashing element; carries the fade transition. */
export const FLASH_BASE_CLASS = "price-flash";

export const FLASH_CLASS: Record<FlashDirection, string> = {
  up: "price-flash-up",
  down: "price-flash-down",
};

/** Direction of a price move, or `null` when there is no move to flash (first price, unchanged, missing). */
export function flashDirection(
  previous: number | null | undefined,
  next: number | null | undefined,
): FlashDirection | null {
  if (previous === null || previous === undefined || next === null || next === undefined) {
    return null;
  }
  if (!Number.isFinite(previous) || !Number.isFinite(next) || next === previous) return null;
  return next > previous ? "up" : "down";
}

/** Classes for an element in the given flash state: the base class, plus the direction class while flashing. */
export function flashClassName(direction: FlashDirection | null): string {
  return direction ? `${FLASH_BASE_CLASS} ${FLASH_CLASS[direction]}` : FLASH_BASE_CLASS;
}

export interface Flasher {
  /** Start (or restart) a flash in `direction`; it clears after the duration. */
  trigger(direction: FlashDirection): void;
  /** Feed a new price; flashes if it moved versus the last price fed. */
  update(price: number | null | undefined): void;
  readonly direction: FlashDirection | null;
  /** Cancel any pending clear. */
  dispose(): void;
}

/**
 * Framework-free flash state machine: `onChange` receives the direction when
 * a flash starts and `null` when it ends. A new move restarts the timer.
 */
export function createFlasher(
  onChange: (direction: FlashDirection | null) => void,
  durationMs: number = FLASH_HOLD_MS,
): Flasher {
  let direction: FlashDirection | null = null;
  let lastPrice: number | null | undefined;
  let timer: ReturnType<typeof setTimeout> | null = null;

  function clearTimer() {
    if (timer !== null) {
      clearTimeout(timer);
      timer = null;
    }
  }

  const flasher: Flasher = {
    trigger(next) {
      clearTimer();
      direction = next;
      onChange(next);
      timer = setTimeout(() => {
        timer = null;
        direction = null;
        onChange(null);
      }, durationMs);
    },
    update(price) {
      const dir = flashDirection(lastPrice, price);
      lastPrice = price;
      if (dir) flasher.trigger(dir);
    },
    get direction() {
      return direction;
    },
    dispose: clearTimer,
  };
  return flasher;
}
