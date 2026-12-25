"""May Genie call add_to_cart now? Decided by code, not by the model (C39).

The live bug: "Something spicy under ₹300" is browsing, but Genie added a dish and previewed it.
It also picked dishes from the "N more" part of the results, which the user never saw. So:

1. Order intent. The user's message must ask for food to be ordered: "order", "get me", "add",
   "I want <dish>", "bhej do", "mangwa do", "place it"; a dish with a quantity ("chicken biryani
   for two"); leaving the choice to Genie ("you choose"); their usual; a change to a cart that has
   something in it ("make it two"); or an answer to Genie's own "which one?" or "shall I add it?".
2. Visible dish. The dish must have been shown as a card in this chat, be in the cart already, or
   be named by the user. A hidden dish with the same name as a visible card is not "named": the
   user must give its id or restaurant.

Making the cart smaller is always allowed. Missing an intent costs the user one more message;
seeing one that is not there puts food they did not ask for in the cart. So unclear means no.
Nothing here does I/O.
"""

import re
from dataclasses import dataclass, field
from typing import Any

from app.core.hinglish import romanize
from app.genie.consent import is_explicit_yes
from app.genie.grounding import Catalog

NO_INTENT = "NO_ORDER_INTENT"
NOT_SHOWN = "DISH_NOT_SHOWN"
CARDS = 8  # MAX_DISHES in frontend/src/components/Results.tsx; a test keeps them equal

NUM = r"(?:\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten|dozen|ek|teen|char|paanch)"
_VERBS = r"(?:re)?order\w*|add\w*|buy\w*|get|place|want|need|choose|pick|decide|bhej\w*|mang\w*"

# Cut out of each clause first: words that look like an order but are not one.
CUTS = [
    # "what should I order", "where can I get a dosa", "how do I order", "if I order"
    re.compile(r"\b(?:what|whats|which|where|wheres|how|when|why|who|if)\b.*"),
    re.compile(r"\bkya (?:order|mang|kha)\w*.*"),
    # Hindi puts these words anywhere, so the whole clause goes: "dosa kitne ka hai",
    # "main dosa order karu?", "biryani nahi khani hai"
    re.compile(r".*\b(?:kahan|kidhar|kab|kaise|kitn[aei]|kaunsa|konsa|kyun|kyu|"
               r"kaha (?:hai|h|he|tak|pahunch\w*)|(?:order|add) kar(?:u|un|oon))\b.*"),
    re.compile(r".*\b(?:nahi|nahin|mat)\s+(?:khan[aie]|chahiye|lag\w*|de|dena|lao|karo?)\b.*"),
    # "order karne ke liye dosa dikhao"
    re.compile(r"(?:(?!\b(?:and|then|aur|phir)\b).)*\b(?:dikhao|dikha|dikhaiye|batao)\b"),
    # "mera order kahan hai", "order cancel kar do", but not "mera order kar do"
    re.compile(r"\b(?:mera|mere|meri|hamara|humara|pichla|purana) "
               r"(?:(?:wala|pichla|purana|last) )?order\b"
               r"(?! (?:place )?kar(?:o| do| de| dijiye)\b)"),
    re.compile(r"\border (?:cancel|track)\b.*"),
    # "don't add anything", "without ordering", "before I order", "order mat karo"
    re.compile(rf"\b(?:dont|do not|didnt|not|never|without|before|mat|nahi)\s+(?:\w+\s+){{0,2}}"
               rf"(?:{_VERBS})\b.*"),  # fmt: skip
    re.compile(r"\b(?:order|add|bhej\w*|mang\w*)\s+(?:\w+\s+)?(?:mat|nahi|nahin)\b.*"),
    # "show me dosas I can order", up to an "and": "show me desserts and order one"
    re.compile(r"\b(?:show|find|see|suggest|recommend|list|browse|search|explore|compare|"
               r"looking for|look for|dikhao|dikha|batao)\b(?:(?!\b(?:and|then|aur)\b).)*"),
    # "my order", "the last order", "order status": the noun
    re.compile(r"(?<!place )\b(?:my|your|our|last|past|previous|the|this|that|an|any|first|old|"
               r"recent|current|track|cancel|minimum|min|in)\s+order\b"),
    re.compile(r"\border\s+(?:status|history|number|id|details|by)\b"),
]  # fmt: skip
NOT_FOOD = r"(?!.*\b(?:options?|ideas?|suggestions?|recommendations?|list|menus?|details)\b)"
DIRECT = re.compile(
    r"\b(?:(?:re)?order(?:ing)?|buy|grab|"
    r"add(?!.*\b(?:allerg\w*|address|profile|filter)\b)|"
    rf"get (?:me|us|him|her|them)\b{NOT_FOOD}|"
    r"place (?:it|this|that|order|the order|my order|an order)|"
    r"bhej(?:o|do| do| de| dena| dijiye)|bhijwa\w*|mangwa\w*|mang(?:ao|ado|a do|a lo|a de)|"
    r"la do|lado|dila do|de do|dedo|daal do)\b"
)  # fmt: skip
# These need a dish next to them: "I want prawn curry", not "I want something spicy".
WANT = re.compile(
    r"\b(?:want|wanna|need|id like|would like|give (?:me|us)|send (?:me|us)|chahiye|"
    r"(?:ill|i will|lets|let me|can i|could i|may i|can we) (?:have|take|get)|get (?:a|an|one)|"
    r"go with|khan[aie] (?:hai|h|he)|khaung[ai]|laga (?:do|de|dijiye|dena)|lagao|lagado)\b"
)
UNITS = r"(?!\s*(?:min|mins|minutes?|hours?|hrs?|days?|km|rs|rupees|percent|stars?)\b)"
FOR_PEOPLE = re.compile(rf"\bfor {NUM}\b{UNITS}")
QUANTITY = re.compile(
    rf"(?<!under )(?<!below )(?<!within )(?<!above )(?<!over )(?<!max )(?<!rs )(?<!in )(?<!top )"
    rf"(?<!best )(?<!spice )(?<!level )\b{NUM}\b{UNITS}(?:\s*x)?(?:\s+plates?(?: of)?)?"
    r"((?:\s+[a-z]+){1,4})"
)
PLACES = re.compile(r"\b(?:places?|restaurants?|shops?|options?|joints?)\b")
DELEGATES = re.compile(
    r"\b(?:(?:you|u|aap|tum|tu)(?: \w+)? (?:choose|pick|decide|select|chuno|chun (?:lo|do|lijiye))|"
    r"your (?:choice|pick|call)|up to you|surprise me|"
    r"(?:choose|pick|decide)(?: (?:one|any|something|anything))? for (?:me|us)|"
    r"pick (?:one|any|something|anything)|"
    r"whatever (?:you|they|is|the|looks)|"
    r"(?:anything|any|any one|either|either one) (?:is fine|is ok|is okay|is good|works|goes|"
    r"will do|you|that fits)|kuch bhi (?:chalega|de|bhej|mang|la)\w*|apni pasand)\b"
)
USUAL = re.compile(r"\b(?:usual|repeat|reorder|same (?:as|again|order|thing))\b")
EDITS = re.compile(
    rf"\b(?:make (?:it|that|this|them|those)(?: a| to)? (?:{NUM}|double)|double (?:it|that|the)|"
    rf"(?:{NUM}|another) more|another one|(?:just|only) {NUM}|(?:{NUM}|do) kar do|"
    r"swap|switch|replace|exchange|increase|reduce|decrease|remove|instead|quantity|"
    r"change (?:it|that|this|the)\b.*\b(?:to|for|with))\b"
)
PICKS = re.compile(
    r"\b(?:first|second|third|fourth|fifth|last|1st|2nd|3rd|4th|5th|pehl[aei]|doo?sr[aei]|dusr[aei]|"
    r"tee?sr[aei]|"
    r"(?:number|option|no) \d|(?:this|that|the \w+|the \w+ \w+) one)\b|"
    r"^\s*(?:this|that|both|\d)\s*$"
)
# Genie's own questions, in its last reply.
ASKED_WHICH = re.compile(
    r"\b(?:which|kaun ?s[aei]|kons[aei])\b(?!.*\b(?:cuisine|search|city)\b)|\bwould you like\b|"
    r"\b(?:shall|should) i (?:add|order)\b|\bwant me to (?:add|order)\b"
)
OFFERED = re.compile(r"\b(?:add|order|cart|usual)\b")


def plain(text: str) -> str:
    return re.sub(r"['\u2019]", "", romanize(text)).replace("₹", " rs ")


def base_name(name: str) -> str:
    """Without the variant: "Masala Dosa (Large)" gives "masala dosa"."""
    return re.sub(r"\s*\(.*\)$", "", name).strip().lower()


def names_it(text: str, name: str) -> bool:
    return bool(re.search(rf"(?<![a-z0-9]){re.escape(name)}(?:s|es)?(?![a-z0-9])", text))


def clauses(message: str) -> list[str]:
    """The message's clauses, without questions, refusals, browsing and "my order"."""
    found = []
    for clause in re.split(r"[.,;:!?\n]+", plain(message)):
        for cut in CUTS:
            clause = cut.sub(" ", clause)
        if clause.strip():
            found.append(clause)
    return found


def has_dish(text: str, catalog: Catalog) -> bool:
    return any(catalog.mentioned(text))


def asks_to_order(message: str, catalog: Catalog) -> bool:
    """Order intent in the message by itself, whatever was said before."""
    if re.search(r"\bjust (?:browsing|looking|checking)\b", plain(message)):
        return False
    for clause in clauses(message):
        if DIRECT.search(clause) or DELEGATES.search(clause) or USUAL.search(clause):
            return True
        if not has_dish(clause, catalog):
            continue
        if WANT.search(clause):
            return True
        if PLACES.search(clause):
            continue
        if FOR_PEOPLE.search(clause):
            return True
        if any(has_dish(m.group(1), catalog) for m in QUANTITY.finditer(clause)):
            return True
    return False


@dataclass
class Adding:
    """What the user has said and seen, for one turn. The agent keeps cart and shown up to date."""

    message: str
    catalog: Catalog
    last_reply: str = ""  # Genie's previous reply
    earlier: list[str] = field(default_factory=list)  # the user's earlier messages
    shown: dict[str, str] = field(default_factory=dict)  # dish id -> name: every card so far
    cart: dict[str, Any] = field(default_factory=dict)
    past_orders: list[dict[str, Any]] = field(default_factory=list)
    cards: list[dict[str, Any]] = field(default_factory=list)  # the latest result's cards

    def show(self, dishes: list[dict[str, Any]]) -> None:
        """The web app draws the first CARDS dishes of a result; the rest are "and N more"."""
        self.cards = dishes[:CARDS]
        self.shown |= {d["id"]: base_name(str(d.get("name", ""))) for d in self.cards}

    def quantities(self) -> dict[str, int]:
        return {line["dish"]["id"]: int(line["quantity"]) for line in self.cart.get("items") or []}

    def questions(self) -> str:
        """The questions in Genie's last reply."""
        return " ".join(re.findall(r"[^.?!\n]*\?", plain(self.last_reply)))

    def makes_smaller(self, arguments: dict[str, Any]) -> bool:
        if arguments.get("mode") != "set" or not isinstance(arguments.get("quantity"), int):
            return False
        have = self.quantities().get(str(arguments.get("dish_id", "")).upper(), 0)
        return arguments["quantity"] <= have

    def intent(self, dish: dict[str, Any]) -> bool:
        if asks_to_order(self.message, self.catalog):
            return True
        text = " , ".join(clauses(self.message))
        if self.quantities() and EDITS.search(text):
            return True
        questions = self.questions()
        if is_explicit_yes(self.message):
            return bool(OFFERED.search(questions))
        if "?" in self.message or not text:
            return False
        if names_it(text, dish["id"].lower()):  # just the id: "D0123"
            return True
        if not ASKED_WHICH.search(questions):
            return False
        name = base_name(dish["name"])
        head = name.split()[-1]
        return (
            bool(PICKS.search(text))
            or names_it(text, name)
            or (head in self.catalog.heads and names_it(text, head))
        )

    def visible(self, dish: dict[str, Any]) -> bool:
        dish_id, name = dish["id"], base_name(dish["name"])
        if dish_id in self.shown or dish_id in self.quantities():
            return True
        said = plain("\n".join([*self.earlier, self.message]))
        if names_it(said, dish_id.lower()):
            return True
        if names_it(said, name) and (
            name not in self.shown.values() or names_it(said, plain(dish.get("restaurant") or "\0"))
        ):
            return True
        usual = any(USUAL.search(c) for c in clauses(self.message)) or "usual" in self.questions()
        return usual and any(i["id"] == dish_id for o in self.past_orders for i in o["items"])

    def refusal(
        self, arguments: dict[str, Any], dish: dict[str, Any] | None
    ) -> tuple[str, str] | None:
        """(code, why, written for the model), or None to let add_to_cart run."""
        if self.makes_smaller(arguments):
            return None
        on_screen = "; ".join(f"{d['name']} [{d['id']}] ₹{d['price']}" for d in self.cards)
        if not self.intent(dish or {"id": str(arguments.get("dish_id", "")), "name": "?"}):
            show = (f"Name up to 3 of the dishes on their screen ({on_screen})" if on_screen
                    else "Search if you have not, name up to 3 of the dishes found")  # fmt: skip
            return NO_INTENT, (
                "Not added: the user is looking, and has not asked to order. Do not call "
                f"add_to_cart or preview_order in this turn. {show}, with prices, and ask which "
                "one they would like."
            )
        if dish is not None and not self.visible(dish):
            pick = (f"Pick one of the dishes on their screen: {on_screen}. Or search" if on_screen
                    else "Search")  # fmt: skip
            return NOT_SHOWN, (
                f"Not added: {dish['name']} [{dish['id']}] is not on the user's screen, and they "
                f"did not name it. {pick} with narrower filters, so that the dish is shown first."
            )
        return None  # an unknown dish id is left to the server
