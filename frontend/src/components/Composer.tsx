import { forwardRef, useState, type KeyboardEvent } from "react";

export const Composer = forwardRef<HTMLTextAreaElement, { busy: boolean; onSend: (text: string) => void }>(
  function Composer({ busy, onSend }, ref) {
    const [text, setText] = useState("");
    const send = () => {
      const message = text.trim();
      if (!message || busy) return;
      onSend(message);
      setText("");
    };
    const onKey = (event: KeyboardEvent<HTMLTextAreaElement>) => {
      if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
        event.preventDefault();
        send();
      }
    };
    return (
      <form
        className="composer"
        onSubmit={(event) => {
          event.preventDefault();
          send();
        }}
      >
        <textarea
          ref={ref}
          rows={1}
          value={text}
          maxLength={2000}
          placeholder={busy ? "Genie is answering…" : "Ask Genie for something to eat…"}
          aria-label="Message to Genie"
          onChange={(event) => setText(event.target.value)}
          onKeyDown={onKey}
        />
        <button type="submit" className="button primary send" disabled={busy || !text.trim()} aria-label="Send">
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <path d="M4 12l16-8-6 16-2.5-6.5z" fill="currentColor" />
          </svg>
        </button>
      </form>
    );
  },
);
