/**
 * The chat as state: what each of Genie's events does to the screen.
 *
 * A pure reducer, so every gate-related state (the preview's Confirm button, the second question
 * for a large order, the busy error) is tested without a browser. The backend decides what is
 * allowed; this only shows it. Confirm just sends "yes", and Genie's code gate checks it.
 */

import type { Cart, User } from "./api";
import { toResults, type ResultsView } from "./results";
import type { SSEEvent } from "./sse";
import { json } from "./sse";

export type ToolStatus = "running" | "ok" | "blocked" | "error";

export interface ToolTrace {
  id: string;
  name: string;
  args: unknown;
  status: ToolStatus;
  summary?: string;
  code?: string | null;
}

export interface Preview {
  confirmation_id: string;
  total: number;
  items: string[];
  restaurant: string | null;
  delivery_address: string | null;
  eta_minutes: number | null;
  required_acknowledgements: string[];
  warnings: { code: string; message: string }[];
  expires_at: string | null;
}

export interface ConfirmNeeded {
  confirmation_id: string;
  total: number;
  required_acknowledgements: string[];
  high_value_limit: number;
  budget: number | null;
}

export interface PlacedOrder {
  order_id: string;
  status: string;
  total: number;
  eta_minutes: number | null;
  restaurant_name: string | null;
}

export interface ChatError {
  code: string;
  message: string;
  retryAfter: number | null;
  retryable: boolean;
}

/** Allergies and diet the user stated in this chat. Genie's code adds them to every check. */
export interface ChatRules {
  allergens: string[];
  other_allergens: string[];
  diet: string | null;
  /** The lowest order total the user stated in this chat ("under 350"); Genie's code enforces it. */
  max_total?: number | null;
}

export type Block =
  | { kind: "text"; text: string }
  | { kind: "save_offer"; allergens: string[] }
  | { kind: "tools"; tools: ToolTrace[] }
  | { kind: "results"; results: ResultsView }
  | { kind: "preview"; preview: Preview }
  | { kind: "confirm"; confirm: ConfirmNeeded }
  | { kind: "order"; order: PlacedOrder }
  | { kind: "error"; error: ChatError };

export interface TurnMeta {
  models: string[];
  latency_ms: number;
  tokens_in: number;
  tokens_out: number;
  cost_usd: number;
  waited_seconds: number;
}

export interface Turn {
  id: string;
  user: string;
  blocks: Block[];
  done: boolean;
  meta?: TurnMeta;
}

/** The profile the server read for a turn (sent in its start event). */
export interface TurnProfile {
  diet: string;
  allergens: string[];
  other_allergens: string[];
  city: string;
  budget: number | null;
}

/** True when the header's user is not the profile Genie just used: it changed elsewhere. */
export function profileDiffers(user: User, profile: TurnProfile): boolean {
  const allergies = (a: string[], b: string[]) => [...a, ...b].sort().join("|");
  return (
    user.diet !== profile.diet ||
    user.city !== profile.city ||
    (user.default_budget ?? null) !== (profile.budget ?? null) ||
    allergies(user.allergens, user.other_allergens) !== allergies(profile.allergens, profile.other_allergens)
  );
}

export interface ChatState {
  conversationId: string | null;
  turns: Turn[];
  cart: Cart | null;
  busy: boolean;
  /** The preview whose Confirm button is live: the newest one, until the cart changes. */
  activePreview: string | null;
  /** The large-order question waiting for its second yes. */
  activeConfirm: string | null;
  chatRules: ChatRules | null;
  /** Allergies saved to the profile from this chat; their offers are done. */
  saved: string[];
  /** Goes up when Genie saved to the profile, so the page reloads the user. */
  profileVersion: number;
  /** The profile the latest turn ran with, so the header can catch up with it. */
  turnProfile: TurnProfile | null;
}

export type Action =
  | { type: "send"; text: string; turnId: string }
  | { type: "event"; event: SSEEvent }
  | { type: "fail"; code: string; message: string; retryAfter?: number | null }
  | { type: "ended" }
  | { type: "cart"; cart: Cart }
  | { type: "reset" }
  | { type: "open"; state: ChatState };

export const initialChat: ChatState = {
  conversationId: null,
  turns: [],
  cart: null,
  busy: false,
  activePreview: null,
  activeConfirm: null,
  chatRules: null,
  saved: [],
  profileVersion: 0,
  turnProfile: null,
};

/** Worth a retry button: the request itself was fine. */
const RETRYABLE = new Set([
  "GENIE_BUSY", "GENIE_UNAVAILABLE", "NETWORK_ERROR", "RATE_LIMITED", "TURN_IN_PROGRESS",
  "INTERNAL_ERROR",
]); // prettier-ignore

const FRIENDLY: Record<string, string> = {
  GENIE_BUSY: "Genie is busy right now: the AI service has reached its per-minute limit. Try again shortly.",
  TURN_IN_PROGRESS: "Genie is still answering your last message. Give it a moment.",
  CONVERSATION_NOT_FOUND: "That conversation has ended. Your next message starts a new one.",
};

export function chatError(code: string, message: string, retryAfter: number | null = null): ChatError {
  return { code, message: FRIENDLY[code] ?? message, retryAfter, retryable: RETRYABLE.has(code) };
}

function updateLastTurn(state: ChatState, change: (turn: Turn) => Turn): ChatState {
  if (state.turns.length === 0) return state;
  const turns = state.turns.slice();
  turns[turns.length - 1] = change(turns[turns.length - 1]);
  return { ...state, turns };
}

function pushBlock(state: ChatState, block: Block): ChatState {
  return updateLastTurn(state, (turn) => ({ ...turn, blocks: [...turn.blocks, block] }));
}

function finish(state: ChatState, error?: ChatError): ChatState {
  const ended = updateLastTurn(state, (turn) => ({
    ...turn,
    done: true,
    blocks: error ? [...turn.blocks, { kind: "error", error }] : turn.blocks,
  }));
  return { ...ended, busy: false };
}

function onEvent(state: ChatState, event: SSEEvent): ChatState {
  const data = json<Record<string, any>>(event) ?? {};
  switch (event.event) {
    case "start":
      return {
        ...state,
        conversationId: data.conversation_id ?? state.conversationId,
        turnProfile: (data.profile as TurnProfile | undefined) ?? state.turnProfile,
      };
    case "text":
      return updateLastTurn(state, (turn) => {
        const blocks = turn.blocks.slice();
        const last = blocks[blocks.length - 1];
        if (last?.kind === "text") blocks[blocks.length - 1] = { kind: "text", text: last.text + data.delta };
        else blocks.push({ kind: "text", text: String(data.delta ?? "") });
        return { ...turn, blocks };
      });
    case "tool_call": {
      const trace: ToolTrace = { id: data.id, name: data.name, args: data.args, status: "running" };
      return updateLastTurn(state, (turn) => {
        const blocks = turn.blocks.slice();
        const last = blocks[blocks.length - 1];
        if (last?.kind === "tools") blocks[blocks.length - 1] = { kind: "tools", tools: [...last.tools, trace] };
        else blocks.push({ kind: "tools", tools: [trace] });
        return { ...turn, blocks };
      });
    }
    case "tool_result": {
      const status: ToolStatus = data.blocked ? "blocked" : data.ok ? "ok" : "error";
      const next = updateLastTurn(state, (turn) => ({
        ...turn,
        blocks: turn.blocks.map((block) =>
          block.kind !== "tools"
            ? block
            : {
                kind: "tools",
                tools: block.tools.map((t) =>
                  t.id === data.id ? { ...t, status, summary: data.summary, code: data.code ?? null } : t,
                ),
              },
        ),
      }));
      // The cart changed, so the shown preview no longer applies (the backend drops it too).
      if (data.name === "add_to_cart" && data.ok) return { ...next, activePreview: null, activeConfirm: null };
      return next;
    }
    case "results":
      // Cards come from the cleaned tool data the model was given, never from parsing its text.
      return pushBlock(state, { kind: "results", results: toResults(String(data.tool ?? ""), data.data) });
    case "cart":
      return { ...state, cart: data as Cart };
    case "chat_rules":
      return {
        ...state,
        chatRules: data as ChatRules,
        // New rules: the server dropped the preview that was checked with the old ones.
        ...(describeRules(data as ChatRules) !== describeRules(state.chatRules) ? { activePreview: null, activeConfirm: null } : {}),
      };
    case "save_offer":
      return pushBlock(state, { kind: "save_offer", allergens: data.allergens ?? [] });
    case "profile_updated":
      return {
        ...state,
        saved: [...new Set([...state.saved, ...(data.allergens ?? []), ...(data.other_allergens ?? [])])],
        profileVersion: state.profileVersion + 1,
      };
    case "preview":
      return {
        ...pushBlock(state, { kind: "preview", preview: data as Preview }),
        activePreview: data.confirmation_id,
        activeConfirm: null,
      };
    case "confirm_needed":
      return {
        ...pushBlock(state, { kind: "confirm", confirm: data as ConfirmNeeded }),
        activePreview: null,
        activeConfirm: data.confirmation_id,
      };
    case "order_placed":
      return {
        ...pushBlock(state, { kind: "order", order: data as PlacedOrder }),
        cart: { items: [], total: 0 }, // Twiggy empties the cart when an order is placed
        activePreview: null,
        activeConfirm: null,
      };
    case "error":
      return pushBlock(state, {
        kind: "error",
        error: chatError(data.code ?? "ERROR", data.message ?? "", typeof data.retry_after === "number" ? data.retry_after : null),
      });
    case "done":
      return {
        ...updateLastTurn(state, (turn) => ({ ...turn, done: true, meta: data as TurnMeta })),
        busy: false,
      };
    default:
      return state; // an event this version does not know: ignore it
  }
}

export function chatReducer(state: ChatState, action: Action): ChatState {
  switch (action.type) {
    case "send":
      return {
        ...state,
        busy: true,
        turns: [...state.turns, { id: action.turnId, user: action.text, blocks: [], done: false }],
      };
    case "event":
      return onEvent(state, action.event);
    case "fail": {
      const next = finish(state, chatError(action.code, action.message, action.retryAfter ?? null));
      return action.code === "CONVERSATION_NOT_FOUND" ? { ...next, conversationId: null } : next;
    }
    case "ended": {
      const last = state.turns[state.turns.length - 1];
      if (!last || last.done) return { ...state, busy: false };
      return finish(state, chatError("NETWORK_ERROR", "The connection dropped before Genie finished. Try again."));
    }
    case "cart":
      return { ...state, cart: action.cart };
    case "reset":
      // The cart lives on the server, across chats. Chat rules belong to the chat that is ending.
      return { ...initialChat, cart: state.cart };
    case "open": // a past chat, as it was left; the cart is today's, so its preview no longer counts
      return {
        ...initialChat,
        ...action.state,
        cart: state.cart,
        busy: false,
        activePreview: null,
        activeConfirm: null,
        turns: action.state.turns.map((turn) => ({ ...turn, done: true })),
      };
  }
}

/**
 * The dishes Genie added to the cart or previewed in this turn, for the "Genie's pick" label.
 * Read from the tool trace and the preview, never from Genie's text. A refused add, or a dish
 * added and then removed, is not a pick.
 */
export function pickedDishes(turn: Turn): string[] {
  const picks = new Set<string>();
  for (const block of turn.blocks) {
    if (block.kind === "tools") {
      for (const tool of block.tools) {
        const args = tool.args as { dish_id?: unknown; quantity?: unknown } | null | undefined;
        if (tool.name !== "add_to_cart" || tool.status !== "ok" || typeof args?.dish_id !== "string") continue;
        const id = args.dish_id.trim().toUpperCase();
        if (args.quantity === 0) picks.delete(id);
        else picks.add(id);
      }
    } else if (block.kind === "preview") {
      for (const item of block.preview.items) {
        const id = /\[(D\d+)\]\s*$/.exec(item)?.[1];
        if (id) picks.add(id);
      }
    }
  }
  return [...picks];
}

/** A compact one-line view of a tool's arguments for the trace card. */
export function shortArgs(args: unknown, max = 90): string {
  if (args === null || args === undefined) return "";
  if (typeof args === "string") return args.length > max ? `${args.slice(0, max - 1)}…` : args;
  const parts = Object.entries(args as Record<string, unknown>).map(
    ([key, value]) => `${key}: ${typeof value === "string" ? `"${value}"` : JSON.stringify(value)}`,
  );
  const text = parts.join(", ");
  return text.length > max ? `${text.slice(0, max - 1)}…` : text;
}

export function cartCount(cart: Cart | null): number {
  return (cart?.items ?? []).reduce((sum, line) => sum + line.quantity, 0);
}

/** "dairy, sesame · veg diet": what the badge shows. */
export function describeRules(rules: ChatRules | null): string {
  if (!rules) return "";
  const parts = [...rules.allergens, ...rules.other_allergens].map((a) => a.replace("_", " "));
  const text = parts.length ? `no ${parts.join(", ")}` : "";
  const limit = rules.max_total ? `total ≤ ₹${rules.max_total}` : "";
  return [text, rules.diet ? `${rules.diet} only` : "", limit].filter(Boolean).join(" · ");
}
