import { installFakeSpeech, voice } from "../test/fakeSpeech";
import type { Block, Preview, Turn } from "./chat";
import {
  loadReadAloud,
  pickVoice,
  saveReadAloud,
  setListening,
  speak,
  speechLang,
  speechSupported,
  spokenReply,
  stopSpeaking,
} from "./speech";

const turn = (...blocks: Block[]): Turn => ({ id: "t", user: "hi", blocks, done: true });
const say = (text: string) => spokenReply(turn({ kind: "text", text }), null);
const preview = (changes: Partial<Preview> = {}): Block => ({
  kind: "preview",
  preview: {
    confirmation_id: "c1", total: 1456, items: ["2 x Butter Chicken (Regular) [D0418]"], restaurant: "Masala Kitchen 17",
    delivery_address: "City centre, Pune", eta_minutes: 29, required_acknowledgements: [], warnings: [], expires_at: null,
    ...changes,
  }, // prettier-ignore
});

afterEach(() => {
  setListening(false);
  vi.unstubAllGlobals();
  localStorage.clear();
});

describe("spokenReply", () => {
  it("drops ids, markdown and emoji, and says prices in words", () => {
    const text = say("I added the **Egg Fried Rice** [D0464] for ₹1,286! 🎉 It is from Royal Co 19 (R019).");
    expect(text).toBe("I added the Egg Fried Rice for 1286 rupees! It is from Royal Co 19.");
  });

  it("says the first 3 names with prices of a list, then that more is on screen", () => {
    const text = say(
      "Here are some options:\n\n- **Vada Pav** [D0505] – ₹92, ★4.5, 19 min\n- Bhel Puri (Regular) [D0508] ₹138\n" +
        "  Spice level: 3\n- Jeera Rice: ₹341 | veg\n- Dabeli [D0600] – ₹143\n\nWhich one would you like?",
    );
    expect(text).toBe(
      "Here are some options: Vada Pav, 92 rupees. Bhel Puri (Regular), 138 rupees. Jeera Rice, 341 rupees. " +
        "and more on screen. Which one would you like?",
    );
  });

  it("does not claim more for a list of 3, and reads dish lines without bullets as a list", () => {
    expect(say("Vada Pav [D0505] ₹92  \nBhel Puri [D0508] ₹138  \nJeera Rice [D0208] ₹341")).toBe(
      "Vada Pav, 92 rupees. Bhel Puri, 138 rupees. Jeera Rice, 341 rupees.",
    );
  });

  it("does not read out an order id", () => {
    const text = say("Your order is placed!\n**Order ID:** b3f5053b-8257-43c1-823f-9c9664ce599e\n**Total:** ₹143");
    expect(text).toBe("Your order is placed! Total: 143 rupees.");
    expect(say("Your order is placed! Order ID **dfad1fd2-4235-4575-9092-b7e8bd0436d1**, total ₹143.")).toBe(
      "Your order is placed! total 143 rupees.",
    );
  });

  it("cuts a long reply at a sentence and points to the screen", () => {
    const text = say("This dish has a rich gravy and soft paneer. ".repeat(20));
    expect(text.length).toBeLessThan(340);
    expect(text).toMatch(/paneer\. and more on screen\.$/);
  });

  it("uses only the last text, never the tool trace, and says nothing for a failed turn", () => {
    const tools: Block = { kind: "tools", tools: [{ id: "1", name: "get_menu", args: {}, status: "ok", summary: "SECRET" }] };
    const text = (t: string): Block => ({ kind: "text", text: t });
    expect(spokenReply(turn(text("Let me look."), tools, text("Found it.")), null)).toBe("Found it.");
    const error: Block = { kind: "error", error: { code: "X", message: "m", retryAfter: null, retryable: false } };
    expect(spokenReply(turn(text("Half an ans"), error), null)).toBe("");
    expect(spokenReply(turn(tools), null)).toBe("");
  });

  it("says the answer as well as the offer to save an allergy that follows it", () => {
    const blocks: Block[] = [
      { kind: "tools", tools: [] }, { kind: "text", text: "These have no peanuts." },
      { kind: "save_offer", allergens: ["peanut"] }, { kind: "text", text: "Say save it to keep that." },
    ]; // prettier-ignore
    expect(spokenReply(turn(...blocks), null)).toBe("These have no peanuts. Say save it to keep that.");
  });

  it("handles symbols found in real replies", () => {
    expect(say("Items: Rogan Josh × 1 – ₹272")).toBe("Items: Rogan Josh, 1 – 272 rupees.");
    expect(say("Item: Masala Dosa – 1 × ₹272")).toBe("Item: Masala Dosa – 1 at 272 rupees."); // not "1 272"
    expect(say("They fit your budget (≤ ₹400).")).toBe("They fit your budget (up to 400 rupees).");
    expect(say("Add one? (Just say which.)")).toBe("Add one? (Just say which.)");
  });

  it("always says a preview's dishes, total, time and how to confirm, whatever the model wrote", () => {
    for (const reply of ["Here you go.", "- **Total:** ₹1\n- ETA: 5 min\n\nShall I place the order?"]) {
      expect(spokenReply(turn(preview(), { kind: "text", text: reply }), "c1")).toBe(
        "Your order: 2 Butter Chicken (Regular). Total 1456 rupees. Arrives in about 29 minutes. Say or type yes to confirm.",
      );
    }
    expect(spokenReply(turn(preview()), "c1")).toContain("Total 1456 rupees");
  });

  it("mentions a preview's warning, but not the note that chat rules were applied", () => {
    const warned = (code: string) => spokenReply(turn(preview({ warnings: [{ code, message: "m" }] })), "c1");
    expect(warned("UNVERIFIED_ALLERGENS")).toContain("Check the warning on screen first.");
    expect(warned("EXTRA_RULES_APPLIED")).not.toContain("warning");
  });

  it("does not ask for a yes to a preview that is no longer current", () => {
    expect(spokenReply(turn(preview(), { kind: "text", text: "I changed the cart." }), null)).toBe("I changed the cart.");
  });
});

describe("language and voice", () => {
  it("uses Hindi for Hindi script, Hinglish, or when the user chose it", () => {
    expect(speechLang("यह रहा आपका ऑर्डर")).toBe("hi-IN");
    expect(speechLang("Aapka order ready hai, confirm karein?")).toBe("hi-IN");
    expect(speechLang("Here is your order.", true)).toBe("hi-IN");
    expect(speechLang("Here is the Paneer ka Salan from Ghar ki Rasoi. Shall I place the order?")).toBe("en-IN");
  });

  it("prefers the exact voice, then the language, then Indian English, then any", () => {
    const pick = (lang: "en-IN" | "hi-IN", ...langs: string[]) => pickVoice(langs.map(voice), lang)?.lang;
    expect(pick("en-IN", "en-US", "en_IN")).toBe("en_IN"); // Android writes en_IN
    expect(pick("en-IN", "fr-FR", "en-GB")).toBe("en-GB");
    expect(pick("hi-IN", "en-US", "en-IN", "hi-IN")).toBe("hi-IN");
    expect(pick("hi-IN", "en-US", "en-IN")).toBe("en-IN");
    expect(pick("hi-IN", "fr-FR")).toBe("fr-FR");
    expect(pick("en-IN")).toBeUndefined();
  });
});

describe("speaking", () => {
  it("speaks with the picked voice, replacing what was being said", () => {
    const fake = installFakeSpeech();
    speak("First.", "en-IN");
    speak("Doosra. Teesra.", "hi-IN");
    expect(fake.queue.map((u) => u.text)).toEqual(["Doosra.", "Teesra."]);
    expect(fake.queue[0]).toMatchObject({ lang: "hi-IN", voice: { lang: "hi-IN" } });
    stopSpeaking();
    expect(fake.queue).toEqual([]);
  });

  it("asks for the language when the browser has not listed its voices yet", () => {
    const fake = installFakeSpeech([]);
    speak("Hello.", "en-IN");
    expect(fake.queue[0]).toMatchObject({ lang: "en-IN", voice: null });
  });

  it("stops when the mic starts and stays silent while it listens", () => {
    const fake = installFakeSpeech();
    speak("Hello.", "en-IN");
    setListening(true);
    expect(fake.queue).toEqual([]);
    speak("Not now.", "en-IN");
    expect(fake.queue).toEqual([]);
    setListening(false);
    speak("Now.", "en-IN");
    expect(fake.queue).toHaveLength(1);
  });

  it("does nothing, without an error, in a browser that cannot speak", () => {
    expect(speechSupported()).toBe(false);
    speak("Hello.", "en-IN");
    stopSpeaking();
    setListening(true);
    installFakeSpeech();
    expect(speechSupported()).toBe(true);
  });
});

describe("the saved choice", () => {
  it("is off by default, remembered, and survives blocked storage", () => {
    expect(loadReadAloud()).toBe(false);
    saveReadAloud(true);
    expect(loadReadAloud()).toBe(true);
    saveReadAloud(false);
    expect(loadReadAloud()).toBe(false);
    const blocked = () => {
      throw new Error("blocked");
    };
    vi.stubGlobal("localStorage", { getItem: blocked, setItem: blocked, clear: () => undefined });
    expect(() => saveReadAloud(true)).not.toThrow();
    expect(loadReadAloud()).toBe(false);
  });
});
