import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";

import { AppRoutes } from "../App";
import { AuthProvider } from "../lib/auth";
import { setListening } from "../lib/speech";
import { ToastProvider } from "../lib/toast";
import { installFakeSpeech } from "../test/fakeSpeech";

const USER = {
  id: "u1", email: "a@example.com", name: "Asha", diet: "veg", allergens: [], other_allergens: [],
  default_budget: 500, city: "Pune", address_line: "City centre, Pune", is_guest: false, is_eval_user: false,
}; // prettier-ignore
type Ev = [string, unknown];
const PREVIEW: Ev = [
  "preview",
  {
    confirmation_id: "c1", total: 456, items: ["2 x Paneer Tikka [D0418]"], restaurant: "Masala Kitchen 17",
    delivery_address: "Pune", eta_minutes: 29, required_acknowledgements: [], warnings: [], expires_at: null,
  },
]; // prettier-ignore
const DONE: Ev = ["done", { models: [], latency_ms: 1, tokens_in: 0, tokens_out: 0, cost_usd: 0, waited_seconds: 0 }];

/** The next Genie reply; `release` lets a held stream finish. */
let events: Ev[];
let hold: Promise<void> | null;

beforeEach(() => {
  localStorage.clear();
  sessionStorage.clear();
  localStorage.setItem("twiggy-genie-token", "saved");
  events = [["text", { delta: "Try the **Paneer Tikka** [D0418]." }], DONE];
  hold = null;
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      const path = new URL(url, "http://x").pathname;
      if (path === "/api/genie/chat") {
        const encode = ([event, data]: Ev) => new TextEncoder().encode(`event: ${event}\ndata: ${JSON.stringify(data)}\n\n`);
        const [mine, held] = [events, hold];
        const body = new ReadableStream({
          async start(controller) {
            mine.slice(0, -1).forEach((e) => controller.enqueue(encode(e)));
            await held;
            controller.enqueue(encode(mine[mine.length - 1]));
            controller.close();
          },
        });
        return new Response(body, { status: 200 });
      }
      const replies: Record<string, unknown> = { "/api/me": USER, "/api/cart": { items: [], total: 0 }, "/api/orders": [] };
      return new Response(JSON.stringify(replies[path] ?? {}), { status: 200 });
    }),
  );
});
afterEach(() => {
  setListening(false);
  vi.unstubAllGlobals();
});

async function openChat() {
  const view = render(
    <ToastProvider>
      <AuthProvider>
        <MemoryRouter initialEntries={["/chat"]}>
          <AppRoutes />
        </MemoryRouter>
      </AuthProvider>
    </ToastProvider>,
  );
  await screen.findByRole("heading", { name: /What are you hungry for/ });
  return view;
}
const toggle = () => screen.getByRole("button", { name: "Read replies aloud" });
const ask = (text: string) => userEvent.type(screen.getByLabelText("Message to Genie"), `${text}{Enter}`);
const answered = () => waitFor(() => expect(screen.getByPlaceholderText(/Ask Genie/)).toBeInTheDocument());

describe("read replies aloud", () => {
  it("is off by default and says nothing", async () => {
    const fake = installFakeSpeech();
    await openChat();
    expect(toggle()).toHaveAttribute("aria-pressed", "false");
    await ask("hi");
    await screen.findByText("Paneer Tikka");
    await answered();
    expect(fake.speak).not.toHaveBeenCalled();
  });

  it("when on, speaks the short reply once, only after the turn finishes, and is remembered", async () => {
    const fake = installFakeSpeech();
    const { unmount } = await openChat();
    await userEvent.click(toggle());
    expect(toggle()).toHaveAttribute("aria-pressed", "true");
    let release = () => {};
    hold = new Promise((resolve) => (release = resolve));
    await ask("hi");
    await screen.findByText("Paneer Tikka");
    expect(fake.speak).not.toHaveBeenCalled();
    await act(async () => release());
    await waitFor(() => expect(fake.said.map((u) => u.text)).toEqual(["Try the Paneer Tikka."]));

    // Reopened: still on, and the restored chat is not read out again.
    unmount();
    fake.said = [];
    render(
      <ToastProvider>
        <AuthProvider>
          <MemoryRouter initialEntries={["/chat"]}>
            <AppRoutes />
          </MemoryRouter>
        </AuthProvider>
      </ToastProvider>,
    );
    await screen.findByText("Paneer Tikka");
    expect(toggle()).toHaveAttribute("aria-pressed", "true");
    expect(fake.said).toEqual([]);
  });

  it("speaks a preview's total, time and how to confirm", async () => {
    const fake = installFakeSpeech();
    await openChat();
    await userEvent.click(toggle());
    events = [PREVIEW, ["text", { delta: "Here it is." }], DONE];
    await ask("order it");
    await waitFor(() => expect(fake.text()).toContain("Say or type yes to confirm."));
    expect(fake.text()).toContain("Total 456 rupees. Arrives in about 29 minutes.");
    expect(fake.text()).not.toContain("D0418");
  });

  const speaking = async () => {
    const fake = installFakeSpeech();
    const view = await openChat();
    await userEvent.click(toggle());
    await ask("hi");
    await waitFor(() => expect(fake.queue).toHaveLength(1));
    await answered();
    return { fake, ...view };
  };

  it("stops when the user sends a message", async () => {
    const { fake } = await speaking();
    hold = new Promise(() => {});
    await ask("next");
    expect(fake.queue).toEqual([]);
  });

  it("stops when the mic starts, and a reply that arrives while listening is not spoken", async () => {
    const { fake } = await speaking();
    setListening(true);
    expect(fake.queue).toEqual([]);
    fake.said = [];
    await ask("next");
    await answered();
    expect(fake.said).toEqual([]);
  });

  it("stops on a new chat, when turned off, and when leaving the page", async () => {
    const { fake, unmount } = await speaking();
    await userEvent.click(screen.getByRole("button", { name: "New chat" }));
    expect(fake.queue).toEqual([]);

    await ask("again");
    await waitFor(() => expect(fake.queue).toHaveLength(1));
    window.dispatchEvent(new Event("pagehide")); // a reload or a closed tab
    expect(fake.queue).toEqual([]);

    await answered();
    await ask("again");
    await waitFor(() => expect(fake.queue).toHaveLength(1));
    await userEvent.click(toggle());
    expect(fake.queue).toEqual([]);

    await userEvent.click(toggle());
    await answered();
    await ask("again");
    await waitFor(() => expect(fake.queue).toHaveLength(1));
    unmount(); // another page of the app
    expect(fake.queue).toEqual([]);
  });

  it("hides the toggle in a browser that cannot speak", async () => {
    await openChat();
    expect(screen.queryByRole("button", { name: "Read replies aloud" })).toBeNull();
  });
});
