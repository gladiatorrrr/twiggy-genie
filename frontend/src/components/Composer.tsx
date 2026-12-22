import { forwardRef, useState, type KeyboardEvent } from "react";
import { SendHorizontal, Sparkles } from "lucide-react";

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
        <Sparkles className="composer-icon" size={18} aria-hidden="true" />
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
          <SendHorizontal size={18} aria-hidden="true" />
        </button>
      </form>
    );
  },
);
