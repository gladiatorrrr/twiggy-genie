import { Ban, Clock, Plus, ShieldCheck, Sparkles, Store } from "lucide-react";
import { useId, useState } from "react";

import { rupees } from "../lib/format";
import { addMessage, ALLERGEN_NOTE, menuMessage, type BlockedView, type DishView, type RestaurantView, type ResultsView } from "../lib/results";
import { AllergenTags, CuisineTile, FoodLegend, FoodMark, Rating, Spice } from "./Food";

interface DishCardProps {
  dish: DishView;
  busy: boolean;
  onSend: (text: string) => void;
  /** Genie added or previewed this dish in the same turn. */
  picked?: boolean;
  /** The home screen: this kitchen is outside its hours. */
  closed?: boolean;
}

/** A dish Genie found. "Add" only sends a chat message; Genie and Twiggy's checks still decide. */
export function DishCard({ dish, busy, onSend, picked = false, closed = false }: DishCardProps) {
  return (
    <article className="dish-card" aria-label={dish.name}>
      <CuisineTile cuisine={dish.cuisine} name={dish.name} />
      <div className="dish-body">
        {picked && (
          <span className="pill pill-pick">
            <Sparkles size={12} aria-hidden="true" /> Genie's pick
          </span>
        )}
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
        {closed && <span className="pill pill-closed">Closed now</span>}
        <div className="dish-foot">
          <strong className="price">{rupees(dish.price)}</strong>
          <button
            type="button"
            className="button add tap"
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

interface ResultsBlockProps {
  results: ResultsView;
  busy: boolean;
  onSend: (text: string) => void;
  /** Ids of the dishes Genie added or previewed in this turn (pickedDishes). */
  picks?: string[];
}

/** What a search or menu returned, as cards: Genie's pick first, then the order they came in. */
export function ResultsBlock({ results, busy, onSend, picks = [] }: ResultsBlockProps) {
  const [expanded, setExpanded] = useState(false);
  const gridId = useId();
  const { dishes, restaurants, blocked, hiddenUnsafe, noResults } = results;
  const menu = results.tool === "get_menu";
  if (!dishes.length && !blocked.length && !restaurants.length && !hiddenUnsafe && !noResults) return null;
  const isPick = (dish: DishView) => picks.includes(dish.id);
  const ordered = [...dishes.filter(isPick), ...dishes.filter((dish) => !isPick(dish))];
  const hidden = ordered.length - MAX_DISHES;
  return (
    <section className="results" aria-label={menu ? "Menu" : "Search results"}>
      {menu && restaurants[0] && <RestaurantCard restaurant={restaurants[0]} />}
      {!menu && restaurants.length > 0 && (
        <div className="restaurant-strip" role="group" aria-label="Restaurants">
          {restaurants.map((r) => (
            <button
              key={r.id}
              type="button"
              className="restaurant-chip"
              disabled={busy}
              aria-label={`Open the menu of ${r.name}`}
              onClick={() => onSend(menuMessage(r))}
            >
              <Store size={13} aria-hidden="true" /> {r.name} <Rating value={r.rating} />
            </button>
          ))}
        </div>
      )}
      {dishes.length > 0 && (
        <div className="dish-grid" id={gridId}>
          {(expanded ? ordered : ordered.slice(0, MAX_DISHES)).map((dish) => (
            <DishCard key={dish.id} dish={dish} busy={busy} onSend={onSend} picked={isPick(dish)} />
          ))}
        </div>
      )}
      {hidden > 0 && (
        <button
          type="button"
          className="button small show-more"
          aria-expanded={expanded}
          aria-controls={gridId}
          onClick={() => setExpanded(!expanded)}
        >
          {expanded ? "Show fewer" : `Show ${hidden} more`}
        </button>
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
