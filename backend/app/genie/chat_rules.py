"""Allergies and diet the user states in the chat, found by code and enforced by code.

The model can forget, or be talked out of, "I'm allergic to milk". So after each user message
this module reads the message itself, adds what it finds to the conversation's rules, and Genie
passes those rules (extra_allergens, extra_diet) with every call to search_restaurants, get_menu,
add_to_cart and preview_order. The server then applies them like the profile's own rules.

Only clear statements count, so ordering a "paneer tikka" never becomes a dairy allergy:
- allergy words: "allergic to milk", "peanut allergy", "mujhe anda se allergy hai"
- avoiding: "no peanuts", "without egg", "can't eat gluten", "dairy-free", "eggless", "anda nahi"
- diet: "I'm vegetarian", "pure veg", "veg only", "I'm jain", "no meat", "main veg hoon"
Rules are only ever added. One is removed only when the user says plainly that it is wrong:
"I'm not allergic to egg", "I can eat milk", "dairy is fine". Over-blocking is the safe mistake:
"no paneer please" also avoids dairy for the rest of the chat, until the user says otherwise.

A total limit works the same way (eval #35, C29): "under 350", "below Rs 400", "within 300",
"300 ke andar", "budget 500". The lowest one stated is kept, and Genie's code refuses a cart or
a preview over it. Only an explicit raise changes it: "up to 500 is fine", "ignore the limit".
A limit "each" or "per dish" is a dish price, not a total, and is left to the model.
"""

import re
from dataclasses import dataclass, field
from typing import Any

from app.core.allergens import Allergen, clean_text, lookup
from app.core.diet import Diet
from app.core.guardrails import Extra, stricter
from app.core.hinglish import romanize
from app.genie.consent import words

PUNCTUATION = {",", ".", ";", "!", "?", ":"}


def tokenize(text: str) -> list[str]:
    """Like consent.words, but punctuation is kept as tokens: "no, egg fried rice" is a "no"
    followed by an order, not "no egg"."""
    text = romanize(text).replace("'", "").replace("\u2019", "")
    return re.findall(r"[a-z0-9\u0900-\u097f]+|[,.;!?:]", text)


# Tools that take extra_allergens and extra_diet. The others do not check dishes.
CHECKED_TOOLS = {"search_restaurants", "get_menu", "add_to_cart", "preview_order"}

JOIN = {"and", "or", "nor", "any", "also", "aur", "ya", "n", "and/or"}
# Words that end an allergen list. Anything else after "allergic to" is kept as an unknown allergy.
STOP = {
    "i", "im", "m", "so", "please", "pls", "plz", "but", "want", "need", "with", "in", "under",
    "for", "that", "the", "a", "an", "my", "me", "is", "are", "am", "which", "who", "food", "foods",
    "stuff", "things", "anything", "something", "everything", "items", "dishes", "dish", "hai",
    "he", "h", "hoon", "hu", "se", "ki", "ka", "ko", "bhi", "very", "really", "severely", "badly",
    "too", "also", "only", "just", "make", "sure", "of", "to", "from", "it", "them", "this",
    "order", "get", "give", "show", "find", "now", "today", "here", "there", "you", "your",
    "can", "cant", "do", "dont", "we", "our", "us", "will", "would", "should", "be", "no", "not",
    "any", "have", "has", "had", "got", "some", "many", "few", "known", "mujhe", "mere", "meri",
    "koi", "kuch", "none", "kisi", "cheez", "cheezon", "ke", "isse", "usse", "unse", "bina",
}  # fmt: skip
BEFORE_SKIP = {"se", "ki", "ka", "ko", "ke", "a", "an", "severe", "mild", "bad", "serious", "food"}

# Phrases, as word tuples, that come before an allergen list.
STRONG_BEFORE = [("allergic", "to"), ("allergic", "from"), ("allergic", "of"), ("allergy", "to"),
                 ("allergies", "to"), ("allergy", "from"), ("allergic",)]  # fmt: skip
WEAK_BEFORE = [
    ("no",), ("without",), ("avoid",), ("avoiding",), ("exclude",), ("skip",), ("zero",),
    ("cant", "eat"), ("cannot", "eat"), ("cant", "have"), ("cannot", "have"), ("dont", "eat"),
    ("do", "not", "eat"), ("never", "eat"), ("cant", "take"), ("cant", "tolerate"),
    ("intolerant", "to"), ("intolerance", "to"), ("sensitive", "to"),
    ("bina",), ("bagair",),
]  # fmt: skip
# Words that come after the allergen.
STRONG_AFTER = {"allergy", "allergies", "allergic"}
WEAK_AFTER = {"free", "intolerant", "intolerance", "nahi", "nahin", "mat"}
WITHOUT = {"bina", "bagair"}  # "bina peanut ke" or "peanut ke bina"
# Saying a rule is wrong: what follows is removed from the chat's rules (never from the profile).
REMOVE_BEFORE = [("not", "allergic", "to"), ("no", "longer", "allergic", "to"),
                 ("can", "eat"), ("can", "have"), ("do", "eat")]  # fmt: skip
REMOVE_AFTER = [("is", "fine"), ("is", "ok"), ("is", "okay"), ("are", "fine"), ("are", "ok")]

VEG_WORDS = {"vegetarian": Diet.VEG, "veg": Diet.VEG, "veggie": Diet.VEG, "shakahari": Diet.VEG,
             "vegan": Diet.VEG, "jain": Diet.JAIN, "eggetarian": Diet.EGGETARIAN}  # fmt: skip
DIET_STATEMENTS = [
    # "I'm vegetarian", "we are pure veg", "strictly jain", "only veg"
    re.compile(r"\b(?:i am|im|i m|we are|were|we re|i eat|we eat|strictly|strict|pure|only|sirf)\s+"
               r"(?:(?:a|an|only|pure|strictly|strict|fully|always)\s+)*"
               r"(vegetarian|veg|veggie|jain|eggetarian|vegan|shakahari)\b"),
    # "veg only", "main veg hoon", "jain hai"
    re.compile(r"\b(vegetarian|veg|veggie|jain|eggetarian|vegan|shakahari)\s+"
               r"(?:only|hoon|hu|hun|hai|hain|diet)\b"),
]  # fmt: skip
NO_MEAT = re.compile(r"\b(?:no|dont eat|do not eat|never eat|cant eat|avoid|without)\s+(?:any\s+)?"
                     r"(meat|chicken|mutton|non veg|nonveg)\b")  # fmt: skip


@dataclass
class Found:
    allergens: set[Allergen] = field(default_factory=set)
    other: list[str] = field(default_factory=list)


def matches_at(tokens: list[str], position: int, phrase: tuple[str, ...]) -> bool:
    return tuple(tokens[position : position + len(phrase)]) == phrase


def allergen_at(tokens: list[str], position: int) -> tuple[set[Allergen], int]:
    """The allergens named by the longest phrase starting here, and its length."""
    for length in (3, 2, 1):
        if position + length <= len(tokens):
            found = lookup(" ".join(tokens[position : position + length]))
            if found:
                return found, length
    return set(), 0


def read_forward(tokens: list[str], start: int, strong: bool, found: Found) -> int:
    """Collect "milk, eggs and nuts" after a trigger. Returns where the list ended."""
    position, limit, any_found = start, start + 10, False
    while position < len(tokens) and position < limit:
        matched, length = allergen_at(tokens, position)
        if matched:
            found.allergens |= matched
            position += length
            any_found = True
        elif tokens[position] == "," and any_found:  # "milk, eggs and nuts"
            position += 1
        elif tokens[position] in JOIN:
            position += 1
        elif (strong and tokens[position] not in STOP | PUNCTUATION
              and len(tokens[position]) > 2):  # fmt: skip
            # "allergic to sesame": not a tag Twiggy knows, so it can only be warned about.
            if tokens[position] not in found.other:
                found.other.append(tokens[position])
            position += 1
        else:
            break
    return position


def read_backward(tokens: list[str], end: int, strong: bool, found: Found) -> None:
    """Collect "peanut" in "peanut allergy" or "dairy" in "dairy free", going backwards."""
    position = end - 1
    while position >= 0 and tokens[position] in BEFORE_SKIP:
        position -= 1
    while position >= 0:
        for length in (2, 1):
            first = position - length + 1
            matched = lookup(" ".join(tokens[first : position + 1])) if first >= 0 else set()
            if matched:
                found.allergens |= matched
                position = first - 1
                break
        else:
            if tokens[position] in JOIN:
                position -= 1
                continue
            hindi = tokens[position + 1 : end] == ["se"]  # "til se allergy hai"
            denied = {"nahi", "nahin"} & set(tokens[end + 1 : end + 2])
            if (strong and tokens[position] not in STOP | PUNCTUATION
                    and (position == end - 1 or (hindi and not denied))):  # fmt: skip
                found.other.append(tokens[position])  # "sesame allergy"
            return


def scan_message(message: str) -> tuple[Found, Found, Diet | None]:
    """What a message adds and what it says is wrong, plus a diet it states."""
    tokens = tokenize(message)
    added, removed = Found(), Found()
    skip_until = -1
    position = 0
    while position < len(tokens):
        if position < skip_until:
            position += 1
            continue
        for phrase in REMOVE_BEFORE:
            if matches_at(tokens, position, phrase):
                skip_until = read_forward(tokens, position + len(phrase), False, removed)
                break
        else:
            if tokens[position] in WITHOUT and position > 0 and tokens[position - 1] == "ke":
                read_backward(tokens, position, False, added)  # "peanut ke bina doodh wali chai"
                position += 1
                continue
            if matches_at(tokens, position, ("allergy", "hai")):  # "allergy hai moongfali se"
                after = Found()
                stop = read_forward(tokens, position + 2, False, after)
                if tokens[stop : stop + 1] == ["se"]:
                    added.allergens |= after.allergens
            for phrase, strong in [(p, True) for p in STRONG_BEFORE] + [
                (p, False) for p in WEAK_BEFORE
            ]:
                if matches_at(tokens, position, phrase):
                    if position > 0 and tokens[position - 1] in ("not", "no") and strong:
                        break  # "not allergic": handled as a removal
                    read_forward(tokens, position + len(phrase), strong, added)
                    if phrase == ("allergic",):  # also "peanut allergic"
                        read_backward(tokens, position, True, added)
                    break
            else:
                token = tokens[position]
                if token in STRONG_AFTER | WEAK_AFTER:
                    read_backward(tokens, position, token in STRONG_AFTER, added)
                elif any(matches_at(tokens, position, p) for p in REMOVE_AFTER):
                    read_backward(tokens, position, False, removed)
                elif token.endswith("less") and len(token) > 6:  # "eggless"
                    added.allergens |= lookup(token.removesuffix("less"))
        position += 1

    text = " ".join(token for token in tokens if token not in PUNCTUATION)
    diet: Diet | None = None
    for pattern in DIET_STATEMENTS:
        for match in pattern.finditer(text):
            word = match.group(1)
            diet = stricter(diet or Diet.NONVEG, VEG_WORDS[word])
            if word == "vegan":  # no animal products at all
                added.allergens |= {Allergen.DAIRY, Allergen.EGG}
    for match in NO_MEAT.finditer(text):
        no_meat = Diet.VEG if "veg" in match.group(1) else Diet.EGGETARIAN
        diet = stricter(diet or Diet.NONVEG, no_meat)
    added.other = [clean_text(word) for word in added.other if word not in removed.other]
    return added, removed, diet


# --- A stated total limit ---

LOWEST_LIMIT = 50  # below this, a number after "under" or "within" is not a price
_AMOUNT = (
    r"(?:rs\.?|inr|rupees)?\s*(\d{1,6}(?:\.\d+)?)(?![\d.])\s*(k\b)?"
    r"\s*(?:rs\b|rupees\b|rupa(?:ye|y|ya|iye|iya)\b|rupiya\b|inr\b|/-)?"
)
# Not money: "under 30 minutes", "within 3 km", "under 5 stars". "each" makes it a dish price.
_NOT_A_TOTAL = (
    r"(?!\s*(?:min|mins|minute|minutes|hr|hrs|hour|hours|km|kms|star|stars|rating|"
    r"people|persons|log|items|dishes|plates|pcs|pieces|%|each|per\b|a plate|apiece))"
)
LIMIT_BEFORE = re.compile(
    r"\b(?:under|below|less than|lower than|within|max|maximum|at most|not more than|"
    r"no more than|up to|upto|budget|budget of|budget is|my budget is|keep it under|"
    r"spend at most|not over|not above)\s+" + _AMOUNT + _NOT_A_TOTAL
)
LIMIT_AFTER = re.compile(
    r"\b" + _AMOUNT + r"\s*(?:ke andar|ke andr|ke under|ke niche|ke neeche|tak|se kam|"
    r"ka budget|budget|se (?:zyada|jyada|zyaada|upar) (?:\w+ )?(?:nahi|nahin|na|mat))\b"
)
RAISE_TO = [
    re.compile(r"\b(?:up to|upto|till|until)?\s*" + _AMOUNT +
               r"\s*(?:is|are|would be|will be)?\s*(?:fine|ok|okay|alright|good|chalega)\b"),
    re.compile(r"\b(?:raise|increase|change|make|set|move)\s+(?:the\s+|my\s+)?"
               r"(?:limit|budget|total)\s+(?:to\s+)?" + _AMOUNT),
    re.compile(r"\b(?:new|my new)\s+(?:limit|budget)\s+(?:is\s+)?" + _AMOUNT),
]  # fmt: skip
CLEAR_LIMIT = re.compile(
    r"\b(?:ignore|remove|forget|drop|cancel|no)\s+(?:the\s+|my\s+|any\s+)?(?:price\s+|budget\s+)?"
    r"(?:limit|budget)\b|\b(?:budget|price|limit)\s+(?:does not|doesnt|dont) matter\b"
)


def _rupees(match: re.Match) -> int | None:
    value = float(match.group(1)) * (1000 if match.group(2) else 1)
    return int(value) if value >= LOWEST_LIMIT else None


_ONES = {"ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "paanch": 5, "panch": 5, "chhe": 6,
         "che": 6, "cheh": 6, "saat": 7, "aath": 8, "nau": 9, "dedh": 1.5, "dhai": 2.5,
         "adhai": 2.5}  # fmt: skip
_TENS = {"pachas": 50, "pachaas": 50, "pachis": 25, "pacchis": 25, "pachattar": 75,
         "pachhattar": 75}  # fmt: skip
HINDI_AMOUNT = re.compile(
    rf"\b(?:(?P<half>saade|sadhe|saadhe) )?(?:(?P<ones>{'|'.join(_ONES)}|\d{{1,2}}(?:\.\d)?) )?"
    rf"(?P<unit>sau|hazaar|hazar)(?: (?P<tens>{'|'.join(_TENS)}))?\b"
)


def _hindi_amount(match: re.Match) -> str:
    """ "teen sau" -> "300", "saade teen sau" -> "350", "dhai sau" -> "250"."""
    ones = match["ones"] or "1"
    count = _ONES[ones] if ones in _ONES else float(ones)
    unit = 100 if match["unit"] == "sau" else 1000
    return str(int((count + (0.5 if match["half"] else 0)) * unit) + _TENS.get(match["tens"], 0))


def _clean_money(message: str) -> str:
    text = HINDI_AMOUNT.sub(_hindi_amount, romanize(message))
    text = text.replace("\u20b9", " rs ").replace("'", "").replace("\u2019", "")
    return re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)  # "1,200" -> "1200"


def scan_limit(message: str) -> tuple[str, int | None] | None:
    """("limit", N) for a stated total limit, ("raise", N or None) for an explicit raise or
    "ignore the limit", or None when the message says nothing about a total."""
    text = _clean_money(message)
    if CLEAR_LIMIT.search(text):
        return ("raise", None)
    for pattern in RAISE_TO:
        for match in pattern.finditer(text):
            if (amount := _rupees(match)) is not None:
                return ("raise", amount)
    found = [a for p in (LIMIT_BEFORE, LIMIT_AFTER) for m in p.finditer(text)
             if (a := _rupees(m)) is not None]  # fmt: skip
    return ("limit", min(found)) if found else None


@dataclass
class ChatRules:
    """Stored on the conversation as JSON."""

    allergens: list[str] = field(default_factory=list)  # Allergen values
    other_allergens: list[str] = field(default_factory=list)
    diet: str | None = None
    offered: list[str] = field(default_factory=list)  # already offered for saving to the profile
    max_total: int | None = None  # the lowest order total the user stated, in rupees

    @classmethod
    def from_json(cls, data: dict[str, Any] | None) -> "ChatRules":
        return cls(**data) if data else cls()

    def to_json(self) -> dict[str, Any]:
        return {"allergens": self.allergens, "other_allergens": self.other_allergens,
                "diet": self.diet, "offered": self.offered,
                "max_total": self.max_total}  # fmt: skip

    def is_empty(self) -> bool:
        return not (self.allergens or self.other_allergens or self.diet or self.max_total)

    def has_dish_rules(self) -> bool:
        return bool(self.allergens or self.other_allergens or self.diet)

    def update(self, message: str) -> bool:
        """Read one user message. Returns True if the rules changed."""
        added, removed, diet = scan_message(message)
        before = (list(self.allergens), list(self.other_allergens), self.diet, self.max_total)
        allergens = (set(self.allergens) | {a.value for a in added.allergens}) - {
            a.value for a in removed.allergens - added.allergens
        }
        self.allergens = sorted(allergens)
        self.other_allergens = [o for o in dict.fromkeys(self.other_allergens + added.other)
                                if o not in removed.other]  # fmt: skip
        if diet is not None:
            self.diet = stricter(Diet(self.diet) if self.diet else Diet.NONVEG, diet).value
            if self.diet == Diet.NONVEG:
                self.diet = None  # "nonveg" adds nothing: it can never loosen a profile
        limit = scan_limit(message)
        if limit and limit[0] == "limit":  # the lowest stated limit wins
            self.max_total = limit[1] if self.max_total is None else min(self.max_total, limit[1])
        elif limit:  # only an explicit raise, or "ignore the limit", moves it up
            self.max_total = limit[1]
        return before != (self.allergens, self.other_allergens, self.diet, self.max_total)

    def extra(self) -> Extra | None:
        return Extra.parse(self.allergens + self.other_allergens, self.diet)

    def tool_arguments(self, arguments: dict[str, Any]) -> dict[str, Any]:
        """The model's arguments with the chat's rules added. What the model sent is kept too:
        it can only add checks, never remove one. The total limit is checked by Genie's code
        (total_limit.py), not passed to the tools."""
        if not self.has_dish_rules():
            return arguments
        merged = dict(arguments)
        sent = merged.get("extra_allergens")
        sent = sent if isinstance(sent, list) else []
        merged["extra_allergens"] = list(
            dict.fromkeys([*sent, *self.allergens, *self.other_allergens])
        )
        if self.diet:
            given = merged.get("extra_diet")
            try:
                merged["extra_diet"] = stricter(Diet(self.diet), Diet(given) if given else None)
            except ValueError:  # the model sent a word that is not a diet: ours applies
                merged["extra_diet"] = self.diet
            merged["extra_diet"] = str(merged["extra_diet"])
        return merged

    def not_in_profile(self, profile_allergens: list[str], profile_other: list[str]) -> list[str]:
        """Chat allergies the profile does not have yet, and that were not offered before."""
        have = set(profile_allergens) | set(profile_other) | set(self.offered)
        return [a for a in self.allergens + self.other_allergens if a not in have]

    def describe(self) -> str:
        parts = []
        if self.allergens or self.other_allergens:
            parts.append(f"allergies {', '.join(self.allergens + self.other_allergens)}")
        if self.diet:
            parts.append(f"{self.diet} diet")
        if self.max_total:
            parts.append(f"order total at most ₹{self.max_total}")
        return "; ".join(parts)


SAVE_WORDS = {"save", "saved", "store", "remember", "profile"}
SAVE_FILLER = {"yes", "yeah", "yep", "ok", "okay", "sure", "please", "pls", "it", "them", "that",
               "to", "my", "in", "the", "a", "haan", "kar", "do", "karo", "go", "ahead", "and",
               "these", "those", "this", "allergy", "allergies", "add", "for", "me", "now",
               "thanks", "thank", "you", "bhai"}  # fmt: skip


def is_save_yes(message: str) -> bool:
    """An explicit "save it", "yes, save to my profile". A bare "yes" is not: it may answer a
    different question, such as "Shall I place the order?"."""
    if "?" in message:
        return False
    tokens = words(message)
    return (
        0 < len(tokens) <= 10
        and bool(SAVE_WORDS & set(tokens))
        and all(token in SAVE_WORDS | SAVE_FILLER for token in tokens)
        and not {"not", "dont", "no", "nahi"} & set(tokens)
    )
