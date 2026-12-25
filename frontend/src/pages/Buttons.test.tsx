import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { DONE, fakeBackend, renderApp, USER, type Ev } from "../test/app";

/** Buttons not covered by a test of their own screen: each one must do something. */
const PREVIEW: Ev = [
  "preview",
  {
    confirmation_id: "p1", total: 200, items: ["1 x Rice [D0464]"], restaurant: "Cafe", delivery_address: "Pune",
    eta_minutes: 20, required_acknowledgements: [], warnings: [], expires_at: null,
  },
]; // prettier-ignore
const click = async (name: string | RegExp) => userEvent.click(await screen.findByRole("button", { name }));
const ask = (text: string) => userEvent.type(screen.getByLabelText("Message to Genie"), `${text}{Enter}`);

beforeEach(() => sessionStorage.clear());
afterEach(() => vi.unstubAllGlobals());

describe("chat buttons", () => {
  it("an example prompt sends itself", async () => {
    const { sent } = fakeBackend();
    renderApp("/chat");
    await screen.findByText("Try asking");
    const prompt = document.querySelector<HTMLButtonElement>(".prompt-card")!;
    await userEvent.click(prompt);
    await waitFor(() => expect(sent).toHaveLength(1));
    expect(prompt.textContent).toContain(sent[0]); // the card also shows an icon
  });

  it("Change something goes to the message box and sends nothing; Confirm order sends yes", async () => {
    const { sent } = fakeBackend({ reply: (m) => (m === "preview" ? [PREVIEW, DONE] : [["text", { delta: "OK." }], DONE]) });
    renderApp("/chat");
    await screen.findByText("Try asking");
    await ask("preview");
    await click("Change something");
    expect(screen.getByLabelText("Message to Genie")).toHaveFocus();
    expect(sent).toEqual(["preview"]);
    await click("Confirm order");
    await waitFor(() => expect(sent).toEqual(["preview", "yes"]));
  });

  it("Save to profile asks Genie to save", async () => {
    const { sent } = fakeBackend({ reply: () => [["save_offer", { allergens: ["dairy"] }], DONE] });
    renderApp("/chat");
    await screen.findByText("Try asking");
    await ask("no dairy");
    await click("Save to profile");
    await waitFor(() => expect(sent).toEqual(["no dairy", "save it"]));
  });

  it("Try again after an error sends the same message", async () => {
    const { sent } = fakeBackend({ reply: () => [["error", { code: "INTERNAL", message: "Something broke.", retryable: true }]] });
    renderApp("/chat");
    await screen.findByText("Try asking");
    await ask("dosa");
    await click("Try again");
    await waitFor(() => expect(sent).toEqual(["dosa", "dosa"]));
  });
});

it("the profile's save button stores the changes", async () => {
  const { calls } = fakeBackend({ routes: { "PATCH /api/me": { ...USER, city: "Mumbai" } } });
  renderApp("/profile");
  await userEvent.click(await screen.findByLabelText("Jain"));
  await click(/Save/);
  await waitFor(() => expect(calls.find((c) => c.key === "PATCH /api/me")?.body.diet).toBe("jain"));
  expect(await screen.findByText(/Saved/)).toBeInTheDocument();
});

it("a notice can be dismissed", async () => {
  fakeBackend();
  vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ code: "UNAUTHORIZED", message: "x" }), { status: 401 })));
  renderApp("/chat");
  expect(await screen.findByText("Please sign in again")).toBeInTheDocument();
  await click("Dismiss");
  expect(screen.queryByText("Please sign in again")).toBeNull();
});
