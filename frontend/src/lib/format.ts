import type { Order, OrderStatus } from "./api";

/** "Your usual": the restaurants of recent orders that were not cancelled. */
export function usualFrom(orders: Order[]): string[] {
  const names = orders.filter((o) => o.status !== "CANCELLED").map((o) => o.restaurant_name);
  return [...new Set(names)].slice(0, 2);
}

export const rupees = (amount: number | null | undefined) =>
  amount === null || amount === undefined ? "" : `₹${amount.toLocaleString("en-IN")}`;

export const STATUS_LABELS: Record<OrderStatus, string> = {
  PLACED: "Order placed",
  ACCEPTED: "Restaurant accepted",
  PREPARING: "Being prepared",
  OUT_FOR_DELIVERY: "Out for delivery",
  DELIVERED: "Delivered",
  CANCELLED: "Cancelled",
};

export const TOOL_LABELS: Record<string, string> = {
  search_restaurants: "Searched restaurants",
  get_menu: "Read a menu",
  add_to_cart: "Updated the cart",
  view_cart: "Checked the cart",
  preview_order: "Prepared a preview",
  place_order: "Placed the order",
  track_order: "Tracked the order",
  cancel_order: "Cancelled the order",
};

export const time = (iso: string) =>
  new Date(iso).toLocaleTimeString("en-IN", { hour: "numeric", minute: "2-digit" });

export const ACK_LABELS: Record<string, string> = {
  acknowledge_high_value: "above the large-order limit",
  acknowledge_over_budget: "over your budget",
};
