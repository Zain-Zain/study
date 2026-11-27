import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { Block } from "../../types/api";
import { SlideBlocks } from "./SlideBlocks";

const block = (over: Partial<Block>): Block => ({ type: "paragraph", text: "", level: null, rows: null, ...over });

const url = "https://wayground.com/admin/quiz/685bd48f9ec5b3fcd901f7cb";

describe("SlideBlocks", () => {
  it("lets long unbroken text wrap in every block type", () => {
    const blocks: Block[] = [
      block({ type: "heading", text: url }),
      block({ text: url + "/p" }),
      block({ type: "bullet", text: url + "/b", level: 0 }),
      block({ type: "table", rows: [["h"], [url + "/t"]] }),
    ];
    render(<SlideBlocks blocks={blocks} />);
    const container = screen.getByRole("heading", { level: 3 }).parentElement!;
    expect(container).toHaveClass("[overflow-wrap:anywhere]");
    for (const text of [url, url + "/p", url + "/b", url + "/t"]) {
      expect(container).toContainElement(screen.getByText(text));
    }
  });

  it("keeps code blocks scrollable", () => {
    render(<SlideBlocks blocks={[block({ type: "code", text: "x = 1" })]} />);
    expect(screen.getByText("x = 1").closest("pre")).toHaveClass("overflow-x-auto");
  });
});
