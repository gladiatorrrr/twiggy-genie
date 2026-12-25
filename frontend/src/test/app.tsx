/** The whole app at a path, with a fake backend: for tests of pages and navigation. */
import { render } from "@testing-library/react";
import { MemoryRouter, useLocation } from "react-router";

import { AppRoutes } from "../App";
import { AuthProvider } from "../lib/auth";
import { ToastProvider } from "../lib/toast";

export const USER = {
  id: "u1", email: "a@example.com", name: "Asha Rao", diet: "veg", allergens: ["peanut"], other_allergens: [],
  default_budget: 500, city: "Pune", address_line: "City centre, Pune", is_guest: false, is_eval_user: false,
}; // prettier-ignore

export type Ev = [string, unknown];
export const DONE: Ev = ["done", { models: [], latency_ms: 1, tokens_in: 0, tokens_out: 0, waited_seconds: 0 }];

/** Fake fetch. `reply` gives Genie's events for a message; `routes` answers "GET /api/orders". */
export function fakeBackend({
  reply = () => [["text", { delta: "OK." }], DONE],
  routes = {},
}: { reply?: (message: string) => Ev[]; routes?: Record<string, unknown> } = {}) {
  const sent: string[] = [];
  const calls: { key: string; body: any }[] = [];
  const all: Record<string, unknown> = {
    "GET /api/me": USER,
    "GET /api/cart": { items: [], total: 0 },
    "GET /api/orders": [],
    "GET /api/restaurants": { restaurants: [] },
    "POST /api/auth/login": { access_token: "t" },
    "POST /api/auth/guest": { access_token: "t" },
    ...routes,
  };
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      const key = `${init?.method ?? "GET"} ${new URL(url, "http://x").pathname}`;
      const body = init?.body ? JSON.parse(String(init.body)) : undefined;
      calls.push({ key, body });
      if (key === "POST /api/genie/chat") {
        sent.push(body.message);
        const start: Ev = ["start", { conversation_id: `c-${sent.length}` }];
        const events = [start, ...reply(body.message)];
        return new Response(events.map(([e, d]) => `event: ${e}\ndata: ${JSON.stringify(d)}\n\n`).join(""), { status: 200 });
      }
      if (all[key] === undefined) return new Response(JSON.stringify({ code: "NOT_FOUND", message: "No such order." }), { status: 404 });
      return new Response(JSON.stringify(all[key]), { status: 200 });
    }),
  );
  return { sent, calls };
}

function Where() {
  const { pathname, search, hash } = useLocation();
  return <output data-testid="where">{pathname + search + hash}</output>;
}

export function renderApp(path: string, signedIn = true) {
  localStorage.clear();
  if (signedIn) localStorage.setItem("twiggy-genie-token", "saved");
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
