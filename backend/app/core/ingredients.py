"""Allergies that restaurants do not tag, judged by the dish's name (C44).

The dataset tags only the allergens in core/allergens.py. For any other allergy ("potatoes") the
only evidence is the name of the dish, so a dish is blocked when its name:
1. has the ingredient, in English or a common Indian name: potato, "Aloo Paratha";
2. is a dish that usually contains it: potato, "Masala Dosa";
3. has a word of an allergy that is in no list here: chicken, "Butter Chicken".
Plurals, Hindi script and one wrong letter count too. Blocking too much is the safe mistake. A
dish that is not blocked may still contain the ingredient, so the user is always told to ask.
"""

import re
from collections.abc import Iterable
from functools import lru_cache
from typing import NamedTuple

from app.core.allergens import one_typo
from app.core.hinglish import romanize, same_letters


class Ingredient(NamedTuple):
    names: str  # comma separated, singular
    dishes: str  # dishes that usually contain it; one word matches a whole word of the name


_GRAVIES = (
    "butter chicken, paneer butter masala, kadai paneer, rogan josh, chettinad, curry, "
    "crab masala, chole, dal makhani, korma, vindaloo, bhuna, tikka masala"
)
_INDO_CHINESE = (
    "manchurian, hakka noodle, chowmein, schezwan, chilli paneer, chilli chicken, kung pao"
)

INGREDIENTS = {
    "potato": Ingredient(
        "potato, aloo, alu, aaloo, allu, batata, batate",
        "masala dosa, vada pav, wada pav, pav bhaji, puri bhaji, samosa, dum aloo, aloo paratha, "
        "dabeli, pani puri, golgappa, bhel, sev puri, chaat, tikki, cutlet, bonda, frankie, "
        "fries, veg dum biryani, thali",
    ),
    "onion": Ingredient(
        "onion, spring onion, pyaz, pyaaz, pyaj, kanda, shallot",
        f"{_GRAVIES}, {_INDO_CHINESE}, fried rice, masala dosa, uttapam, sambar, medu vada, "
        "pav bhaji, vada pav, dabeli, bhel, pani puri, chaat, samosa, pakora, bhajiya, biryani, "
        "upma, poha, khichdi, kathi roll, frankie, tikka, thali",
    ),
    "garlic": Ingredient(
        "garlic, lahsun, lahsoon, lehsun, lasun, lasan",
        f"{_GRAVIES}, {_INDO_CHINESE}, fried rice, pav bhaji, vada pav, dabeli, biryani, "
        "kathi roll, frankie, tikka, tandoori, kebab, grilled chicken, fish fry, thali, "
        "mysore masala dosa",
    ),
    "tomato": Ingredient(
        "tomato, tamatar, tamater, tameta, ketchup",
        f"{_GRAVIES}, manchurian, pav bhaji, bhel, chaat, dabeli, sambar, masala dosa, medu vada, "
        "rasam, biryani, pizza, pasta, salad, thali",
    ),
    "mushroom": Ingredient("mushroom, khumb, khumbi, dhingri, guchhi", "manchow"),
    "sesame": Ingredient(
        "sesame, til, tahini, gingelly",
        f"{_INDO_CHINESE}, fried rice, hummus, falafel, gajak, rewri, revdi, chikki, burger",
    ),
    "mustard": Ingredient(
        "mustard, sarson, sarso, rai, kasundi",
        "lemon rice, curd rice, upma, poha, sambar, masala dosa, medu vada, vada pav, dhokla, "
        "khandvi, achar, pickle, prawn curry, fish curry, crab masala, chettinad, coastal, thali",
    ),
    "coconut": Ingredient(
        "coconut, nariyal, narial, khopra, copra",
        "idli, dosa, uttapam, medu vada, upma, chettinad, prawn curry, fish curry, crab masala, "
        "coastal, malabar, goan, moilee, korma, avial, dabeli",
    ),
    "corn": Ingredient(
        "corn, sweet corn, baby corn, sweetcorn, makka, makki, makai, maize, bhutta, cornflour, "
        "cornstarch, popcorn",
        "manchurian, chilli paneer, chilli chicken, kung pao, schezwan, hakka noodle, custard, "
        "nachos, taco",
    ),
    "chickpea": Ingredient(
        "chickpea, chick pea, chana, channa, chole, chhole, besan, gram flour, garbanzo",
        "bhel, pani puri, chaat, vada pav, pakora, bhajiya, dhokla, khandvi, hummus, falafel, "
        "thali",
    ),
    "lentil": Ingredient(
        "lentil, dal, daal, dhal, urad, moong, masoor, toor",
        "idli, dosa, uttapam, sambar, medu vada, khichdi, sprout, dhokla, thali",
    ),
    "rice": Ingredient(
        "rice, chawal, chaawal",
        "biryani, pulao, idli, dosa, uttapam, khichdi, bhel, poha, kheer, thali",
    ),
    "lemon": Ingredient("lemon, lime, nimbu, nimboo", "chaat, bhel, pani puri"),
}  # fmt: skip

# Real words one letter away from a name above.
_NOT_TYPOS = {"custard", "union"}
# In an allergy note these say nothing about one ingredient.
_IGNORED = {"veg", "non", "and", "the", "with", "from", "all", "food", "allergy", "allergic"}


def _singular(word: str) -> str:
    if word.endswith("ies") and len(word) > 5:
        return word[:-3] + "y"
    if word.endswith(("oes", "shes", "ches")):
        return word[:-2]
    return word[:-1] if word.endswith("s") and not word.endswith("ss") and len(word) > 3 else word


# Kept here, not in hinglish.py: a chat stores and shows the allergy as the user typed it.
_HINDI = {
    same_letters(hindi): roman
    for roman, spellings in {
        "aloo": "आलू आलु", "pyaz": "प्याज", "lahsun": "लहसुन", "tamatar": "टमाटर", "til": "तिल",
        "mushroom": "मशरूम", "sarson": "सरसों सरसो", "rai": "राई", "nariyal": "नारियल",
        "makka": "मक्का मकई", "bhutta": "भुट्टा", "chana": "चना चने", "dal": "दाल",
        "chawal": "चावल", "nimbu": "नींबू निंबू",
    }.items()
    for hindi in spellings.split()
}  # fmt: skip


def _tokens(text: str) -> tuple[str, ...]:
    """The words in Latin letters, singular. A Hindi word that is not listed is left out."""
    text = re.sub(
        r"[\u0900-\u097f]+",
        lambda m: f" {_HINDI.get(same_letters(m.group()), '')} ",
        romanize(text),
    )
    return tuple(_singular(word) for word in re.findall(r"[^\W_]+", text))


def _phrases(listed: str) -> list[tuple[str, ...]]:
    return [_tokens(phrase) for phrase in listed.split(",")]


_NAMES = {words: key for key, item in INGREDIENTS.items() for words in _phrases(item.names)}
_USUALLY = {key: _phrases(item.dishes) for key, item in INGREDIENTS.items()}


def named_at(tokens: list[str], position: int) -> int:
    """How many words from here name a listed ingredient: 2 for "sweet corn", 0 for none."""
    for length in (2, 1):
        words = _tokens(" ".join(tokens[position : position + length]))
        if len(words) == length and words in _NAMES:
            return length
    return 0


@lru_cache(maxsize=2000)
def understand(allergy: str) -> tuple[frozenset[str], frozenset[str]]:
    """(listed ingredients, other words) in an allergy the user typed, which may be a sentence."""
    tokens = list(_tokens(allergy))
    listed: set[str] = set()
    other: set[str] = set()
    position = 0
    while position < len(tokens):
        if length := named_at(tokens, position):
            listed.add(_NAMES[tuple(tokens[position : position + length])])
            position += length
            continue
        word = tokens[position]
        position += 1
        typo = {
            key for name, key in _NAMES.items()
            if len(name) == 1 and min(len(word), len(name[0])) >= 5
            and word not in _NOT_TYPOS and one_typo(word, name[0])
        }  # fmt: skip
        listed |= typo
        if not typo and len(word) >= 3 and word not in _IGNORED:
            other.add(word)
    return frozenset(listed), frozenset(other)


def _has(dish: tuple[str, ...], phrase: tuple[str, ...]) -> bool:
    if len(phrase) == 1:
        return phrase[0] in dish
    return "".join(phrase) in "".join(dish)  # "Vadapav" too


def _same_word(word: str, in_name: str) -> bool:
    return (
        word == in_name
        or (len(word) >= 4 and word in in_name)
        or (min(len(word), len(in_name)) >= 5 and one_typo(word, in_name))
    )


def base_name(dish: str) -> str:
    """Without the variant: "Masala Dosa (Large)" gives "Masala Dosa"."""
    return dish.split(" (")[0].strip()


@lru_cache(maxsize=20_000)
def _found(dish: str, allergy: str) -> frozenset[str]:
    name = _tokens(dish)
    listed, other = understand(allergy)
    found = {
        key for key in listed
        if any(key == k and _in_name(name, words) for words, k in _NAMES.items())
        or any(_has(name, phrase) for phrase in _USUALLY[key])
    }  # fmt: skip
    # The dish's own word, never the user's text: this ends up in a message a model reads.
    return frozenset(found | {part for word in other for part in name if _same_word(word, part)})


def _in_name(dish: tuple[str, ...], words: tuple[str, ...]) -> bool:
    if len(words) > 1:
        return _has(dish, words)
    return any(words[0] == part or (len(words[0]) >= 4 and words[0] in part) for part in dish)


def in_dish_name(dish: str, allergies: Iterable[str]) -> list[str]:
    """What a dish probably contains, by its name, out of these untagged allergies."""
    name = base_name(dish)
    return sorted({found for allergy in allergies for found in _found(name, allergy)})


def same_allergy(first: str, second: str) -> bool:
    """ "potatoes", "potato" and "aloo" are one allergy: taking one back takes back the others."""
    if first == second or _tokens(first) == _tokens(second) != ():
        return True
    return understand(first)[0] == understand(second)[0] != frozenset()


MAX_LISTED = 12


def untagged_note(allergies: list[str], hidden: list[str], hinglish: bool = False) -> str:
    """For the user: on the checkout card, and at the end of Genie's reply."""
    typed = ", ".join(f'"{allergy}"' for allergy in allergies)
    names = ", ".join(hidden[:MAX_LISTED])
    more = len(hidden) - MAX_LISTED
    if hinglish:
        names += f" aur {more} aur" if more > 0 else ""
        middle = f" Naam dekhkar yeh dishes hata di hain: {names}." if hidden else ""
        return (
            f"Restaurants apne tags mein yeh allergy nahi batate: {typed}. Twiggy sirf dish ke "
            f"naam se check karta hai.{middle} Baaki dishes mein bhi yeh ho sakta hai, isliye "
            "order se pehle restaurant se zaroor poochein."
        )
    names += f" and {more} more" if more > 0 else ""
    middle = f" Hidden because of their names: {names}." if hidden else ""
    return (
        f"Restaurant tags do not cover this allergy: {typed}. Twiggy can only go by dish names."
        f"{middle} Other dishes may still contain it, so check with the restaurant before you "
        "order."
    )
