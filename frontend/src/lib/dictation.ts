/**
 * Voice input with the browser's own SpeechRecognition: no package, no API key, no backend call.
 *
 * It only ever hands text to the message box. Nothing here can send: a misheard "yes" could place
 * an order, so the user checks the words and presses Send. One mic, so one session at a time.
 * Genie is silent from before the mic opens until the browser says it has closed.
 */

import { setListening } from "./speech";

export type SpeechLang = "en-IN" | "hi-IN";

/** The parts of SpeechRecognition used here; TypeScript's DOM types do not include it. */
interface Recognition {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  onresult: ((event: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null;
  onerror: ((event: { error: string }) => void) | null;
  onend: (() => void) | null;
  start(): void;
  stop(): void;
  abort(): void;
}
type RecognitionClass = new () => Recognition;

interface Handlers {
  /** All the words heard so far in this session, replacing the earlier ones. */
  onText: (heard: string) => void;
  /** The mic closed. The message is for the user, or null when there is nothing to say. */
  onEnd: (message: string | null) => void;
}

const LANG_KEY = "twiggy-genie-voice-lang";
const NOTE_KEY = "twiggy-genie-voice-note";

const MESSAGES: Record<string, string | null> = {
  aborted: null,
  "not-allowed": "The mic is blocked. Allow it in your browser's site settings, or just type.",
  "service-not-allowed": "The mic is blocked. Allow it in your browser's site settings, or just type.",
  "audio-capture": "No microphone was found. You can still type.",
  "no-speech": "I did not hear anything. Tap the mic to try again, or just type.",
  network: "Could not reach your browser's speech service. You can still type.",
  "language-not-supported": "Your browser cannot listen in this language. You can still type.",
};
const FAILED = "The mic did not work this time. You can still type.";

function recognitionClass(): RecognitionClass | undefined {
  const w = window as unknown as Record<string, RecognitionClass | undefined>;
  return w.SpeechRecognition ?? w.webkitSpeechRecognition;
}
export const dictationSupported = () => typeof window !== "undefined" && !!recognitionClass();

export function loadVoiceLang(): SpeechLang {
  try {
    return localStorage.getItem(LANG_KEY) === "hi-IN" ? "hi-IN" : "en-IN";
  } catch {
    return "en-IN"; // storage blocked: the default
  }
}

export function saveVoiceLang(lang: SpeechLang): void {
  try {
    localStorage.setItem(LANG_KEY, lang);
  } catch {
    // storage blocked: the choice lasts until the page closes
  }
}

/** True the first time only: the user has not yet been told where their speech may go. */
export function firstUse(): boolean {
  try {
    if (localStorage.getItem(NOTE_KEY)) return false;
    localStorage.setItem(NOTE_KEY, "shown");
  } catch {
    // storage blocked: tell them again
  }
  return true;
}

interface Session {
  recognition: Recognition;
  /** Reports the end to the page once, then nothing more: no late words after Send. */
  finish: (message: string | null) => void;
  stopping: boolean;
}
let current: Session | null = null;
/** The last recognition that was started: an older one that closes late must not end the silence. */
let open: Recognition | null = null;
function closed(recognition: Recognition): void {
  if (open !== recognition) return;
  open = null;
  setListening(false);
}

/** Open the mic. Call it from a click, and only when dictationSupported(). */
export function startDictation(lang: SpeechLang, { onText, onEnd }: Handlers): void {
  const Recognition = recognitionClass();
  if (!Recognition) return;
  abortDictation();
  const recognition = new Recognition();
  recognition.lang = lang;
  recognition.interimResults = true; // show the words while the user speaks
  recognition.continuous = false; // a pause ends it, so the mic is never left open
  let reported = false;
  let heard = false;
  let error: string | null = null;
  const session: Session = {
    recognition,
    stopping: false,
    finish: (message) => {
      if (reported) return;
      reported = true;
      onEnd(message);
    },
  };
  recognition.onresult = (event) => {
    if (reported) return;
    const text = Array.from(event.results, (result) => result[0].transcript.trim()).join(" ").trim();
    if (!text) return;
    heard = true;
    onText(text);
  };
  recognition.onerror = (event) => {
    error = event.error;
  };
  recognition.onend = () => {
    const code = error ?? (heard || session.stopping ? "aborted" : "no-speech");
    session.finish(code in MESSAGES ? MESSAGES[code] : FAILED);
    if (current === session) current = null; // else a newer session has the mic
    closed(recognition);
  };
  current = session;
  open = recognition;
  setListening(true);
  try {
    recognition.start();
  } catch {
    session.finish(FAILED);
    current = null;
    closed(recognition);
  }
}

/** The user is done speaking: keep listening just long enough for the last words. */
export function stopDictation(): void {
  if (!current) return;
  if (current.stopping) return abortDictation(); // a second click: close it now
  current.stopping = true;
  current.recognition.stop();
}

/** Close the mic now, and take no more words: on Send, New chat, typing, or leaving the page. */
export function abortDictation(): void {
  const session = current;
  if (!session) return;
  current = null;
  session.finish(null);
  session.recognition.abort();
}
