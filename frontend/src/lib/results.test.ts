import { chatReducer, initialChat } from "./chat";
import { addMessage, friendlyReason, toResults, vegType } from "./results";

const SEARCH = {
  city: "Delhi", total_restaurants: 1, hidden_unsafe_dishes: 7,
  restaurants: [{ id: "R015", name: "Coastal 15", cuisine: "Seafood", rating: 4.2, open_now: true, dishes: [
    { id: "D0352", name: "Fish Fry", veg_type: "nonveg", spice_level: 3, allergens: ["fish"], price: 320, rating: 4.5, eta_minutes: 38 },
    { id: "D0353", name: "Egg Curry", veg_type: "egg", spice_level: 2, allergens: ["egg"], price: 210, rating: 4.1, eta_minutes: 41 },
    { id: "D0354", name: "Dal", veg_type: "veg", spice_level: 0, allergens: [], price: 150, rating: 3.9, eta_minutes: 30 },
  ] }],
}; // prettier-ignore

describe("toResults", () => {
  it("turns a search into restaurants and dishes with the restaurant's name and cuisine", () => {
    const view = toResults("search_restaurants", SEARCH);
    expect(view.restaurants).toEqual([
      { id: "R015", name: "Coastal 15", cuisine: "Seafood", rating: 4.2, openNow: true, acceptingOrders: null, eta: 30 },
    ]);
    expect(view.dishes.map((d) => [d.id, d.vegType, d.restaurantName, d.cuisine])).toEqual([
      ["D0352", "nonveg", "Coastal 15", "Seafood"],
      ["D0353", "egg", "Coastal 15", "Seafood"],
      ["D0354", "veg", "Coastal 15", "Seafood"],
    ]);
    expect(view.dishes[0].allergens).toEqual(["fish"]); // inferred allergens come through as sent
    expect(view.hiddenUnsafe).toBe(7);
  });

  it("splits a menu into allowed dishes and blocked ones with readable reasons", () => {
    const view = toResults("get_menu", {
      restaurant: { id: "R019", name: "Royal Co 19", cuisine: "Chinese", rating: 4.4, open_now: true, is_open: true, accepting_orders: false },
      dishes: [
        { id: "D1", name: "Veg Noodles", veg_type: "veg", allowed: true, restaurant_name: "Royal Co 19", price: 200, allergens: ["gluten"] },
        { id: "D2", name: "Chilli Paneer", allowed: false, blocked_reasons: ["Chilli Paneer contains dairy, which the user is allergic to"] },
      ],
    });
    expect(view.dishes.map((d) => d.id)).toEqual(["D1"]);
    expect(view.blocked).toEqual([{ id: "D2", name: "Chilli Paneer", reasons: ["Contains dairy"] }]);
    expect(view.restaurants[0].acceptingOrders).toBe(false);
  });

  it("reads Genie's trimmed menu: allowed dishes, and blocked ones by name with reasons", () => {
    const view = toResults("get_menu", {
      restaurant: { id: "R019", name: "Royal Co 19", cuisine: "Chinese", rating: 4.4, open_now: true },
      dishes: [{ id: "D1", name: "Veg Noodles", veg_type: "veg", price: 200, allergens: ["gluten"] }],
      blocked: [
        { name: "Chilli Paneer", reasons: ["contains dairy, which the user is allergic to"] },
        { name: "Chicken 65", reasons: ["does not fit the user's veg diet"] },
      ],
    });
    expect(view.dishes.map((d) => [d.id, d.restaurantName, d.cuisine])).toEqual([["D1", "Royal Co 19", "Chinese"]]);
    expect(view.blocked).toEqual([
      { id: null, name: "Chilli Paneer", reasons: ["Contains dairy"] },
      { id: null, name: "Chicken 65", reasons: ["Not for your veg diet"] },
    ]);
  });

  it("never treats unknown or missing data as veg", () => {
    expect(vegType(undefined)).toBe("nonveg");
    expect(vegType("vegan?")).toBe("nonveg");
    expect(vegType("egg")).toBe("egg");
    expect(toResults("search_restaurants", null).dishes).toEqual([]);
  });

  it("states no-results filters, and other tools give nothing", () => {
    expect(toResults("search_restaurants", { no_results_reason: { blocking_filters: ["query"] } }).noResults).toEqual(["query"]);
    expect(toResults("view_cart", SEARCH).dishes).toEqual([]);
  });
});

it("rewrites the backend's reasons for people, and keeps unknown wording", () => {
  expect(
    friendlyReason("may contain potato, judging by its name; the user is allergic to it and restaurants do not tag it"),
  ).toBe("May contain potato (going by its name)");
  expect(friendlyReason("Kung Pao contains peanut, soy, which the user is allergic to")).toBe("Contains peanut, soy");
  expect(friendlyReason("Mutton Biryani does not fit the user's veg diet")).toBe("Not for your veg diet");
  expect(friendlyReason("Something else")).toBe("Something else");
});

it("Add sends a chat message naming the dish id", () => {
  expect(addMessage("D0464")).toBe("add D0464");
});

it("a results event adds a results block to the turn", () => {
  const sent = chatReducer(initialChat, { type: "send", text: "fish", turnId: "t1" });
  const next = chatReducer(sent, {
    type: "event",
    event: { event: "results", data: JSON.stringify({ id: "1.1", tool: "search_restaurants", data: SEARCH }) },
  });
  const block = next.turns[0].blocks[0];
  expect(block.kind).toBe("results");
  if (block.kind === "results") expect(block.results.dishes).toHaveLength(3);
});
