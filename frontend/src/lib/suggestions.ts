import data from "./suggestions.json";

export interface Suggestion {
  emoji: string;
  text: string;
}

type Entry = Suggestion & { check: unknown };

const strip = ({ emoji, text }: Entry): Suggestion => ({ emoji, text });

/** The home screen's "Try asking" prompts for the user's city: only dishes that city has, so
 * a prompt never leads to "nothing found" (Bengaluru has no biryani). */
export function suggestionsFor(city: string | undefined): Suggestion[] {
  const cities = data.cities as Record<string, Entry[]>;
  const local = (city && cities[city]) || data.fallback;
  return [data.common.spicy, ...local, data.common.light].map(strip);
}
