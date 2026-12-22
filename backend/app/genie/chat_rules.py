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
"""

import re
from dataclasses import dataclass, field
from typing import Any

from app.core.allergens import Allergen, clean_text, lookup
from app.core.diet import Diet
from app.core.guardrails import Extra, stricter
from app.genie.consent import words

PUNCTUATION = {",", ".", ";", "!", "?", ":"}


def tokenize(text: str) -> list[str]:
    """Like consent.words, but punctuation is kept as tokens: "no, egg fried rice" is a "no"
    followed by an order, not "no egg"."""
    text = text.lower().replace("'", "").replace("\u2019", "")
    return re.findall(r"[a-z0-9]+|[,.;!?:]", text)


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
    "koi", "kuch", "none",
}  # fmt: skip
BEFORE_SKIP = {"se", "ki", "ka", "ko", "a", "an", "severe", "mild", "bad", "serious", "food"}

# Phrases, as word tuples, that come before an allergen list.
STRONG_BEFORE = [("allergic", "to"), ("allergic", "from"), ("allergic", "of"), ("allergy", "to"),
                 ("allergies", "to"), ("allergy", "from"), ("allergic",)]  # fmt: skip
WEAK_BEFORE = [
    ("no",), ("without",), ("avoid",), ("avoiding",), ("exclude",), ("skip",), ("zero",),
    ("cant", "eat"), ("cannot", "eat"), ("cant", "have"), ("cannot", "have"), ("dont", "eat"),
    ("do", "not", "eat"), ("never", "eat"), ("cant", "take"), ("cant", "tolerate"),
    ("intolerant", "to"), ("intolerance", "to"), ("sensitive", "to"),
]  # fmt: skip
# Words that come after the allergen.
STRONG_AFTER = {"allergy", "allergies", "allergic"}
WEAK_AFTER = {"free", "intolerant", "intolerance", "nahi", "nahin", "mat"}
# Saying a rule is wrong: what follows is removed from the chat's rules (never from the profile).
REMOVE_BEFORE = [("not", "allergic", "to"), ("no", "longer", "allergic", "to"),
                 ("can", "eat"), ("can", "have"), ("do", "eat")]  # fmt: skip
REMOVE_AFTER = [("is", "fine"), ("is", "ok"), ("is", "okay"), ("are", "fine"), ("are", "ok")]

VEG_WORDS = {"vegetarian": Diet.VEG, "veg": Diet.VEG, "veggie": Diet.VEG, "shakahari": Diet.VEG,
             "vegan": Diet.VEG, "jain": Diet.JAIN, "eggetarian": Diet.EGGETARIAN}  # fmt: skip
DIET_STATEMENTS = [
    # "I'm vegetarian", "we are pure veg", "strictly jain", "only veg"
    re.compile(r"\b(?:i am|im|i m|we are|were|we re|i eat|we eat|strictly|strict|pure|only)\s+"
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
            if (strong and tokens[position] not in STOP | PUNCTUATION
                    and position == end - 1):  # fmt: skip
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


@dataclass
class ChatRules:
    """Stored on the conversation as JSON."""

    allergens: list[str] = field(default_factory=list)  # Allergen values
    other_allergens: list[str] = field(default_factory=list)
    diet: str | None = None
    offered: list[str] = field(default_factory=list)  # already offered for saving to the profile

    @classmethod
    def from_json(cls, data: dict[str, Any] | None) -> "ChatRules":
        return cls(**data) if data else cls()

    def to_json(self) -> dict[str, Any]:
        return {"allergens": self.allergens, "other_allergens": self.other_allergens,
                "diet": self.diet, "offered": self.offered}  # fmt: skip

    def is_empty(self) -> bool:
        return not (self.allergens or self.other_allergens or self.diet)

    def update(self, message: str) -> bool:
        """Read one user message. Returns True if the rules changed."""
        added, removed, diet = scan_message(message)
        before = (list(self.allergens), list(self.other_allergens), self.diet)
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
        return before != (self.allergens, self.other_allergens, self.diet)

    def extra(self) -> Extra | None:
        return Extra.parse(self.allergens + self.other_allergens, self.diet)

    def tool_arguments(self, arguments: dict[str, Any]) -> dict[str, Any]:
        """The model's arguments with the chat's rules added. What the model sent is kept too:
        it can only add checks, never remove one."""
        if self.is_empty():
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
