import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, useLocation } from "react-router";

import { AppRoutes } from "./App";
import { AuthProvider, nextPath, safeFrom } from "./lib/auth";
import { ToastProvider } from "./lib/toast";

const USER = {
  id: "u1", email: "a@example.com", name: "Asha", diet: "veg", allergens: [], other_allergens: [],
  default_budget: 500, city: "Pune", address_line: "City centre, Pune", is_guest: false, is_eval_user: false,
}; // prettier-ignore
const TOKEN_KEY = "twiggy-genie-token";

type Reply = { status: number; body: unknown } | Promise<never>;
let routes: Record<string, () => Reply>;

function reply(status: number, body: unknown) {
  return { status, body };
}

beforeEach(() => {
  localStorage.clear();
  sessionStorage.clear();
  routes = {
    "GET /api/me": () => reply(200, USER),
    "GET /api/cart": () => reply(200, { items: [], total: 0 }),
    "GET /api/orders": () => reply(200, []),
    "POST /api/auth/login": () => reply(200, { access_token: "fresh" }),
  };
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      const key = `${init?.method ?? "GET"} ${new URL(url, "http://x").pathname}`;
      const handler = routes[key];
      if (!handler) return new Response(JSON.stringify({ code: "NOT_FOUND", message: key }), { status: 404 });
      const result = await handler();
      return new Response(JSON.stringify(result.body), { status: result.status, headers: { "Content-Type": "application/json" } });
    }),
  );
});
afterEach(() => vi.unstubAllGlobals());

function Where() {
  const location = useLocation();
  return <output data-testid="where">{location.pathname + location.search}</output>;
}

function renderAt(path: string) {
  return render(
    <ToastProvider>
      <AuthProvider>
        <MemoryRouter initialEntries={[path]}>
          <AppRoutes />
          <Where />
        </MemoryRouter>
      </AuthProvider>
    </ToastProvider>,
  );
}
const where = () => screen.getByTestId("where").textContent;

describe("route guard", () => {
  it("sends a signed-out visitor from / and from protected pages to /login", async () => {
    for (const path of ["/", "/chat", "/profile", "/orders", "/orders/abc", "/anything"]) {
      const { unmount } = renderAt(path);
      await waitFor(() => expect(where()).toBe("/login"));
      expect(screen.getByRole("heading", { name: "Log in" })).toBeInTheDocument();
      unmount();
    }
  });

  it("shows a splash, not the chat, while the saved token is checked", async () => {
    localStorage.setItem(TOKEN_KEY, "saved");
    let finish: (value: Reply) => void = () => undefined;
    routes["GET /api/me"] = () => new Promise((resolve) => (finish = resolve)) as never;
    renderAt("/chat");
    expect(screen.getByLabelText("Checking your sign-in")).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: /What are you hungry for/ })).toBeNull();
    await act(async () => finish(reply(200, USER)));
    expect(await screen.findByRole("heading", { name: /What are you hungry for/ })).toBeInTheDocument();
  });

  it("returns to the page the user tried to open after signing in", async () => {
    renderAt("/orders/abc");
    await waitFor(() => expect(where()).toBe("/login"));
    await userEvent.click(screen.getByRole("button", { name: /Ananya/ }));
    await waitFor(() => expect(where()).toBe("/orders/abc"));
  });

  it("goes home after signing in, or to the profile first if it lacks city or diet", async () => {
    renderAt("/login");
    await userEvent.click(screen.getByRole("button", { name: /Ananya/ }));
    await waitFor(() => expect(where()).toBe("/home"));
    expect(nextPath({ ...USER, city: "" } as never)).toBe("/profile?welcome");
    expect(nextPath(USER as never, "/orders/x")).toBe("/orders/x");
  });

  it("sends a signed-in user who opens /login home", async () => {
    localStorage.setItem(TOKEN_KEY, "saved");
    renderAt("/login");
    await waitFor(() => expect(where()).toBe("/home"));
  });

  it("on a 401 clears the token and the saved chat, says so, and goes to /login", async () => {
    localStorage.setItem(TOKEN_KEY, "expired");
    sessionStorage.setItem("twiggy-genie-chat:u1", "{}");
    routes["GET /api/me"] = () => reply(401, { code: "UNAUTHORIZED", message: "Invalid token" });
    renderAt("/chat");
    await waitFor(() => expect(where()).toBe("/login"));
    expect(await screen.findByText("Please sign in again")).toBeInTheDocument();
    expect(localStorage.getItem(TOKEN_KEY)).toBeNull();
    expect(sessionStorage.length).toBe(0);
  });

  it("signs out from the account menu: token and chat cleared, back at /login", async () => {
    localStorage.setItem(TOKEN_KEY, "saved");
    renderAt("/chat");
    await screen.findByRole("heading", { name: /What are you hungry for/ });
    sessionStorage.setItem("twiggy-genie-chat:u1", "{}");
    await userEvent.click(screen.getByRole("button", { name: /Account menu/ }));
    await userEvent.click(screen.getByRole("menuitem", { name: "Sign out" }));
    await waitFor(() => expect(where()).toBe("/login"));
    expect(localStorage.getItem(TOKEN_KEY)).toBeNull();
    expect(sessionStorage.length).toBe(0);
    expect(screen.queryByText("Please sign in again")).toBeNull(); // a chosen sign-out is not an error
  });

  it("only returns to this app's own signed-in pages", () => {
    expect(safeFrom("/orders/1")).toBe("/orders/1");
    for (const bad of ["//evil.example", "https://evil.example", "/login", "/signup", "/", null]) {
      expect(safeFrom(bad)).toBeNull();
    }
  });
});
