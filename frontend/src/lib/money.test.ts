import { describe, expect, it } from "vitest";
import { formatUsd } from "./money";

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
