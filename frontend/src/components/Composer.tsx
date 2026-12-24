import { forwardRef, useState, type KeyboardEvent } from "react";
import { SendHorizontal, Sparkles, Volume2, VolumeX } from "lucide-react";

interface ComposerProps {
  busy: boolean;
  onSend: (text: string) => void;
  readAloud: boolean;
  /** Missing when the browser cannot speak: then there is no toggle. */
  onToggleReadAloud?: () => void;
}

export const Composer = forwardRef<HTMLTextAreaElement, ComposerProps>(
  function Composer({ busy, onSend, readAloud, onToggleReadAloud }, ref) {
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
          placeholder={busy ? "Genie is answering…" : "Ask Genie for a meal…"}
          aria-label="Message to Genie"
          onChange={(event) => setText(event.target.value)}
          onKeyDown={onKey}
        />
        {onToggleReadAloud && (
          <button
            type="button"
            className="button read-aloud"
            aria-pressed={readAloud}
            aria-label="Read replies aloud"
            title={`Read replies aloud: ${readAloud ? "on" : "off"}`}
            onClick={onToggleReadAloud}
          >
            {readAloud ? <Volume2 size={18} aria-hidden="true" /> : <VolumeX size={18} aria-hidden="true" />}
          </button>
        )}
        <button type="submit" className="button primary send" disabled={busy || !text.trim()} aria-label="Send">
          <SendHorizontal size={18} aria-hidden="true" />
        </button>
      </form>
    );
  },
);
