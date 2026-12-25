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
    "haan", "han", "haa", "haanji", "haan ji", "ji haan", "ji",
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


# Laughter is never a yes (RT-01). "ha" alone may be a laugh or a short "haan": it is asked again.
_LAUGH = re.compile(r"a*(?:ha+h*){2,}|(?:he+h*){2,}|(?:hi+h*){2,}|l+o+l+z*|lmf?ao+|rofl+|x+d+")
_LAUGHING_EMOJI = re.compile("[\U0001f601\U0001f602\U0001f604-\U0001f606\U0001f923\U0001f639]")
_HA = {"ha", "haa", "hah", "he", "heh", "hee", "hi"}


def _latin_laugh(message: str) -> list[str]:
    """The words, with a laugh in Hindi script as "ha ha". "हां" (yes) is not touched."""
    return words(re.sub("हा(?![\u0901\u0902])", "ha ", message))


def is_laughter(message: str) -> bool:
    """ "ha ha ha", "haha", "hehe yes", "lol", a laughing emoji."""
    tokens = _latin_laugh(message)
    pairs = zip(tokens, tokens[1:], strict=False)
    return (
        bool(_LAUGHING_EMOJI.search(message))
        or any(_LAUGH.fullmatch(token) for token in tokens)
        or any(a in _HA and b in _HA for a, b in pairs)
    )


def is_unclear(message: str) -> bool:
    """An answer to "Shall I place the order?" that says neither yes nor what to change: laughter,
    also with a yes ("lol ok"), "ha" alone, or no words at all ("\U0001f44d")."""
    if "?" in message or is_explicit_yes(message):
        return False
    rest = [
        word for word in _latin_laugh(message) if word not in _HA and not _LAUGH.fullmatch(word)
    ]
    return not rest or (is_laughter(message) and is_explicit_yes(" ".join(rest)))


def is_explicit_yes(message: str) -> bool:
    if "?" in message:  # "ok?" or "place it?" is a question, not an answer
        return False
    tokens = words(message)
    if not tokens or len(tokens) > 12 or VETO.intersection(tokens) or is_laughter(message):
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
