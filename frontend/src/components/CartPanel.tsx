import { Clock, ShoppingBag, Store, TriangleAlert, X } from "lucide-react";

import type { Cart } from "../lib/api";
import { rupees } from "../lib/format";
import { FoodMark } from "./Food";

export const PREVIEW_MESSAGE = "Show me the order preview";

/** How much of the budget the cart uses: green, then amber once over. */
export function budgetUse(total: number, budget: number | null | undefined): { percent: number; over: boolean } | null {
  if (!budget || budget <= 0) return null;
  return { percent: Math.min(100, Math.round((total / budget) * 100)), over: total > budget };
}

export function CartPanel({
  cart,
  busy = false,
  onClose,
  onSend,
}: {
  cart: Cart | null;
  busy?: boolean;
  onClose?: () => void;
  onSend?: (text: string) => void;
}) {
  const items = cart?.items ?? [];
  const total = cart?.total ?? 0;
  const budget = budgetUse(total, cart?.default_budget);
  return (
    <aside className="cart" aria-label="Your cart">
      <div className="sheet-handle" aria-hidden="true" />
      <div className="cart-head">
        <h2>
          <ShoppingBag size={18} aria-hidden="true" /> Your cart
        </h2>
        {onClose && (
          <button type="button" className="icon-button cart-close" aria-label="Close cart" onClick={onClose}>
            <X size={18} aria-hidden="true" />
          </button>
        )}
      </div>
      {cart === null ? (
        <div className="skeleton-stack" aria-busy="true" aria-label="Loading cart">
          <span className="skeleton" />
          <span className="skeleton" />
          <span className="skeleton short" />
        </div>
      ) : items.length === 0 ? (
        <div className="cart-empty">
          <span className="empty-icon" aria-hidden="true">
            🛍️
          </span>
          <p>Your cart is empty.</p>
          <p className="muted small">Ask Genie for a dish, or tap Add on one it finds.</p>
        </div>
      ) : (
        <>
          <div className="cart-scroll">
            {cart.restaurant && (
              <p className="cart-restaurant">
                <Store size={15} aria-hidden="true" /> {cart.restaurant.name}
              </p>
            )}
            <ul className="cart-lines">
              {items.map((line) => (
                <li key={line.dish.id}>
                  <FoodMark type={line.dish.veg_type} size={12} />
                  <span className="cart-dish">
                    {line.dish.name}
                    <small>
                      {line.quantity} × {rupees(line.dish.price)}
                    </small>
                  </span>
                  <span className="qty-pill" aria-label={`Quantity ${line.quantity}`}>
                    {line.quantity}
                  </span>
                  <span className="price">{rupees(line.line_total)}</span>
                </li>
              ))}
            </ul>
            <dl className="bill">
              <div>
                <dt>Items</dt>
                <dd>{items.reduce((sum, line) => sum + line.quantity, 0)}</dd>
              </div>
              <div className="bill-total">
                <dt>To pay</dt>
                <dd>{rupees(total)}</dd>
              </div>
            </dl>
            {cart.eta_minutes ? (
              <p className="cart-eta">
                <Clock size={14} aria-hidden="true" /> Delivery in about {cart.eta_minutes} min
              </p>
            ) : null}
            {budget && (
              <div className={`budget ${budget.over ? "budget-over" : ""}`}>
                <div className="budget-row">
                  <span>Budget {rupees(cart.default_budget)}</span>
                  <span>{budget.over ? `${rupees(total - (cart.default_budget ?? 0))} over` : `${budget.percent}% used`}</span>
                </div>
                <div className="budget-bar" role="meter" aria-label="Budget used" aria-valuemin={0} aria-valuemax={100} aria-valuenow={budget.percent}>
                  <span style={{ width: `${budget.percent}%` }} />
                </div>
              </div>
            )}
            {cart.over_budget && (
              <p className="note note-warn">
                <TriangleAlert size={15} aria-hidden="true" /> Over your budget: Genie will ask you to confirm the total
                separately.
              </p>
            )}
            {(cart.warnings ?? []).map((warning) => (
              <p key={warning.code} className="note note-warn">
                {warning.message}
              </p>
            ))}
          </div>
          {onSend && (
            <div className="cart-action">
              <button type="button" className="button primary wide" disabled={busy} onClick={() => onSend(PREVIEW_MESSAGE)}>
                <span>Preview order</span>
                <strong>{rupees(total)}</strong>
              </button>
              <p className="hint">Genie shows the preview; nothing is ordered until you confirm.</p>
            </div>
          )}
        </>
      )}
    </aside>
  );
}
