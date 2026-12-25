/**
 * The "results" event: the same cleaned data the model received from search_restaurants or
 * get_menu, turned into what the cards show. Cards are drawn from this structured data, never by
 * parsing Genie's text. Allergens here are the restaurant's tags plus the ones Twiggy infers
 * (for example fish in a fish fry), exactly as the backend checks them.
 */

export type VegType = "veg" | "egg" | "nonveg";

export interface DishView {
  id: string;
  name: string;
  vegType: VegType;
  spice: number;
  allergens: string[];
  price: number;
  rating: number | null;
  eta: number | null;
  restaurantId: string | null;
  restaurantName: string | null;
  cuisine: string | null;
}

export interface BlockedView {
  /** Genie's trimmed menu names blocked dishes without ids, so they cannot be added by mistake. */
  id: string | null;
  name: string;
  reasons: string[];
}

export interface RestaurantView {
  id: string;
  name: string;
  cuisine: string;
  rating: number | null;
  openNow: boolean | null;
  acceptingOrders: boolean | null;
  eta: number | null;
}

export interface ResultsView {
  tool: string;
  restaurants: RestaurantView[];
  dishes: DishView[];
  blocked: BlockedView[];
  hiddenUnsafe: number;
  noResults: string[] | null;
}

type Raw = Record<string, any>;

const num = (value: unknown): number | null => (typeof value === "number" && Number.isFinite(value) ? value : null);
const text = (value: unknown): string => (typeof value === "string" ? value : "");
const list = (value: unknown): Raw[] => (Array.isArray(value) ? value.filter((v) => v && typeof v === "object") : []);

/** Unknown values never become "veg": a dish shows the veg mark only when the data says veg. */
export function vegType(value: unknown): VegType {
  return value === "veg" || value === "egg" ? value : "nonveg";
}

function dish(raw: Raw, restaurant: Raw | null): DishView {
  return {
    id: text(raw.id),
    name: text(raw.name),
    vegType: vegType(raw.veg_type),
    spice: Math.max(0, Math.min(5, num(raw.spice_level) ?? 0)),
    allergens: Array.isArray(raw.allergens) ? raw.allergens.map(String) : [],
    price: num(raw.price) ?? 0,
    rating: num(raw.rating),
    eta: num(raw.eta_minutes),
    restaurantId: text(raw.restaurant_id) || text(restaurant?.id) || null,
    restaurantName: text(raw.restaurant_name) || text(restaurant?.name) || null,
    cuisine: text(restaurant?.cuisine) || null,
  };
}

function restaurant(raw: Raw, dishes: DishView[]): RestaurantView {
  const etas = dishes.map((d) => d.eta).filter((e): e is number => e !== null);
  return {
    id: text(raw.id),
    name: text(raw.name),
    cuisine: text(raw.cuisine),
    rating: num(raw.rating),
    openNow: typeof raw.open_now === "boolean" ? raw.open_now : typeof raw.is_open === "boolean" ? raw.is_open : null,
    acceptingOrders: typeof raw.accepting_orders === "boolean" ? raw.accepting_orders : null,
    eta: etas.length ? Math.min(...etas) : null,
  };
}

export function toResults(tool: string, data: unknown): ResultsView {
  const raw = (data && typeof data === "object" ? data : {}) as Raw;
  const view: ResultsView = { tool, restaurants: [], dishes: [], blocked: [], hiddenUnsafe: 0, noResults: null };
  if (tool === "search_restaurants") {
    for (const r of list(raw.restaurants)) {
      const dishes = list(r.dishes).map((d) => dish(d, r));
      view.restaurants.push(restaurant(r, dishes));
      view.dishes.push(...dishes);
    }
    view.hiddenUnsafe = num(raw.hidden_unsafe_dishes) ?? 0;
    const reason = raw.no_results_reason as Raw | undefined;
    if (reason && Array.isArray(reason.blocking_filters)) view.noResults = reason.blocking_filters.map(String);
  } else if (tool === "get_menu") {
    const r = (raw.restaurant ?? {}) as Raw;
    const all = list(raw.dishes);
    const allowed = all.filter((d) => d.allowed !== false).map((d) => dish(d, r));
    view.restaurants.push(restaurant(r, allowed));
    view.dishes = allowed;
    const reasons = (value: unknown) => (Array.isArray(value) ? value.map((r) => friendlyReason(String(r))) : []);
    if (Array.isArray(raw.blocked)) {
      // Genie's trimmed menu: "dishes" are the allowed ones, "blocked" names the others.
      view.blocked = list(raw.blocked).map((d) => ({ id: null, name: text(d.name), reasons: reasons(d.reasons) }));
    } else {
      // The full menu, as the REST API and older backends send it.
      view.blocked = all
        .filter((d) => d.allowed === false)
        .map((d) => ({ id: text(d.id), name: text(d.name), reasons: reasons(d.blocked_reasons) }));
    }
  }
  return view;
}

/**
 * The backend writes reasons for the model ("X contains dairy, which the user is allergic to").
 * The screen says the same thing to the user: "Contains dairy". Unknown wording is shown as is.
 */
export function friendlyReason(reason: string): string {
  const allergy = /\bcontains (.+), which the user is allergic to\.?$/i.exec(reason);
  if (allergy) return `Contains ${allergy[1]}`;
  const byName = /\bmay contain (.+), judging by its name\b/i.exec(reason); // an allergy restaurants do not tag
  if (byName) return `May contain ${byName[1]} (going by its name)`;
  const diet = /\bdoes not fit the user's (\w+) diet\.?$/i.exec(reason);
  if (diet) return `Not for your ${diet[1] === "nonveg" ? "non-veg" : diet[1]} diet`;
  return reason;
}

/** The message an "Add" button sends. Genie and its code still decide what happens. */
export const addMessage = (dishId: string) => `add ${dishId}`;

/** The message a restaurant chip sends. Genie's code opens the menu itself, without the model. */
export const menuMessage = (restaurant: RestaurantView) =>
  `Show the menu of ${restaurant.name.replace(/[[\]]/g, "")} [${restaurant.id}]`;

/** A cuisine's emoji, and the gradient behind its drawing (components/FoodArt.tsx). */
const ART: [RegExp, string, string][] = [
  [/biryani|mughlai|hyderabadi/i, "🍛", "linear-gradient(135deg,#ffe7b8,#ffb347)"],
  [/south|dosa|udupi|kerala|chettinad/i, "🥞", "linear-gradient(135deg,#d9f5dd,#8fd6a0)"],
  [/north|punjabi|tandoor|mughal/i, "🍲", "linear-gradient(135deg,#ffeebf,#ffbf4d)"],
  [/chinese|asian|thai|momo|noodle/i, "🍜", "linear-gradient(135deg,#ffe0dc,#ff9d8f)"],
  [/seafood|fish|coastal/i, "🦐", "linear-gradient(135deg,#d6f3fb,#7ccbe4)"],
  [/dessert|sweet|bakery|cake|ice/i, "🍨", "linear-gradient(135deg,#ffe0ec,#ff9fc2)"],
  [/street|chaat|snack|mumbai/i, "🥙", "linear-gradient(135deg,#e7e2ff,#b5a8f5)"],
  [/healthy|salad|bowl/i, "🥗", "linear-gradient(135deg,#ecf8c9,#b5dc6a)"],
  [/cafe|coffee|beverage|juice/i, "☕", "linear-gradient(135deg,#f3e6da,#c69c72)"],
];
export function cuisineArt(cuisine: string | null): { emoji: string; background: string } {
  for (const [pattern, emoji, background] of ART) if (cuisine && pattern.test(cuisine)) return { emoji, background };
  return { emoji: "🍽️", background: "linear-gradient(135deg,#fff1e6,#f4b183)" };
}

export const ALLERGEN_NOTE = "Allergen info comes from restaurant tags.";
