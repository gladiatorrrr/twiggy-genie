import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { toResults } from "../lib/results";
import { FoodMark } from "./Food";
import { ResultsBlock } from "./Results";

const MENU = toResults("get_menu", {
  restaurant: { id: "R015", name: "Coastal 15", cuisine: "Seafood", rating: 4.2, open_now: false },
  dishes: [
    { id: "D0352", name: "Fish Fry", veg_type: "nonveg", spice_level: 3, allergens: ["fish"], price: 320, rating: 4.5, eta_minutes: 38, allowed: true, restaurant_name: "Coastal 15" },
    { id: "D0353", name: "Egg Curry", veg_type: "egg", spice_level: 0, allergens: ["egg"], price: 210, allowed: true },
    { id: "D0360", name: "Paneer Tikka", allowed: false, blocked_reasons: ["Paneer Tikka contains dairy, which the user is allergic to"] },
  ],
}); // prettier-ignore

describe("ResultsBlock", () => {
  it("shows each dish's mark, price, spice, rating and allergens, inferred ones included", () => {
    render(<ResultsBlock results={MENU} busy={false} onSend={() => undefined} />);
    const fish = screen.getByRole("article", { name: "Fish Fry" });
    expect(within(fish).getByRole("img", { name: "Non-veg" })).toBeInTheDocument();
    expect(within(fish).getByText("₹320")).toBeInTheDocument();
    expect(within(fish).getByRole("img", { name: "Spice 3 of 5" })).toBeInTheDocument();
    expect(within(fish).getByLabelText("Rated 4.5 out of 5")).toBeInTheDocument();
    expect(within(fish).getByText("Fish")).toBeInTheDocument();
    expect(within(fish).getByText("38 min")).toBeInTheDocument();
    const egg = screen.getByRole("article", { name: "Egg Curry" });
    expect(within(egg).getByRole("img", { name: "Contains egg" })).toBeInTheDocument();
    expect(within(egg).queryByRole("img", { name: "Veg" })).toBeNull();
    expect(within(egg).queryByRole("img", { name: "Non-veg" })).toBeNull();
  });

  it("shows the restaurant as closed, the blocked dish with its reason, the legend and the allergen note", () => {
    render(<ResultsBlock results={MENU} busy={false} onSend={() => undefined} />);
    expect(screen.getByText("Closed")).toBeInTheDocument();
    const blocked = screen.getByRole("listitem", { name: /Paneer Tikka: blocked/ });
    expect(blocked).toHaveTextContent("Contains dairy");
    expect(screen.queryByRole("button", { name: "Add Paneer Tikka" })).toBeNull();
    const legend = screen.getByLabelText("Food marks");
    for (const name of ["Veg", "Contains egg", "Non-veg"]) expect(within(legend).getByRole("img", { name })).toBeInTheDocument();
    expect(screen.getByText("Allergen info comes from restaurant tags.")).toBeInTheDocument();
  });

  it("Add only sends a chat message with the dish id, and waits while Genie answers", async () => {
    const onSend = vi.fn();
    const { rerender } = render(<ResultsBlock results={MENU} busy={false} onSend={onSend} />);
    await userEvent.click(screen.getByRole("button", { name: "Add Fish Fry" }));
    expect(onSend).toHaveBeenCalledExactlyOnceWith("add D0352");
    rerender(<ResultsBlock results={MENU} busy onSend={onSend} />);
    expect(screen.getByRole("button", { name: "Add Fish Fry" })).toBeDisabled();
  });

  it("says how many dishes the safety filter hid from a search", () => {
    render(<ResultsBlock results={{ ...MENU, tool: "search_restaurants", blocked: [], hiddenUnsafe: 12 }} busy={false} onSend={() => undefined} />);
    expect(screen.getByText(/12 dishes hidden for your diet and allergies/)).toBeInTheDocument();
  });
});

it("an unknown food type gets the non-veg mark, never veg", () => {
  render(<FoodMark type="mystery" />);
  expect(screen.getByRole("img", { name: "Non-veg" })).toBeInTheDocument();
});
