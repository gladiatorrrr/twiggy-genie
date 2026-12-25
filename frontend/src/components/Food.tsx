import { Flame, Star } from "lucide-react";

import { ALLERGEN_LABELS } from "../lib/api";
import { cuisineArt, vegType, type VegType } from "../lib/results";
import { FoodArt } from "./FoodArt";

const MARK_LABELS: Record<VegType, string> = { veg: "Veg", egg: "Contains egg", nonveg: "Non-veg" };

/**
 * The square food mark: green dot for veg, amber-brown triangle for egg, maroon triangle for
 * non-veg. Egg has its own mark, so an egg dish is never shown as veg or as non-veg.
 */
export function FoodMark({ type, size = 14 }: { type: VegType | string | undefined; size?: number }) {
  const kind = vegType(type);
  return (
    <span
      className={`food-mark mark-${kind}`}
      role="img"
      aria-label={MARK_LABELS[kind]}
      title={MARK_LABELS[kind]}
      style={{ width: size, height: size }}
    >
      <i aria-hidden="true" />
    </span>
  );
}

export function FoodLegend() {
  return (
    <p className="food-legend" aria-label="Food marks">
      {(["veg", "egg", "nonveg"] as const).map((kind) => (
        <span key={kind}>
          <FoodMark type={kind} size={12} /> {MARK_LABELS[kind]}
        </span>
      ))}
    </p>
  );
}

export function Spice({ level }: { level: number }) {
  if (level <= 0) return <span className="spice spice-none">Not spicy</span>;
  const label = `Spice ${level} of 5`;
  return (
    <span className="spice" role="img" aria-label={label} title={label}>
      {Array.from({ length: Math.min(level, 5) }, (_, i) => (
        <Flame key={i} size={13} fill="currentColor" strokeWidth={1.5} aria-hidden="true" />
      ))}
    </span>
  );
}

export function Rating({ value }: { value: number | null }) {
  if (value === null) return null;
  return (
    <span className={`rating ${value >= 4 ? "rating-high" : ""}`} aria-label={`Rated ${value.toFixed(1)} out of 5`}>
      <Star size={12} aria-hidden="true" />
      {value.toFixed(1)}
    </span>
  );
}

/** The restaurant's tags and the allergens Twiggy infers, as one list: what the checks use. */
export function AllergenTags({ allergens }: { allergens: string[] }) {
  if (allergens.length === 0) return <span className="tag tag-quiet">No listed allergens</span>;
  return (
    <span className="tags" aria-label={`Contains ${allergens.map((a) => ALLERGEN_LABELS[a] ?? a).join(", ")}`}>
      {allergens.map((allergen) => (
        <span key={allergen} className="tag">
          {ALLERGEN_LABELS[allergen] ?? allergen.replace(/_/g, " ")}
        </span>
      ))}
    </span>
  );
}

/** A dish's drawing on its cuisine's colour. */
export function CuisineTile({ cuisine, name = null, size = "md" }: { cuisine: string | null; name?: string | null; size?: "sm" | "md" }) {
  return (
    <span className={`cuisine-tile tile-${size}`} style={{ background: cuisineArt(cuisine).background }} aria-hidden="true">
      <FoodArt name={name} cuisine={cuisine} />
    </span>
  );
}
