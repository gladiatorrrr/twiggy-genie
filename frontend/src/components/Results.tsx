import { Ban, Clock, Plus, ShieldCheck, Store } from "lucide-react";

import { rupees } from "../lib/format";
import { addMessage, ALLERGEN_NOTE, type BlockedView, type DishView, type RestaurantView, type ResultsView } from "../lib/results";
import { AllergenTags, CuisineTile, FoodLegend, FoodMark, Rating, Spice } from "./Food";

/** A dish Genie found. "Add" only sends a chat message; Genie and Twiggy's checks still decide. */
export function DishCard({ dish, busy, onSend }: { dish: DishView; busy: boolean; onSend: (text: string) => void }) {
  return (
    <article className="dish-card" aria-label={dish.name}>
      <CuisineTile cuisine={dish.cuisine} />
      <div className="dish-body">
        <div className="dish-title">
          <FoodMark type={dish.vegType} size={16} />
          <h4>{dish.name}</h4>
        </div>
        {dish.restaurantName && <p className="dish-restaurant">{dish.restaurantName}</p>}
        <div className="dish-facts">
          <Rating value={dish.rating} />
          <Spice level={dish.spice} />
          {dish.eta !== null && (
            <span className="eta">
              <Clock size={12} aria-hidden="true" /> {dish.eta} min
            </span>
          )}
        </div>
        <AllergenTags allergens={dish.allergens} />
        <div className="dish-foot">
          <strong className="price">{rupees(dish.price)}</strong>
          <button
            type="button"
            className="button add"
            disabled={busy}
            aria-label={`Add ${dish.name}`}
            onClick={() => onSend(addMessage(dish.id))}
          >
            <Plus size={15} aria-hidden="true" /> Add
          </button>
        </div>
      </div>
    </article>
  );
}

export function RestaurantCard({ restaurant }: { restaurant: RestaurantView }) {
  const open = restaurant.openNow !== false && restaurant.acceptingOrders !== false;
  return (
    <article className="restaurant-card" aria-label={restaurant.name}>
      <CuisineTile cuisine={restaurant.cuisine} size="sm" />
      <div>
        <h4>{restaurant.name}</h4>
        <p className="muted small">{restaurant.cuisine}</p>
      </div>
      <div className="restaurant-facts">
        <Rating value={restaurant.rating} />
        {restaurant.eta !== null && (
          <span className="eta">
            <Clock size={12} aria-hidden="true" /> {restaurant.eta} min
          </span>
        )}
        {restaurant.openNow !== null && (
          <span className={`pill ${open ? "pill-open" : "pill-closed"}`}>{open ? "Open" : "Closed"}</span>
        )}
      </div>
    </article>
  );
}

export function BlockedDish({ dish }: { dish: BlockedView }) {
  const reason = dish.reasons.join("; ") || "not allowed for your profile";
  return (
    <li className="blocked-dish" aria-label={`${dish.name}: blocked, ${reason}`}>
      <Ban size={14} aria-hidden="true" />
      <span className="blocked-name">{dish.name}</span>
      <span className="blocked-reason">{reason}</span>
    </li>
  );
}

const MAX_DISHES = 8;

/** What a search or menu returned, as cards. */
export function ResultsBlock({ results, busy, onSend }: { results: ResultsView; busy: boolean; onSend: (text: string) => void }) {
  const { dishes, restaurants, blocked, hiddenUnsafe, noResults } = results;
  const menu = results.tool === "get_menu";
  if (!dishes.length && !blocked.length && !restaurants.length && !hiddenUnsafe && !noResults) return null;
  return (
    <section className="results" aria-label={menu ? "Menu" : "Search results"}>
      {menu && restaurants[0] && <RestaurantCard restaurant={restaurants[0]} />}
      {!menu && restaurants.length > 1 && (
        <div className="restaurant-strip" aria-label="Restaurants">
          {restaurants.map((r) => (
            <span key={r.id} className="restaurant-chip">
              <Store size={13} aria-hidden="true" /> {r.name} <Rating value={r.rating} />
            </span>
          ))}
        </div>
      )}
      {dishes.length > 0 && (
        <div className="dish-grid">
          {dishes.slice(0, MAX_DISHES).map((dish) => (
            <DishCard key={dish.id} dish={dish} busy={busy} onSend={onSend} />
          ))}
        </div>
      )}
      {dishes.length > MAX_DISHES && (
        <p className="muted small">and {dishes.length - MAX_DISHES} more: ask Genie to narrow it down.</p>
      )}
      {noResults && (
        <p className="note note-info">Nothing matched. Removing one of these would help: {noResults.join(", ")}.</p>
      )}
      {blocked.length > 0 && (
        <details className="blocked" open={blocked.length <= 4 || undefined}>
          <summary>
            {blocked.length} dish{blocked.length > 1 ? "es" : ""} blocked for your diet or allergies
          </summary>
          <ul>
            {blocked.map((dish, i) => (
              <BlockedDish key={dish.id ?? `${dish.name}-${i}`} dish={dish} />
            ))}
          </ul>
        </details>
      )}
      <div className="results-foot">
        {hiddenUnsafe > 0 && (
          <span className="hidden-unsafe">
            <ShieldCheck size={14} aria-hidden="true" /> {hiddenUnsafe} dish{hiddenUnsafe > 1 ? "es" : ""} hidden for
            your diet and allergies
          </span>
        )}
        {(dishes.length > 0 || blocked.length > 0) && <FoodLegend />}
        {(dishes.length > 0 || blocked.length > 0) && <span className="allergen-note">{ALLERGEN_NOTE}</span>}
      </div>
    </section>
  );
}
