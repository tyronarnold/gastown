import { describe, expect, it } from "vitest";
import { sparklinePoints, sparklineTrend } from "./sparkline";

function parse(points: string): [number, number][] {
  return points.split(" ").map((p) => p.split(",").map(Number) as [number, number]);
}

describe("sparklinePoints", () => {
  it("needs at least two prices", () => {
    expect(sparklinePoints([], 100, 20)).toBe("");
    expect(sparklinePoints([5], 100, 20)).toBe("");
  });

  it("spans the full width with evenly spaced x", () => {
    const pts = parse(sparklinePoints([1, 2, 3, 4, 5], 100, 20));
    expect(pts.map(([x]) => x)).toEqual([0, 25, 50, 75, 100]);
  });

  it("puts the max at the top and the min at the bottom, inside padding", () => {
    const pts = parse(sparklinePoints([10, 20, 15], 60, 20));
    expect(pts[1][1]).toBe(1); // max → top padding
    expect(pts[0][1]).toBe(19); // min → bottom padding
    expect(pts[2][1]).toBe(10); // midpoint
  });

  it("draws a flat series through the middle", () => {
    const pts = parse(sparklinePoints([5, 5, 5], 40, 20));
    expect(pts.every(([, y]) => y === 10)).toBe(true);
  });

  it("skips non-finite prices and rejects empty boxes", () => {
    expect(parse(sparklinePoints([1, Number.NaN, 2], 10, 10))).toHaveLength(2);
    expect(sparklinePoints([1, 2], 0, 10)).toBe("");
  });
});

describe("sparklineTrend", () => {
  it("compares the last price to the first", () => {
    expect(sparklineTrend([1, 3, 2])).toBe("up");
    expect(sparklineTrend([3, 1, 2])).toBe("down");
    expect(sparklineTrend([2, 5, 2])).toBe("flat");
    expect(sparklineTrend([2])).toBe("flat");
  });
});
