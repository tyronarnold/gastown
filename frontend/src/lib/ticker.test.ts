import { describe, expect, it } from "vitest";
import { normalizeTicker, parseTicker } from "./ticker";

describe("ticker normalization", () => {
  it("trims and uppercases", () => {
    expect(normalizeTicker("  aapl ")).toBe("AAPL");
  });

  it.each(["AAPL", " nvda", "brk.b", "A", "GOOGLX"])("accepts %j", (input) => {
    expect(parseTicker(input)).toBe(input.trim().toUpperCase());
  });

  it.each(["", "   ", "1ABC", ".AB", "TOOLONG", "AB-C", "A B", "ÄBC"])("rejects %j", (input) => {
    expect(parseTicker(input)).toBeNull();
  });
});
