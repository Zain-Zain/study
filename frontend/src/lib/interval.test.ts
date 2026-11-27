import { describe, expect, it } from "vitest";
import { formatInterval } from "./interval";

describe("formatInterval", () => {
  it.each([
    [1, "1d"],
    [6, "6d"],
    [29, "29d"],
    [30, "1mo"],
    [37, "1.2mo"],
    [365, "1y"],
    [400, "1.1y"],
  ])("%i days is %s", (days, text) => {
    expect(formatInterval(days)).toBe(text);
  });
});
