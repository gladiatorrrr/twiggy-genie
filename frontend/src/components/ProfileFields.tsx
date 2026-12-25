import { ALLERGEN_LABELS, ALLERGENS, CITIES, DIET_LABELS, DIETS, type Diet } from "../lib/api";

export function DietPicker({ value, onChange }: { value: Diet; onChange: (diet: Diet) => void }) {
  return (
    <fieldset className="field">
      <legend>Diet</legend>
      <div className="segmented" role="radiogroup">
        {DIETS.map((diet) => (
          <label key={diet} className={diet === value ? "selected" : ""}>
            <input type="radio" name="diet" value={diet} checked={diet === value} onChange={() => onChange(diet)} />
            {DIET_LABELS[diet]}
          </label>
        ))}
      </div>
    </fieldset>
  );
}

/** Chips for the allergens Twiggy can check, plus free text for anything else. */
export function AllergenPicker({
  known,
  other,
  onChange,
}: {
  known: string[];
  other: string;
  onChange: (known: string[], other: string) => void;
}) {
  const toggle = (allergen: string) =>
    onChange(known.includes(allergen) ? known.filter((a) => a !== allergen) : [...known, allergen], other);
  return (
    <fieldset className="field">
      <legend>Allergies</legend>
      <div className="chips">
        {ALLERGENS.map((allergen) => (
          <button
            type="button"
            key={allergen}
            className={`chip ${known.includes(allergen) ? "chip-on" : ""}`}
            aria-pressed={known.includes(allergen)}
            onClick={() => toggle(allergen)}
          >
            {ALLERGEN_LABELS[allergen]}
          </button>
        ))}
      </div>
      <input
        className="input"
        aria-label="Other allergies"
        placeholder="Anything else? e.g. sesame, mustard (comma separated)"
        value={other}
        maxLength={300}
        onChange={(event) => onChange(known, event.target.value)}
      />
      <p className="hint">
        Twiggy filters dishes by the restaurants' own allergen tags. For any other allergy it can
        only hide dishes by their name, so check with the restaurant too.
      </p>
    </fieldset>
  );
}

export function CitySelect({ value, onChange }: { value: string; onChange: (city: string) => void }) {
  return (
    <label className="field">
      <span className="label">City</span>
      <select className="input" value={value} onChange={(event) => onChange(event.target.value)}>
        {CITIES.map((city) => (
          <option key={city}>{city}</option>
        ))}
      </select>
    </label>
  );
}

/** Chips and free text together, as the backend expects: one list of words. */
export function allergenList(known: string[], other: string): string[] {
  const extra = other
    .split(",")
    .map((word) => word.trim())
    .filter(Boolean);
  return [...known, ...extra];
}
