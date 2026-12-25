/**
 * Genie's replies read aloud with the browser's own speechSynthesis: no package, no API key.
 *
 * What is said is a short version of what is on screen. A preview is spoken from its data, not
 * from the model's text, so the total the user hears is the total they would confirm.
 * The mic (dictation.ts) calls setListening(true) before it opens and setListening(false) after it
 * closes, so that it never hears Genie.
 */

import { useState } from "react";

import type { Preview, Turn } from "./chat";
import type { SpeechLang } from "./dictation";

const STORAGE_KEY = "twiggy-genie-read-aloud";
const LIST_NAMES = 3;
const MAX_PROSE = 300; // characters, about 20 seconds
const MORE = "and more on screen.";

export const speechSupported = () =>
  typeof window !== "undefined" && !!window.speechSynthesis && typeof window.SpeechSynthesisUtterance === "function";

export function loadReadAloud(): boolean {
  try {
    return localStorage.getItem(STORAGE_KEY) === "on";
  } catch {
    return false; // storage blocked: off, as by default
  }
}

export function saveReadAloud(on: boolean): void {
  try {
    localStorage.setItem(STORAGE_KEY, on ? "on" : "off");
  } catch {
    // storage blocked: the choice lasts until the page closes
  }
}

/** The speaker button's state. toggle is missing when the browser cannot speak: then no button. */
export function useReadAloud(): { readAloud: boolean; toggle?: () => void } {
  const [readAloud, setReadAloud] = useState(loadReadAloud);
  const toggle = () => {
    if (readAloud) stopSpeaking();
    saveReadAloud(!readAloud);
    setReadAloud(!readAloud);
  };
  return { readAloud, toggle: speechSupported() ? toggle : undefined };
}

// --- What to say ---

const spokenRupees = (amount: string | number) => `${String(amount).replace(/,/g, "")} rupees`;

/** One line without ids, markdown or symbols a voice would read out. */
function clean(line: string): string {
  return line
    .replace(/[\u00a0\u202f]/g, " ")
    .replace(/\u2011/g, "-")
    .replace(/[[(]\s*[DR]\d{3,}\s*[\])]|\bD\d{4,}\b/g, "")
    .replace(/\p{Extended_Pictographic}(?:\uFE0F|\u200D\p{Extended_Pictographic})*|[★☆]/gu, "")
    .replace(/[*_`#]/g, "")
    .replace(/\b(?:order\s*(?:id)?\s*:?\s*)?[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b,?/gi, "")
    .replace(/(?:₹|\bRs\.?)\s*(\d[\d,]*(?:\.\d+)?)/g, (_, amount: string) => spokenRupees(amount))
    .replace(/(\d+)\s*[x×]\s*(?=[\d.]+ rupees)/g, "$1 at ")
    .replace(/(\d+)\s*[x×]\s+/g, "$1 ")
    .replace(/\s*×\s*(?=\d)/g, ", ")
    .replace(/≤\s*/g, "up to ")
    .replace(/[~≈]\s*(?=\d)/g, "about ")
    .replace(/(\d)\s*min\b\.?/g, "$1 minutes")
    .replace(/\s*[·|→]\s*/g, ", ")
    .replace(/\s+/g, " ")
    .replace(/\s+([,.!?:।])/g, "$1")
    .trim();
}

const sentence = (text: string) => (/[.!?:।][)"”]?$/.test(text) ? text : `${text}.`);

/** "**Vada Pav** [D0505] – ₹92, 19 min" -> "Vada Pav, 92 rupees." Without a price, all of it. */
function listItem(line: string): string {
  const price = /(?:₹|\bRs\.?)\s*(\d[\d,]*)/.exec(line);
  const text = clean(line);
  if (!price) return sentence(text);
  const name = clean(line.split(/\s[–—-]\s|[–—:,|→₹]|\bRs\b/)[0]);
  return name ? `${name}, ${spokenRupees(price[1])}.` : sentence(text);
}

function shortReply(reply: string): string {
  const said: string[] = [];
  let items: string[] = [];
  let prose = 0;
  let cut = false;
  const flush = () => {
    said.push(...items.slice(0, LIST_NAMES).map(listItem));
    if (items.length > LIST_NAMES) said.push(MORE);
    items = [];
  };
  for (const line of reply.split("\n")) {
    if (!line.trim()) continue;
    const bullet = /^\s*(?:[-*•]|\d+[.)])\s+(.*)$/.exec(line);
    // Some replies list dishes without bullets: "Vada Pav [D0505] ₹92".
    if (bullet || (/\[D\d+\]/.test(line) && !/[.!?]\s*$/.test(line))) {
      items.push(bullet ? bullet[1] : line);
      continue;
    }
    if (items.length && /^\s{2,}/.test(line)) continue; // details under a dish
    flush();
    for (const part of clean(line).split(/(?<=[.!?।])\s+/)) {
      if (!/[\p{L}\p{N}]/u.test(part)) continue;
      prose += part.length;
      if (prose > MAX_PROSE) cut = true;
      else said.push(sentence(part));
    }
  }
  flush();
  if (cut && said[said.length - 1] !== MORE) said.push(MORE);
  return said.join(" ");
}

function spokenPreview(preview: Preview): string {
  const names = preview.items.slice(0, LIST_NAMES).map(clean).join(", ");
  // This one only repeats the rules the user gave; the others need the user's eyes.
  const warned = preview.warnings.some((w) => w.code !== "EXTRA_RULES_APPLIED");
  return [
    names && `Your order: ${names}${preview.items.length > LIST_NAMES ? `, ${MORE}` : "."}`,
    `Total ${spokenRupees(preview.total)}.`,
    preview.eta_minutes && `Arrives in about ${preview.eta_minutes} minutes.`,
    warned && "Check the warning on screen first.",
    "Say or type yes to confirm.",
  ]
    .filter(Boolean)
    .join(" ");
}

/** What to say for a finished turn; "" for nothing. Only a preview that is still current counts. */
export function spokenReply(turn: Turn, activePreview: string | null): string {
  for (const block of turn.blocks) {
    if (block.kind === "error") return ""; // the reply may be cut off; the page shows the error
    if (block.kind === "preview" && block.preview.confirmation_id === activePreview) return spokenPreview(block.preview);
  }
  // The answer comes after the last tool; an offer to save an allergy may follow it as more text.
  const lastTool = turn.blocks.map((block) => block.kind).lastIndexOf("tools");
  const answer = turn.blocks.slice(lastTool + 1).filter((block) => block.kind === "text");
  return shortReply(answer.map((block) => block.text).join("\n"));
}

// --- In which voice ---

/** Common Hinglish words that are not English and are not used in dish or restaurant names. */
const HINGLISH = new Set(
  ("hai hain hoon aap aapka aapke aapki aapko mein kya kaise nahi nahin haan karo karein karna kar chahiye " +
    "raha rahi rahe gaya gayi diya wala wali liye aur yeh abhi bhi theek mujhe tumhara").split(" "),
);

/** Hindi for a reply in Hindi script or Hinglish, or when the user chose Hindi. */
export function speechLang(reply: string, choseHindi = false): SpeechLang {
  if (choseHindi || /[\u0900-\u097F]/.test(reply)) return "hi-IN";
  const words = new Set(reply.toLowerCase().match(/[a-z]+/g));
  return [...words].filter((word) => HINGLISH.has(word)).length >= 2 ? "hi-IN" : "en-IN";
}

/** The exact voice, else the same language, else Indian English, else whatever there is. */
export function pickVoice(voices: SpeechSynthesisVoice[], lang: SpeechLang): SpeechSynthesisVoice | null {
  const tag = (voice: SpeechSynthesisVoice) => voice.lang.replace("_", "-").toLowerCase();
  const starts = (prefix: string) => voices.find((voice) => tag(voice).startsWith(prefix));
  return starts(lang.toLowerCase()) ?? starts(lang.slice(0, 2)) ?? starts("en-in") ?? voices[0] ?? null;
}

// --- Speaking ---

let listening = false;

export function stopSpeaking(): void {
  if (speechSupported()) window.speechSynthesis.cancel();
}

/** The mic opened or closed. Opening stops Genie, and nothing is spoken until it closes. */
export function setListening(on: boolean): void {
  listening = on;
  if (on) stopSpeaking();
}

export function speak(text: string, lang: SpeechLang): void {
  if (!speechSupported() || listening) return;
  stopSpeaking();
  const voice = pickVoice(window.speechSynthesis.getVoices(), lang);
  // One utterance per sentence: Chrome's online voices stop partway through a long one.
  for (const part of text.split(/(?<=[.!?।])\s+/)) {
    if (!part) continue;
    const utterance = new SpeechSynthesisUtterance(part);
    utterance.voice = voice;
    utterance.lang = voice?.lang ?? lang;
    window.speechSynthesis.speak(utterance);
  }
}
