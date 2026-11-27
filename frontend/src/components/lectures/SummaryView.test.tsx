import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import { SummaryView } from "./SummaryView";

function json(status: number, body: unknown) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

function renderView() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <SummaryView lectureId={7} />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("SummaryView", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("renders headings, points and slide chips", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        json(200, {
          created_at: "",
          sections: [
            { heading: "Least squares", points: ["Minimise residuals", "Closed form exists"], slides: [3, 4] },
            { heading: "Overfitting", points: ["Too flexible"], slides: [9] },
          ],
        }),
      ),
    );
    renderView();
    expect(screen.getByRole("heading", { name: "Summary", level: 2 })).toBeInTheDocument();
    expect(await screen.findByRole("heading", { name: "Least squares", level: 3 })).toBeInTheDocument();
    expect(screen.getAllByRole("list").some((l) => within(l).queryByText("Closed form exists"))).toBe(true);
    const chip = screen.getByRole("link", { name: "Slide 3" });
    expect(chip).toHaveAttribute("href", "/library/lectures/7#slide-3");
    expect(screen.getByRole("link", { name: "Slide 9" })).toBeInTheDocument();
  });

  it("says so when there is no summary yet", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => json(404, { error: { code: "not_found", message: "No summary yet." } })),
    );
    renderView();
    expect(await screen.findByText("No summary yet.")).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });
});
