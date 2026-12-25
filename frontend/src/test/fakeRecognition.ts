/** A fake SpeechRecognition: the test says what is heard, and when the mic closes. */
export class FakeRecognition {
  static all: FakeRecognition[] = [];
  static get last() {
    return FakeRecognition.all[FakeRecognition.all.length - 1];
  }
  lang = "";
  continuous = true;
  interimResults = false;
  open = false;
  onresult: ((event: unknown) => void) | null = null;
  onerror: ((event: { error: string }) => void) | null = null;
  onend: (() => void) | null = null;
  start = vi.fn(() => {
    this.open = true;
  });
  /** Like the browser: closing is reported a little later, with end(). */
  stop = vi.fn();
  abort = vi.fn();
  constructor() {
    FakeRecognition.all.push(this);
  }
  hear(...parts: string[]) {
    this.onresult?.({ results: parts.map((transcript) => [{ transcript }]) });
  }
  end(error?: string) {
    if (error) this.onerror?.({ error });
    this.open = false;
    this.onend?.();
  }
}

export function installFakeRecognition(name = "webkitSpeechRecognition") {
  FakeRecognition.all = [];
  vi.stubGlobal(name, FakeRecognition);
  return FakeRecognition;
}
