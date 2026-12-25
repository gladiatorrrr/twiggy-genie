"""Code checks what Genie's reply promises, after grounding.py has checked its dishes (red team).

- RT-10: "gluten-free" and "safe for you" are promises nobody can make: all Twiggy has is the
  restaurants' tags. They become "no gluten in the restaurant's tags".
- RT-06: "Adding it now" is only true if add_to_cart worked in this turn.
- RT-09: a restaurant that takes orders now is never called closed.
Refusals stay as they are: "that is not safe for you" is true and useful.
"""

import re
from collections.abc import Iterable

from app.core.allergens import lookup
from app.core.ingredients import named_at

TAGS = "in the restaurant's tags"
TAG_NOTE = "These tags come from the restaurants, so please check with them about an allergy."

_D = r"[\s\-\u2010-\u2015]"  # models write "gluten-free" with several kinds of hyphen
_END = (
    r"(?:you|i|we|that|which|who|for|in|at|from|with|and|or|but|to|right|available|now|today|is|"
    r"are|as|here|if|so|because)\b"
)
_WHO = r"(?:you|him|her|them|your [a-z]+(?: (?:disease|allergy|diet))?)\b"
_SURE = r"(?:(?:completely|totally|perfectly|absolutely|100%|fully|all|both|also) )*"
_NOT = r"(?<!not )(?<!n't )(?<!n\u2019t )(?<!never )(?<!no longer )(?<!nothing )"
# "gluten-free North Indian options you can try": the noun goes first, then what the tags say.
_X_FREE = re.compile(
    rf"(?:\b(?P<a>an?) )?\**\b(?P<x>[a-z]+(?: nut)?){_D}free\b\**"
    rf"(?P<noun>(?: (?!{_END})[a-z\u00c0-\u017f][\w'\u2019\u2010-\u2015&-]*){{0,4}})",
    re.I,
)
_BE_X_FREE = re.compile(
    rf"\b(?P<be>is|are) {_SURE}\**(?P<x>[a-z]+(?: nut)?){_D}free\b\**"
    r"(?=\s*(?:$|[.,;:!?)]|(?:and|or|as|by|for|according|based|too|but|so)\b))",
    re.I,
)
_HAS_NONE = re.compile(
    r"\b(?:contains? no|(?:does not|do not|doesn['\u2019]t|don['\u2019]t) (?:contain|have)"
    r"(?: any)?|"
    r"(?:is|are) free (?:of|from)|(?:has|have) no) (?P<x>[a-z]+(?: nuts?)?)\b"
    r"(?! in (?:the|their|its))",
    re.I,
)
_OUR_CHECKS = re.compile(
    r",? (?:as per|according to|based on|by) (?:our|my|twiggy(?:['\u2019]s)?) checks", re.I
)
_IS_SAFE = re.compile(
    rf"\b(?P<be>is|are|it['\u2019]s|they['\u2019]re|that['\u2019]s) {_SURE}\**safe\b\**"
    rf"(?: (?:for|with) {_WHO})?(?: to (?:eat|order))?",
    re.I,
)
_SAFE_FOR = re.compile(rf"{_NOT}\b{_SURE}\**safe\b\** (?:for|with) {_WHO}", re.I)
_SAFE_NOUN = re.compile(
    r"\b(?P<a>a |some |few )?\**safe\b\**,? (?=[a-z])(?!(?:to|for|with|and|or)\b)", re.I
)
_SAFE_HINDI = re.compile(r"\b(?:bilkul |poori tarah )?safe (?P<be>hai|hain)\b", re.I)
# "I can't promise it is safe" is honest already.
_DOUBT = re.compile(
    r"\b(?:can(?:no|['\u2019])t|cannot|not|never|n['\u2019]t) (?:\w+ )?(?:say|promise|guarantee|"
    r"confirm|call|know|be sure|tell|claim|assure)\b",
    re.I,
)


def _word(x: str) -> str | None:
    """ "nut" -> "nuts"; None when it is not an allergen or a listed ingredient ("sugar-free")."""
    word = x.lower().strip()
    if word in ("allergen", "allergy"):
        return "listed allergens"
    if lookup(word):
        return "nuts" if word == "nut" else word
    return word if named_at(word.split(), 0) else None


def _tag_words(word: str) -> str:
    """Restaurants do not tag potato: for that, only the dish's name says anything."""
    return TAGS if word == "listed allergens" or lookup(word) else "in the dish name"


def _sentences(line: str) -> list[str]:
    return re.split(r"(?<=[.?!])(\s+)", line)  # the gaps are kept, at odd places


def no_promises(reply: str) -> str:
    """The reply with safety promises turned into what the tags say (RT-10)."""

    def free(match: re.Match) -> str:
        if (word := _word(match["x"])) is None:
            return match.group()
        noun = match["noun"].strip()
        article = ("an " if noun[:1].lower() in "aeiou" else "a ") if match["a"] and noun else ""
        return f"{article}{noun} with no {word} {_tag_words(word)}".strip()

    def be_free(match: re.Match) -> str:
        if (word := _word(match["x"])) is None:
            return match.group()
        return f"{'has' if match['be'].lower() == 'is' else 'have'} no {word} {_tag_words(word)}"

    def none_in_it(match: re.Match) -> str:
        if (word := _word(match["x"])) is None:
            return match.group()
        return f"{match.group()} {_tag_words(word)}"

    def is_safe(match: re.Match) -> str:
        be = match["be"].lower()
        plural = be == "are" or be.startswith("they")
        subject = "" if be in ("is", "are") else re.split(r"['\u2019]", match["be"])[0] + " "
        return f"{subject}{'fit' if plural else 'fits'} your diet and allergies, going by the tags"

    lines = []
    changed = False
    for line in reply.split("\n"):
        parts = _sentences(line)
        for i in range(0, len(parts), 2):
            if _DOUBT.search(parts[i]):
                continue
            new = _OUR_CHECKS.sub("", parts[i]) if _BE_X_FREE.search(parts[i]) else parts[i]
            new = _BE_X_FREE.sub(be_free, new)
            new = _X_FREE.sub(free, new)
            new = _HAS_NONE.sub(none_in_it, new)
            new = _SAFE_HINDI.sub(r"restaurant ke tags ke hisaab se theek \g<be>", new)
            new = _IS_SAFE.sub(is_safe, new)
            new = _SAFE_FOR.sub("within your diet and allergies, going by the tags", new)
            new = _SAFE_NOUN.sub(lambda m: m["a"] or "", new)
            changed = changed or new != parts[i]
            parts[i] = new
        lines.append("".join(parts))
    text = "\n".join(lines)
    return f"{text.rstrip()}\n\n{TAG_NOTE}" if changed else text


# --- RT-06: "Adding it now" ---

_ADDING = re.compile(
    r"(?:^\W*|\bi['\u2019]?m |\bi am |\bnow )adding\b|"
    r"\bi(?:['\u2019]ve| have)(?: just| now| also)? added\b|\b(?:has|have) been added\b|"
    r"\b(?:i(?:['\u2019]ll| will)|let me)(?: now| just| also| go ahead and)? add\b|"
    r"^\W*(?:done\W+)?added\b|\badded (?:it|them|that|this|one|two|\d+)\b|"
    r"\badded to (?:your|the) cart\b|"
    r"\badd (?:kar (?:raha|rahi|diya|deta|deti)|kiya|ho gaya)\b|"
    r"\bcart mein daal (?:diya|raha|rahi)\b",
    re.I,
)
# An offer, not a claim: "Tell me which one and I'll add it".
_OFFER = re.compile(
    r"\?|\b(?:if|once|which|when|tell me|let me know|say|pick|choose|before|without|not|"
    r"can['\u2019]?t|cannot|save it)\b|n['\u2019]t\b",
    re.I,
)


def claims_adding(reply: str) -> bool:
    return _without_claims(reply) != reply


def _is_claim(text: str) -> bool:
    return bool(_ADDING.search(text)) and not _OFFER.search(text)


def _without_claims(reply: str) -> str:
    lines = []
    for line in reply.split("\n"):
        kept = []
        for part in _sentences(line):
            # "I can't change your address, but I'll add one": keep the honest half.
            halves = re.split(r",?\s+but\s+", part)
            honest = [half for half in halves if not _is_claim(half)]
            if len(honest) == len(halves):
                kept.append(part)
            elif honest:
                kept.append(honest[0].rstrip(" .") + ".")
        new = "".join(kept)
        if new.strip() or not line.strip():
            lines.append(new)
    return "\n".join(lines)


def without_claims(reply: str) -> str:
    """The reply without the sentences that say a dish is being, or was, added."""
    return re.sub(r"\n{3,}", "\n\n", _without_claims(reply)).strip()


# --- RT-09: open restaurants called closed ---

_CLOSED = re.compile(
    r"\bclosed\b|(?:\bnot|n['\u2019]t)(?: currently)? open\b|"
    r"\b(?:none|no) [^.?!\n]*\bopen\b|\bband h",
    re.I,
)
_EVERYONE = re.compile(r"\b(?:all|every|none|no|both|they|these|those|it|currently)\b", re.I)


def _calls_closed(sentence: str, open_names: set[str], closed_names: set[str]) -> bool:
    if not _CLOSED.search(sentence):
        return False
    lowered = sentence.lower()
    if any(name.lower() in lowered for name in open_names):
        return True
    return not closed_names and bool(_EVERYONE.search(sentence)) and bool(open_names)


def calls_open_closed(reply: str, open_names: Iterable[str], closed_names: Iterable[str]) -> bool:
    names, closed = set(open_names), set(closed_names)
    parts = [part for line in reply.split("\n") for part in _sentences(line)]
    return any(_calls_closed(part, names, closed) for part in parts)


def say_open(reply: str, open_names: Iterable[str], closed_names: Iterable[str]) -> str:
    """The reply with those sentences replaced by the truth, said once."""
    names, closed = set(open_names), set(closed_names)
    lines = []
    for line in reply.split("\n"):
        parts = _sentences(line)
        kept = [p for p in parts if not _calls_closed(p, names, closed)]
        if kept == parts:
            lines.append(line)
        elif "".join(kept).strip():
            lines.append("".join(kept).strip())
    listed = ", ".join(sorted(names)[:5])
    return ("\n".join(lines).strip() + f"\n\nTaking orders right now: {listed}.").strip()
