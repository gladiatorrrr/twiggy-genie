import { useCallback, useEffect, useReducer, useRef, useState } from "react";
import { Link } from "react-router";

import { CartPanel } from "../components/CartPanel";
import { ConfirmCard, ErrorNote, OrderCard, PreviewCard } from "../components/Cards";
import { Composer } from "../components/Composer";
import { Logo } from "../components/Logo";
import { RichText } from "../components/RichText";
import { ToolTrace } from "../components/ToolTrace";
import { api, DIET_LABELS, type Order } from "../lib/api";
import { useAuth } from "../lib/auth";
import {
  cartCount,
  chatReducer,
  describeRules,
  initialChat,
  type Block,
  type ChatState,
  type Turn,
  profileDiffers,
} from "../lib/chat";
import { rupees } from "../lib/format";
import { sendToGenie } from "../lib/genie";

const EXAMPLES = [
  "Something spicy under ₹300",
  "A dosa that arrives in 30 minutes",
  "Biryani for two under ₹700",
  "Something light and not fried for dinner",
];

const saved = (userId: string) => `twiggy-genie-chat:${userId}`;

function restore(userId: string): ChatState {
  try {
    const state = JSON.parse(sessionStorage.getItem(saved(userId)) ?? "null") as ChatState | null;
    if (!state) return initialChat;
    // A turn that was streaming when the page closed cannot resume.
    // initialChat first: a chat saved by an older version of the page lacks newer fields.
    return { ...initialChat, ...state, busy: false, turns: state.turns.map((t) => ({ ...t, done: true })) };
  } catch {
    return initialChat;
  }
}

/** "Your usual" chips: the restaurants of recent orders that were not cancelled. */
function usualFrom(orders: Order[]): string[] {
  const names = orders.filter((o) => o.status !== "CANCELLED").map((o) => o.restaurant_name);
  return [...new Set(names)].slice(0, 2);
}

export function Chat() {
  const { user, signOut, setUser } = useAuth();
  const [state, dispatch] = useReducer(chatReducer, user!.id, restore);
  const [usual, setUsual] = useState<string[]>([]);
  const [cartOpen, setCartOpen] = useState(false);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const endRef = useRef<HTMLDivElement>(null);
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    sessionStorage.setItem(saved(user!.id), JSON.stringify(state));
  }, [state, user]);

  // Genie saved chat allergies to the profile: show the new profile everywhere.
  useEffect(() => {
    if (state.profileVersion > 0) api.me().then(setUser, () => undefined);
  }, [state.profileVersion, setUser]);

  // The profile changed in another tab or device: Genie's turn used the new one, so show it.
  // At most once per turn, so a profile changed again since then cannot loop.
  const checkedProfile = useRef<ChatState["turnProfile"]>(null);
  useEffect(() => {
    const profile = state.turnProfile;
    if (!profile || checkedProfile.current === profile) return;
    checkedProfile.current = profile;
    if (profileDiffers(user!, profile)) api.me().then(setUser, () => undefined);
  }, [state.turnProfile, user, setUser]);

  // Coming back to this tab: the profile may have been changed meanwhile.
  useEffect(() => {
    const refresh = () => {
      if (document.visibilityState === "visible") api.me().then(setUser, () => undefined);
    };
    document.addEventListener("visibilitychange", refresh);
    return () => document.removeEventListener("visibilitychange", refresh);
  }, [setUser]);

  useEffect(() => {
    api.cart().then((cart) => dispatch({ type: "cart", cart }), () => dispatch({ type: "cart", cart: {} }));
    api.orders(10).then((orders) => setUsual(usualFrom(orders)), () => setUsual([]));
    return () => abortRef.current?.abort();
  }, []);

  // Follow the conversation, also when a card grows after it appears (the order timeline loads
  // a moment later), unless the user has scrolled up to read.
  const messagesRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const box = messagesRef.current;
    if (!box) return;
    let pinned = true;
    const onScroll = () => (pinned = box.scrollHeight - box.scrollTop - box.clientHeight < 80);
    const follow = () => pinned && endRef.current?.scrollIntoView({ block: "end" });
    const observer = new ResizeObserver(follow);
    Array.from(box.children).forEach((child) => observer.observe(child));
    box.addEventListener("scroll", onScroll);
    follow();
    return () => {
      observer.disconnect();
      box.removeEventListener("scroll", onScroll);
    };
  }, [state.turns]);

  const send = useCallback(
    (text: string) => {
      if (state.busy) return;
      const controller = new AbortController();
      abortRef.current = controller;
      dispatch({ type: "send", text, turnId: crypto.randomUUID() });
      void sendToGenie(state.conversationId, text, dispatch, controller.signal);
    },
    [state.busy, state.conversationId],
  );

  const newChat = () => {
    abortRef.current?.abort();
    dispatch({ type: "reset" });
    api.orders(10).then((orders) => setUsual(usualFrom(orders)), () => undefined);
    inputRef.current?.focus();
  };

  const focusInput = () => inputRef.current?.focus();
  const count = cartCount(state.cart);
  const lastTurn = state.turns[state.turns.length - 1];

  const renderBlock = (block: Block, index: number, turn: Turn) => {
    switch (block.kind) {
      case "text":
        return (
          <div key={index} className="bubble genie-bubble">
            <RichText text={block.text} />
          </div>
        );
      case "tools":
        return <ToolTrace key={index} tools={block.tools} running={!turn.done} />;
      case "preview":
        return (
          <PreviewCard
            key={index}
            preview={block.preview}
            active={state.activePreview === block.preview.confirmation_id}
            busy={state.busy}
            onConfirm={() => send("yes")}
            onChange={focusInput}
          />
        );
      case "confirm":
        return (
          <ConfirmCard
            key={index}
            confirm={block.confirm}
            active={state.activeConfirm === block.confirm.confirmation_id}
            busy={state.busy}
            onConfirm={() => send("yes")}
            onChange={focusInput}
          />
        );
      case "order":
        return <OrderCard key={index} placed={block.order} />;
      case "save_offer": {
        const done = block.allergens.every((a) => state.saved.includes(a));
        return (
          <section key={index} className="card save-offer" aria-label="Save to profile">
            <p>
              Genie will avoid <strong>{block.allergens.join(", ").replace(/_/g, " ")}</strong> in this chat.
              Save {block.allergens.length > 1 ? "them" : "it"} to your profile so every order checks it?
            </p>
            {done ? (
              <p className="note note-ok">Saved to your profile.</p>
            ) : (
              <div className="card-actions">
                <button type="button" className="button primary small" disabled={state.busy} onClick={() => send("save it")}>
                  Save to profile
                </button>
              </div>
            )}
          </section>
        );
      }
      case "error":
        return (
          <ErrorNote
            key={index}
            error={block.error}
            onRetry={turn === lastTurn && !state.busy ? () => send(turn.user) : undefined}
          />
        );
    }
  };

  return (
    <div className="app">
      <header className="topbar">
        <Logo />
        <nav className="topbar-actions">
          <button type="button" className="button ghost small" onClick={newChat} disabled={state.turns.length === 0}>
            New chat
          </button>
          <button
            type="button"
            className="button ghost small cart-toggle"
            aria-label={`Cart, ${count} items`}
            onClick={() => setCartOpen(true)}
          >
            Cart{count > 0 && <span className="count">{count}</span>}
          </button>
          <Link to="/profile" className="profile-link" title="Your profile">
            <span className="avatar" aria-hidden="true">
              {user!.name.slice(0, 1).toUpperCase()}
            </span>
            <span className="profile-text">
              {user!.is_guest ? "Guest" : user!.name}
              <small>
                {DIET_LABELS[user!.diet]} · {user!.city}
                {user!.default_budget ? ` · ${rupees(user!.default_budget)}` : ""}
              </small>
            </span>
          </Link>
          <button type="button" className="button ghost small" onClick={signOut}>
            Sign out
          </button>
        </nav>
      </header>

      <div className="workspace">
        <main className="chat" aria-live="polite">
          <div className="messages" ref={messagesRef}>
            {state.turns.length === 0 ? (
              <section className="empty">
                <Logo compact />
                <h1>What are you hungry for{user!.is_guest ? "" : `, ${user!.name.split(" ")[0]}`}?</h1>
                <p className="muted">
                  Genie searches Twiggy for you, keeps to your diet and allergies, and only orders when you say yes.
                </p>
                {usual.length > 0 && (
                  <div className="suggestions">
                    <span className="label">Your usual</span>
                    <div className="chips">
                      {usual.map((name) => (
                        <button
                          key={name}
                          type="button"
                          className="chip chip-usual"
                          onClick={() => send(`My usual from ${name}, please`)}
                        >
                          Your usual from {name}?
                        </button>
                      ))}
                    </div>
                  </div>
                )}
                <div className="suggestions">
                  <span className="label">Try asking</span>
                  <div className="chips">
                    {EXAMPLES.map((example) => (
                      <button key={example} type="button" className="chip" onClick={() => send(example)}>
                        {example}
                      </button>
                    ))}
                  </div>
                </div>
              </section>
            ) : (
              state.turns.map((turn) => (
                <div key={turn.id} className="turn">
                  <div className="bubble user-bubble">{turn.user}</div>
                  <div className="genie">
                    {turn.blocks.map((block, index) => renderBlock(block, index, turn))}
                    {!turn.done && (
                      <div className="typing" aria-label="Genie is thinking">
                        <i />
                        <i />
                        <i />
                      </div>
                    )}
                    {turn.done && turn.meta && turn.meta.models.length > 0 && (
                      <p className="meta">
                        {turn.meta.models.map((m) => m.split(":").pop()).join(", ")} ·{" "}
                        {(turn.meta.latency_ms / 1000).toFixed(1)}s · {turn.meta.tokens_in + turn.meta.tokens_out}{" "}
                        tokens
                        {turn.meta.waited_seconds > 0 ? ` · waited ${turn.meta.waited_seconds}s for the AI service` : ""}
                      </p>
                    )}
                  </div>
                </div>
              ))
            )}
            <div ref={endRef} />
          </div>
          {describeRules(state.chatRules) && (
            <p className="rules-badge" title="You said this in the chat. Twiggy's code checks it on every search, cart and order.">
              <span aria-hidden="true">🛡</span> This chat: {describeRules(state.chatRules)}
            </p>
          )}
          <Composer ref={inputRef} busy={state.busy} onSend={send} />
        </main>

        <div className={`cart-wrap ${cartOpen ? "open" : ""}`} onClick={() => setCartOpen(false)}>
          <div onClick={(event) => event.stopPropagation()}>
            <CartPanel cart={state.cart} onClose={() => setCartOpen(false)} />
          </div>
        </div>
      </div>
    </div>
  );
}
