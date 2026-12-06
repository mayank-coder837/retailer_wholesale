import { describe, expect, it } from "vitest";

import {
  cartTotals,
  lineFils,
  parseScaled,
  plusOne,
  settle,
  show,
  toDecimal,
  vatFils,
} from "@/routes/pos/pos-math";

describe("till money maths", () => {
  it("reads decimals exactly and refuses anything else", () => {
    expect(parseScaled("12.5", 4)).toBe(125000n);
    expect(parseScaled("0", 4)).toBe(0n);
    expect(parseScaled("1.12345", 4)).toBeNull(); // too many decimals
    expect(parseScaled("-1", 4)).toBeNull();
    expect(parseScaled("1e3", 4)).toBeNull();
    expect(parseScaled("", 4)).toBeNull();
  });

  it("rounds a line to the fils half-up", () => {
    expect(lineFils("2", "10.5")).toBe(2100n);
    expect(lineFils("3", "0.3333")).toBe(100n); // 0.9999 -> 1.00
    expect(lineFils("1", "0.005")).toBe(1n); // half rounds up
    expect(lineFils("1", "0.004")).toBe(0n);
    expect(lineFils("0.5", "19.99")).toBe(1000n); // 9.995 -> 10.00
    expect(lineFils("x", "1")).toBeNull();
  });

  it("adds VAT half-up per line, as the server does", () => {
    expect(vatFils(10000n, "5")).toBe(500n);
    expect(vatFils(1050n, "5")).toBe(53n); // 52.5 fils -> 53
    expect(vatFils(1030n, "5")).toBe(52n); // 51.5 -> 52
    expect(vatFils(1000n, "0")).toBe(0n);
  });

  it("totals a cart: VAT per line, not on the sum", () => {
    // Two lines of 1.05 each: VAT is 0.05 per line (5.25 fils rounds to 5), not 0.11 on 2.10.
    const t = cartTotals([
      { qty: "1", price: "1.05", rate: "5" },
      { qty: "1", price: "1.05", rate: "5" },
    ]);
    expect(t).toEqual({ net: 210n, vat: 10n, total: 220n, priced: true });
  });

  it("is not priced while a line has no price, a bad quantity, or a zero quantity", () => {
    expect(cartTotals([]).priced).toBe(false);
    expect(cartTotals([{ qty: "1", price: "", rate: "5" }]).priced).toBe(false);
    expect(cartTotals([{ qty: "0", price: "5", rate: "5" }]).priced).toBe(false);
    expect(cartTotals([{ qty: "2", price: "5", rate: "5" }]).priced).toBe(true);
  });

  it("adds one to a quantity exactly", () => {
    expect(plusOne("1")).toBe("2");
    expect(plusOne("2.5")).toBe("3.5");
    expect(plusOne("0.000001")).toBe("1.000001");
    expect(plusOne("abc")).toBe("1");
  });

  it("shows and sends amounts", () => {
    expect(toDecimal(12345n)).toBe("123.45");
    expect(toDecimal(5n)).toBe("0.05");
    expect(toDecimal(0n)).toBe("0.00");
    expect(show(1234567n)).toBe("12,345.67");
    expect(show(5n)).toBe("0.05");
  });

  it("works out what is owed, the change and an oversized card amount", () => {
    expect(settle(1050n, 2000n, 0n)).toEqual({ paid: 2000n, owed: 0n, change: 950n, cardTooMuch: false });
    expect(settle(1050n, 500n, 0n)).toEqual({ paid: 500n, owed: 550n, change: 0n, cardTooMuch: false });
    expect(settle(1050n, 0n, 1050n)).toEqual({ paid: 1050n, owed: 0n, change: 0n, cardTooMuch: false });
    expect(settle(1050n, 0n, 2000n).cardTooMuch).toBe(true);
  });
});
