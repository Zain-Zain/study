import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import LibraryPage from "./LibraryPage";

function json(status: number, body: unknown) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function renderPage() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <LibraryPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

const subject = (id: number, name: string) => ({
  id,
  name,
  created_at: "2026-01-01T00:00:00Z",
  updated_at: "2026-01-01T00:00:00Z",
});

describe("LibraryPage", () => {
  const fetchMock = vi.fn();

  beforeEach(() => {
    fetchMock.mockReset();
    vi.stubGlobal("fetch", fetchMock);
  });
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("shows the empty state when there are no subjects", async () => {
    fetchMock.mockResolvedValue(json(200, []));
    renderPage();
    expect(await screen.findByText(/No subjects yet/)).toBeInTheDocument();
  });

  it("lists subjects returned by the API", async () => {
    fetchMock.mockResolvedValue(json(200, [subject(1, "Biology"), subject(2, "Chemistry")]));
    renderPage();
    expect(await screen.findByText("Biology")).toBeInTheDocument();
    expect(screen.getByText("Chemistry")).toBeInTheDocument();
  });

  it("shows the server's duplicate message after creating a duplicate", async () => {
    const message = "You already have a subject called 'Biology'.";
    fetchMock.mockImplementation(async (_url: string, init?: RequestInit) => {
      if (init?.method === "POST") {
        return json(409, { error: { code: "subject_exists", message } });
      }
      return json(200, [subject(1, "Biology")]);
    });
    const user = userEvent.setup();
    renderPage();
    await screen.findByText("Biology");
    await user.click(screen.getByRole("button", { name: "New subject" }));
    const input = screen.getByRole("textbox", { name: "Subject name" });
    await user.type(input, "Biology{Enter}");
    expect(await screen.findByText(message)).toBeInTheDocument();
    expect(input).toHaveAccessibleDescription(message);
    expect(input).toHaveValue("Biology");
  });

  it("shows the cannot-reach-server notice when fetch rejects", async () => {
    fetchMock.mockRejectedValue(new TypeError("Failed to fetch"));
    renderPage();
    expect(await screen.findByText("Can't reach the server")).toBeInTheDocument();
  });
});
