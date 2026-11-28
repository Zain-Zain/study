import { describe, expect, it } from "vitest";
import { formatGbp, formatUsd } from "./money";

describe("formatUsd", () => {
  it.each([
    ["0.000367", "$0.0004"],
    ["0.018", "$0.018"],
    ["5.000000", "$5.00"],
    ["0", "$0.00"],
    ["0.50", "$0.50"],
    ["0.000001", "<$0.0001"],
    ["12.3456", "$12.35"],
  ])("%s -> %s", (input, expected) => {
    expect(formatUsd(input)).toBe(expected);
  });
});

describe("formatGbp", () => {
  it("converts at the fixed rate and uses the pound sign", () => {
    expect(formatGbp("2")).toBe("£1.50");
    expect(formatGbp("0")).toBe("£0.00");
    expect(formatGbp("0.00001")).toBe("<£0.0001");
  });
});
