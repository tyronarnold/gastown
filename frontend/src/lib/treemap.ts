/**
 * Squarified treemap layout (Bruls, Huizing & van Wijk) for the portfolio
 * heatmap (planning/PLAN.md §10): each rectangle's area is proportional to its
 * value, and rows are chosen to keep rectangles close to square.
 *
 * Pure geometry: the caller renders the rects as absolutely positioned divs.
 */

export interface Rect {
  x: number;
  y: number;
  width: number;
  height: number;
}

export interface TreemapItem {
  /** Size weight (e.g. market value). Items with value ≤ 0 or non-finite are omitted. */
  value: number;
}

export type TreemapRect<T extends TreemapItem> = T & Rect;

interface Scaled<T> {
  item: T;
  area: number;
}

/** Worst aspect ratio of a row of `areas` laid along a side of length `side`. */
function worstRatio(areas: number[], side: number): number {
  let sum = 0;
  let min = Infinity;
  let max = 0;
  for (const a of areas) {
    sum += a;
    if (a < min) min = a;
    if (a > max) max = a;
  }
  const side2 = side * side;
  const sum2 = sum * sum;
  return Math.max((side2 * max) / sum2, sum2 / (side2 * min));
}

/**
 * Lay `row` along the shorter side of `bounds`; returns the remaining space.
 * The last item of a row, and the whole last row (`fill`), snap to the bounds
 * edge so floating-point drift never leaves gaps or overhangs.
 */
function layoutRow<T extends TreemapItem>(
  row: Scaled<T>[],
  bounds: Rect,
  out: TreemapRect<T>[],
  fill: boolean,
): Rect {
  const rowArea = row.reduce((s, r) => s + r.area, 0);
  if (bounds.width >= bounds.height) {
    // Column on the left, items stacked top to bottom.
    const colWidth = fill ? bounds.width : bounds.height > 0 ? rowArea / bounds.height : 0;
    const bottom = bounds.y + bounds.height;
    let y = bounds.y;
    row.forEach(({ item, area }, i) => {
      const height = i === row.length - 1 ? bottom - y : colWidth > 0 ? area / colWidth : 0;
      out.push({ ...item, x: bounds.x, y, width: colWidth, height });
      y += height;
    });
    return { ...bounds, x: bounds.x + colWidth, width: Math.max(0, bounds.width - colWidth) };
  }
  // Row along the top, items left to right.
  const rowHeight = fill ? bounds.height : bounds.width > 0 ? rowArea / bounds.width : 0;
  const right = bounds.x + bounds.width;
  let x = bounds.x;
  row.forEach(({ item, area }, i) => {
    const width = i === row.length - 1 ? right - x : rowHeight > 0 ? area / rowHeight : 0;
    out.push({ ...item, x, y: bounds.y, width, height: rowHeight });
    x += width;
  });
  return { ...bounds, y: bounds.y + rowHeight, height: Math.max(0, bounds.height - rowHeight) };
}

/**
 * Lay out `items` in a `width` × `height` box. Output is ordered by
 * descending value (largest first, top-left). Rects tile the box exactly.
 */
export function squarifiedTreemap<T extends TreemapItem>(
  items: readonly T[],
  width: number,
  height: number,
): TreemapRect<T>[] {
  const valid = items.filter((it) => Number.isFinite(it.value) && it.value > 0);
  if (valid.length === 0) return [];
  if (!(width > 0) || !(height > 0)) {
    return valid
      .slice()
      .sort((a, b) => b.value - a.value)
      .map((item) => ({ ...item, x: 0, y: 0, width: 0, height: 0 }));
  }

  const total = valid.reduce((s, it) => s + it.value, 0);
  const scale = (width * height) / total;
  const scaled: Scaled<T>[] = valid
    .map((item) => ({ item, area: item.value * scale }))
    .sort((a, b) => b.area - a.area);

  const out: TreemapRect<T>[] = [];
  let bounds: Rect = { x: 0, y: 0, width, height };
  let row: Scaled<T>[] = [];

  for (const next of scaled) {
    const side = Math.min(bounds.width, bounds.height);
    if (row.length === 0) {
      row.push(next);
      continue;
    }
    const current = row.map((r) => r.area);
    if (worstRatio([...current, next.area], side) <= worstRatio(current, side)) {
      row.push(next);
    } else {
      bounds = layoutRow(row, bounds, out, false);
      row = [next];
    }
  }
  if (row.length) layoutRow(row, bounds, out, true);
  return out;
}
