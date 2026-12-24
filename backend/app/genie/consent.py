"""Is the user's message an explicit yes? A fixed list, checked in code, so no model decides.

The whole message must be made of yes phrases (and polite filler), with at least one real yes.
"yes but make it two", "ok?" and "haha" are not a yes. Missing a yes only costs the user one more
"yes"; reading a yes that was not meant would place an order they did not want.
"""

import re

from app.core.hinglish import romanize

# A real yes, in English or Hinglish. Each entry is a phrase of one or more words.
YES = [
    "yes", "yeah", "yep", "yup", "ya", "yes yes", "y",
    "ok", "okay", "okk", "k",
    "sure", "confirm", "confirmed", "i confirm", "correct", "right",
    "go ahead", "go for it", "proceed", "do it", "done",
    "place it", "place the order", "place order", "place my order",
    "order it", "order now", "book it", "buy it", "lets do it", "let s do it",
    "haan", "han", "haa", "ha", "haanji", "haan ji", "ji haan", "ji",
    "theek hai", "thik hai", "theek h", "thik h", "chalo",
    "bilkul",
    "kar do", "kardo", "order kar do", "order kardo", "haan kar do", "place kar do",
]  # fmt: skip
# Words that may surround a yes without changing it.
FILLER = [
    "please", "pls", "plz", "thanks", "thank you", "thankyou", "ty", "now", "then", "sir",
    "bhai", "bro", "na", "yaar", "go", "the", "order", "it", "that", "this", "all good",
    # Not a yes by themselves: "mangwa do" may ask for something else.
    "bhej do", "bhejo", "mangwa do", "mangwao",
]  # fmt: skip
# If any of these appear, it is not a plain yes: the user is changing or doubting something.
VETO = {
    "no", "not", "nope", "dont", "don", "t", "wait", "but", "change", "cancel", "stop", "hold",
    "instead", "add", "remove", "make", "swap", "more", "less", "nahi", "nahin", "mat", "ruko",
    "later", "maybe", "why", "what", "how", "if", "only", "except", "without",
    "par", "lekin", "magar", "aur", "ruk", "rehne", "baad",
}  # fmt: skip

_YES = sorted((tuple(p.split()) for p in YES), key=len, reverse=True)
_FILLER = sorted((tuple(p.split()) for p in FILLER), key=len, reverse=True)


def words(text: str) -> list[str]:
    """Lower case, apostrophes dropped ("don't" -> "dont"), everything else that is not a letter
    or digit becomes a space. Letters of any script stay: "yes" with an unknown word is not a
    plain yes."""
    text = romanize(text).replace("'", "").replace("\u2019", "")
    return re.sub(r"[\W_]+", " ", text).split()


def is_explicit_yes(message: str) -> bool:
    if "?" in message:  # "ok?" or "place it?" is a question, not an answer
        return False
    tokens = words(message)
    if not tokens or len(tokens) > 12 or VETO.intersection(tokens):
        return False
    if re.search(r"\bna (?:bhej|mangwa|kar|order|place)", " ".join(tokens)):
        return False  # "theek hai na bhejo": fine, do not send it
    position, saw_yes = 0, False
    while position < len(tokens):
        for phrase, is_yes in [(p, True) for p in _YES] + [(p, False) for p in _FILLER]:
            if tuple(tokens[position : position + len(phrase)]) == phrase:
                position += len(phrase)
                saw_yes = saw_yes or is_yes
                break
        else:
            return False  # a word that is neither a yes nor filler
    return saw_yes
