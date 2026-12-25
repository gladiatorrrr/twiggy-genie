import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { DONE, fakeBackend, renderApp, USER, type Ev } from "../test/app";

const RULES = { allergens: ["dairy", "peanut"], other_allergens: ["sesame"], diet: "jain", max_total: 400 };
const ORDER = {
  id: "o-1", status: "DELIVERED", restaurant_id: "R1", restaurant_name: "Cafe 1",
  items: [{ dish_id: "D0001", name: "Masala Dosa", quantity: 2, line_total: 300 }], total: 300,
  delivery_address: "Pune", eta_minutes: 30, placed_at: "2026-12-24T10:00:00Z", estimated_delivery_at: null, can_cancel: false,
}; // prettier-ignore
const SEARCH: Ev = [
  "results",
  {
    tool: "search_restaurants",
    data: { restaurants: [{ id: "R019", name: "Royal Co 19", cuisine: "Chinese", rating: 4.4, dishes: [{ id: "D0464", name: "Rice", price: 200, veg_type: "veg" }] }] },
  },
];
const PREVIEW: Ev = [
  "preview",
  {
    confirmation_id: "p1", total: 200, items: ["1 x Rice [D0464]"], restaurant: "Royal Co 19", delivery_address: "Pune",
    eta_minutes: 20, required_acknowledgements: [], warnings: [], expires_at: null,
  },
]; // prettier-ignore

beforeEach(() => sessionStorage.clear());
afterEach(() => vi.unstubAllGlobals());

const home = () => screen.findByRole("heading", { name: /What are you hungry for/ });
const logo = () => screen.getByRole("link", { name: "Twiggy Genie, home" });
const where = () => screen.getByTestId("where").textContent;
const ask = async (text: string) => {
  await userEvent.type(screen.getByLabelText("Message to Genie"), `${text}{Enter}`);
  await screen.findByPlaceholderText(/Ask Genie/);
};

describe("the logo", () => {
  it("opens a fresh home screen and keeps the chat, which can be opened again", async () => {
    const { sent } = fakeBackend({ routes: { "GET /api/orders": [ORDER] } });
    renderApp("/chat");
    await home();
    await ask("first question");
    expect(screen.queryByText("Try asking")).toBeNull();
    await userEvent.click(logo());
    await home();
    expect(screen.getByText("Try asking")).toBeInTheDocument();
    expect(await screen.findByText("Your usual from Cafe 1?")).toBeInTheDocument();
    await ask("second question");
    await userEvent.click(logo());
    const list = () => screen.getAllByRole("listitem").map((item) => item.textContent);
    expect(list()).toEqual(["second question", "first question"]);

    await userEvent.click(screen.getByRole("button", { name: "first question" }));
    expect(screen.getByText("OK.")).toBeInTheDocument();
    await ask("more");
    const last = vi.mocked(fetch).mock.calls.filter(([url]) => String(url).endsWith("/chat")).at(-1);
    expect(JSON.parse(String(last?.[1]?.body)).conversation_id).toBe("c-1"); // the same conversation
    expect(sent).toEqual(["first question", "second question", "more"]);
    await userEvent.click(screen.getByRole("button", { name: "New chat" }));
    expect(list()).toEqual(["first question", "second question"]); // no copy of it
  });

  it.each(["/profile", "/orders", "/orders/o-1"])("goes home from %s, and keeps the open chat", async (path) => {
    fakeBackend();
    const first = renderApp("/chat");
    await home();
    await ask("my chat");
    first.unmount();
    renderApp(path);
    await userEvent.click(await screen.findByRole("link", { name: "Twiggy Genie, home" }));
    await home();
    expect(where()).toBe("/home");
    expect(screen.getByRole("button", { name: "my chat" })).toBeInTheDocument();
  });
});

describe("the header", () => {
  it("the location chip opens the profile at the address", async () => {
    fakeBackend();
    renderApp("/chat");
    await home();
    await userEvent.click(screen.getByRole("link", { name: /Pune/ }));
    expect(where()).toBe("/profile#address");
    expect(screen.getByLabelText("Delivery address")).toHaveFocus();
  });

  it("the avatar menu opens Profile and Orders, and signs out", async () => {
    fakeBackend({ routes: { "GET /api/orders": [ORDER] } });
    renderApp("/chat");
    await home();
    const pick = async (name: string) => {
      await userEvent.click(screen.getByRole("button", { name: /Account menu/ }));
      await userEvent.click(screen.getByRole("menuitem", { name }));
    };
    await pick("Profile");
    expect(where()).toBe("/profile");
    await pick("Orders");
    expect(where()).toBe("/orders");
    const row = await screen.findByRole("link", { name: /Cafe 1/ });
    expect(row).toHaveTextContent("2 × Masala Dosa");
    await userEvent.click(row);
    expect(where()).toBe("/orders/o-1");
    await pick("Sign out");
    expect(where()).toBe("/login");
  });

  it("the diet badge explains the profile's checks, and closes with Escape", async () => {
    fakeBackend();
    renderApp("/profile");
    const badge = await screen.findByRole("button", { name: "Vegetarian" });
    await userEvent.click(badge);
    const panel = screen.getByRole("dialog", { name: "What Genie checks" });
    expect(panel).toHaveTextContent("Vegetarian · no peanut");
    expect(within(panel).queryByText("Only in this chat")).toBeNull();
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(badge).toHaveFocus();
  });

  it("a chat rule is removed only after a second question", async () => {
    const { sent } = fakeBackend({
      reply: (message) =>
        message.startsWith("I'm not allergic")
          ? [["chat_rules", { allergens: [], other_allergens: [], diet: null, max_total: null }], DONE]
          : [["chat_rules", RULES], DONE],
    });
    renderApp("/chat");
    await home();
    await ask("my rules");
    const open = () => userEvent.click(screen.getByRole("button", { name: /This chat:/ }));
    await open();
    await userEvent.click(screen.getByRole("button", { name: "Remove: No dairy" }));
    expect(screen.getByText(/Stop avoiding dairy in this chat/)).toBeInTheDocument();
    expect(sent).toEqual(["my rules"]);
    await userEvent.click(screen.getByRole("button", { name: "Keep it" }));
    expect(screen.queryByText(/Stop avoiding dairy/)).toBeNull();

    await userEvent.click(screen.getByRole("button", { name: "Remove: No peanut" }));
    expect(screen.getByText(/also in your profile, so it stays blocked/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Remove: No dairy" }));
    await userEvent.click(screen.getByRole("button", { name: "Yes, I'm not allergic to dairy" }));
    expect(sent).toEqual(["my rules", "I'm not allergic to dairy"]);
    await waitFor(() => expect(screen.queryByRole("button", { name: /This chat:/ })).toBeNull());
  });

  it.each([
    ["No sesame", "Yes, I'm not allergic to sesame", "I'm not allergic to sesame"],
    ["Jain only", "Yes, remove it", "Remove the jain diet from this chat"],
    ["Total up to ₹400", "Yes, remove it", "Remove the total limit from this chat"],
  ])("%s sends the words Genie's code knows", async (label, yes, message) => {
    const { sent } = fakeBackend({ reply: () => [["chat_rules", RULES], DONE] });
    renderApp("/chat");
    await home();
    await ask("my rules");
    await userEvent.click(screen.getByRole("button", { name: /This chat:/ }));
    await userEvent.click(screen.getByRole("button", { name: `Remove: ${label}` }));
    await userEvent.click(screen.getByRole("button", { name: yes }));
    expect(sent.at(-1)).toBe(message);
  });
});

describe("in the chat", () => {
  it("a restaurant chip asks for that restaurant's menu", async () => {
    const { sent } = fakeBackend({ reply: () => [SEARCH, DONE] });
    renderApp("/chat");
    await home();
    await ask("rice");
    await userEvent.click(screen.getByRole("button", { name: "Open the menu of Royal Co 19" }));
    expect(sent).toEqual(["rice", "Show the menu of Royal Co 19 [R019]"]);
  });

  it("a changed rule, and a chat opened again, leave no preview to confirm", async () => {
    let id = 0;
    const preview = (): Ev => ["preview", { ...(PREVIEW[1] as object), confirmation_id: `p${++id}` }];
    fakeBackend({
      reply: (message) =>
        message === "preview" ? [preview(), DONE] : [["chat_rules", { ...RULES, diet: null }], DONE],
    });
    renderApp("/chat");
    await home();
    await ask("preview");
    expect(screen.getByRole("button", { name: "Confirm order" })).toBeInTheDocument();
    await userEvent.click(logo());
    await userEvent.click(await screen.findByRole("button", { name: "preview" }));
    expect(screen.queryByRole("button", { name: "Confirm order" })).toBeNull();
    await ask("preview");
    expect(screen.getByRole("button", { name: "Confirm order" })).toBeInTheDocument();
    await ask("allergic to milk");
    expect(screen.queryByRole("button", { name: "Confirm order" })).toBeNull();
  });
});

describe("the Back button", () => {
  it.each([
    ["/profile", "/chat"],
    ["/orders", "/chat"],
    ["/orders/o-1", "/orders"],
  ])("on %s opened directly goes to %s", async (path, to) => {
    window.history.replaceState(null, "");
    fakeBackend();
    renderApp(path);
    await userEvent.click(await screen.findByRole("button", { name: "Back" }));
    expect(where()).toBe(to);
  });
});

describe("the orders page", () => {
  it("says when there are none, and when they cannot be loaded", async () => {
    fakeBackend();
    const { unmount } = renderApp("/orders");
    expect(await screen.findByText(/No orders yet/)).toBeInTheDocument();
    unmount();
    fakeBackend({ routes: { "GET /api/orders": undefined, "GET /api/me": USER } });
    renderApp("/orders");
    expect(await screen.findByRole("button", { name: "Try again" })).toBeInTheDocument();
  });
});
