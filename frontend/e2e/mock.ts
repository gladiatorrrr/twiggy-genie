/**
 * A fake Twiggy backend inside the browser, for screenshots and UI checks without spending LLM
 * calls. Genie's turns are recorded event streams; the search and menu data in them are real
 * results from the local API, shrunk exactly as Genie's "results" event (fixtures/results.json).
 */
import type { Page, Route } from "@playwright/test";

import homeFood from "./fixtures/home.json" with { type: "json" }; // this user's real search, with daytime opening
import fixtures from "./fixtures/results.json" with { type: "json" };

const TOKEN = "mock-token";

export const USER = {
  id: "00000000-0000-4000-8000-000000000001",
  email: "guest@example.com",
  name: "Guest",
  diet: "nonveg",
  allergens: ["dairy"],
  other_allergens: [],
  default_budget: 600,
  city: "Bengaluru",
  address_line: "12th Main Road, Indiranagar, Bengaluru",
  is_guest: true,
  is_eval_user: false,
};

const RESTAURANT = { id: "R019", name: "Royal Co 19" };
const CART = {
  restaurant: RESTAURANT,
  items: [
    { dish: { id: "D0464", name: "Egg Fried Rice (Large)", price: 286, veg_type: "egg", spice_level: 2 }, quantity: 1, line_total: 286 },
    { dish: { id: "D0454", name: "Kung Pao Chicken", price: 343, veg_type: "nonveg", spice_level: 5 }, quantity: 1, line_total: 343 },
    { dish: { id: "D0451", name: "Veg Hakka Noodles", price: 286, veg_type: "veg", spice_level: 1 }, quantity: 1, line_total: 286 },
  ],
  total: 915,
  eta_minutes: 42,
  over_budget: true,
  default_budget: 600,
  warnings: [],
};
const ORDER_ID = "7c1d2e9a-4b5f-4c3d-9e8f-1a2b3c4d5e6f";

type Ev = [string, unknown];
const sse = (events: Ev[]) => events.map(([event, data]) => `event: ${event}\ndata: ${JSON.stringify(data)}\n\n`).join("");
const meta = (ms: number) => ({ models: ["groq:openai/gpt-oss-120b"], latency_ms: ms, tokens_in: 2400, tokens_out: 160, cost_usd: 0, waited_seconds: 0 });
const profile = { diet: USER.diet, allergens: USER.allergens, other_allergens: [], city: USER.city, budget: USER.default_budget };

/** Each user message picks one recorded turn. */
function turnFor(message: string, n: number): Ev[] {
  const start: Ev = ["start", { conversation_id: "11111111-1111-4111-8111-111111111111", profile }];
  const tool = (id: string, name: string, args: unknown, summary: string, extra: Ev[] = []): Ev[] => [
    ["tool_call", { id, name, args }],
    ["tool_result", { id, name, ok: true, summary, code: null }],
    ...extra,
  ];
  const m = message.toLowerCase();
  if (m.startsWith("show the menu of")) { // a restaurant chip: code answers, no model
    return [start, ...tool(`${n}.1`, "get_menu", { restaurant_id: "R019" }, "Royal Co 19: 21 of 25 dishes allowed",
      [["results", { id: `${n}.1`, tool: "get_menu", data: fixtures.menu }]]),
      ["text", { delta: "Here is the menu of Royal Co 19. Which one would you like?" }], ["done", { ...meta(300), models: [] }]];
  }
  if (m === "i'm not allergic to dairy") {
    return [start, ["chat_rules", { allergens: [], other_allergens: [], diet: null, max_total: null }],
      ["text", { delta: "Done. This chat no longer has that rule." }], ["done", { ...meta(100), models: [] }]];
  }
  if (m.includes("allergic to diary")) {
    return [start, ["chat_rules", { allergens: ["dairy"], other_allergens: [], diet: null, max_total: null }],
      ["text", { delta: "Noted, no dairy. Any cuisine in mind?" }], ["done", meta(900)]];
  }
  if (m.includes("you choose")) { // Genie adds the 9th of 9 dishes: not one of the first 8 cards
    return [start, ...tool(`${n}.1`, "search_restaurants", { query: "fried rice", limit: 4 }, "3 restaurants, 9 dishes",
      [["results", { id: `${n}.1`, tool: "search_restaurants", data: fixtures.search }]]),
      ...tool(`${n}.2`, "add_to_cart", { dish_id: "D1664", quantity: 1 }, "1 items, total ₹286"),
      ["text", { delta: "I added the **Egg Fried Rice (Special)**." }], ["done", meta(3000)]];
  }
  if (m.includes("fried rice")) {
    return [start, ...tool(`${n}.1`, "search_restaurants", { query: "fried rice", sort: "rating", limit: 4 }, "3 restaurants, 9 dishes",
      [["results", { id: `${n}.1`, tool: "search_restaurants", data: fixtures.search }]]),
      ["text", { delta: "Here are the best-rated **fried rice** dishes near you. None of them contain dairy. Tap **Add** on one, or ask me to compare." }],
      ["done", meta(3400)]];
  }
  if (m.includes("menu")) {
    return [start, ...tool(`${n}.1`, "get_menu", { restaurant_id: "R019" }, "Royal Co 19: 21 of 25 dishes allowed",
      [["results", { id: `${n}.1`, tool: "get_menu", data: fixtures.menu }]]),
      ["text", { delta: "Royal Co 19's menu. I hid the **Chilli Paneer** dishes because they contain dairy." }],
      ["done", meta(2900)]];
  }
  if (m.startsWith("add")) {
    return [start, ...tool(`${n}.1`, "add_to_cart", { dish_id: "D0464", quantity: 1 }, "3 items, total ₹915", [["cart", CART]]),
      ["text", { delta: "Added. Your cart has 3 items for **₹915**, which is over your ₹600 budget." }], ["done", meta(1800)]];
  }
  if (m.includes("preview")) {
    return [start, ...tool(`${n}.1`, "preview_order", {}, "preview total ₹915, needs acknowledge_over_budget",
      [["preview", { confirmation_id: "conf-1", total: 915, items: CART.items.map((i) => `${i.quantity} x ${i.dish.name} [${i.dish.id}]`),
        restaurant: RESTAURANT.name, delivery_address: USER.address_line, eta_minutes: 42,
        required_acknowledgements: ["acknowledge_over_budget"], warnings: [], expires_at: null }]]),
      ["text", { delta: "Here is your order. Confirm when you're ready." }], ["done", meta(2100)]];
  }
  if (m === "yes" && n <= 5) {
    return [start, ["confirm_needed", { confirmation_id: "conf-1", total: 915, required_acknowledgements: ["acknowledge_over_budget"], high_value_limit: 2000, budget: 600 }],
      ["text", { delta: "This is over your budget, so I need one more yes." }], ["done", meta(900)]];
  }
  if (m === "yes" || m.startsWith("yes")) {
    return [start, ...tool(`${n}.1`, "place_order", { confirmation_id: "conf-1", acknowledge_over_budget: true }, `order ${ORDER_ID.slice(0, 8)}: PLACED`,
      [["order_placed", { order_id: ORDER_ID, status: "PLACED", total: 915, eta_minutes: 42, restaurant_name: RESTAURANT.name }]]),
      ["text", { delta: "Ordered! I'll keep the tracking live here." }], ["done", meta(2600)]];
  }
  return [start, ["text", { delta: "Tell me what you feel like eating." }], ["done", meta(800)]];
}

function order(status: string) {
  const now = Date.now();
  const at = (min: number) => new Date(now + min * 60_000).toISOString();
  const steps = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"];
  const reached = steps.indexOf(status);
  return {
    id: ORDER_ID, status, restaurant_id: "R019", restaurant_name: RESTAURANT.name,
    items: CART.items.map((i) => ({ dish_id: i.dish.id, name: i.dish.name, quantity: i.quantity, line_total: i.line_total })),
    total: 915, delivery_address: USER.address_line, eta_minutes: 42, placed_at: at(-20),
    estimated_delivery_at: at(12), can_cancel: false,
    timeline: steps.map((s, i) => ({ status: s, at: at(-20 + i * 9), reached: i <= reached })),
  }; // prettier-ignore
}

export interface MockOptions {
  signedIn?: boolean;
  orderStatus?: string;
  /** Give the user one past order. */
  orders?: boolean;
  /** Answer GET /api/me with 401, as an expired token would. */
  expired?: boolean;
}

export async function mockBackend(page: Page, options: MockOptions = {}) {
  let turns = 0;
  let eventStreams = 0;
  const authed = (route: Route) => route.request().headers()["authorization"] === `Bearer ${TOKEN}`;
  const json = (route: Route, body: unknown, status = 200) =>
    route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
  const unauthorized = (route: Route) => json(route, { code: "UNAUTHORIZED", message: "Sign in again." }, 401);

  if (options.signedIn) {
    // Once per tab, not on every load: a page opened after signing out must be signed out.
    await page.addInitScript((token) => {
      if (window.name === "signed-in") return;
      window.name = "signed-in";
      localStorage.setItem("twiggy-genie-token", token);
    }, TOKEN);
  }
  await page.route(/\/api\//, async (route) => {
    const url = new URL(route.request().url());
    const path = url.pathname;
    const method = route.request().method();
    if (path.startsWith("/api/auth/")) return json(route, { access_token: TOKEN, token_type: "bearer" }, 201);
    if (!authed(route) || options.expired) return unauthorized(route);
    if (path === "/api/me") return json(route, USER);
    if (path === "/api/restaurants") return json(route, homeFood);
    if (path === "/api/cart") return json(route, turns >= 3 ? CART : { items: [], total: 0 });
    if (path === "/api/orders" && method === "GET") return json(route, options.orders ? [order("DELIVERED")] : []);
    if (path.endsWith("/events")) {
      // Answer the first two (React's dev mode connects twice), then hold the reconnect open,
      // like a live stream between updates.
      if (++eventStreams > 2) return;
      return route.fulfill({
        status: 200,
        contentType: "text/event-stream",
        body: sse([["status", order(options.orderStatus ?? "OUT_FOR_DELIVERY")], ["end", { reason: "reconnect" }]]),
      });
    }
    if (path === "/api/genie/chat") {
      turns += 1;
      const message = (route.request().postDataJSON() as { message: string }).message;
      return route.fulfill({ status: 200, contentType: "text/event-stream", body: sse(turnFor(message, turns)) });
    }
    return json(route, { code: "NOT_FOUND", message: "Not in the mock." }, 404);
  });
}
