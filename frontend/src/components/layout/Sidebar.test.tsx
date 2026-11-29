import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import { Sidebar } from "./Sidebar";

function renderAt(path: string) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => new Response(JSON.stringify({ id: 1, email: null, auth_mode: "local" }), { status: 200 })),
  );
  return render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter initialEntries={[path]}>
        <Sidebar />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("Sidebar", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it.each(["/library", "/library/subjects/1", "/library/lectures/7"])(
    "keeps Library active on %s",
    (path) => {
      renderAt(path);
      expect(screen.getByRole("link", { name: "Library" })).toHaveAttribute("aria-current", "page");
      expect(screen.getByRole("link", { name: "Dashboard" })).not.toHaveAttribute("aria-current");
    },
  );

  it("shows no sign out in local mode", async () => {
    renderAt("/");
    await screen.findByRole("link", { name: "Library" });
    await new Promise((r) => setTimeout(r, 20));
    expect(screen.queryByRole("button", { name: "Sign out" })).not.toBeInTheDocument();
  });

  it("has no theme toggle, the app is dark only", () => {
    renderAt("/");
    expect(screen.queryByRole("button", { name: "Dark mode" })).not.toBeInTheDocument();
  });
});
