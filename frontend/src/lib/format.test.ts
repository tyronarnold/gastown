import { describe, expect, it } from "vitest";
import {
  formatMoney,
  formatPercent,
  formatPrice,
  formatQuantity,
  formatSignedMoney,
  MISSING,
  trendClass,
} from "./format";

describe("format", () => {
  it("formats money with currency and cents", () => {
    expect(formatMoney(10000)).toBe("$10,000.00");
    expect(formatMoney(8095.5)).toBe("$8,095.50");
  });

  it("signs money, with no sign at zero", () => {
    expect(formatSignedMoney(7.4)).toBe("+$7.40");
    expect(formatSignedMoney(-3.1)).toBe("-$3.10");
    expect(formatSignedMoney(0.001)).toBe("$0.00");
  });

  it("formats prices and quantities", () => {
    expect(formatPrice(190.5)).toBe("190.50");
    expect(formatPrice(1234.567)).toBe("1,234.57");
    expect(formatQuantity(10)).toBe("10");
    expect(formatQuantity(0.12345)).toBe("0.1235");
  });

  it("formats percent units with a sign", () => {
    expect(formatPercent(0.39)).toBe("+0.39%");
    expect(formatPercent(-2.5)).toBe("-2.50%");
    expect(formatPercent(0.001)).toBe("0.00%");
  });

  it("shows — for missing or non-finite values", () => {
    for (const fn of [formatMoney, formatSignedMoney, formatPrice, formatPercent, formatQuantity]) {
      expect(fn(null)).toBe(MISSING);
      expect(fn(undefined)).toBe(MISSING);
      expect(fn(Number.NaN)).toBe(MISSING);
    }
  });

  it("maps sign to a trend color class", () => {
    expect(trendClass(1)).toBe("text-up");
    expect(trendClass(-1)).toBe("text-down");
    expect(trendClass(0)).toBe("text-muted");
    expect(trendClass(0.001)).toBe("text-muted");
    expect(trendClass(null)).toBe("text-muted");
  });
});
