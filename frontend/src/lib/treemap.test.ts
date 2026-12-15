import { describe, expect, it } from "vitest";
import { type Rect, squarifiedTreemap } from "./treemap";

const EPS = 1e-6;

function area(r: Rect) {
  return r.width * r.height;
}

function overlaps(a: Rect, b: Rect) {
  return (
    a.x + a.width > b.x + EPS &&
    b.x + b.width > a.x + EPS &&
    a.y + a.height > b.y + EPS &&
    b.y + b.height > a.y + EPS
  );
}

function expectValidTiling(rects: Rect[], width: number, height: number) {
  for (const r of rects) {
    expect(r.x).toBeGreaterThanOrEqual(-EPS);
    expect(r.y).toBeGreaterThanOrEqual(-EPS);
    expect(r.x + r.width).toBeLessThanOrEqual(width + EPS);
    expect(r.y + r.height).toBeLessThanOrEqual(height + EPS);
  }
  for (let i = 0; i < rects.length; i++) {
    for (let j = i + 1; j < rects.length; j++) {
      expect(overlaps(rects[i], rects[j]), `rects ${i} and ${j} overlap`).toBe(false);
    }
  }
  const total = rects.reduce((s, r) => s + area(r), 0);
  expect(total).toBeCloseTo(width * height, 6);
}

describe("squarifiedTreemap", () => {
  it("returns nothing for no items", () => {
    expect(squarifiedTreemap([], 100, 100)).toEqual([]);
  });

  it("fills the box with a single item", () => {
    const [rect] = squarifiedTreemap([{ value: 42, id: "A" }], 300, 200);
    expect(rect).toEqual({ value: 42, id: "A", x: 0, y: 0, width: 300, height: 200 });
  });

  it("makes areas proportional to values and tiles the box exactly", () => {
    const items = [6, 6, 4, 3, 2, 2, 1].map((value, i) => ({ value, id: `T${i}` }));
    const rects = squarifiedTreemap(items, 600, 400);
    expect(rects).toHaveLength(items.length);
    const total = items.reduce((s, it) => s + it.value, 0);
    for (const r of rects) {
      expect(area(r)).toBeCloseTo((r.value / total) * 600 * 400, 6);
    }
    expectValidTiling(rects, 600, 400);
  });

  it("orders output largest first and keeps item fields", () => {
    const rects = squarifiedTreemap(
      [
        { value: 1, ticker: "S" },
        { value: 10, ticker: "L" },
        { value: 5, ticker: "M" },
      ],
      100,
      100,
    );
    expect(rects.map((r) => r.ticker)).toEqual(["L", "M", "S"]);
    expect(rects[0]).toMatchObject({ x: 0, y: 0 });
  });

  it("keeps rectangles reasonably square (the reference example)", () => {
    // Bruls et al. example: values 6,6,4,3,2,2,1 in a 6×4 box.
    const rects = squarifiedTreemap(
      [6, 6, 4, 3, 2, 2, 1].map((value) => ({ value })),
      6,
      4,
    );
    const worst = Math.max(
      ...rects.map((r) => Math.max(r.width / r.height, r.height / r.width)),
    );
    expect(worst).toBeLessThanOrEqual(3);
    expectValidTiling(rects, 6, 4);
  });

  it("beats slice-and-dice on aspect ratio for many equal items", () => {
    const rects = squarifiedTreemap(
      Array.from({ length: 16 }, () => ({ value: 1 })),
      400,
      400,
    );
    for (const r of rects) {
      expect(r.width / r.height).toBeCloseTo(1, 6);
    }
    expectValidTiling(rects, 400, 400);
  });

  it("works in tall boxes", () => {
    const rects = squarifiedTreemap(
      [50, 30, 20, 10, 5].map((value) => ({ value })),
      120,
      700,
    );
    expectValidTiling(rects, 120, 700);
  });

  it("omits zero, negative and non-finite values", () => {
    const rects = squarifiedTreemap(
      [
        { value: 3, id: "ok" },
        { value: 0, id: "zero" },
        { value: -2, id: "neg" },
        { value: Number.NaN, id: "nan" },
      ],
      10,
      10,
    );
    expect(rects.map((r) => r.id)).toEqual(["ok"]);
  });

  it("returns zero-size rects for an empty box", () => {
    const rects = squarifiedTreemap([{ value: 1 }, { value: 2 }], 0, 100);
    expect(rects.map(area)).toEqual([0, 0]);
    expect(rects.map((r) => r.value)).toEqual([2, 1]);
  });

  it("handles a wide spread of values", () => {
    const values = [10000, 5000, 120, 80, 3, 1, 0.5];
    const rects = squarifiedTreemap(
      values.map((value) => ({ value })),
      800,
      300,
    );
    expectValidTiling(rects, 800, 300);
  });
});
