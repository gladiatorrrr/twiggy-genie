import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";

import { AppRoutes } from "../App";
import { AuthProvider } from "../lib/auth";
import { abortDictation } from "../lib/dictation";
import { ToastProvider } from "../lib/toast";
import { FakeRecognition, installFakeRecognition } from "../test/fakeRecognition";

const USER = {
  id: "u1", email: "a@example.com", name: "Asha", diet: "veg", allergens: [], other_allergens: [],
  default_budget: 500, city: "Pune", address_line: "City centre, Pune", is_guest: false, is_eval_user: false,
}; // prettier-ignore
const REPLY =
  'event: text\ndata: {"delta": "Here you go."}\n\n' +
  'event: done\ndata: {"models": [], "latency_ms": 1, "tokens_in": 0, "tokens_out": 0, "waited_seconds": 0}\n\n';

let sent: string[];
/** While set, Genie does not answer. */
let hold: Promise<void> | null;

beforeEach(() => {
  localStorage.clear();
  sessionStorage.clear();
  localStorage.setItem("twiggy-genie-token", "saved");
  sent = [];
  hold = null;
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      const path = new URL(url, "http://x").pathname;
      if (path === "/api/genie/chat") {
        sent.push(JSON.parse(String(init?.body)).message);
        await hold;
        return new Response(REPLY, { status: 200 });
      }
      const replies: Record<string, unknown> = { "/api/me": USER, "/api/cart": { items: [], total: 0 }, "/api/orders": [] };
      return new Response(JSON.stringify(replies[path] ?? {}), { status: 200 });
    }),
  );
});
afterEach(() => {
  abortDictation();
  FakeRecognition.all.forEach((r) => r.end());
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
const mic = () => screen.getByRole("button", { name: "Speak your message" });
const box = () => screen.getByLabelText<HTMLTextAreaElement>("Message to Genie");
const status = () => document.querySelector(".composer [role=status]")?.textContent;
const hear = (...parts: string[]) => act(() => FakeRecognition.last.hear(...parts));
const end = (error?: string) => act(() => FakeRecognition.last.end(error));

describe("voice input", () => {
  it("shows the words while the user speaks, and never sends them", async () => {
    installFakeRecognition();
    await openChat();
    expect(mic()).toHaveAttribute("aria-pressed", "false");
    await userEvent.click(mic());
    expect(mic()).toHaveAttribute("aria-pressed", "true");
    expect(status()).toContain("Listening");
    expect(FakeRecognition.last).toMatchObject({ lang: "en-IN", interimResults: true, continuous: false });

    hear("ye");
    expect(box().value).toBe("ye");
    hear("yes");
    expect(box().value).toBe("yes");
    end();
    expect(mic()).toHaveAttribute("aria-pressed", "false");
    expect(status()).toContain("Check the text, then press Send.");
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(sent).toEqual([]);

    await userEvent.click(screen.getByRole("button", { name: "Send" }));
    expect(sent).toEqual(["yes"]);
  });

  it("keeps typed text and adds the spoken words after it", async () => {
    installFakeRecognition();
    await openChat();
    await userEvent.type(box(), "Order this: ");
    await userEvent.click(mic());
    hear("two masala", "dosa");
    expect(box().value).toBe("Order this: two masala dosa");
    end();
    await userEvent.click(mic());
    hear("please");
    expect(box().value).toBe("Order this: two masala dosa please");
  });

  it("lets typing take over: later words do not overwrite it", async () => {
    installFakeRecognition();
    await openChat();
    await userEvent.click(mic());
    hear("two");
    await userEvent.type(box(), " idli");
    expect(FakeRecognition.last.abort).toHaveBeenCalled();
    expect(mic()).toHaveAttribute("aria-pressed", "false");
    hear("two dosa");
    expect(box().value).toBe("two idli");
  });

  it("stops on a second click but keeps the last words, and works with the keyboard", async () => {
    installFakeRecognition();
    await openChat();
    mic().focus();
    await userEvent.keyboard(" ");
    hear("masala");
    await userEvent.keyboard("{Enter}");
    expect(FakeRecognition.last.stop).toHaveBeenCalled();
    expect(sent).toEqual([]);
    hear("masala dosa"); // the final result comes after stop()
    end();
    expect(box().value).toBe("masala dosa");
    expect(mic()).toHaveAttribute("aria-pressed", "false");
  });

  it("stops on Send: late words do not land in the empty box, and the mic is off while Genie answers", async () => {
    installFakeRecognition();
    await openChat();
    await userEvent.click(mic());
    hear("one dosa");
    let answer = () => {};
    hold = new Promise((resolve) => (answer = resolve));
    await userEvent.click(screen.getByRole("button", { name: "Send" }));
    expect(FakeRecognition.last.abort).toHaveBeenCalled();
    hear("one dosa please");
    end("aborted");
    expect(box().value).toBe("");
    expect(sent).toEqual(["one dosa"]);
    expect(mic()).toBeDisabled();
    await act(async () => answer());
    await waitFor(() => expect(mic()).toBeEnabled());
    expect(mic()).toHaveAttribute("aria-pressed", "false");
  });

  it("stops on a new chat, a reload and leaving the page", async () => {
    installFakeRecognition();
    const { unmount } = await openChat();
    await userEvent.type(box(), "hi{Enter}");
    await waitFor(() => expect(mic()).toBeEnabled());
    const leave = [
      () => userEvent.click(screen.getByRole("button", { name: "New chat" })),
      async () => void fireEvent(window, new Event("pagehide")),
      async () => unmount(),
    ];
    for (const go of leave) {
      await userEvent.click(mic());
      expect(FakeRecognition.last.abort).not.toHaveBeenCalled();
      await go();
      expect(FakeRecognition.last.abort).toHaveBeenCalled();
      end("aborted");
    }
  });

  it.each([
    ["not-allowed", /The mic is blocked/],
    ["audio-capture", /No microphone was found/],
    ["no-speech", /did not hear anything/],
    ["network", /Could not reach your browser's speech service/],
    ["something-new", /did not work this time/],
  ])("says so in one line on %s, and typing still works", async (error, message) => {
    installFakeRecognition();
    await openChat();
    await userEvent.type(box(), "one ");
    await userEvent.click(mic());
    end(error);
    expect(status()).toMatch(message);
    expect(mic()).toHaveAttribute("aria-pressed", "false");
    await userEvent.type(box(), "dosa{Enter}");
    expect(sent).toEqual(["one dosa"]);
  });

  it("does not break when the browser refuses to start", async () => {
    installFakeRecognition();
    vi.stubGlobal(
      "webkitSpeechRecognition",
      class extends FakeRecognition {
        start = vi.fn(() => {
          throw new Error("InvalidStateError");
        });
      },
    );
    await openChat();
    await userEvent.click(mic());
    expect(status()).toMatch(/did not work this time/);
    expect(mic()).toHaveAttribute("aria-pressed", "false");
  });

  it("says once where the speech may go", async () => {
    installFakeRecognition();
    await openChat();
    const note = "Your browser turns speech into text and may use its own online service.";
    await userEvent.click(mic());
    expect(status()).toContain(note);
    end();
    await userEvent.click(mic());
    expect(status()).not.toContain(note);
  });

  it("listens in Hindi when the user chose it, and remembers it", async () => {
    installFakeRecognition("SpeechRecognition");
    const { unmount } = await openChat();
    expect(screen.getByRole("button", { name: "English" })).toHaveAttribute("aria-pressed", "true");
    await userEvent.click(screen.getByRole("button", { name: /Hindi/ }));
    await userEvent.click(mic());
    expect(FakeRecognition.last.lang).toBe("hi-IN");
    hear("डोसा");
    end();
    await userEvent.click(screen.getByRole("button", { name: "Send" }));
    await waitFor(() => expect(sent).toEqual(["डोसा"]));

    unmount();
    sessionStorage.clear();
    await openChat();
    expect(screen.getByRole("button", { name: /Hindi/ })).toHaveAttribute("aria-pressed", "true");
  });

  it("hides the mic and the language switch in a browser that cannot listen", async () => {
    await openChat();
    expect(screen.queryByRole("button", { name: "Speak your message" })).toBeNull();
    expect(screen.queryByRole("group", { name: "Voice language" })).toBeNull();
    await userEvent.type(box(), "dosa{Enter}");
    expect(sent).toEqual(["dosa"]);
  });
});
