import { useCallback, useEffect, useReducer, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router";
import { History, MessageSquareText, Sparkles } from "lucide-react";

import { CartPanel } from "../components/CartPanel";
import { ConfirmCard, ErrorNote, OrderCard, PreviewCard } from "../components/Cards";
import { Composer } from "../components/Composer";
import { RichText } from "../components/RichText";
import { ResultsBlock } from "../components/Results";
import { ToolTrace } from "../components/ToolTrace";
import { TopBar } from "../components/TopBar";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import {
  cartCount,
  chatReducer,
  initialChat,
  pickedDishes,
  type Block,
  type ChatState,
  type Turn,
  profileDiffers,
} from "../lib/chat";
import { abortDictation, loadVoiceLang, saveVoiceLang, type SpeechLang } from "../lib/dictation";
import { usualFrom } from "../lib/format";
import { sendToGenie } from "../lib/genie";
import { keepChat, loadChat, pastChats, removePast, saveChat, type PastChat } from "../lib/history";
import { speak, speechLang, spokenReply, stopSpeaking, useReadAloud } from "../lib/speech";
import { suggestionsFor } from "../lib/suggestions";

export function Chat() {
  const { user, setUser } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const [state, dispatch] = useReducer(chatReducer, user!.id, loadChat);
  const [usual, setUsual] = useState<string[]>([]);
  const [past, setPast] = useState(() => pastChats(user!.id));
  const [cartOpen, setCartOpen] = useState(false);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const endRef = useRef<HTMLDivElement>(null);
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    saveChat(user!.id, state);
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

  const [voiceLang, setVoiceLang] = useState(loadVoiceLang);

  // Read replies aloud. Only a turn sent from this page is spoken, never a restored chat.
  const { readAloud, toggle: toggleReadAloud } = useReadAloud();
  const toSpeak = useRef<string | null>(null);
  useEffect(() => {
    const turn = state.turns[state.turns.length - 1];
    if (!turn?.done || turn.id !== toSpeak.current) return;
    toSpeak.current = null;
    if (!readAloud) return;
    const said = spokenReply(turn, state.activePreview);
    const reply = turn.blocks.map((block) => (block.kind === "text" ? block.text : "")).join(" ");
    if (said) speak(said, speechLang(reply, voiceLang === "hi-IN"));
  }, [state.turns, state.activePreview, readAloud, voiceLang]);

  // The browser goes on listening and speaking after a page change unless it is told to stop.
  useEffect(() => {
    const quiet = () => {
      abortDictation();
      stopSpeaking();
    };
    window.addEventListener("pagehide", quiet);
    return () => {
      window.removeEventListener("pagehide", quiet);
      quiet();
    };
  }, []);

  const chooseVoiceLang = (lang: SpeechLang) => {
    saveVoiceLang(lang);
    setVoiceLang(lang);
  };

  const send = useCallback(
    (text: string) => {
      if (state.busy) return;
      abortDictation(); // also for a card's button, which sends without the message box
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

  // A message chosen on the home screen, sent once. The history entry is cleared first, so a reload
  // or the browser's Back never sends it again. The timer lets React's development-only second mount
  // cancel the first, which would otherwise be sent and then aborted.
  const asked = (location.state as { ask?: unknown } | null)?.ask;
  useEffect(() => {
    if (typeof asked !== "string" || !asked) return;
    const timer = setTimeout(() => {
      navigate("/chat", { replace: true, state: null });
      send(asked);
    }, 0);
    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- only when a new message arrives
  }, [asked]);

  /** The logo: this chat moves to "Recent chats", which the home screen shows. */
  const goHome = () => {
    newChat();
    saveChat(user!.id, initialChat); // now: this page closes before its own save runs
  };

  /** New chat: this chat moves to "Recent chats", and the start screen opens. */
  const newChat = () => {
    keepChat(user!.id, state);
    setPast(pastChats(user!.id));
    abortRef.current?.abort();
    abortDictation();
    stopSpeaking();
    toSpeak.current = null; // if this chat is opened again, it is not read out
    dispatch({ type: "reset" });
    api.orders(10).then((orders) => setUsual(usualFrom(orders)), () => undefined);
    inputRef.current?.focus();
  };

  const openPast = (chat: PastChat) => {
    removePast(user!.id, chat.id); // it is the open chat now, and is kept again when left
    setPast(pastChats(user!.id));
    dispatch({ type: "open", state: chat.state });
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

  return (
    <div className="app">
      <TopBar
        cartCount={count}
        onCart={() => setCartOpen(true)}
        onNewChat={state.turns.length > 0 ? newChat : undefined}
        onHome={goHome}
        chatRules={state.chatRules}
        busy={state.busy}
        onSend={send}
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
                {past.length > 0 && (
                  <div className="suggestions">
                    <span className="label">
                      <MessageSquareText size={14} aria-hidden="true" /> Recent chats
                    </span>
                    <ul className="past-chats">
                      {past.map((chat) => (
                        <li key={chat.id}>
                          <button type="button" className="past-chat" onClick={() => openPast(chat)}>
                            {chat.title}
                          </button>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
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
            voiceLang={voiceLang}
            onVoiceLang={chooseVoiceLang}
            readAloud={readAloud}
            onToggleReadAloud={toggleReadAloud}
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
