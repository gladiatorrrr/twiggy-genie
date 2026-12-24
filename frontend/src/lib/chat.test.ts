import type { SSEEvent } from "./sse";
import type { User } from "./api";
import {
  cartCount,
  chatReducer,
  describeRules,
  initialChat,
  pickedDishes,
  profileDiffers,
  shortArgs,
  type Action,
  type ChatState,
} from "./chat";

const ev = (event: string, data: object): Action => ({ type: "event", event: { event, data: JSON.stringify(data) } as SSEEvent });

const run = (...actions: Action[]): ChatState => actions.reduce(chatReducer, initialChat);
const send = (text = "dosa"): Action => ({ type: "send", text, turnId: text });

const PREVIEW = {
  confirmation_id: "conf-1", total: 343, items: ["1 x Mysore Masala Dosa [D0001]"], restaurant: "Dosa Point",
  delivery_address: "City centre, Bengaluru", eta_minutes: 32, required_acknowledgements: [], warnings: [],
  expires_at: null,
}; // prettier-ignore

describe("chatReducer", () => {
  it("streams text into one bubble and remembers the conversation", () => {
    const state = run(send(), ev("start", { conversation_id: "c1", turn: 1 }), ev("text", { delta: "Hel" }), ev("text", { delta: "lo" }));
    expect(state.conversationId).toBe("c1");
    expect(state.busy).toBe(true);
    expect(state.turns[0].blocks).toEqual([{ kind: "text", text: "Hello" }]);
  });

  it("pairs each tool result with its call by id", () => {
    const state = run(
      send(),
      ev("tool_call", { id: "1.1", name: "search_restaurants", args: { query: "dosa" } }),
      ev("tool_call", { id: "1.2", name: "add_to_cart", args: { dish_id: "D1456" } }),
      ev("tool_result", { id: "1.2", name: "add_to_cart", ok: false, summary: "ALLERGEN_BLOCKED: egg", code: "ALLERGEN_BLOCKED" }),
      ev("tool_result", { id: "1.1", name: "search_restaurants", ok: true, summary: "3 restaurants" }),
    );
    const block = state.turns[0].blocks[0];
    expect(block.kind).toBe("tools");
    if (block.kind !== "tools") return;
    expect(block.tools.map((t) => [t.id, t.status, t.code])).toEqual([
      ["1.1", "ok", null],
      ["1.2", "error", "ALLERGEN_BLOCKED"],
    ]);
  });

  it("shows a call the gate blocked as blocked", () => {
    const state = run(
      send("place it"),
      ev("tool_call", { id: "1.1", name: "place_order", args: { confirmation_id: "x" } }),
      ev("tool_result", { id: "1.1", name: "place_order", ok: false, blocked: true, summary: "Blocked: not an explicit yes" }),
    );
    const block = state.turns[0].blocks[0];
    expect(block.kind === "tools" && block.tools[0].status).toBe("blocked");
  });

  it("updates the cart from cart events", () => {
    const state = run(send(), ev("cart", { items: [{ dish: { id: "D0001", name: "Dosa", price: 343 }, quantity: 2, line_total: 686 }], total: 686 }));
    expect(state.cart?.total).toBe(686);
    expect(cartCount(state.cart)).toBe(2);
  });

  it("makes the newest preview the one Confirm works on", () => {
    const state = run(send(), ev("preview", PREVIEW), ev("preview", { ...PREVIEW, confirmation_id: "conf-2" }));
    expect(state.activePreview).toBe("conf-2");
  });

  it("turns the preview off when the cart changes after it", () => {
    const state = run(
      send(), ev("preview", PREVIEW), ev("done", {}),
      send("make it two"),
      ev("tool_call", { id: "2.1", name: "add_to_cart", args: {} }),
      ev("tool_result", { id: "2.1", name: "add_to_cart", ok: true, summary: "1 items" }),
    ); // prettier-ignore
    expect(state.activePreview).toBeNull();
  });

  it("keeps the preview when a cart change was refused", () => {
    const state = run(send(), ev("preview", PREVIEW),
      ev("tool_call", { id: "1.1", name: "add_to_cart", args: {} }),
      ev("tool_result", { id: "1.1", name: "add_to_cart", ok: false, summary: "no" })); // prettier-ignore
    expect(state.activePreview).toBe("conf-1");
  });

  it("shows the large-order question as its own card and moves Confirm there", () => {
    const confirm = { confirmation_id: "conf-1", total: 4500, required_acknowledgements: ["acknowledge_high_value", "acknowledge_over_budget"], high_value_limit: 2000, budget: 400 };
    const state = run(send(), ev("preview", PREVIEW), ev("done", {}), send("yes"), ev("confirm_needed", confirm), ev("text", { delta: "One more check" }));
    expect(state.activeConfirm).toBe("conf-1");
    expect(state.activePreview).toBeNull();
    expect(state.turns[1].blocks[0]).toEqual({ kind: "confirm", confirm });
  });

  it("empties the cart and turns off every Confirm when the order is placed", () => {
    const state = run(
      send(), ev("cart", { items: [{ dish: { id: "D0001", name: "Dosa", price: 343 }, quantity: 1, line_total: 343 }], total: 343 }),
      ev("preview", PREVIEW), ev("done", {}), send("yes"),
      ev("order_placed", { order_id: "o1", status: "PLACED", total: 343, eta_minutes: 32, restaurant_name: "Dosa Point" }),
    ); // prettier-ignore
    expect(cartCount(state.cart)).toBe(0);
    expect(state.activePreview).toBeNull();
    expect(state.turns[1].blocks[0].kind).toBe("order");
  });

  it("frees the input after a busy error, with a retry", () => {
    const state = run(send(), ev("start", { conversation_id: "c1" }), ev("error", { code: "GENIE_BUSY", message: "busy" }), ev("done", {}));
    expect(state.busy).toBe(false);
    const block = state.turns[0].blocks[0];
    expect(block.kind === "error" && block.error).toMatchObject({ code: "GENIE_BUSY", retryable: true });
    expect(block.kind === "error" && block.error.message).toMatch(/Genie is busy/);
  });

  it("shows a refused request (before any stream) and frees the input", () => {
    const state = run(send(), { type: "fail", code: "RATE_LIMITED", message: "Too many messages", retryAfter: 60 });
    expect(state.busy).toBe(false);
    expect(state.turns[0].done).toBe(true);
    const block = state.turns[0].blocks[0];
    expect(block.kind === "error" && block.error).toMatchObject({ code: "RATE_LIMITED", retryAfter: 60, retryable: true });
  });

  it("starts a new conversation when the old one is gone", () => {
    const state = run(send(), ev("start", { conversation_id: "c1" }), ev("done", {}), send("hi"), { type: "fail", code: "CONVERSATION_NOT_FOUND", message: "" });
    expect(state.conversationId).toBeNull();
  });

  it("reports a stream cut off before done", () => {
    const state = run(send(), ev("text", { delta: "Let me" }), { type: "ended" });
    expect(state.busy).toBe(false);
    expect(state.turns[0].blocks.at(-1)).toMatchObject({ kind: "error", error: { code: "NETWORK_ERROR" } });
  });

  it("does nothing more when a finished stream ends", () => {
    const state = run(send(), ev("done", {}), { type: "ended" });
    expect(state.turns[0].blocks).toEqual([]);
  });

  it("keeps the cart but forgets the chat on New chat", () => {
    const state = run(send(), ev("start", { conversation_id: "c1" }), ev("cart", { total: 1, items: [] }), { type: "reset" });
    expect(state).toEqual({ ...initialChat, cart: { total: 1, items: [] } });
  });

  it("ignores events it does not know", () => {
    const before = run(send());
    expect(chatReducer(before, ev("future_event", {}))).toBe(before);
  });
});

describe("shortArgs", () => {
  it("shows arguments on one line, cut to fit", () => {
    expect(shortArgs({ query: "dosa", max_price: 300 })).toBe('query: "dosa", max_price: 300');
    expect(shortArgs({ query: "x".repeat(200) }).length).toBe(90);
    expect(shortArgs(undefined)).toBe("");
  });
});

describe("chat rules", () => {
  it("shows the rules Genie's code found, and the offer to save them", () => {
    const state = run(
      send("I'm allergic to milk"),
      ev("chat_rules", { allergens: ["dairy"], other_allergens: ["sesame"], diet: "veg" }),
      ev("save_offer", { allergens: ["dairy", "sesame"] }),
    );
    expect(describeRules(state.chatRules)).toBe("no dairy, sesame · veg only");
    expect(state.turns[0].blocks[0]).toEqual({ kind: "save_offer", allergens: ["dairy", "sesame"] });
  });

  it("marks allergies saved and asks the page to reload the profile", () => {
    const state = run(send("save it"), ev("profile_updated", { allergens: ["dairy"], other_allergens: ["sesame"] }));
    expect(state.saved).toEqual(["dairy", "sesame"]);
    expect(state.profileVersion).toBe(1);
  });

  it("forgets the rules on New chat, like the server does", () => {
    const state = run(send(), ev("chat_rules", { allergens: ["egg"], other_allergens: [], diet: null }), { type: "reset" });
    expect(state.chatRules).toBeNull();
    expect(describeRules(null)).toBe("");
  });

  it("shows a total limit stated in the chat in the badge", () => {
    const state = run(send("dinner under 350"), ev("chat_rules", { allergens: ["dairy"], other_allergens: [], diet: "veg", max_total: 350 }));
    expect(describeRules(state.chatRules)).toBe("no dairy · veg only · total ≤ ₹350");
    expect(describeRules({ allergens: [], other_allergens: [], diet: null, max_total: 300 })).toBe("total ≤ ₹300");
    expect(describeRules({ allergens: [], other_allergens: [], diet: null, max_total: null })).toBe("");
  });
});

describe("profile used by a turn (C24)", () => {
  const user: User = {
    id: "u", email: "e", name: "n", diet: "veg", allergens: ["peanut"], other_allergens: ["kiwi"],
    default_budget: null, city: "Mumbai", address_line: "a", is_guest: false, is_eval_user: false,
  };
  const same = { diet: "veg", allergens: ["peanut"], other_allergens: ["kiwi"], city: "Mumbai", budget: null };

  it("keeps the profile each turn's start event carries", () => {
    const state = run(ev("start", { conversation_id: "c", turn: 2, profile: same }));
    expect(state.turnProfile).toEqual(same);
  });

  it("tells when the header is behind the profile Genie used", () => {
    expect(profileDiffers(user, same)).toBe(false);
    expect(profileDiffers(user, { ...same, allergens: ["kiwi"], other_allergens: ["peanut"] })).toBe(false);
    expect(profileDiffers(user, { ...same, diet: "nonveg" })).toBe(true);
    expect(profileDiffers(user, { ...same, city: "Pune" })).toBe(true);
    expect(profileDiffers(user, { ...same, allergens: [] })).toBe(true);
    expect(profileDiffers(user, { ...same, budget: 500 })).toBe(true);
  });
});

describe("why Genie could not answer", () => {
  it("a used-up daily quota keeps the server's words and offers no retry", () => {
    const state = run(
      send(),
      ev("start", { conversation_id: "c1" }),
      ev("error", { code: "GENIE_QUOTA_EXHAUSTED", message: "Genie has used up today's AI quota.", retry_after: 5400 }),
      ev("done", {}),
    );
    const block = state.turns[0].blocks.at(-1)!;
    expect(block.kind === "error" && block.error).toMatchObject({
      code: "GENIE_QUOTA_EXHAUSTED", message: "Genie has used up today's AI quota.", retryable: false,
    }); // prettier-ignore
  });

  it("a short busy wait is retryable after the server's wait", () => {
    const state = run(send(), ev("start", {}), ev("error", { code: "GENIE_BUSY", message: "busy", retry_after: 16 }), ev("done", {}));
    const block = state.turns[0].blocks.at(-1)!;
    expect(block.kind === "error" && block.error).toMatchObject({ code: "GENIE_BUSY", retryable: true, retryAfter: 16 });
  });
});

describe("pickedDishes", () => {
  const add = (id: string, args: object, result: object = { ok: true }) => [
    ev("tool_call", { id, name: "add_to_cart", args }),
    ev("tool_result", { id, name: "add_to_cart", ...result }),
  ];
  const picks = (...actions: Action[]) => pickedDishes(run(send(), ...actions).turns.at(-1)!);

  it("is what Genie added or previewed in the turn", () => {
    expect(picks(...add("1.1", { dish_id: "D1216", quantity: 1 }))).toEqual(["D1216"]);
    expect(picks(ev("preview", PREVIEW))).toEqual(["D0001"]);
    expect(picks(...add("1.1", { dish_id: "D0001" }), ev("preview", PREVIEW))).toEqual(["D0001"]);
  });

  it("leaves out a refused add, a removed dish, a search, and earlier turns", () => {
    expect(picks(...add("1.1", { dish_id: "D1216" }, { ok: false, blocked: true, code: "DISH_NOT_SHOWN" }))).toEqual([]);
    expect(picks(...add("1.1", { dish_id: "D1216" }), ...add("1.2", { dish_id: "D1216", quantity: 0, mode: "set" }))).toEqual([]);
    expect(picks(ev("tool_call", { id: "1.1", name: "search_restaurants", args: { query: "dosa" } }))).toEqual([]);
    expect(picks(...add("1.1", { dish_id: "D1216" }), ev("done", {}), send("thanks"))).toEqual([]);
  });
});
