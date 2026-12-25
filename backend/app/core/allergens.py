"""Allergen vocabulary and the mapping from everyday words to it."""

import re
import unicodedata
from enum import StrEnum
from typing import NamedTuple

from app.core.hinglish import romanize


class Allergen(StrEnum):
    DAIRY = "dairy"
    EGG = "egg"
    FISH = "fish"  # not in the raw dataset; see dishes.inferred_allergens
    GLUTEN = "gluten"
    PEANUT = "peanut"
    SHELLFISH = "shellfish"
    SOY = "soy"
    TREE_NUT = "tree_nut"


# Words people use for each allergen, in singular form (a plural "s" is handled in code).
SYNONYMS: dict[str, set[Allergen]] = {
    # Ambiguous words map to every allergen they could mean: over-blocking is the safe mistake.
    "nut": {Allergen.PEANUT, Allergen.TREE_NUT},
    "seafood": {Allergen.SHELLFISH, Allergen.FISH},
    **dict.fromkeys(
        ["groundnut", "ground nut", "peanut butter", "mungfali", "moongfali", "moongphali",
         "mungphali", "mumfali", "moong fali", "moong phali", "singdana"],
        {Allergen.PEANUT},
    ),
    **dict.fromkeys(
        ["treenut", "almond", "almond milk", "cashew", "walnut", "pistachio", "hazelnut", "pecan",
         "kaju", "badam", "akhrot", "pista"],
        {Allergen.TREE_NUT},
    ),
    **dict.fromkeys(
        ["milk", "paneer", "lactose", "cheese", "butter", "ghee", "curd", "dahi", "yogurt",
         "yoghurt", "cream", "whey", "dairy product", "doodh", "dudh", "makkhan", "makhan",
         "malai"],
        {Allergen.DAIRY},
    ),
    **dict.fromkeys(
        ["wheat", "maida", "atta", "barley", "rye", "semolina", "gehun", "gehu", "sooji", "suji"],
        {Allergen.GLUTEN},
    ),
    **dict.fromkeys(
        ["prawn", "shrimp", "crab", "lobster", "crustacean", "jhinga", "jhinge", "jheenga"],
        {Allergen.SHELLFISH},
    ),
    **dict.fromkeys(["salmon", "tuna", "machli", "machhli", "machhi"], {Allergen.FISH}),
    **dict.fromkeys(
        ["soya", "soybean", "soyabean", "soy sauce", "soy milk", "tofu"], {Allergen.SOY}
    ),
    **dict.fromkeys(["anda", "ande", "andey"], {Allergen.EGG}),
    # Common misspellings (C43). guess() finds others, but only next to an allergy word.
    **dict.fromkeys(["diary", "dairy milk", "dairry", "dary", "mlik", "chees", "cheeze"],
                    {Allergen.DAIRY}),
    **dict.fromkeys(["penut", "panut", "pnut", "peenut", "pea nut"], {Allergen.PEANUT}),
    **dict.fromkeys(["cashewnut", "cashew nut", "cashu"], {Allergen.TREE_NUT}),
    **dict.fromkeys(["egss", "eggz"], {Allergen.EGG}),
    **dict.fromkeys(["shell fish", "shelfish", "pron", "prwan"], {Allergen.SHELLFISH}),
    **dict.fromkeys(["glutin", "gluteen", "glutan"], {Allergen.GLUTEN}),
}  # fmt: skip

# Ways of saying "I have no allergies". Without this they would be stored as unknown allergens.
MEANS_NO_ALLERGY = {"", "none", "no", "nil", "n/a", "-", "no allergy", "no allergies"}

# People often type several allergies in one entry: "peanuts and eggs", "milk, nuts".
SEPARATORS = re.compile(r"[,;/&+]|\s(?:and|or)\s", re.IGNORECASE)

MAX_OTHER_ALLERGENS = 10
MAX_OTHER_LENGTH = 40
# Used instead of dropping something silently, so the agent still warns the user.
UNREADABLE = "unreadable allergy"
MORE_NOT_LISTED = "more allergies not listed"


class ParsedAllergens(NamedTuple):
    known: list[Allergen]  # we can check these against dish tags
    other: list[str]  # not tagged: judged by dish names (ingredients.py), with a warning


def lookup(text: str) -> set[Allergen]:
    """Allergens meant by one word or phrase; empty set if not recognised."""
    key = " ".join(romanize(text).replace("_", " ").replace("-", " ").split())
    for candidate in (key, key.removesuffix("s")):
        if candidate in SYNONYMS:
            return SYNONYMS[candidate]
        tag = candidate.replace(" ", "_")
        if tag in Allergen:
            return {Allergen(tag)}
    return set()


_NOT_TYPOS = {"bitter", "better", "batter", "makhana"}  # real words one letter from a known one
_VOCABULARY = [w for w in [*SYNONYMS, *Allergen] if len(w) >= 5 and w.isalpha()]


def one_typo(word: str, known: str) -> bool:
    """One letter added, missing, changed, or swapped with its neighbour."""
    if abs(len(word) - len(known)) > 1:
        return False
    start = 0
    while start < min(len(word), len(known)) and word[start] == known[start]:
        start += 1
    a, b = word[start:], known[start:]
    return a[1:] == b[1:] or a[1:] == b or a == b[1:] or (a[:2] == b[:2][::-1] and a[2:] == b[2:])


def guess(word: str) -> set[Allergen]:
    """The allergens a misspelt word probably means: "peannut", "glutten". Only for a word said to
    be an allergy: anywhere else, one letter is too little to go on."""
    word = word.lower()
    found: set[Allergen] = set()
    for candidate in {word, word.removesuffix("s")} - _NOT_TYPOS:
        if len(candidate) >= 5:
            for known in _VOCABULARY:
                if one_typo(candidate, known):
                    found |= lookup(known)
    return found


def clean_text(text: str) -> str:
    """Lower-case letters, numbers, spaces and hyphens only. This text will reach an LLM."""

    def allowed(char: str) -> bool:
        # L and N are letters and numbers. M is vowel signs, without which Hindi words break.
        return char in " -" or unicodedata.category(char)[0] in "LNM"

    kept = "".join(char if allowed(char) else " " for char in text.lower())
    return " ".join(kept.split())


def scan(text: str) -> set[Allergen]:
    """Allergens named anywhere in a sentence, such as "allergic to peanuts".

    Longer phrases win, so "tree nuts" does not also count as "nuts". It does not understand
    "not": "I can eat eggs" blocks egg, because over-blocking is the safe mistake.
    """
    words = text.replace("-", " ").split()
    found: set[Allergen] = set()
    position = 0
    while position < len(words):
        for length in (3, 2, 1):
            matches = lookup(" ".join(words[position : position + length]))
            if matches:
                found |= matches
                break
        position += length if matches else 1
    return found


def split_entry(entry: str) -> list[str]:
    """One entry can name several allergies. Parts that mean "no allergy" are left out."""
    if entry.strip().lower() in MEANS_NO_ALLERGY:  # before splitting: "n/a" contains a "/"
        return []
    parts = [part.strip() for part in SEPARATORS.split(entry)]
    return [part for part in parts if part.lower() not in MEANS_NO_ALLERGY]


def parse_allergens(values: list[str]) -> ParsedAllergens:
    """Split user input into known tags and unrecognised text. Never raises.

    Unrecognised text is cleaned, but the fact that it was there is never lost.
    """
    known: set[Allergen] = set()
    other: list[str] = []
    for part in [part for value in values for part in split_entry(value)]:
        text = clean_text(part)
        matches = lookup(part) or lookup(text)  # "peanuts!" is only recognised once cleaned
        if matches:
            known |= matches
            continue
        # Block what we recognise in the sentence, and still warn: it may say more than that.
        known |= scan(text)
        shown = text[:MAX_OTHER_LENGTH].strip(" -") or UNREADABLE
        if shown not in other:
            other.append(shown)
    if len(other) > MAX_OTHER_ALLERGENS:
        other = other[: MAX_OTHER_ALLERGENS - 1] + [MORE_NOT_LISTED]
    return ParsedAllergens(sorted(known), other)
