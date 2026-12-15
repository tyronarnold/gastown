import { describe, expect, it } from "vitest";
import { heatmapColor, heatmapIntensity } from "./heatmap";

describe("heatmapIntensity", () => {
  it("scales linearly to ±1 at ±10%", () => {
    expect(heatmapIntensity(0)).toBe(0);
    expect(heatmapIntensity(5)).toBe(0.5);
    expect(heatmapIntensity(-2.5)).toBe(-0.25);
    expect(heatmapIntensity(10)).toBe(1);
    expect(heatmapIntensity(-10)).toBe(-1);
  });

  it("clamps beyond ±10%", () => {
    expect(heatmapIntensity(37)).toBe(1);
    expect(heatmapIntensity(-99)).toBe(-1);
  });

  it("treats missing or non-finite input as neutral", () => {
    expect(heatmapIntensity(null)).toBe(0);
    expect(heatmapIntensity(undefined)).toBe(0);
    expect(heatmapIntensity(Number.NaN)).toBe(0);
    expect(heatmapIntensity(Infinity)).toBe(0);
  });
});

describe("heatmapColor", () => {
  it("is neutral gray at 0%", () => {
    expect(heatmapColor(0)).toBe("rgb(48, 54, 61)");
  });

  it("is full green at +10% and full red at -10%", () => {
    expect(heatmapColor(10)).toBe("rgb(63, 185, 80)");
    expect(heatmapColor(-10)).toBe("rgb(248, 81, 73)");
  });

  it("clamps: +25% looks like +10%", () => {
    expect(heatmapColor(25)).toBe(heatmapColor(10));
    expect(heatmapColor(-25)).toBe(heatmapColor(-10));
  });

  it("blends halfway at ±5%", () => {
    // neutral (48,54,61) → up (63,185,80): midpoint rounds to (56,120,71)
    expect(heatmapColor(5)).toBe("rgb(56, 120, 71)");
    // neutral → down (248,81,73): midpoint (148,68,67)
    expect(heatmapColor(-5)).toBe("rgb(148, 68, 67)");
  });

  it("gets greener as profit grows", () => {
    const green = (pct: number) => Number(heatmapColor(pct).match(/\d+/g)![1]);
    expect(green(1)).toBeLessThan(green(4));
    expect(green(4)).toBeLessThan(green(9));
  });
});
