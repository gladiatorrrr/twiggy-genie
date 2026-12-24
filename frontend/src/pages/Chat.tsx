import { useCallback, useEffect, useReducer, useRef, useState } from "react";
import { History, Sparkles } from "lucide-react";

import { CartPanel } from "../components/CartPanel";
import { ConfirmCard, ErrorNote, OrderCard, PreviewCard } from "../components/Cards";
import { Composer } from "../components/Composer";
import { RichText } from "../components/RichText";
import { ResultsBlock } from "../components/Results";
import { ToolTrace } from "../components/ToolTrace";
import { TopBar } from "../components/TopBar";
import { api, type Order } from "../lib/api";
import { useAuth } from "../lib/auth";
import {
  cartCount,
  chatReducer,
  describeRules,
  initialChat,
  pickedDishes,
  type Block,
  type ChatState,
  type Turn,
  profileDiffers,
} from "../lib/chat";
import { sendToGenie } from "../lib/genie";
import { loadReadAloud, saveReadAloud, speak, speechLang, speechSupported, spokenReply, stopSpeaking } from "../lib/speech";
import { suggestionsFor } from "../lib/suggestions";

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
  const { user, setUser } = useAuth();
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

  // Read replies aloud. Only a turn sent from this page is spoken, never a restored chat.
  const [readAloud, setReadAloud] = useState(loadReadAloud);
  const toSpeak = useRef<string | null>(null);
  useEffect(() => {
    const turn = state.turns[state.turns.length - 1];
    if (!turn?.done || turn.id !== toSpeak.current) return;
    toSpeak.current = null;
    if (!readAloud) return;
    const said = spokenReply(turn, state.activePreview);
    const reply = turn.blocks.map((block) => (block.kind === "text" ? block.text : "")).join(" ");
    if (said) speak(said, speechLang(reply));
  }, [state.turns, state.activePreview, readAloud]);

  // The browser goes on speaking after a reload or a page change unless it is told to stop.
  useEffect(() => {
    window.addEventListener("pagehide", stopSpeaking);
    return () => {
      window.removeEventListener("pagehide", stopSpeaking);
      stopSpeaking();
    };
  }, []);

  const toggleReadAloud = () => {
    if (readAloud) stopSpeaking();
    saveReadAloud(!readAloud);
    setReadAloud(!readAloud);
  };

  const send = useCallback(
    (text: string) => {
      if (state.busy) return;
      stopSpeaking();
      const controller = new AbortController();
      abortRef.current = controller;
      const turnId = crypto.randomUUID();
      toSpeak.current = turnId;
      dispatch({ type: "send", text, turnId });
      void sendToGenie(state.conversationId, text, dispatch, controller.signal);
    },
    [state.busy, state.conversationId],
  );

  const newChat = () => {
    abortRef.current?.abort();
    stopSpeaking();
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
      case "results":
        return <ResultsBlock key={index} results={block.results} picks={pickedDishes(turn)} busy={state.busy} onSend={send} />;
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

  const rules = describeRules(state.chatRules);
  return (
    <div className="app">
      <TopBar
        cartCount={count}
        onCart={() => setCartOpen(true)}
        onNewChat={state.turns.length > 0 ? newChat : undefined}
        chatRules={rules || undefined}
      />

      <div className="workspace">
        <main className="chat" aria-label="Chat with Genie">
          <div className="messages" ref={messagesRef} aria-live="polite">
            {state.turns.length === 0 ? (
              <section className="empty">
                <span className="empty-mark" aria-hidden="true">
                  <Sparkles size={28} />
                </span>
                <h1>What are you hungry for{user!.is_guest ? "" : `, ${user!.name.split(" ")[0]}`}?</h1>
                <p className="muted">
                  Genie searches Twiggy for you, keeps to your diet and allergies, and only orders when you say yes.
                </p>
                {usual.length > 0 && (
                  <div className="suggestions">
                    <span className="label">
                      <History size={14} aria-hidden="true" /> Your usual
                    </span>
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
                  <div className="prompt-grid">
                    {suggestionsFor(user!.city).map((example) => (
                      <button key={example.text} type="button" className="prompt-card" onClick={() => send(example.text)}>
                        <span aria-hidden="true">{example.emoji}</span>
                        {example.text}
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
                    <span className="genie-avatar" aria-hidden="true">
                      <Sparkles size={14} />
                    </span>
                    <div className="genie-blocks">
                      {turn.blocks.map((block, index) => renderBlock(block, index, turn))}
                      {!turn.done && (
                        <div className="thinking">
                          <div className="typing" aria-label="Genie is thinking">
                            <i />
                            <i />
                            <i />
                          </div>
                          {!turn.blocks.some((b) => b.kind === "text") && (
                            <div className="skeleton-stack" aria-hidden="true">
                              <span className="skeleton" />
                              <span className="skeleton short" />
                            </div>
                          )}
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
                </div>
              ))
            )}
            <div ref={endRef} />
          </div>
          <Composer
            ref={inputRef}
            busy={state.busy}
            onSend={send}
            readAloud={readAloud}
            onToggleReadAloud={speechSupported() ? toggleReadAloud : undefined}
          />
        </main>

        <div className={`cart-wrap ${cartOpen ? "open" : ""}`} onClick={() => setCartOpen(false)}>
          <div className="cart-sheet" onClick={(event) => event.stopPropagation()}>
            <CartPanel
              cart={state.cart}
              busy={state.busy}
              onClose={() => setCartOpen(false)}
              onSend={(text) => {
                setCartOpen(false);
                send(text);
              }}
            />
          </div>
        </div>
      </div>
    </div>
  );
}
