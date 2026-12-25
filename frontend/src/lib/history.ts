/**
 * The chats of this tab: the open one, and the ones the user left (logo, New chat), so that going
 * home never loses a conversation. Kept in sessionStorage, which signing out clears.
 */

import { initialChat, type ChatState } from "./chat";

export interface PastChat {
  id: string;
  title: string;
  state: ChatState;
}

const MAX_PAST = 10;
const openKey = (userId: string) => `twiggy-genie-chat:${userId}`;
const pastKey = (userId: string) => `twiggy-genie-past:${userId}`;

function read<T>(key: string): T | null {
  try {
    return JSON.parse(sessionStorage.getItem(key) ?? "null") as T | null;
  } catch {
    return null; // storage blocked, or not JSON
  }
}

function write(key: string, value: unknown): boolean {
  try {
    sessionStorage.setItem(key, JSON.stringify(value));
    return true;
  } catch {
    return false; // storage blocked or full
  }
}

export function loadChat(userId: string): ChatState {
  const state = read<ChatState>(openKey(userId));
  if (!state || !Array.isArray(state.turns)) return initialChat;
  // A turn that was streaming when the page closed cannot resume.
  // initialChat first: a chat saved by an older version of the page lacks newer fields.
  return { ...initialChat, ...state, busy: false, turns: state.turns.map((t) => ({ ...t, done: true })) };
}

export const saveChat = (userId: string, state: ChatState) => void write(openKey(userId), state);

export function pastChats(userId: string): PastChat[] {
  const chats = read<PastChat[]>(pastKey(userId));
  return Array.isArray(chats) ? chats : [];
}

function savePast(userId: string, chats: PastChat[]): void {
  let kept = chats.slice(0, MAX_PAST);
  while (!write(pastKey(userId), kept) && kept.length > 1) kept = kept.slice(0, -1); // full: drop the oldest
}

/** Leave a chat: it moves to the front of the past ones. An empty chat is not kept. */
export function keepChat(userId: string, state: ChatState): void {
  const first = state.turns[0];
  if (!first) return;
  const others = pastChats(userId).filter((chat) => chat.id !== first.id);
  savePast(userId, [{ id: first.id, title: first.user, state: { ...state, busy: false } }, ...others]);
}

/** The logo, and a message from the home screen: the saved chat becomes a past one, so /chat opens
 * at its start. */
export function leaveSavedChat(userId: string): void {
  keepChat(userId, loadChat(userId));
  saveChat(userId, initialChat);
}

/** From the home screen: this past chat becomes the open one. */
export function openPastChat(userId: string, chat: PastChat): void {
  leaveSavedChat(userId);
  removePast(userId, chat.id); // it is the open chat now, and is kept again when left
  saveChat(userId, { ...chat.state, activePreview: null, activeConfirm: null });
}

export function removePast(userId: string, id: string): void {
  savePast(userId, pastChats(userId).filter((chat) => chat.id !== id));
}
