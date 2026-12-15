"use client";

import {
  AreaSeries,
  ColorType,
  createChart,
  type IChartApi,
  type ISeriesApi,
  LineSeries,
  type UTCTimestamp,
} from "lightweight-charts";
import { useEffect, useRef } from "react";
import type { LinePoint } from "@/lib/chartData";

/** Theme tokens (globals.css); canvas charts cannot read CSS variables. */
const THEME = {
  background: "#161b22",
  text: "#8b949e",
  grid: "#21262d",
  border: "#30363d",
};

interface TimeSeriesChartProps {
  data: LinePoint[];
  color: string;
  variant?: "line" | "area";
  /** When this changes the view refits to the data (e.g. a new ticker). */
  fitKey?: string;
  /** Shown over the chart while there are no points. */
  emptyText: string;
  testId?: string;
}

/**
 * One Lightweight Charts (canvas) time series that fills its parent. The chart
 * is created once; data updates go through `setData`.
 */
export function TimeSeriesChart({
  data,
  color,
  variant = "line",
  fitKey,
  emptyText,
  testId,
}: TimeSeriesChartProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const seriesRef = useRef<ISeriesApi<"Line"> | ISeriesApi<"Area"> | null>(null);
  const lastFitKey = useRef<string | undefined>(undefined);

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;
    const chart = createChart(container, {
      autoSize: true,
      layout: {
        background: { type: ColorType.Solid, color: THEME.background },
        textColor: THEME.text,
        fontSize: 11,
        attributionLogo: false,
      },
      grid: {
        vertLines: { color: THEME.grid },
        horzLines: { color: THEME.grid },
      },
      rightPriceScale: { borderColor: THEME.border },
      timeScale: { borderColor: THEME.border, timeVisible: true, secondsVisible: true },
    });
    const common = { lineWidth: 2 as const, priceLineVisible: false };
    seriesRef.current =
      variant === "area"
        ? chart.addSeries(AreaSeries, {
            ...common,
            lineColor: color,
            topColor: `${color}55`,
            bottomColor: `${color}05`,
          })
        : chart.addSeries(LineSeries, { ...common, color });
    chartRef.current = chart;
    lastFitKey.current = undefined;
    return () => {
      chart.remove();
      chartRef.current = null;
      seriesRef.current = null;
    };
  }, [color, variant]);

  useEffect(() => {
    const series = seriesRef.current;
    if (!series) return;
    series.setData(data.map((p) => ({ time: p.time as UTCTimestamp, value: p.value })));
    if (data.length > 0 && lastFitKey.current !== fitKey) {
      chartRef.current?.timeScale().fitContent();
      lastFitKey.current = fitKey;
    }
  }, [data, fitKey, color, variant]);

  return (
    <div data-testid={testId} data-points={data.length} className="absolute inset-0">
      <div ref={containerRef} className="absolute inset-0" />
      {data.length === 0 ? (
        <div className="pointer-events-none absolute inset-0 flex items-center justify-center font-mono text-xs text-muted">
          {emptyText}
        </div>
      ) : null}
    </div>
  );
}
