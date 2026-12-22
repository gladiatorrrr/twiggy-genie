/**
 * Talking to the Twiggy backend.
 *
 * The token is kept in localStorage and sent as "Authorization: Bearer". No cookies, so the app
 * works across domains and in incognito windows, where third-party cookies are blocked. The cost:
 * a script injected into this page could read the token (XSS). React escapes everything we render,
 * and this is a demo; production would use an httpOnly cookie instead. See docs/DECISIONS.md.
 */

import { readEvents, type SSEEvent } from "./sse";

export const API_URL = (import.meta.env.VITE_API_URL ?? "").replace(/\/+$/, "");
const TOKEN_KEY = "twiggy-genie-token";

export const DIETS = ["veg", "jain", "eggetarian", "nonveg"] as const;
export type Diet = (typeof DIETS)[number];
export const DIET_LABELS: Record<Diet, string> = {
  veg: "Vegetarian",
  jain: "Jain",
  eggetarian: "Eggetarian",
  nonveg: "Non-veg",
};
export const ALLERGENS = [
  "peanut", "tree_nut", "dairy", "egg", "gluten", "soy", "shellfish", "fish",
] as const; // prettier-ignore
export const ALLERGEN_LABELS: Record<string, string> = {
  peanut: "Peanut",
  tree_nut: "Tree nuts",
  dairy: "Dairy",
  egg: "Egg",
  gluten: "Gluten",
  soy: "Soy",
  shellfish: "Shellfish",
  fish: "Fish",
};
export const CITIES = ["Bengaluru", "Chennai", "Delhi", "Hyderabad", "Mumbai", "Pune"] as const;

export interface User {
  id: string;
  email: string;
  name: string;
  diet: Diet;
  allergens: string[];
  other_allergens: string[];
  default_budget: number | null;
  city: string;
  address_line: string;
  is_guest: boolean;
  is_eval_user: boolean;
}

export interface Notice {
  code: string;
  message: string;
}

export interface CartLine {
  dish: { id: string; name: string; price: number; veg_type?: string; spice_level?: number };
  quantity: number;
  line_total: number;
}

/** GET /api/cart, or Genie's cart event (the same shape, with empty fields left out). */
export interface Cart {
  restaurant?: { id: string; name: string } | null;
  items?: CartLine[];
  total?: number;
  eta_minutes?: number | null;
  warnings?: Notice[];
  over_budget?: boolean;
  high_value?: boolean;
  default_budget?: number | null;
}

export interface TimelineStep {
  status: OrderStatus;
  at: string;
  reached: boolean;
}

export type OrderStatus =
  | "PLACED"
  | "ACCEPTED"
  | "PREPARING"
  | "OUT_FOR_DELIVERY"
  | "DELIVERED"
  | "CANCELLED";

export interface Order {
  id: string;
  status: OrderStatus;
  restaurant_id: string;
  restaurant_name: string;
  items: { dish_id: string; name: string; quantity: number; line_total: number }[];
  total: number;
  delivery_address: string;
  eta_minutes: number;
  placed_at: string;
  estimated_delivery_at: string | null;
  can_cancel: boolean;
  timeline?: TimelineStep[];
}

/** Every backend error has this shape (see the README's error table). */
export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
    public details: Record<string, unknown> = {},
  ) {
    super(message);
  }

  get retryAfterSeconds(): number | null {
    const value = this.details.retry_after_seconds;
    return typeof value === "number" ? value : null;
  }
}

export const NETWORK_ERROR = "NETWORK_ERROR";

export function getToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_KEY);
  } catch {
    return null; // storage blocked: behave as signed out
  }
}

/** "expired": a 401 cleared it, so the user is told to sign in again. */
export type TokenChange = "signin" | "signout" | "expired";

export function setToken(token: string | null, reason: TokenChange = token ? "signin" : "signout"): void {
  try {
    if (token) localStorage.setItem(TOKEN_KEY, token);
    else localStorage.removeItem(TOKEN_KEY);
  } catch {
    // storage blocked: nothing was saved
  }
  window.dispatchEvent(new CustomEvent("twiggy-auth", { detail: reason }));
}

async function toApiError(response: Response): Promise<ApiError> {
  try {
    const body = await response.json();
    return new ApiError(response.status, body.code ?? "ERROR", body.message ?? "Something went wrong.", body.details ?? {});
  } catch {
    return new ApiError(response.status, "ERROR", `The server answered ${response.status}.`);
  }
}

async function send(path: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers);
  const token = getToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (init.body) headers.set("Content-Type", "application/json");
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, { ...init, headers });
  } catch (error) {
    if ((error as Error).name === "AbortError") throw error;
    throw new ApiError(0, NETWORK_ERROR, "Could not reach Twiggy. Check your connection and try again.");
  }
  if (response.status === 401 && token) setToken(null, "expired"); // expired or revoked: sign out
  if (!response.ok) throw await toApiError(response);
  return response;
}

export async function request<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  const response = await send(path, { method, body: body === undefined ? undefined : JSON.stringify(body) });
  return (await response.json()) as T;
}

/** Open an event stream. Errors before the stream starts are thrown as ApiError. */
export async function* stream(path: string, init: RequestInit = {}): AsyncGenerator<SSEEvent> {
  const response = await send(path, { ...init, headers: { Accept: "text/event-stream" } });
  if (!response.body) throw new ApiError(0, NETWORK_ERROR, "The server sent no stream.");
  try {
    yield* readEvents(response.body);
  } catch (error) {
    if ((error as Error).name === "AbortError") throw error;
    throw new ApiError(0, NETWORK_ERROR, "The connection dropped.");
  }
}

export interface GuestProfile {
  diet: Diet;
  allergens: string[];
  city: string;
  budget: number;
}

export const api = {
  login: (email: string, password: string) =>
    request<{ access_token: string }>("/api/auth/login", "POST", { email, password }),
  signup: (body: { email: string; password: string; name: string; diet: Diet; city: string }) =>
    request<{ access_token: string }>("/api/auth/signup", "POST", body),
  guest: (body: GuestProfile) => request<{ access_token: string }>("/api/auth/guest", "POST", body),
  me: () => request<User>("/api/me"),
  updateMe: (body: Partial<Omit<User, "default_budget">> & { default_budget?: number | null }) =>
    request<User>("/api/me", "PATCH", body),
  cart: () => request<Cart>("/api/cart"),
  orders: (limit = 10) => request<Order[]>(`/api/orders?limit=${limit}`),
};
