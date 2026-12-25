import { forwardRef, useState, type KeyboardEvent, type Ref } from "react";
import { Mic, SendHorizontal, Sparkles, Volume2, VolumeX } from "lucide-react";

import { abortDictation, dictationSupported, firstUse, startDictation, stopDictation, type SpeechLang } from "../lib/dictation";

interface ComposerProps {
  placeholder?: string;
  /** For a button elsewhere that opens the mic. */
  micRef?: Ref<HTMLButtonElement>;
  busy: boolean;
  onSend: (text: string) => void;
  voiceLang: SpeechLang;
  onVoiceLang: (lang: SpeechLang) => void;
  readAloud: boolean;
  /** Missing when the browser cannot speak: then there is no speaker button. */
  onToggleReadAloud?: () => void;
}

const MAX_LENGTH = 2000;
const VOICE_NOTE = "Your browser turns speech into text and may use its own online service.";
const LANGUAGES: { lang: SpeechLang; short: string; name: string }[] = [
  { lang: "en-IN", short: "EN", name: "English" },
  { lang: "hi-IN", short: "हिंदी", name: "हिंदी, Hindi" },
];

export const Composer = forwardRef<HTMLTextAreaElement, ComposerProps>(
  function Composer(
    { busy, onSend, voiceLang, onVoiceLang, readAloud, onToggleReadAloud, placeholder = "Ask Genie for a meal…", micRef },
    ref,
  ) {
    const [text, setText] = useState("");
    const [listening, setListening] = useState(false);
    const [status, setStatus] = useState("");
    const [note, setNote] = useState(false);
    const canListen = dictationSupported();

    const send = () => {
      const message = text.trim();
      if (!message || busy) return;
      abortDictation(); // before the box is cleared, so no late words land in it
      setStatus("");
      setNote(false);
      onSend(message);
      setText("");
    };
    const onKey = (event: KeyboardEvent<HTMLTextAreaElement>) => {
      if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
        event.preventDefault();
        send();
      }
    };
    const onMic = () => {
      if (listening) return stopDictation();
      const typed = text.trimEnd();
      let heard = false;
      setNote(firstUse());
      setStatus("Listening… speak now.");
      setListening(true);
      startDictation(voiceLang, {
        // Only fills the box. The user checks the words and presses Send.
        onText: (words) => {
          heard = true;
          setText(`${typed ? `${typed} ` : ""}${words}`.slice(0, MAX_LENGTH));
        },
        onEnd: (message) => {
          setListening(false);
          setStatus(message ?? (heard ? "Check the text, then press Send." : ""));
        },
      });
    };

    return (
      <form
        className="composer"
        onSubmit={(event) => {
          event.preventDefault();
          send();
        }}
      >
        <div className="composer-row">
          <Sparkles className="composer-icon" size={18} aria-hidden="true" />
          <textarea
            ref={ref}
            rows={1}
            value={text}
            maxLength={MAX_LENGTH}
            placeholder={busy ? "Genie is answering…" : placeholder}
            aria-label="Message to Genie"
            onChange={(event) => {
              abortDictation(); // typing takes over: later words must not overwrite it
              setText(event.target.value);
            }}
            onKeyDown={onKey}
          />
          {canListen && (
            <button
              ref={micRef}
              type="button"
              className="button mic"
              aria-pressed={listening}
              aria-label="Speak your message"
              title={listening ? "Stop listening" : "Speak your message"}
              disabled={busy}
              onClick={onMic}
            >
              <Mic size={18} aria-hidden="true" />
            </button>
          )}
          <button type="submit" className="button primary send" disabled={busy || !text.trim()} aria-label="Send">
            <SendHorizontal size={18} aria-hidden="true" />
          </button>
        </div>
        {(canListen || onToggleReadAloud) && (
          <div className="composer-tools">
            {/* For the mic and for Genie's voice, so also without a mic. */}
            <div className="voice-lang" role="group" aria-label="Voice language">
              {LANGUAGES.map(({ lang, short, name }) => (
                <button
                  key={lang}
                  type="button"
                  lang={lang}
                  aria-pressed={voiceLang === lang}
                  aria-label={name}
                  onClick={() => {
                    abortDictation(); // the open mic is listening in the other language
                    onVoiceLang(lang);
                  }}
                >
                  {short}
                </button>
              ))}
            </div>
            {onToggleReadAloud && (
              <button
                type="button"
                className="read-aloud"
                aria-pressed={readAloud}
                aria-label="Read replies aloud"
                title={`Read replies aloud: ${readAloud ? "on" : "off"}`}
                onClick={onToggleReadAloud}
              >
                {readAloud ? <Volume2 size={17} aria-hidden="true" /> : <VolumeX size={17} aria-hidden="true" />}
              </button>
            )}
            {/* Always here, so screen readers announce each change. */}
            <p className="voice-status" role="status">
              {status} {note && VOICE_NOTE}
            </p>
          </div>
        )}
      </form>
    );
  },
);
