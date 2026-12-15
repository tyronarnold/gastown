import { describe, expect, it } from "vitest";
import { priceHistoryToLineData, snapshotsToLineData, toLineData } from "./chartData";

describe("toLineData", () => {
  it("buckets by whole second, keeping the latest value, ascending", () => {
    expect(
      toLineData([
        { time: 101.2, value: 3 },
        { time: 100.1, value: 1 },
        { time: 100.6, value: 2 },
      ]),
    ).toEqual([
      { time: 100, value: 2 },
      { time: 101, value: 3 },
    ]);
  });

  it("drops non-finite points", () => {
    expect(toLineData([{ time: Number.NaN, value: 1 }, { time: 5, value: Number.NaN }])).toEqual([]);
  });
});

describe("priceHistoryToLineData", () => {
  it("maps SSE history points", () => {
    expect(priceHistoryToLineData([{ time: 1764950400.5, price: 190.5 }])).toEqual([
      { time: 1764950400, value: 190.5 },
    ]);
    expect(priceHistoryToLineData(undefined)).toEqual([]);
  });
});

describe("snapshotsToLineData", () => {
  it("converts ISO timestamps to Unix seconds", () => {
    expect(
      snapshotsToLineData([
        { total_value: 10000, recorded_at: "2026-12-05T14:30:00Z" },
        { total_value: 10012.5, recorded_at: "2026-12-05T14:30:30.250Z" },
      ]),
    ).toEqual([
      { time: Date.UTC(2026, 11, 5, 14, 30, 0) / 1000, value: 10000 },
      { time: Date.UTC(2026, 11, 5, 14, 30, 30) / 1000, value: 10012.5 },
    ]);
  });

  it("skips unparseable timestamps", () => {
    expect(snapshotsToLineData([{ total_value: 1, recorded_at: "not a date" }])).toEqual([]);
  });
});
