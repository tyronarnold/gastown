"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { formatPercent } from "@/lib/format";
import { heatmapColor } from "@/lib/heatmap";
import { squarifiedTreemap } from "@/lib/treemap";
import type { Position } from "@/lib/types";

/** Layout aspect used until the container has been measured (and in tests). */
const FALLBACK_SIZE = { width: 400, height: 240 };

interface HeatmapProps {
  /** Live-valued positions. */
  positions: Position[];
  onSelect?: (ticker: string) => void;
}

/**
 * Portfolio treemap (planning/PLAN.md §10): one absolutely positioned div per
 * position, area ∝ market value, colored by unrealized P&L % (±10% clamp).
 * Rects are laid out at the measured size and placed in percent, so the map
 * stays exact while the pane resizes.
 */
export function Heatmap({ positions, onSelect }: HeatmapProps) {
  const ref = useRef<HTMLDivElement>(null);
  const [size, setSize] = useState(FALLBACK_SIZE);

  useEffect(() => {
    const el = ref.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(([entry]) => {
      const { width, height } = entry.contentRect;
      if (width > 0 && height > 0) setSize({ width, height });
    });
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  const rects = useMemo(
    () =>
      squarifiedTreemap(
        positions.map((p) => ({ ...p, value: p.market_value })),
        size.width,
        size.height,
      ),
    [positions, size],
  );

  return (
    <div ref={ref} data-testid="heatmap" className="absolute inset-0 overflow-hidden">
      {rects.length === 0 ? (
        <div className="flex h-full items-center justify-center font-mono text-xs text-muted">
          No positions
        </div>
      ) : (
        rects.map((r) => {
          const area = r.width * r.height;
          const showPct = r.width > 44 && r.height > 30;
          return (
            <button
              type="button"
              key={r.ticker}
              data-testid={`heatmap-tile-${r.ticker}`}
              data-pnl-percent={r.unrealized_pnl_percent}
              title={`${r.ticker} ${formatPercent(r.unrealized_pnl_percent)}`}
              onClick={() => onSelect?.(r.ticker)}
              className="absolute flex flex-col items-center justify-center overflow-hidden border border-bg font-mono text-text transition-[background-color] duration-300 hover:brightness-110"
              style={{
                left: `${(r.x / size.width) * 100}%`,
                top: `${(r.y / size.height) * 100}%`,
                width: `${(r.width / size.width) * 100}%`,
                height: `${(r.height / size.height) * 100}%`,
                backgroundColor: heatmapColor(r.unrealized_pnl_percent),
              }}
            >
              <span className={`font-semibold ${area > 6000 ? "text-sm" : "text-[10px]"}`}>
                {r.ticker}
              </span>
              {showPct ? (
                <span className="text-[10px] opacity-90">{formatPercent(r.unrealized_pnl_percent)}</span>
              ) : null}
            </button>
          );
        })
      )}
    </div>
  );
}
