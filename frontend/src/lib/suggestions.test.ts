import { suggestionsFor } from "./suggestions";

describe("suggestionsFor", () => {
  it("never suggests biryani in Bengaluru, which has none", () => {
    const texts = suggestionsFor("Bengaluru").map((s) => s.text);
    expect(texts.some((t) => /biryani/i.test(t))).toBe(false);
    expect(texts).toContain("Paneer for two under ₹700");
  });

  it("suggests biryani where there is some, and no dosa in Delhi", () => {
    expect(suggestionsFor("Hyderabad").map((s) => s.text)).toContain("Biryani for two under ₹700");
    expect(suggestionsFor("Delhi").some((s) => /dosa/i.test(s.text))).toBe(false);
  });

  it("falls back to dishes every city has", () => {
    expect(suggestionsFor(undefined)).toHaveLength(3);
    expect(suggestionsFor("Atlantis")[1].text).toBe("Paneer for two under ₹700");
  });
});
