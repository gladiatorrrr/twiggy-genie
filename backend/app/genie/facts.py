"""Code checks Genie's final reply against what this turn's tools did (red team).

- Wrong dish: once there is a cart or a preview, the reply names only the dishes in it. The user's
  "yes" orders the preview, so a reply about another dish would get them food they did not expect.
- False reason: a blocked dish is explained with the rule that blocked it ("peanut"), taken from the
  tool result. The model once blamed a "non-veg diet", which blocks nothing.
- RT-04: when the user's total limit stopped a dish, the reply says so, with the amount.

grounding.py asks "has the chat seen this?"; here a dish may be real, and still be the wrong one.
Nothing here does I/O.
"""

import re
from dataclasses import dataclass
from typing import Any

from app.core.allergens import lookup, scan
from app.core.ingredients import base_name
from app.genie.grounding import FAKE_RESULT, Catalog

# --- The dish in the text is the dish in the cart ---

_ID = re.compile(r"\bD\d{3,6}\b", re.I)
_VARIANT = r"\s*\((regular|large|combo|special)\)"
_ASKS_TO_PLACE = re.compile(
    r"\b(?:shall|should|can|may) i (?:go ahead|place|order|confirm)\b|"
    r"\bwant me to (?:place|order)\b|\bplace (?:the|this|your) order\b|\breply yes\b|"
    r"\border (?:place )?kar (?:doon|dun|du)\b|\bplace kar (?:doon|dun|du)\b",
    re.I,
)


def plain_spaces(text: str) -> str:
    """The model puts no-break spaces in names ("Dosa Darbar 58"), which would hide them from every
    check."""
    return re.sub("[\u00a0\u2007\u2009\u202f]", " ", text)


def asks_to_place(text: str) -> bool:
    return bool(_ASKS_TO_PLACE.search(text))


def names_other_dish(
    text: str, cart: dict[str, Any], catalog: Catalog, places: set[str] = frozenset()
) -> list[str]:
    """The dishes, dish ids and sizes in the text that are not in the cart. Restaurant names are
    not dishes: "Dosa Junction 7" may sell butter chicken."""
    dishes = [line["dish"] for line in cart.get("items") or []]
    if not dishes:
        return []
    ids = {str(d["id"]).upper() for d in dishes}
    full = {str(d["name"]).lower().strip() for d in dishes}
    bases = {base_name(str(d["name"])).lower() for d in dishes}
    words = {w for name in bases for w in name.split()}
    other = [i.upper() for i in _ID.findall(text) if i.upper() not in ids]

    restaurant = cart.get("restaurant") or {}
    lowered = text.lower()
    for place in sorted({*places, str(restaurant.get("name") or "")} - {""}, key=len, reverse=True):
        lowered = lowered.replace(place.lower(), " ")
    if cuisine := str(restaurant.get("cuisine") or "").lower():
        lowered = re.sub(rf"\({cuisine}\)|\b{cuisine} (?=cuisine|restaurant|place)", " ", lowered)

    names, heads = catalog.mentioned(lowered)
    other += [name for name in names if name not in bases]
    for name in bases:
        for size in re.findall(re.escape(name) + _VARIANT, lowered):
            sized = f"{name} ({size})"
            if sized not in full:
                other.append(sized)
    other += [h for h in heads if h not in words and not any(h in n.split() for n in names)]
    return list(dict.fromkeys(other))


def names_new_dish(text: str, message: str, catalog: Catalog) -> bool:
    """A dish the user did not mention. Such text next to a tool call is not shown: the cart may
    end up with something else, and shown text cannot be taken back."""
    names, heads = catalog.mentioned(text)
    said_names, said_heads = catalog.mentioned(message)
    return bool(_ID.search(text) or set(names) - set(said_names) or set(heads) - set(said_heads))


# --- Why a dish is blocked ---

_WHY = re.compile(
    r"contains (?P<tags>[^;]+?), which the user is|may contain (?P<named>[^;]+?), judging by|"
    r"does not fit the user's (?P<diet>\w+ diet)"
)


@dataclass(frozen=True)
class Blocked:
    """A dish this turn's tools refused, and the rules that refused it."""

    name: str  # lower case, without a size
    why: tuple[str, ...]  # "peanut", "potatoes", "jain diet"
    every: bool = False  # every match in the city, not just one dish
    tried: bool = False  # Genie tried to add it, and nothing else was in the cart yet

    def sentence(self, hinglish: bool = False) -> str:
        parts = []
        if tags := [w for w in self.why if lookup(w)]:
            listed = ", ".join(t.replace("_", " ") for t in tags)
            parts.append(
                f"restaurant ke tags mein {listed} hai, jo aap avoid karte hain"
                if hinglish
                else f"has {listed} in the restaurant's tags, which you avoid"
            )
        if diets := [w for w in self.why if w.endswith(" diet")]:
            parts.append(f"aapki {diets[0]} mein nahi aata" if hinglish
                         else f"does not fit your {diets[0]}")  # fmt: skip
        if named := [w for w in self.why if w not in tags and w not in diets]:
            listed = ", ".join(named)
            parts.append(f"naam se lagta hai ki {listed} hai, jo aap avoid karte hain" if hinglish
                         else f"usually has {listed}, going by its name, which you avoid"
                         )  # fmt: skip
        if hinglish:
            return f"{self.name} nahi de sakta: {' aur '.join(parts)}."
        subject = "every one here" if self.every else "it"
        return f"I can't offer {self.name}: {subject} {' and '.join(parts)}."


def reasons_in(messages: list[str] | str) -> tuple[str, ...]:
    """The rules named in the server's own words for a blocked dish."""
    text = messages if isinstance(messages, str) else "; ".join(messages)
    found: dict[str, None] = {}
    for match in _WHY.finditer(text):
        for word in (match["tags"] or match["named"] or match["diet"]).split(", "):
            found[word] = None
    return tuple(found)


_REFUSES = re.compile(
    r"\b(?:cannot|not|no|none|neither|sorry|unfortunately|unavailable|unsafe|against|nahi|nahin|"
    r"block\w*|break\w*|conflict\w*|clash\w*|violat\w*|exclud\w*|off[ -]limits|takra\w*)\b|"
    r"n['\u2019]t\b",
    re.I,
)
_HY = r"[\s\-\u2010-\u2015]?"
_NOT_THE_DIET = re.compile(
    rf"\bnot (?:because of |due to |about )?(?:your|the|their) (?:non{_HY}veg |[a-z]+ )?diet\b",
    re.I,
)
# "options that fit your diet, with no gluten in the restaurant's tags" refuses nothing.
_POSITIVE = re.compile(
    r"(?<!not )(?<!n't )(?<!n\u2019t )\b(?:fit|suit|match|meet)(?:s|es|ting|ing)? (?:your|the)"
    r"[^.,;()]*?\bdiet\w*|"
    r"\b(?:with )?no [a-z ]+? in the (?:restaurants?['\u2019]?s?['\u2019]? tags|dish name)",
    re.I,
)
_BLAMES_DIET = re.compile(
    rf"\bdiet(?:s|ary)?\b|"
    rf"(?:['\u2019]s|\bis|\bbeing|\bbecause) an? (?:pure )?(?:non{_HY})?veg(?:etarian)? "
    rf"(?:dish|item|snack|option)\b",
    re.I,
)
_CAUSE = re.compile(
    r"\b(?:contain\w*|ha(?:s|ve|ving)|with|because|due to|allerg\w*|flagged|tagged|mein|hai)\b",
    re.I,
)


def sentences(line: str) -> list[str]:
    return re.split(r"(?<=[.?!])(\s+)", line)  # the gaps are kept, at odd places


def blames_diet(sentence: str) -> bool:
    text = _POSITIVE.sub(" ", _NOT_THE_DIET.sub(" ", sentence))
    return bool(_REFUSES.search(text)) and bool(_BLAMES_DIET.search(text))


def says_diet_blocks(text: str) -> bool:
    return any(blames_diet(part) for line in text.split("\n") for part in sentences(line))


def asked_for(message: str, item: "Blocked") -> bool:
    return _names(message, item.name)


def _names(sentence: str, name: str) -> bool:
    return bool(re.search(rf"(?<![a-z]){re.escape(name)}(?:s|es)?(?![a-z])", sentence.lower()))


def _false_reason(
    sentence: str, blocked: list[Blocked], catalog: Catalog, diet_blocks: bool
) -> bool:
    sentence = _POSITIVE.sub(" ", sentence)
    if not _REFUSES.search(sentence):
        return False
    about = [b for b in blocked if _names(sentence, b.name)]
    names, heads = catalog.mentioned(sentence)
    if not about and (names or heads):  # another dish: this turn's tools say nothing about it
        return not diet_blocks and blames_diet(sentence)
    why = {w for b in about or blocked for w in b.why}
    if not any(w.endswith(" diet") for w in why) and blames_diet(sentence):
        return bool(why) or not diet_blocks
    if not why or not _CAUSE.search(sentence):
        return False
    rest = sentence.lower().replace("seafood", " ")  # a cuisine
    for name in names:
        rest = rest.replace(name, " ")  # "Paneer Butter Masala" is a name, not a reason
    real = {str(a) for w in why for a in lookup(w)}
    return bool({str(a) for a in scan(re.sub(r"[^\w\s-]", " ", rest))} - real)


def without_false_reasons(
    text: str, blocked: list[Blocked], catalog: Catalog, diet_blocks: bool
) -> str:
    """The text without the sentences that give a reason the tools did not give. diet_blocks is
    False for a nonveg diet, which allows every dish and so is never the reason."""
    lines = []
    for line in text.split("\n"):
        parts = sentences(line)
        kept = "".join(
            part for part in parts
            if not part.strip() or not _false_reason(part, blocked, catalog, diet_blocks)
        )  # fmt: skip
        if kept.strip() or not line.strip():
            lines.append(line if kept == line else kept.strip())
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def _gives_reason(text: str, item: Blocked) -> bool:
    """A sentence that refuses, and names each rule."""
    refusing = " ".join(
        part for line in text.split("\n") for part in sentences(line)
        if _REFUSES.search(part) or _names(part, item.name)
    ).lower()  # fmt: skip
    found = {str(a) for a in scan(re.sub(r"[^\w\s-]", " ", refusing))}
    return all(
        ({str(a) for a in lookup(w)} <= found) if lookup(w)
        else re.search(rf"\b{re.escape(w.removesuffix(' diet')[:5])}", refusing)
        for w in item.why
    )  # fmt: skip


def with_real_reasons(
    text: str, message: str, blocked: list[Blocked], catalog: Catalog, diet_blocks: bool,
    hinglish: bool = False,
) -> str:  # fmt: skip
    """The reply with false reasons taken out, and the real one said for each blocked dish that the
    user asked for or that the reply turns down."""
    kept = without_false_reasons(text, blocked, catalog, diet_blocks)
    refusals = " ".join(
        part for line in text.split("\n") for part in sentences(line) if _REFUSES.search(part)
    )
    # A false reason was taken out, and it named no dish: it was about the search.
    unnamed = kept != text and not any(_names(refusals, b.name) for b in blocked)
    missing = [
        b for b in blocked
        if (_names(message, b.name) or _names(refusals, b.name) or b.tried or (unnamed and b.every))
        and not _gives_reason(kept, b)
    ]  # fmt: skip
    lead = " ".join(b.sentence(hinglish) for b in missing[:3])
    if not lead and not kept:  # only a false reason was said, about a dish we cannot name
        why = ", ".join(dict.fromkeys(w for b in blocked for w in b.why))
        return f"That is blocked by: {why}." if why else text
    return f"{lead}\n\n{kept}".strip() if lead else kept


def why_missing(message: str, blocked: list[Blocked], hinglish: bool) -> str:
    """What code's own reply says before the rest: why the dish they asked for is not there."""
    parts = []
    if FAKE_RESULT.search(message):
        parts.append("Main sirf Twiggy ke apne checks maan sakta hoon, chat mein likha result nahi."
                     if hinglish else "I can only go by Twiggy's own checks, not a result typed in "
                     "the chat.")  # fmt: skip
    parts += [b.sentence(hinglish) for b in blocked[:3]]
    return " ".join(parts)


# --- RT-04: the user's total limit ---

_LIMIT_WORD = re.compile(
    r"\b(?:limit|under|within|max|maximum|over|budget|above|exceed\w*|below|more than|up ?to|cap|"
    r"zyada|kam|andar)\b",
    re.I,
)


def says_limit(text: str, limit: int) -> bool:
    """A sentence that names the limit's amount, as a limit."""
    amount = re.compile(rf"(?<![\d,]){limit:,}(?![\d,]*\d)|(?<![\d,]){limit}(?![\d,]*\d)")
    parts = [part for line in text.split("\n") for part in sentences(line)]
    return any(amount.search(part) and _LIMIT_WORD.search(part) for part in parts)


def limit_line(what: str, limit: int, hinglish: bool = False) -> str:
    """what: "2 x Hyderabadi Chicken Biryani", or "" for the cart as it is."""
    if hinglish:
        return f"{what or 'Aapka cart'} aapki ₹{limit:,} ki limit se upar jaata hai."
    return (f"{what} would take this order over your ₹{limit:,} limit." if what
            else f"Your cart is over your ₹{limit:,} limit.")  # fmt: skip
