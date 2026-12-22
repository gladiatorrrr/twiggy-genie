import type { Cart } from "../lib/api";
import { rupees } from "../lib/format";

export function CartPanel({ cart, onClose }: { cart: Cart | null; onClose?: () => void }) {
  const items = cart?.items ?? [];
  return (
    <aside className="cart" aria-label="Your cart">
      <div className="cart-head">
        <h2>Your cart</h2>
        {onClose && (
          <button type="button" className="icon-button" aria-label="Close cart" onClick={onClose}>
            ×
          </button>
        )}
      </div>
      {cart === null ? (
        <p className="muted">Loading…</p>
      ) : items.length === 0 ? (
        <div className="cart-empty">
          <p>Your cart is empty.</p>
          <p className="muted">Ask Genie for a dish and it will appear here.</p>
        </div>
      ) : (
        <>
          {cart.restaurant && <p className="cart-restaurant">{cart.restaurant.name}</p>}
          <ul className="cart-lines">
            {items.map((line) => (
              <li key={line.dish.id}>
                <span className="qty">{line.quantity}×</span>
                <span className="cart-dish">
                  {line.dish.name}
                  <small>{line.dish.id}</small>
                </span>
                <span className="price">{rupees(line.line_total)}</span>
              </li>
            ))}
          </ul>
          <div className="cart-total">
            <span>Total</span>
            <strong>{rupees(cart.total ?? 0)}</strong>
          </div>
          {cart.eta_minutes ? <p className="muted">Delivery in about {cart.eta_minutes} min</p> : null}
          {cart.over_budget && (
            <p className="note note-warn">
              Over your {cart.default_budget ? `${rupees(cart.default_budget)} ` : ""}budget: Genie will ask you to
              confirm the total separately.
            </p>
          )}
          {(cart.warnings ?? []).map((warning) => (
            <p key={warning.code} className="note note-warn">
              {warning.message}
            </p>
          ))}
          <p className="hint">Ask Genie to change anything, or to show you the order preview.</p>
        </>
      )}
    </aside>
  );
}
