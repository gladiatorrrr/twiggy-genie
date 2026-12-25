import { useEffect, useState } from "react";
import { Link } from "react-router";
import { ChevronRight } from "lucide-react";

import { BackButton } from "../components/BackButton";
import { TopBar } from "../components/TopBar";
import { api, ApiError, type Order } from "../lib/api";
import { rupees, STATUS_LABELS } from "../lib/format";

const placedOn = (iso: string) =>
  new Date(iso).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });

/** The user's orders, newest first. Each opens its tracking page. */
export function Orders() {
  const [orders, setOrders] = useState<Order[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let current = true;
    setError(null);
    api.orders(50).then(
      (list) => current && setOrders(list),
      (failure) => current && setError(failure instanceof ApiError ? failure.message : "Could not load your orders."),
    );
    return () => {
      current = false;
    };
  }, [attempt]);

  return (
    <div className="app">
      <TopBar />
      <main className="page" aria-label="Your orders">
        <BackButton to="/chat" />
        <h1 className="page-title">Your orders</h1>
        {error ? (
          <div className="note note-error" role="alert">
            <p>{error}</p>
            <button type="button" className="button small" onClick={() => setAttempt(attempt + 1)}>
              Try again
            </button>
          </div>
        ) : orders === null ? (
          <div className="skeleton-stack" aria-busy="true" aria-label="Loading your orders">
            <span className="skeleton" />
            <span className="skeleton" />
          </div>
        ) : orders.length === 0 ? (
          <p className="muted">
            No orders yet. <Link to="/chat">Ask Genie for something to eat</Link>.
          </p>
        ) : (
          <ul className="order-list">
            {orders.map((order) => (
              <li key={order.id}>
                <Link to={`/orders/${order.id}`} className="order-row">
                  <span>
                    <strong>{order.restaurant_name}</strong>
                    <small>{order.items.map((item) => `${item.quantity} × ${item.name}`).join(", ")}</small>
                    <small>
                      {placedOn(order.placed_at)} · {STATUS_LABELS[order.status] ?? order.status}
                    </small>
                  </span>
                  <strong className="price">{rupees(order.total)}</strong>
                  <ChevronRight size={16} aria-hidden="true" />
                </Link>
              </li>
            ))}
          </ul>
        )}
      </main>
    </div>
  );
}
