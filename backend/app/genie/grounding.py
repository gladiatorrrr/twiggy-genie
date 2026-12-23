"""Code checks Genie's reply before it is shown: no dish, price or delivery time that the chat
has not seen (C36).

The live bug: a search found no veg biryani in Bengaluru, the next search was stopped (C35), and
the model wrote "Veg Fried Rice ₹180, 30 min", which no tool had returned. The prompt already
forbade inventing dishes; this makes it a rule the model cannot break.

"Seen" means every message the model was given except the system prompt (which has example
dishes): tool results, refusals, the cart and past orders in the state block, the user's own
words, and earlier replies, which were checked when they were sent. A reply fails if it has:
- a price (₹N, Rs N, N rupees) whose number was never seen, unless it is a seen price times a
  quantity up to the per-dish limit, or a seen limit (budget, stated total, ₹2000) minus a seen
  number ("₹116 left");
- a time in minutes more than 5 away from every number seen;
- a dish from the catalog, by its full name or by the word that names the dish ("rice", "dosa",
  "noodles"), that the chat has not seen.

A dish name the catalog does not have cannot be recognised by itself; its price and time still
are, and those are what make a made-up dish look real.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from app.config import settings

PRICE = re.compile(r"(?:₹|\brs\.?|\binr)\s*(\d[\d,]*)|\b(\d[\d,]*)\s*(?:rupees|/-)", re.I)
MINUTES = re.compile(r"\b(\d{1,3})(?:\s*(?:-|–|to)\s*(\d{1,3}))?\s*(?:min|mins|minutes)\b", re.I)
NUMBER = re.compile(r"\d[\d,]*")
FIELD = re.compile(r'"([a-z_]+)":\s*(\d+(?:\.\d+)?)')  # a number field in a JSON tool result
MONEY_KEYS = ("price", "total", "fee", "budget", "amount", "limit")
MINUTE_KEYS = ("minutes", "eta")
WORD = re.compile(r"[a-z]+")
# The last word of a catalog name usually names the dish ("fried rice", "masala dosa"). These
# also name an ingredient, a diet or an allergy, which a reply may mention without offering a dish.
NOT_A_DISH = frozenset({"chicken", "paneer", "masala", "egg", "fish", "prawn", "peanut", "veg"})
MINUTES_SLACK = 5


def _number(text: str) -> int:
    return int(text.replace(",", ""))


def _plural(word: str) -> str:
    return rf"{word}(?:s|es)?"


class Catalog:
    """The catalog's dish names, as patterns to find them in a reply."""

    def __init__(self, names: Iterable[str]) -> None:
        self.names = sorted({n.lower().strip() for n in names if n.strip()}, key=len, reverse=True)
        heads = {name.split()[-1] for name in self.names} - NOT_A_DISH
        self.heads = sorted(heads, key=len, reverse=True)
        self._names = re.compile(
            r"(?<![a-z])(" + "|".join(re.escape(n) for n in self.names) + r")(?![a-z])"
        ) if self.names else None  # fmt: skip
        self._heads = re.compile(
            r"(?<![a-z])(" + "|".join(_plural(re.escape(h)) for h in self.heads) + r")(?![a-z])"
        ) if self.heads else None  # fmt: skip

    def mentioned(self, text: str) -> tuple[list[str], list[str]]:
        """(full dish names, dish words) found in the text, lower case; a plural gives its
        singular."""
        lowered = text.lower()
        names = [m.group(1) for m in self._names.finditer(lowered)] if self._names else []
        found = [m.group(1) for m in self._heads.finditer(lowered)] if self._heads else []
        heads = [next(h for h in self.heads if word in (h, h + "s", h + "es")) for word in found]
        return names, heads


@dataclass
class Seen:
    """What the chat has seen, apart from the system prompt."""

    money: set[int] = field(default_factory=set)  # prices, totals, fees, budgets, ₹ amounts
    minutes: set[int] = field(default_factory=set)  # ETAs, prep times, "N min"
    text: str = ""  # lower case, for dish names
    words: set[str] = field(default_factory=set)

    @classmethod
    def of(cls, messages: list[dict[str, Any]]) -> "Seen":
        """Every message's text. A number the user typed counts as money and as minutes ("under
        300", "in 30 minutes"); in other messages only a money or time field, or a ₹ or minutes
        figure, counts, so a dish id or a spice level is not a price. Tool call arguments are
        left out: the model's own search for "veg fried rice" does not make it real."""
        seen = cls()
        texts = []
        for message in messages:
            content = str(message.get("content") or "")
            if not content:
                continue
            texts.append(content)
            if message.get("role") == "user":
                numbers = {_number(n) for n in NUMBER.findall(content)}
                seen.money |= numbers
                seen.minutes |= numbers
                continue
            for key, value in FIELD.findall(content):
                number = round(float(value))
                if any(word in key for word in MONEY_KEYS):
                    seen.money.add(number)
                elif any(word in key for word in MINUTE_KEYS):
                    seen.minutes.add(number)
            seen.money |= {_number(m.group(1) or m.group(2)) for m in PRICE.finditer(content)}
            seen.minutes |= {int(n) for m in MINUTES.finditer(content) for n in m.groups() if n}
        seen.text = "\n".join(texts).lower()
        seen.words = set(WORD.findall(seen.text))
        return seen


def unsupported(
    reply: str, seen: Seen, catalog: Catalog, limits: Iterable[int | None] = ()
) -> list[str]:
    """What in the reply the chat has not seen: [] when the reply is grounded."""
    caps = [limit for limit in (*limits, settings.high_value_limit) if limit]
    problems: list[str] = []
    for match in PRICE.finditer(reply):
        amount = _number(match.group(1) or match.group(2))
        if not _price_seen(amount, seen.money, caps):
            problems.append(f"₹{amount}")
    for match in MINUTES.finditer(reply):
        for part in filter(None, match.groups()):
            minutes = int(part)
            if not any(abs(minutes - n) <= MINUTES_SLACK for n in seen.minutes):
                problems.append(f"{minutes} min")
    names, heads = catalog.mentioned(reply)
    problems += [name for name in names if name not in seen.text]
    problems += [head for head in heads if not {head, head + "s", head + "es"} & seen.words]
    return list(dict.fromkeys(problems))


def _price_seen(amount: int, numbers: set[int], caps: list[int]) -> bool:
    if amount in numbers or amount in caps:
        return True
    quantities = range(2, settings.max_quantity_per_dish + 1)
    if any(amount % q == 0 and amount // q in numbers for q in quantities):
        return True  # two of a ₹184 dish: ₹368
    return any(cap - amount in numbers for cap in caps)  # what is left of a limit


def found_dishes(tool: str, data: dict[str, Any]) -> list[dict[str, Any]]:
    """The dishes a search or menu result offers, for a reply written by code."""
    found: list[dict[str, Any]] = []
    if tool == "search_restaurants":
        for restaurant in data.get("restaurants") or []:
            for dish in restaurant.get("dishes") or []:
                if dish.get("allowed") is not False:
                    found.append(dish | {"restaurant": restaurant.get("name"),
                                         "eta_minutes": restaurant.get("eta_minutes")})  # fmt: skip
    elif tool == "get_menu":
        restaurant = data.get("restaurant") or {}
        for dish in data.get("dishes") or []:
            found.append(dish | {"restaurant": restaurant.get("name"),
                                 "eta_minutes": restaurant.get("eta_minutes")})  # fmt: skip
    return found


def safe_reply(city: str, cuisines: list[str], found: list[dict[str, Any]], not_here: bool) -> str:
    """Written by code when the model's reply named something the chat has not seen."""
    if found:
        lines = []
        for dish in found[:3]:
            where = f" at {dish['restaurant']}" if dish.get("restaurant") else ""
            eta = f", about {dish['eta_minutes']} min" if dish.get("eta_minutes") else ""
            name, dish_id, price = dish.get("name"), dish.get("id"), dish.get("price")
            lines.append(f"- {name} ({dish_id}), ₹{price}{where}{eta}")
        return "Here is what I found:\n" + "\n".join(lines) + "\n\nWhich one would you like?"
    lead = f"I could not find that in {city}. " if not_here else ""
    if cuisines:
        return f"{lead}Cuisines in {city}: {', '.join(cuisines)}. Which one should I search?"
    return f"{lead}What would you like me to search for?"
