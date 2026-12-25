import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { fakeBackend, renderApp } from "../test/app";

beforeEach(() => sessionStorage.clear());
afterEach(() => vi.unstubAllGlobals());

describe("before login", () => {
  it("offers Log in and Sign up first, then guest, then the demo accounts", async () => {
    fakeBackend();
    renderApp("/login", false);
    const logIn = await screen.findByRole("button", { name: "Log in" });
    const order = [
      screen.getByRole("heading", { name: "Log in" }),
      logIn,
      screen.getByRole("link", { name: "Sign up" }),
      screen.getByRole("link", { name: /Continue as guest/ }),
      screen.getByRole("heading", { name: "Demo accounts (for reviewers)" }),
    ];
    for (let i = 1; i < order.length; i++) {
      expect(order[i - 1].compareDocumentPosition(order[i]) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    }
    expect(screen.getByLabelText("Email")).toBeVisible();
    expect(screen.getByLabelText("Password")).toBeVisible();
  });

  it("shows no chat, example prompts or food suggestions", async () => {
    fakeBackend();
    const { container } = renderApp("/login", false);
    await screen.findByRole("heading", { name: "Log in" });
    expect(container.textContent).not.toMatch(/biryani|thali|chettinad|spicy|₹\d|Try asking|Try instantly/i);
    expect(screen.queryByLabelText("Message to Genie")).toBeNull();
    expect(container.querySelectorAll(".hero-points li")).toHaveLength(3);
  });

  it("opens the guest profile as its own page, and creates the account from it", async () => {
    const { calls } = fakeBackend();
    renderApp("/login", false);
    const guest = await screen.findByRole("link", { name: /Continue as guest/ });
    expect(guest).toHaveTextContent("Creates a private guest account with this profile");
    expect(screen.queryByLabelText("City")).toBeNull();
    await userEvent.click(guest);
    expect(screen.getByRole("heading", { name: "Continue as guest" })).toBeInTheDocument();
    expect(screen.queryByLabelText("Password")).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Back" }));
    await userEvent.click(await screen.findByRole("link", { name: /Continue as guest/ }));
    await userEvent.click(screen.getByLabelText("Jain"));
    await userEvent.click(screen.getByRole("button", { name: "Dairy" }));
    await userEvent.selectOptions(screen.getByLabelText("City"), "Mumbai");
    await userEvent.clear(screen.getByLabelText("Budget (₹)"));
    await userEvent.type(screen.getByLabelText("Budget (₹)"), "700");
    await userEvent.click(screen.getByRole("button", { name: /Start as guest/ }));
    await waitFor(() => expect(screen.getByTestId("where")).toHaveTextContent("/home"));
    expect(calls.find((c) => c.key === "POST /api/auth/guest")?.body).toEqual({
      diet: "jain", allergens: ["dairy"], city: "Mumbai", budget: 700,
    }); // prettier-ignore
    expect(await screen.findByText("Try asking")).toBeInTheDocument(); // the examples come after login
  });

  it("a guest lands on the page they first asked for", async () => {
    fakeBackend();
    renderApp("/orders", false);
    await userEvent.click(await screen.findByRole("link", { name: /Continue as guest/ }));
    await userEvent.click(screen.getByRole("button", { name: /Start as guest/ }));
    await waitFor(() => expect(screen.getByTestId("where")).toHaveTextContent("/orders"));
  });

  it("logs in with email, and Sign up opens the form, which leads back", async () => {
    const { calls } = fakeBackend();
    renderApp("/login", false);
    await userEvent.click(await screen.findByRole("link", { name: "Sign up" }));
    expect(screen.getByRole("heading", { name: "Create an account" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("link", { name: "Log in" }));
    await userEvent.type(screen.getByLabelText("Email"), "a@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "secret-123{Enter}");
    await waitFor(() => expect(screen.getByTestId("where")).toHaveTextContent("/home"));
    expect(calls.some((c) => c.key === "POST /api/auth/login" && c.body.email === "a@example.com")).toBe(true);
  });
});
