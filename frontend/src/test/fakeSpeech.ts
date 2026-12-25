/** A fake speechSynthesis: records what would be said, and forgets the queue on cancel(). */
export class FakeUtterance {
  lang = "";
  voice: SpeechSynthesisVoice | null = null;
  constructor(public text: string) {}
}

export const voice = (lang: string) => ({ lang, name: lang }) as SpeechSynthesisVoice;

export function installFakeSpeech(voices = [voice("en-US"), voice("en-IN"), voice("hi-IN")]) {
  const fake = {
    /** Queued now: empty after cancel(). */
    queue: [] as FakeUtterance[],
    /** Everything ever spoken. */
    said: [] as FakeUtterance[],
    getVoices: () => voices,
    speak: vi.fn((utterance: FakeUtterance) => {
      fake.queue.push(utterance);
      fake.said.push(utterance);
    }),
    cancel: vi.fn(() => {
      fake.queue = [];
    }),
    text: () => fake.said.map((u) => u.text).join(" "),
  };
  vi.stubGlobal("speechSynthesis", fake);
  vi.stubGlobal("SpeechSynthesisUtterance", FakeUtterance);
  return fake;
}
