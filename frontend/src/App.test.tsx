import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";

function json(status: number, body: unknown) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}
const unauth = () => json(401, { error: { code: "not_authenticated", message: "Please log in." } });
const me = { id: 1, email: "a@b.co", auth_mode: "password" };

let loggedIn: boolean;
let dashboard401: boolean;
let signupBody: unknown;

function renderApp(path: string) {
  return render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter initialEntries={[path]}>
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  loggedIn = false;
  dashboard401 = false;
  signupBody = null;
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      if (url === "/api/auth/me") return loggedIn ? json(200, me) : unauth();
      if (url === "/api/auth/login") {
        loggedIn = true;
        return json(200, { id: 1, email: "a@b.co" });
      }
      if (url === "/api/auth/signup") {
        signupBody = JSON.parse(String(init?.body));
        loggedIn = true;
        return json(201, { id: 1, email: "a@b.co" });
      }
      if (url === "/api/auth/logout") {
        loggedIn = false;
        return new Response(null, { status: 204 });
      }
      if (url === "/api/subjects" && dashboard401) return unauth();
      return json(200, []);
    }),
  );
});
afterEach(() => {
  vi.unstubAllGlobals();
  sessionStorage.clear();
});

async function logIn(user: ReturnType<typeof userEvent.setup>) {
  await user.type(await screen.findByLabelText("Email"), "a@b.co");
  await user.type(screen.getByLabelText("Password"), "password123");
  await user.click(screen.getByRole("button", { name: "Log in" }));
}

describe("auth", () => {
  it("sends a logged-out visitor to login and back to next on success", async () => {
    const user = userEvent.setup();
    renderApp("/library");
    await logIn(user);
    expect(await screen.findByRole("heading", { name: "Library" })).toBeInTheDocument();
    expect(screen.getByText("a@b.co")).toBeInTheDocument();
  });

  it("ignores an off-site next", async () => {
    const user = userEvent.setup();
    renderApp("/login?next=//evil.example");
    await logIn(user);
    expect(await screen.findByRole("heading", { name: "Dashboard - very WIP" })).toBeInTheDocument();
  });

  it("signs up with just an email and a short password", async () => {
    const user = userEvent.setup();
    renderApp("/signup");
    await user.type(await screen.findByLabelText("Email"), "a@b.co");
    await user.type(screen.getByLabelText("Password"), "zain");
    expect(screen.queryByLabelText("Invite code")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Sign up" }));
    expect(await screen.findByRole("heading", { name: "Dashboard - very WIP" })).toBeInTheDocument();
    expect(signupBody).toEqual({ email: "a@b.co", password: "zain" });
  });

  it("asks yes or no after logging in, and yes lets you in", async () => {
    const user = userEvent.setup();
    renderApp("/library");
    await logIn(user);
    const dialog = await screen.findByRole("dialog", { name: "Heads up" });
    expect(dialog).toHaveTextContent("dont burn through my credits");
    expect(screen.getByRole("button", { name: "Yes" })).toHaveFocus();
    await user.click(screen.getByRole("button", { name: "Yes" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Library" })).toBeInTheDocument();
    expect(sessionStorage.getItem("study:welcome")).toBeNull();
  });

  it("no logs you out", async () => {
    const replace = vi.fn();
    vi.stubGlobal("location", { ...window.location, replace });
    const user = userEvent.setup();
    renderApp("/library");
    await logIn(user);
    await user.click(await screen.findByRole("button", { name: "No" }));
    await waitFor(() => expect(replace).toHaveBeenCalledWith("about:blank"));
    expect(loggedIn).toBe(false);
  });

  it("signs out", async () => {
    loggedIn = true;
    const user = userEvent.setup();
    renderApp("/library");
    await user.click(await screen.findByRole("button", { name: "Sign out" }));
    expect(await screen.findByRole("heading", { name: "Log in" })).toBeInTheDocument();
  });

  it("goes to login when a request gets 401 mid-session", async () => {
    loggedIn = true;
    dashboard401 = true;
    renderApp("/library");
    expect(await screen.findByRole("heading", { name: "Log in" })).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByRole("button", { name: "Sign out" })).not.toBeInTheDocument());
  });

  it("keeps the page you were on as next after a mid-session 401", async () => {
    const user = userEvent.setup();
    loggedIn = true;
    dashboard401 = true;
    renderApp("/library");
    expect(await screen.findByRole("heading", { name: "Log in" })).toBeInTheDocument();
    dashboard401 = false;
    await logIn(user);
    expect(await screen.findByRole("heading", { name: "Library" })).toBeInTheDocument();
  });
});
