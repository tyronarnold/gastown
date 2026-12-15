import { sparklinePoints, sparklineTrend } from "@/lib/sparkline";

const TREND_STROKE = { up: "var(--color-up)", down: "var(--color-down)", flat: "var(--color-muted)" };

interface SparklineProps {
  prices: readonly number[];
  width?: number;
  height?: number;
  testId?: string;
}

/** Inline SVG polyline of prices since page load (no chart library). */
export function Sparkline({ prices, width = 72, height = 20, testId }: SparklineProps) {
  const points = sparklinePoints(prices, width, height);
  return (
    <svg
      data-testid={testId}
      data-points={prices.length}
      width={width}
      height={height}
      viewBox={`0 0 ${width} ${height}`}
      aria-hidden
      className="block"
    >
      {points ? (
        <polyline
          points={points}
          fill="none"
          stroke={TREND_STROKE[sparklineTrend(prices)]}
          strokeWidth={1.25}
          strokeLinejoin="round"
          strokeLinecap="round"
        />
      ) : null}
    </svg>
  );
}
