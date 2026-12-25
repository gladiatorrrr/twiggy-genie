/** The home screen's data: one call to the existing search API, no model. */
import { request } from "./api";
import { toResults, type DishView, type RestaurantView } from "./results";

export interface NearbyRestaurant extends RestaurantView {
  distanceKm: number | null;
  openHours: string | null;
}

export interface HomeFood {
  /** Best rated first, one per kitchen, open kitchens before closed ones. */
  spotlight: (DishView & { closed: boolean })[];
  /** Open first, then nearest. */
  nearby: NearbyRestaurant[];
  /** Only cuisines this city has something for. */
  cuisines: string[];
  /** A kitchen that closes after midnight is open now. */
  lateOpen: boolean;
}

/** The search already leaves out every dish that breaks the user's diet or allergies. */
export const loadHome = () => request<unknown>("/api/restaurants?sort=rating&limit=20").then(toHome);

const SPOTLIGHT = 10;
export const CUISINES: Record<string, string> = {
  Biryani: "Show me the best biryani",
  "South Indian": "Show me the best South Indian dishes",
  Chinese: "Show me the best Chinese dishes",
  "Street Food": "Show me the best street food",
  "North Indian": "Show me the best North Indian dishes",
  Healthy: "Show me the best healthy dishes",
  Seafood: "Show me the best seafood",
  Desserts: "Show me the best desserts",
};

export function toHome(data: unknown): HomeFood {
  const { restaurants, dishes } = toResults("search_restaurants", data);
  const raw = ((data as { restaurants?: Record<string, unknown>[] } | null)?.restaurants ?? []) as Record<string, unknown>[];
  const nearby = restaurants.map((r, i): NearbyRestaurant => {
    const { distance_km: km, open_hours: hours } = raw[i] ?? {};
    return { ...r, distanceKm: typeof km === "number" ? km : null, openHours: typeof hours === "string" ? hours : null };
  });
  const closed = new Set(nearby.filter((r) => r.openNow === false).map((r) => r.id));
  const best = new Map<string | null, DishView>();
  for (const dish of dishes) {
    const other = best.get(dish.restaurantId);
    if (!other || (dish.rating ?? 0) > (other.rating ?? 0)) best.set(dish.restaurantId, dish);
  }
  return {
    spotlight: [...best.values()]
      .map((dish) => ({ ...dish, closed: closed.has(dish.restaurantId ?? "") }))
      .sort((a, b) => Number(a.closed) - Number(b.closed) || (b.rating ?? 0) - (a.rating ?? 0))
      .slice(0, SPOTLIGHT),
    nearby: [...nearby].sort(
      (a, b) => Number(closed.has(a.id)) - Number(closed.has(b.id)) || (a.distanceKm ?? 999) - (b.distanceKm ?? 999),
    ),
    cuisines: Object.keys(CUISINES).filter((name) => nearby.some((r) => r.cuisine === name)),
    lateOpen: nearby.some((r) => {
      const [from, to] = (r.openHours ?? "").split("-");
      return r.openNow === true && Boolean(to) && to < from;
    }),
  };
}

/** Night in India, where every kitchen is: 21:00 to 04:59. */
export function isNight(now = new Date()): boolean {
  const hour = Number(new Intl.DateTimeFormat("en-GB", { hour: "2-digit", hourCycle: "h23", timeZone: "Asia/Kolkata" }).format(now));
  return hour >= 21 || hour < 5;
}
