import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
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

  it("keeps focus in the name input after a duplicate-name error", async () => {
    const message = "You already have a subject called 'Biology'.";
    fetchMock.mockImplementation(async (_url: string, init?: RequestInit) =>
      init?.method === "POST"
        ? json(409, { error: { code: "subject_exists", message } })
        : json(200, [subject(1, "Biology")]),
    );
    const user = userEvent.setup();
    renderPage();
    await screen.findByText("Biology");
    await user.click(screen.getByRole("button", { name: "New subject" }));
    const input = screen.getByRole("textbox", { name: "Subject name" });
    await user.type(input, "Biology{Enter}");
    expect(await screen.findByRole("alert")).toHaveTextContent(message);
    expect(document.activeElement).toBe(input);
  });

  it("shows a 422 field message next to the name input", async () => {
    fetchMock.mockImplementation(async (_url: string, init?: RequestInit) =>
      init?.method === "POST"
        ? json(422, { error: { code: "validation_error", message: "Request validation failed", fields: { name: "Too long" } } })
        : json(200, [subject(1, "Biology")]),
    );
    const user = userEvent.setup();
    renderPage();
    await screen.findByText("Biology");
    await user.click(screen.getByRole("button", { name: "New subject" }));
    await user.type(screen.getByRole("textbox", { name: "Subject name" }), "X{Enter}");
    expect(await screen.findByRole("alert")).toHaveTextContent("Too long");
  });

  it("returns focus to the New subject button after creating a subject", async () => {
    let created = false;
    fetchMock.mockImplementation(async (_url: string, init?: RequestInit) => {
      if (init?.method === "POST") {
        created = true;
        return json(201, subject(2, "Physics"));
      }
      return json(200, created ? [subject(1, "Biology"), subject(2, "Physics")] : [subject(1, "Biology")]);
    });
    const user = userEvent.setup();
    renderPage();
    await screen.findByText("Biology");
    await user.click(screen.getByRole("button", { name: "New subject" }));
    await user.type(screen.getByRole("textbox", { name: "Subject name" }), "Physics{Enter}");
    expect(await screen.findByText("Physics")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "New subject" })).toHaveFocus();
  });

  it("moves focus to the next row after deleting a subject", async () => {
    let deleted = false;
    fetchMock.mockImplementation(async (_url: string, init?: RequestInit) => {
      if (init?.method === "DELETE") {
        deleted = true;
        return new Response(null, { status: 204 });
      }
      return json(200, deleted ? [subject(2, "Chemistry")] : [subject(1, "Biology"), subject(2, "Chemistry")]);
    });
    const user = userEvent.setup();
    renderPage();
    await screen.findByText("Biology");
    await user.click(screen.getByRole("button", { name: "Delete Biology" }));
    await user.click(screen.getByRole("button", { name: "Delete" }));
    await waitFor(() => expect(screen.queryByText("Biology")).not.toBeInTheDocument());
    expect(screen.getByRole("button", { name: "Rename Chemistry" })).toHaveFocus();
  });

  it("returns focus to the Delete button when the delete confirm is cancelled", async () => {
    fetchMock.mockResolvedValue(json(200, [subject(1, "Biology")]));
    const user = userEvent.setup();
    renderPage();
    await screen.findByText("Biology");
    await user.click(screen.getByRole("button", { name: "Delete Biology" }));
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.getByRole("button", { name: "Delete Biology" })).toHaveFocus();
  });

  it("shows the cannot-reach-server notice when fetch rejects", async () => {
    fetchMock.mockRejectedValue(new TypeError("Failed to fetch"));
    renderPage();
    expect(await screen.findByText("Can't reach the server")).toBeInTheDocument();
  });

  it("subject name links to subject page", async () => {
    fetchMock.mockResolvedValue(json(200, [subject(3, "Biology")]));
    renderPage();
    expect(await screen.findByRole("link", { name: "Biology" })).toHaveAttribute(
      "href",
      "/library/subjects/3",
    );
  });
});
