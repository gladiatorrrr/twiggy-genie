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

describe("Genie's pick and Show more", () => {
  const dishes = (count: number) =>
    toResults("search_restaurants", {
      restaurants: [
        {
          id: "R049",
          name: "Chaat House 49",
          cuisine: "Street Food",
          dishes: Array.from({ length: count }, (_, i) => ({ id: `D${i + 1}`, name: `Dish ${i + 1}`, veg_type: "veg", price: 100 })),
        },
      ],
    });
  const names = () => screen.getAllByRole("article").map((card) => card.getAttribute("aria-label"));
  const numbered = (...numbers: number[]) => numbers.map((n) => `Dish ${n}`);
  const show = (count: number, picks?: string[]) =>
    render(<ResultsBlock results={dishes(count)} picks={picks} busy={false} onSend={() => undefined} />);

  it("shows a pick from outside the first 8 first, labelled, and keeps the order of the others", () => {
    show(13, ["D11"]);
    expect(names()).toEqual(numbered(11, 1, 2, 3, 4, 5, 6, 7));
    expect(screen.getAllByText("Genie's pick")).toHaveLength(1);
    expect(within(screen.getByRole("article", { name: "Dish 11" })).getByText("Genie's pick")).toBeInTheDocument();
  });

  it("the button shows the rest and hides them again", async () => {
    show(13, ["D11"]);
    const button = screen.getByRole("button", { name: "Show 5 more" });
    expect(button).toHaveAttribute("aria-expanded", "false");
    await userEvent.click(button);
    expect(names()).toEqual(numbered(11, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 13));
    expect(button).toHaveTextContent("Show fewer");
    expect(button).toHaveAttribute("aria-expanded", "true");
    await userEvent.click(button);
    expect(names()).toHaveLength(8);
    expect(button).toHaveTextContent("Show 5 more");
  });

  it("the button works with the keyboard and keeps the focus", async () => {
    show(9);
    const button = screen.getByRole("button", { name: "Show 1 more" });
    while (document.activeElement !== button) await userEvent.tab();
    await userEvent.keyboard("{Enter}");
    expect(names()).toHaveLength(9);
    expect(button).toHaveFocus();
    await userEvent.keyboard(" ");
    expect(names()).toHaveLength(8);
  });

  it("has no button with 8 dishes or fewer", () => {
    show(8);
    expect(names()).toHaveLength(8);
    expect(screen.queryByRole("button", { name: /^Show/ })).toBeNull();
  });

  it("labels nothing without a pick, or when the pick is not in these results", () => {
    const { unmount } = show(9);
    expect(screen.queryByText("Genie's pick")).toBeNull();
    unmount();
    show(9, ["D999"]);
    expect(screen.queryByText("Genie's pick")).toBeNull();
    expect(names()).toEqual(numbered(1, 2, 3, 4, 5, 6, 7, 8));
  });
});

it("an unknown food type gets the non-veg mark, never veg", () => {
  render(<FoodMark type="mystery" />);
  expect(screen.getByRole("img", { name: "Non-veg" })).toBeInTheDocument();
});
