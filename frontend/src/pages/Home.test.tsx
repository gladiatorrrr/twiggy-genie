import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { drawingFor } from "../components/FoodArt";
import { isNight, toHome } from "../lib/home";
import { fakeBackend, renderApp, USER } from "../test/app";
import { FakeRecognition, installFakeRecognition } from "../test/fakeRecognition";

const dish = (id: string, name: string, rating: number) => ({
  id, name, rating, veg_type: "veg", spice_level: 1, allergens: [], price: 200, eta_minutes: 30,
}); // prettier-ignore
const kitchen = (id: string, cuisine: string, distance_km: number, open_now: boolean, dishes: object[], open_hours = "10:00-23:00") => ({
  id, name: `Kitchen ${id}`, cuisine, rating: 4.2, distance_km, open_now, open_hours, dishes,
}); // prettier-ignore
const FOOD = {
  restaurants: [
    kitchen("R1", "South Indian", 5, false, [dish("D0001", "Masala Dosa", 4.9)]),
    kitchen("R2", "Chinese", 3, true, [dish("D0002", "Veg Manchurian", 4.1), dish("D0003", "Veg Hakka Noodles", 4.6)]),
    kitchen("R3", "Desserts", 1, true, [dish("D0004", "Rasmalai", 4.7)], "18:00-02:00"),
  ],
};
const ORDER = { id: "o-1", status: "DELIVERED", restaurant_name: "Cafe 1", items: [], total: 300 };
const where = () => screen.getByTestId("where").textContent;
const open = async (routes: Record<string, unknown> = {}) => {
  const backend = fakeBackend({ routes: { "GET /api/restaurants": FOOD, ...routes } });
  renderApp("/home");
  await screen.findByRole("heading", { name: "In the spotlight" });
  return backend;
};
const click = (name: string | RegExp) => userEvent.click(screen.getByRole("button", { name }));

beforeEach(() => sessionStorage.clear());
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("the home screen's data", () => {
  it("puts open kitchens first, one dish each, and nearest first", () => {
    const food = toHome(FOOD);
    expect(food.spotlight.map((d) => d.id)).toEqual(["D0004", "D0003", "D0001"]);
    expect(food.spotlight.map((d) => d.closed)).toEqual([false, false, true]);
    expect(food.nearby.map((r) => r.id)).toEqual(["R3", "R2", "R1"]);
    expect(food.cuisines).toEqual(["South Indian", "Chinese", "Desserts"]); // no Biryani here
    expect(food.lateOpen).toBe(true);
    expect(toHome({ restaurants: [FOOD.restaurants[0]] }).lateOpen).toBe(false);
    expect(toHome(null).nearby).toEqual([]);
  });

  it("knows night in India, wherever the browser is", () => {
    expect(isNight(new Date("2026-12-25T16:00:00Z"))).toBe(true); // 21:30
    expect(isNight(new Date("2026-12-25T07:00:00Z"))).toBe(false); // 12:30
  });

  it("draws a dish by its name, then by cuisine", () => {
    expect(drawingFor("Medu Vada", "South Indian")).toBe("vada");
    expect(drawingFor("Mysore Masala Dosa (Large)", "South Indian")).toBe("dosa");
    expect(drawingFor("Vada Pav", "Street Food")).toBe("bun");
    expect(drawingFor("Chilli Paneer", "Chinese")).toBe("chilli");
    expect(drawingFor("Something new", "Seafood")).toBe("prawn");
    expect(drawingFor("Something new", null)).toBe("plate");
  });
});

describe("every tap on Home is one message in a new chat", () => {
  it.each([
    ["Chinese", "Show me the best Chinese dishes"],
    ["Add Rasmalai", "add D0004"],
    ["Open the menu of Kitchen R2", "Show the menu of Kitchen R2 [R2]"],
    ["Show my picks", "Show me the top rated dishes for my diet and allergies"],
    ["Get my usual", "My usual from Cafe 1, please"],
    [/Something spicy/, "Something spicy under ₹300"],
  ])("%s", async (button, message) => {
    const { sent, calls } = await open({ "GET /api/orders": [ORDER] });
    await screen.findByText("Your usual from Cafe 1?");
    await click(button);
    await waitFor(() => expect(sent).toEqual([message]));
    expect(where()).toBe("/chat");
    // Nothing on Home touches the cart or an order by itself.
    expect(calls.filter((c) => !c.key.startsWith("GET")).map((c) => c.key)).toEqual(["POST /api/genie/chat"]);
    expect(calls.find((c) => c.key === "POST /api/genie/chat")?.body.conversation_id ?? null).toBeNull();
  });

  it("a typed message starts a new chat and keeps the old one", async () => {
    const { sent } = await open();
    const box = () => screen.getByLabelText("Message to Genie");
    await userEvent.type(box(), "first{Enter}");
    await waitFor(() => expect(sent).toEqual(["first"]));
    await userEvent.click(screen.getByRole("link", { name: "Home" }));
    await userEvent.type(box(), "second{Enter}");
    await waitFor(() => expect(sent).toEqual(["first", "second"]));
    expect(screen.queryByText("first")).toBeNull();
    await userEvent.click(screen.getByRole("link", { name: "Home" }));
    await userEvent.click(screen.getByRole("button", { name: "first" }));
    expect(await screen.findByText("first")).toBeInTheDocument();
    expect(sent).toHaveLength(2); // opening a chat sends nothing
  });

  it("the voice banner opens the mic, fills the box and sends nothing", async () => {
    installFakeRecognition();
    const { sent } = await open();
    await click("Order by voice");
    expect(screen.getByRole("button", { name: "Speak your message" })).toHaveAttribute("aria-pressed", "true");
    act(() => FakeRecognition.last.hear("ek dosa"));
    expect(screen.getByLabelText("Message to Genie")).toHaveValue("ek dosa");
    expect(sent).toEqual([]);
    expect(where()).toBe("/home");
  });
});

describe("what Home says", () => {
  it("claims only what the tags show, and warns about an allergy nobody tags", async () => {
    await open({ "GET /api/me": { ...USER, other_allergens: ["sesame"] } });
    expect(screen.getByText(/Fits your vegetarian diet, no peanut in the tags/)).toBeInTheDocument();
    expect(screen.getByText(/do not tag sesame/)).toBeInTheDocument();
  });

  it("shows closed kitchens as closed, and no cuisine the city lacks", async () => {
    await open();
    expect(screen.getByRole("button", { name: "Open the menu of Kitchen R1" })).toHaveTextContent("Closed now · 10:00 to 23:00");
    expect(within(screen.getByRole("article", { name: "Masala Dosa" })).getByText("Closed now")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Biryani" })).toBeNull();
  });

  it("offers late kitchens only at night", async () => {
    vi.useFakeTimers({ toFake: ["Date"], now: new Date("2026-12-25T07:00:00Z") });
    await open();
    expect(screen.queryByText("Hungry at night?")).toBeNull();
    act(() => vi.setSystemTime(new Date("2026-12-25T17:00:00Z")));
    await userEvent.click(screen.getByRole("link", { name: "Orders" }));
    await userEvent.click(screen.getByRole("link", { name: "Home" }));
    expect(await screen.findByText("Hungry at night?")).toBeInTheDocument();
  });

  it("still lets the user ask when the kitchens cannot be loaded", async () => {
    const { calls } = fakeBackend({ routes: { "GET /api/restaurants": undefined } });
    renderApp("/home");
    await userEvent.click(await screen.findByRole("button", { name: "Load again" }));
    await waitFor(() => expect(calls.filter((c) => c.key === "GET /api/restaurants")).toHaveLength(2));
    expect(screen.getByLabelText("Message to Genie")).toBeEnabled();
  });
});

describe("banners", () => {
  it("the dots choose one, and moving by itself can be stopped", async () => {
    vi.useFakeTimers({ toFake: ["Date"], now: new Date("2026-12-25T07:00:00Z") }); // day: no late banner
    await open();
    await click("Show idea 2 of 2");
    expect(screen.getByRole("button", { name: "Show idea 2 of 2" })).toHaveAttribute("aria-current", "true");
    expect(screen.getByRole("button", { name: "Move ideas automatically" })).toBeInTheDocument(); // stopped
  });
});

describe("the tabs", () => {
  it("open every screen and mark the one that is open", async () => {
    fakeBackend();
    renderApp("/home");
    const nav = await screen.findByRole("navigation", { name: "Main" });
    for (const [name, path] of [["Genie", "/chat"], ["Orders", "/orders"], ["Profile", "/profile"], ["Home", "/home"]]) {
      await userEvent.click(within(screen.getByRole("navigation", { name: "Main" })).getByRole("link", { name }));
      expect(where()).toBe(path);
      const current = screen.getAllByRole("link", { current: "page" }).map((link) => link.textContent);
      expect(current).toEqual([name]);
    }
    expect(nav).not.toBeNull();
  });

  it("are not shown, and Home is not reachable, before login", async () => {
    fakeBackend();
    renderApp("/home", false);
    await waitFor(() => expect(where()).toBe("/login"));
    expect(screen.queryByRole("navigation", { name: "Main" })).toBeNull();
  });
});
