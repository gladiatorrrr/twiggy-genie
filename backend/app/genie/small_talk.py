"""Greetings get an answer, not a sales pitch (C45).

"hi how are you doing" was answered with only "Your usual from ... Shall I add it to your cart?".
The model writes the reply; this module checks it before it is shown:
- small talk: sentences about the usual or the cart go. If no real answer is left, code writes a
  short one. Code then adds one line about the usual, in the first reply of a chat only;
- any other message that did not ask for food: the usual may be mentioned, but "Shall I add it to
  your cart?" goes.
"""

import re

from app.core.hinglish import is_hinglish, romanize
from app.genie.consent import is_explicit_yes

_HELLO = (
    r"(?:hi+|hello+|hey+|heya|hiya|yo|namaste|namaskar|salaam|good (?:morning|afternoon|evening))"
)
_HOW = (
    r"(?:how (?:are|r) (?:you|u|things)|how (?:have you|you) been|how do you do|"
    r"hows? (?:is )?(?:it going|life|your day|everything|things)|how you doing|"
    r"whats up|wassup|sup|kaise (?:(?:aap|tum) )?h(?:o|ain?)|kaisa hai|kya haal|"
    r"kya chal raha)"
)
_THANKS = r"(?:thanks|thank you|thankyou|thx|shukriya|dhanyavaad)"
_BYE = r"(?:bye+|goodbye|good night|see you|alvida)"
_STARTS = re.compile(rf"\b(?:{_HELLO}|{_HOW}|{_THANKS}|{_BYE}|nice to meet you|who are you)\b")
# Everything else in the message must be one of these: "hi, a dosa please" is not small talk.
_FILLER = set(
    "genie twiggy there bro bhai yaar dear friend buddy man sir doing today day going so far you u "
    "ur your is it been i im am good fine great well hope and a an the very much lot all for help "
    "to again later see tomorrow aap tum ho hai hain sab theek badhiya chaal ji mera main hoon my "
    "name what how nice meet are".split()
)
_ANSWERS_HOW = re.compile(
    r"\b(?:i am|im|doing|feeling|great|good|well|fine|fantastic|wonderful|badhiya|theek|accha|"
    r"mast|thanks|thank|shukriya)\b"
)
_GREETS = re.compile(rf"\b(?:{_HELLO}|welcome|nice|good|great|glad|happy)\b")
_USUAL = re.compile(r"\b(?:usual|same as last time|last order|past order)\b", re.I)
_CART = re.compile(
    r"\b(?:shall|should|can|may) i (?:add|order)\b|\b(?:want|like) me to (?:add|order)\b|"
    r"\badd (?:it|them|that|this|one)\b|\b(?:to|in) (?:your|the) cart\b|\bcart mein\b|\badd kar",
    re.I,
)


_HINDI = {"नमस्ते": "namaste", "नमस्कार": "namaskar", "शुक्रिया": "shukriya", "धन्यवाद": "dhanyavaad",
          "कैसे": "kaise", "कैसी": "kaise", "हाल": "haal", "चाल": "chaal"}  # fmt: skip


def _plain(text: str) -> str:
    for hindi, roman in _HINDI.items():
        text = text.replace(hindi, roman)
    text = re.sub(r"['\u2019]", "", romanize(text))
    return " ".join(re.findall(r"[^\W_]+", text))


def is_small_talk(message: str) -> bool:
    """The whole message is a greeting, "how are you", thanks or goodbye."""
    text = _plain(message)
    if not _STARTS.search(text) or is_explicit_yes(message):  # "ok thanks" can answer a preview
        return False
    return all(word in _FILLER for word in _STARTS.sub(" ", text).split())


def _own_answer(message: str) -> str:
    text, hinglish = _plain(message), is_hinglish(message)
    if re.search(rf"\b{_HOW}\b", text):
        if hinglish:
            return "Main badhiya hoon, poochne ke liye shukriya! Aaj kya khane ka mood hai?"
        return "I'm doing great, thanks for asking! What are you in the mood for today?"
    if re.search(rf"\b{_THANKS}\b", text):
        return "You're welcome! I'm here whenever you're hungry."
    if re.search(rf"\b{_BYE}\b", text):
        return "Bye! Come back whenever you're hungry."
    if hinglish or "namaste" in text:
        return "Namaste! Aaj kya khane ka mood hai?"
    return "Hello! Good to see you. What are you in the mood for today?"


def _without(reply: str, *patterns: re.Pattern[str]) -> str:
    """The reply without the sentences that match any of the patterns."""
    lines = []
    for line in reply.split("\n"):
        kept = [
            s for s in re.split(r"(?<=[.?!])\s+", line) if not any(p.search(s) for p in patterns)
        ]
        if kept or not line.strip():
            lines.append(" ".join(kept))
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def _greeting_only(text: str) -> bool:
    return not re.sub(rf"\b(?:{_HELLO}|there|again)\b", " ", _plain(text)).split()


def friendly(reply: str, message: str, usual: str | None, wants_food: bool) -> str:
    """The model's reply, made to answer the message first. usual is the restaurant of the user's
    latest order, only in the first reply of a chat. wants_food: they asked to order something."""
    if not is_small_talk(message):
        if wants_food or not (_USUAL.search(reply) and _CART.search(reply)):
            return reply
        kept = _without(reply, _CART)
        if _without(kept, _USUAL):
            return kept
        return f"{kept}\n\nOr tell me what you feel like eating.".strip()
    kept = _without(reply, _USUAL, _CART)
    text = _plain(message)
    asks_how = bool(re.search(rf"\b{_HOW}\b", text))
    greets = bool(re.search(rf"\b{_HELLO}\b", text))
    if not kept or (kept != reply.strip() and _greeting_only(kept)):
        kept = _own_answer(message)
    elif asks_how and not _ANSWERS_HOW.search(_plain(kept)):
        lead = _own_answer(message).split("! ")[0]
        kept = f"{lead}! {kept}"
    elif greets and not asks_how and not _GREETS.search(_plain(kept)):
        kept = f"Hi! {kept}"
    if usual and (greets or asks_how):
        kept += (f"\n\n{usual} wala aapka usual bhi hai, bas bol dijiye." if is_hinglish(message)
                 else f"\n\nYour usual from {usual} is there too, if you fancy it."
                 )  # fmt: skip
    return kept
