import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { CartPanel, PREVIEW_MESSAGE, budgetUse } from "./CartPanel";
import { ConfirmCard, countdown, ErrorNote, PreviewCard, previewLine } from "./Cards";
import { ToolTrace } from "./ToolTrace";
import { chatError } from "../lib/chat";

const PREVIEW = {
  confirmation_id: "conf-1", total: 4500, items: ["10 x Paneer Biryani [D2001]"], restaurant: "Biryani House",
  delivery_address: "City centre, Hyderabad", eta_minutes: 41,
  required_acknowledgements: ["acknowledge_high_value", "acknowledge_over_budget"],
  warnings: [{ code: "ALLERGEN_TAGS", message: "Allergen information comes from the restaurant." }], expires_at: null,
}; // prettier-ignore

describe("PreviewCard", () => {
  it("shows the total, ETA, address and warnings, and Confirm only calls back", async () => {
    const onConfirm = vi.fn();
    render(<PreviewCard preview={PREVIEW} active busy={false} onConfirm={onConfirm} onChange={() => undefined} />);
    expect(screen.getByText("₹4,500")).toBeInTheDocument();
    expect(screen.getByText("about 41 min")).toBeInTheDocument();
    expect(screen.getByText("City centre, Hyderabad")).toBeInTheDocument();
    expect(screen.getByText(/comes from the restaurant/)).toBeInTheDocument();
    expect(screen.getByText(/Genie will ask you once more/)).toBeInTheDocument();
    expect(screen.getByText("Allergen info comes from restaurant tags.")).toBeInTheDocument();
    expect(screen.getByText("Paneer Biryani")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Confirm order" }));
    expect(onConfirm).toHaveBeenCalledOnce();
  });

  it("has no Confirm button once the preview is no longer current", () => {
    render(<PreviewCard preview={PREVIEW} active={false} busy={false} onConfirm={() => undefined} onChange={() => undefined} />);
    expect(screen.queryByRole("button", { name: "Confirm order" })).toBeNull();
    expect(screen.getByText("This preview is no longer current.")).toBeInTheDocument();
  });

  it("disables Confirm while Genie is answering", () => {
    render(<PreviewCard preview={PREVIEW} active busy onConfirm={() => undefined} onChange={() => undefined} />);
    expect(screen.getByRole("button", { name: "Confirm order" })).toBeDisabled();
  });
});

describe("ConfirmCard", () => {
  it("names the total and every limit it is over", async () => {
    const onConfirm = vi.fn();
    const confirm = { confirmation_id: "conf-1", total: 4500, required_acknowledgements: ["acknowledge_high_value", "acknowledge_over_budget"], high_value_limit: 2000, budget: 400 };
    render(<ConfirmCard confirm={confirm} active busy={false} onConfirm={onConfirm} onChange={() => undefined} />);
    expect(screen.getByRole("heading", { name: "Place this order for ₹4,500?" })).toBeInTheDocument();
    expect(screen.getByText(/above the ₹2,000 limit/)).toBeInTheDocument();
    expect(screen.getByText(/over your budget of ₹400/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Yes, place it for ₹4,500" }));
    expect(onConfirm).toHaveBeenCalledOnce();
  });
});

describe("ErrorNote", () => {
  it("shows the busy message with a retry", async () => {
    const onRetry = vi.fn();
    render(<ErrorNote error={chatError("GENIE_BUSY", "x")} onRetry={onRetry} />);
    expect(screen.getByRole("alert")).toHaveTextContent("Genie is busy right now");
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(onRetry).toHaveBeenCalledOnce();
  });

  it("makes you wait out a rate limit", () => {
    render(<ErrorNote error={chatError("RATE_LIMITED", "Too many", 60)} onRetry={() => undefined} />);
    expect(screen.getByRole("button", { name: "Try again in 60s" })).toBeDisabled();
  });

  it("offers no retry for errors a retry cannot fix", () => {
    render(<ErrorNote error={chatError("VALIDATION_ERROR", "Bad input")} onRetry={() => undefined} />);
    expect(screen.queryByRole("button")).toBeNull();
  });
});

describe("ToolTrace", () => {
  it("labels each call and opens when something was refused", () => {
    const { container } = render(
      <ToolTrace
        running={false}
        tools={[
          { id: "1.1", name: "search_restaurants", args: { query: "egg fried rice" }, status: "ok", summary: "4 restaurants" },
          { id: "1.2", name: "add_to_cart", args: { dish_id: "D1456" }, status: "error", summary: "ALLERGEN_BLOCKED: contains egg", code: "ALLERGEN_BLOCKED" },
        ]}
      />,
    );
    expect(container.querySelector("details")).toHaveAttribute("open");
    expect(screen.getByText("Allowed")).toBeInTheDocument();
    expect(screen.getByText("Refused")).toBeInTheDocument();
    expect(screen.getByText('dish_id: "D1456"')).toBeInTheDocument();
    expect(screen.getByText("ALLERGEN_BLOCKED: contains egg")).toBeInTheDocument();
  });
});

describe("CartPanel", () => {
  const cart = {
    restaurant: { id: "R1", name: "Royal Co 19" },
    items: [{ dish: { id: "D1", name: "Egg Fried Rice", price: 300, veg_type: "egg" }, quantity: 3, line_total: 900 }],
    total: 900, eta_minutes: 40, over_budget: true, default_budget: 600,
  }; // prettier-ignore

  it("shows the lines with their food mark, the bill and the budget, and Preview only sends a message", async () => {
    const onSend = vi.fn();
    render(<CartPanel cart={cart} onSend={onSend} />);
    expect(screen.getByRole("img", { name: "Contains egg" })).toBeInTheDocument();
    expect(screen.getByText("₹300 over")).toBeInTheDocument();
    expect(screen.getByRole("meter", { name: "Budget used" })).toHaveAttribute("aria-valuenow", "100");
    await userEvent.click(screen.getByRole("button", { name: /Preview order/ }));
    expect(onSend).toHaveBeenCalledExactlyOnceWith(PREVIEW_MESSAGE);
  });

  it("has an empty state and no Preview button with nothing in it", () => {
    render(<CartPanel cart={{ items: [], total: 0 }} onSend={() => undefined} />);
    expect(screen.getByText("Your cart is empty.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Preview order/ })).toBeNull();
  });
});

it("budget use, preview lines and the countdown", () => {
  expect(budgetUse(300, 600)).toEqual({ percent: 50, over: false });
  expect(budgetUse(300, null)).toBeNull();
  expect(previewLine("2 x Paneer Tikka [D0101]")).toEqual({ quantity: "2", name: "Paneer Tikka", id: "D0101" });
  expect(previewLine("odd text")).toEqual({ quantity: "", name: "odd text", id: "" });
  const now = Date.parse("2026-12-22T10:00:00Z");
  expect(countdown("2026-12-22T10:12:05Z", now)).toBe("12:05");
  expect(countdown("2026-12-22T09:59:00Z", now)).toBeNull();
});
