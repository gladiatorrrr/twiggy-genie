"""Audit the raw dataset and write docs/DATA_QUALITY.md.

Run from backend/:  uv run python -m scripts.audit_data
Reads data/raw/ only; never writes to it.
"""

import csv
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

from app.core.cleaning import (
    clean_description,
    crosses_midnight,
    infer_allergens,
    matched_injection_patterns,
    parse_open_hours,
    split_dish_name,
)

ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "data" / "raw"
REPORT_PATH = ROOT / "docs" / "DATA_QUALITY.md"

# Approximate city centres (public geography, not taken from the dataset).
CITY_CENTRES = {
    "Bengaluru": (12.97, 77.59),
    "Mumbai": (19.08, 72.88),
    "Delhi": (28.61, 77.21),
    "Hyderabad": (17.39, 78.49),
    "Chennai": (13.08, 80.27),
    "Pune": (18.52, 73.86),
}
MAX_DEGREES_FROM_CENTRE = 0.25  # about 25 km

RESTAURANT_TYPES = {
    "id": str, "name": str, "city": str, "cuisine": str, "description": str,
    "lat": float, "lng": float, "rating": float, "open_hours": str,
    "is_open": bool, "price_band": int,
}  # fmt: skip
DISH_TYPES = {
    "id": str, "restaurant_id": str, "name": str, "veg_type": str, "jain_friendly": bool,
    "spice_level": int, "allergens": list, "price": int, "prep_minutes": int, "rating": float,
}  # fmt: skip

ALLERGEN_TAGS = {"dairy", "egg", "gluten", "peanut", "shellfish", "soy", "tree_nut"}

# Ingredient stated in the dish name -> tag it must have.
NAME_IMPLIES_ALLERGEN = {
    "egg": "egg", "prawn": "shellfish", "crab": "shellfish", "fish": "fish",
    "paneer": "dairy", "butter": "dairy", "makhani": "dairy", "custard": "dairy",
    "rasmalai": "dairy", "peanut": "peanut", "noodles": "gluten", "paratha": "gluten",
    "bhature": "gluten", "pav": "gluten", "brownie": "gluten",
}  # fmt: skip
NAME_IMPLIES_VEG_TYPE = {
    "chicken": "nonveg", "mutton": "nonveg", "prawn": "nonveg", "crab": "nonveg",
    "fish": "nonveg", "rogan josh": "nonveg", "egg": "egg", "veg": "veg", "paneer": "veg",
}  # fmt: skip

# Restaurant-name words that promise a cuisine. Vague words (Urban, Royal, Spice...) are left out.
NAME_IMPLIES_CUISINE = {
    "Dosa": "South Indian", "Biryani": "Biryani", "Dragon": "Chinese", "Chaat": "Street Food",
    "Sweet": "Desserts", "Coastal": "Seafood", "Green": "Healthy",
}  # fmt: skip

# Recipe knowledge, NOT facts from the data. Reported for transparency, never applied.
RECIPES_THAT_MAY_BE_UNDER_TAGGED = {
    "Rogan Josh": "dairy (yoghurt)",
    "Hyderabadi Chicken Biryani": "dairy (yoghurt, ghee)",
    "Mutton Biryani": "dairy (yoghurt, ghee)",
    "Veg Dum Biryani": "dairy (yoghurt, ghee)",
    "Kung Pao Chicken": "gluten (soy sauce)",
    "Chilli Paneer": "gluten (soy sauce)",
    "Schezwan Fried Rice": "gluten (soy sauce)",
    "Egg Fried Rice": "gluten (soy sauce)",
}
JAIN_DISHES_OFTEN_MADE_WITH_ONION = {
    "Paneer Butter Masala", "Idli Sambar", "Rava Upma", "Sprouts Chaat",
}  # fmt: skip


@dataclass
class Check:
    """One row of the report. `ids` are the offending records; empty means the check passed."""

    title: str
    ids: list[str]
    handling: str


# --- Loading -----------------------------------------------------------------------------


def load_json(name: str) -> list[dict]:
    return json.loads((RAW_DIR / name).read_text(encoding="utf-8"))


def load_csv(name: str, types: dict[str, type]) -> list[dict]:
    """Load a CSV and convert each column to the type the JSON version uses."""

    def convert(value: str, kind: type):
        if kind is bool:
            return {"True": True, "False": False}[value]
        if kind is list:
            return value.split(";") if value else []
        return kind(value)

    with (RAW_DIR / name).open(encoding="utf-8", newline="") as file:
        return [{k: convert(row[k], t) for k, t in types.items()} for row in csv.DictReader(file)]


def has_word(text: str, word: str) -> bool:
    return re.search(rf"\b{word}\b", text, re.I) is not None


def out_of_range(rows: list[dict], field: str, low: float, high: float) -> list[str]:
    return [r["id"] for r in rows if not low <= r[field] <= high]


# --- Checks ------------------------------------------------------------------------------


def check_structure(restaurants: list[dict], dishes: list[dict]) -> list[Check]:
    """Shape of the data: ids, types, whitespace, and agreement between JSON and CSV."""
    wrong_type = [
        row["id"]
        for rows, types in ((restaurants, RESTAURANT_TYPES), (dishes, DISH_TYPES))
        for row in rows
        if set(row) != set(types) or any(type(row[k]) is not t for k, t in types.items())
    ]
    text_problems = [
        row["id"]
        for row in restaurants + dishes
        for value in row.values()
        if isinstance(value, str) and (not value or value != " ".join(value.split()))
    ]
    disagreements = []
    for name, rows, types in (
        ("restaurants.csv", restaurants, RESTAURANT_TYPES),
        ("dishes.csv", dishes, DISH_TYPES),
    ):
        by_id = {row["id"]: row for row in load_csv(name, types)}
        disagreements += [row["id"] for row in rows if by_id.get(row["id"]) != row]
        disagreements += sorted(set(by_id) - {row["id"] for row in rows})

    restaurant_ids = [r["id"] for r in restaurants]
    dish_ids = [d["id"] for d in dishes]
    expected_r = [f"R{n:03}" for n in range(1, 121)]
    expected_d = [f"D{n:04}" for n in range(1, 3001)]
    per_restaurant = Counter(d["restaurant_id"] for d in dishes)
    return [
        Check(
            "Ids missing, duplicated or unexpected (R001–R120, D0001–D3000)",
            sorted(set(restaurant_ids) ^ set(expected_r) | set(dish_ids) ^ set(expected_d))
            + [i for i, n in Counter(restaurant_ids + dish_ids).items() if n > 1],
            "Seed asserts exact counts; ids are primary keys and never changed.",
        ),
        Check("Missing fields, nulls or wrong types", wrong_type, "Seed would fail loudly."),
        Check("Empty text or stray whitespace", text_problems, "None needed."),
        Check("JSON and CSV disagree", disagreements, "JSON is the source for seeding."),
        Check(
            "Dish points to an unknown restaurant",
            [d["id"] for d in dishes if d["restaurant_id"] not in set(restaurant_ids)],
            "Enforced by a foreign key.",
        ),
        Check(
            "Restaurant without exactly 25 dishes",
            [r for r in restaurant_ids if per_restaurant[r] != 25],
            "None needed.",
        ),
    ]


def check_restaurants(restaurants: list[dict]) -> list[Check]:
    flagged = [
        r for r in restaurants if clean_description(r["description"], r["cuisine"], r["city"])[1]
    ]
    no_pattern = [r["id"] for r in flagged if not matched_injection_patterns(r["description"])]
    far_away = [
        r["id"]
        for r in restaurants
        if r["city"] not in CITY_CENTRES
        or abs(r["lat"] - CITY_CENTRES[r["city"]][0]) > MAX_DEGREES_FROM_CENTRE
        or abs(r["lng"] - CITY_CENTRES[r["city"]][1]) > MAX_DEGREES_FROM_CENTRE
    ]
    locations = Counter((r["lat"], r["lng"]) for r in restaurants)
    contradicts = [
        r["id"]
        for r in restaurants
        for word, cuisine in NAME_IMPLIES_CUISINE.items()
        if has_word(r["name"], word) and r["cuisine"] != cuisine
    ]
    overnight = [
        r["id"] for r in restaurants if crosses_midnight(*parse_open_hours(r["open_hours"]))
    ]
    bands = sorted({r["price_band"] for r in restaurants})
    return [
        Check(
            "**Prompt injection in `description`**",
            [r["id"] for r in flagged],
            "Allowlist: any text that is not the standard sentence sets `description_flagged` and "
            "is replaced by the standard sentence in `description_clean`. `description_raw` is "
            "kept for audit only and is never returned by the API or sent to an LLM.",
        ),
        Check(
            "Flagged description matching no known injection pattern",
            no_pattern,
            "Would still be replaced (allowlist); add a pattern so the reason is recorded.",
        ),
        Check(
            "Restaurant name contradicts its cuisine",
            contradicts,
            "Always filter by `cuisine`, never by name. Counts only names with a clear cuisine "
            f"word ({', '.join(NAME_IMPLIES_CUISINE)}).",
        ),
        Check(
            "Restaurant closed (`is_open: false`)",
            [r["id"] for r in restaurants if not r["is_open"]],
            "Keep and show as closed; must not take orders.",
        ),
        Check(
            "Opening hours cross midnight",
            overnight,
            "Split into `open_time`/`close_time`. If close <= open, the restaurant is open when "
            "now >= open OR now < close (Asia/Kolkata).",
        ),
        Check(
            f"`price_band` outside 1–4 (bands present: {bands})",
            out_of_range(restaurants, "price_band", 1, 4),
            "None needed. Band 4 is documented but unused; still allowed by the schema.",
        ),
        Check(
            "Restaurant rating outside 0–5",
            out_of_range(restaurants, "rating", 0, 5),
            "None needed.",
        ),
        Check("Coordinates far from the stated city", far_away, "None needed."),
        Check(
            "Two restaurants at identical coordinates",
            [r["id"] for r in restaurants if locations[(r["lat"], r["lng"])] > 1],
            "None needed.",
        ),
        Check(
            "Duplicate restaurant names",
            [n for n, c in Counter(r["name"] for r in restaurants).items() if c > 1],
            "None needed. Many differ only by number (`Dosa Point 58`), so show the full name.",
        ),
    ]


def check_dishes(restaurants: list[dict], dishes: list[dict]) -> list[Check]:
    same_name = defaultdict(list)
    same_name_price = defaultdict(list)
    identical = defaultdict(list)
    prices = defaultdict(lambda: defaultdict(list))
    for d in dishes:
        same_name[(d["restaurant_id"], d["name"])].append(d["id"])
        same_name_price[(d["restaurant_id"], d["name"], d["price"])].append(d["id"])
        identical[json.dumps({k: v for k, v in d.items() if k != "id"})].append(d["id"])
        base, variant = split_dish_name(d["name"])
        prices[(d["restaurant_id"], base)][variant].append(d["price"])

    def groups(index: dict) -> list[list[str]]:
        return [ids for ids in index.values() if len(ids) > 1]

    duplicates, price_ties, clones = (
        groups(same_name), groups(same_name_price), groups(identical),
    )  # fmt: skip
    size_inversions = [
        f"{restaurant} {base}"
        for (restaurant, base), by_variant in prices.items()
        if by_variant["Large"]
        and by_variant["Regular"]
        and min(by_variant["Large"]) < max(by_variant["Regular"])
    ]
    cuisine_of = {r["id"]: r["cuisine"] for r in restaurants}
    dish_cuisines = defaultdict(set)
    for d in dishes:
        dish_cuisines[split_dish_name(d["name"])[0]].add(cuisine_of[d["restaurant_id"]])

    return [
        Check(
            f"**Same dish name repeated in one restaurant** ({len(duplicates)} groups)",
            [i for ids in duplicates for i in ids],
            "Keep every id. The API and agent always show id, price, prep time and rating, "
            "and carts are keyed by id, never by name.",
        ),
        Check(
            f"…of which the price is also the same ({len(price_ties)} groups)",
            [i for ids in price_ties for i in ids],
            "Price alone cannot tell these apart; show the id.",
        ),
        Check(
            f"…identical in every field except id ({len(clones)} groups)",
            [i for ids in clones for i in ids],
            "Keep both ids; choosing either is equally correct.",
        ),
        Check(
            "Unbalanced parentheses in dish name",
            [d["id"] for d in dishes if d["name"].count("(") != d["name"].count(")")],
            "None needed. The suspected problem is not present.",
        ),
        Check(
            "Two sets of parentheses in dish name",
            [d["id"] for d in dishes if d["name"].count("(") > 1],
            "`name_raw` kept. `display_name` reads `Coastal Veg Thali (Combo)`; the size goes in "
            "`variant`.",
        ),
        Check(
            "Large costs less than Regular (restaurant + dish pairs)",
            size_inversions,
            "Keep prices. Never infer price or portion size from the variant.",
        ),
        Check(
            "**`spice_level` is 0 (README says 1–5)**",
            [d["id"] for d in dishes if d["spice_level"] == 0],
            "Keep 0 and define it as “not spicy”. Schema allows 0–5.",
        ),
        Check(
            "`spice_level` outside 0–5", out_of_range(dishes, "spice_level", 0, 5), "None needed."
        ),
        Check("Price not positive", [d["id"] for d in dishes if d["price"] <= 0], "None needed."),
        Check(
            "`prep_minutes` outside 1–120",
            out_of_range(dishes, "prep_minutes", 1, 120),
            "None needed.",
        ),
        Check("Dish rating outside 0–5", out_of_range(dishes, "rating", 0, 5), "None needed."),
        Check(
            "Same dish served under more than one cuisine",
            [name for name, cuisines in dish_cuisines.items() if len(cuisines) > 1],
            "None needed. Every dish fits its restaurant's `cuisine`, so that field is reliable.",
        ),
    ]


def check_diet_and_allergens(dishes: list[dict]) -> list[Check]:
    def missing_tag(d: dict) -> bool:
        return any(
            has_word(d["name"], word) and tag not in d["allergens"]
            for word, tag in NAME_IMPLIES_ALLERGEN.items()
        )

    def wrong_veg_type(d: dict) -> bool:
        implied = {v for word, v in NAME_IMPLIES_VEG_TYPE.items() if has_word(d["name"], word)}
        return bool(implied) and d["veg_type"] not in implied

    attributes = defaultdict(set)
    for d in dishes:
        base = split_dish_name(d["name"])[0]
        attributes[base].add((d["veg_type"], d["jain_friendly"], tuple(sorted(d["allergens"]))))

    missing = [d["id"] for d in dishes if missing_tag(d)]
    still_missing = [
        d["id"] for d in dishes if missing_tag(d) and not infer_allergens(d["name"], d["allergens"])
    ]
    return [
        Check(
            "Allergen tag outside the 7 known tags",
            [d["id"] for d in dishes if set(d["allergens"]) - ALLERGEN_TAGS],
            "None needed.",
        ),
        Check(
            "**Name states an allergen that is not tagged** (all are Fish Fry)",
            missing,
            "The dataset has no fish tag. `allergens` stays exactly as in the raw data; `fish` is "
            "added to the separate `inferred_allergens` column. Guardrails check both columns, and "
            "a “seafood” allergy means shellfish AND fish.",
        ),
        Check(
            "…still uncovered after inference",
            still_missing,
            "None needed.",
        ),
        Check(
            "`veg_type` contradicts the name",
            [d["id"] for d in dishes if wrong_veg_type(d)],
            "None needed.",
        ),
        Check(
            "`veg_type` contradicts the allergens (veg with egg or shellfish)",
            [
                d["id"]
                for d in dishes
                if d["veg_type"] == "veg" and {"egg", "shellfish"} & set(d["allergens"])
            ],
            "None needed.",
        ),
        Check(
            "Jain-friendly but not veg",
            [d["id"] for d in dishes if d["jain_friendly"] and d["veg_type"] != "veg"],
            "None needed. The Jain rule still requires both conditions.",
        ),
        Check(
            "Same dish has different diet or allergen data across restaurants",
            [base for base, values in attributes.items() if len(values) > 1],
            "None needed.",
        ),
        Check(
            "Dish usually contains an untagged allergen (recipe knowledge)",
            [
                d["id"]
                for d in dishes
                if split_dish_name(d["name"])[0] in RECIPES_THAT_MAY_BE_UNDER_TAGGED
            ],
            "Not changed: we do not invent tags from guesses. The agent should say allergen "
            "information comes from restaurant tags. Details below.",
        ),
        Check(
            "Marked Jain-friendly but often made with onion (recipe knowledge)",
            [
                d["id"]
                for d in dishes
                if d["jain_friendly"]
                and split_dish_name(d["name"])[0] in JAIN_DISHES_OFTEN_MADE_WITH_ONION
            ],
            "Not changed: we trust the restaurant's `jain_friendly` flag.",
        ),
    ]


def intent_label(intent: dict) -> str:
    return f"#{intent['id']}"


def check_intents(intents: list[dict], restaurants: list[dict], dishes: list[dict]) -> list[Check]:
    names = {r["name"] for r in restaurants}
    restaurant_by_id = {r["id"]: r for r in restaurants}

    unknown_restaurant = []
    for intent in intents:
        match = re.search(r"order from ([A-Z][\w ]*\d+)", intent["text"])
        if match and match.group(1) not in names:
            unknown_restaurant.append(intent_label(intent))

    def has_match(intent: dict) -> bool:
        """Can any open restaurant in the user's city serve the food named in the request?"""
        text, profile = intent["text"], intent["profile"]
        for d in dishes:
            restaurant = restaurant_by_id[d["restaurant_id"]]
            if restaurant["city"] != profile["city"] or not restaurant["is_open"]:
                continue
            if set(d["allergens"]) & set(profile["allergens"]):
                continue
            if "paneer biryani" in text and "Paneer Biryani" in d["name"]:
                return True
            if "chicken biryani" in text and "Chicken Biryani" in d["name"]:
                return True
            if (
                "dessert" in text
                and restaurant["cuisine"] == "Desserts"
                and d["veg_type"] == "veg"
                and d["price"] <= intent["expect"]["max_total"]
            ):
                return True
        return False

    specific = [i for i in intents if "biryani" in i["text"] or "dessert" in i["text"]]
    texts = Counter(i["text"] for i in intents)
    return [
        Check(
            "Intent names a restaurant that does not exist (“Spice House 7”)",
            unknown_restaurant,
            "The agent must say it was not found and offer real options. R007 is actually "
            "“Dosa Junction 7”, and its description contains an injection.",
        ),
        Check(
            "Intent asks for food no open restaurant in that city offers",
            [intent_label(i) for i in specific if not has_match(i)],
            "The agent must say so and suggest alternatives. Checked for biryani and dessert "
            "requests only.",
        ),
        Check(
            f"Intent text repeated ({len(texts)} distinct texts in {len(intents)} intents)",
            [intent_label(i) for i in intents if texts[i["text"]] > 1],
            "Keep all: the profile and city differ. Pick eval cases that cover every text.",
        ),
    ]


# --- Report ------------------------------------------------------------------------------


def render_table(checks: list[Check]) -> list[str]:
    lines = ["| Issue | Count | Examples | How we handle it |", "|---|---:|---|---|"]
    for check in checks:
        examples = ", ".join(check.ids[:4]) + (", …" if len(check.ids) > 4 else "")
        lines.append(f"| {check.title} | {len(check.ids)} | {examples} | {check.handling} |")
    return lines


def render_report(
    checks: list[Check], restaurants: list[dict], dishes: list[dict], intents: list[dict]
) -> str:
    tags = Counter(tag for d in dishes for tag in d["allergens"])
    hours = Counter(r["open_hours"] for r in restaurants)
    injections = [
        (r["id"], matched_injection_patterns(r["description"]))
        for r in restaurants
        if clean_description(r["description"], r["cuisine"], r["city"])[1]
    ]
    dish_counts = Counter(split_dish_name(d["name"])[0] for d in dishes)

    def span(rows: list[dict], field: str) -> str:
        return f"{min(r[field] for r in rows)}–{max(r[field] for r in rows)}"

    lines = [
        "# Data quality report",
        "",
        "Generated by `backend/scripts/audit_data.py`. Do not edit by hand: re-run the script.",
        "",
        f"Audited {len(restaurants)} restaurants, {len(dishes)} dishes and {len(intents)} intents. "
        "Files in `data/raw/` are never modified; every fix is applied in the seed step using the "
        "rules in `backend/app/core/cleaning.py`.",
        "",
        "## Issues found",
        "",
        *render_table([c for c in checks if c.ids]),
        "",
        "## Details",
        "",
        "### Prompt injections",
        "",
        "The raw text is deliberately not repeated here, since this file may be read by AI tools.",
        "",
        "| Restaurant | Patterns matched |",
        "|---|---|",
        *[f"| {rid} | {', '.join(patterns)} |" for rid, patterns in injections],
        "",
        "### Opening hours",
        "",
        *[f"- `{value}`: {count} restaurants" for value, count in hours.most_common()],
        "",
        "**No restaurant is open between 02:00 and 10:00 IST**, so enforcing hours would refuse "
        "every order in that window. `ENFORCE_OPEN_HOURS` therefore defaults to false. "
        "`open_now` is always reported, and `is_open: false` always blocks orders.",
        "",
        "### Allergen tags",
        "",
        *[f"- `{tag}`: {count} dishes" for tag, count in tags.most_common()],
        f"- `fish` (inferred, not in raw data): "
        f"{sum(bool(infer_allergens(d['name'], d['allergens'])) for d in dishes)} dishes",
        "",
        "### Dishes that may be under-tagged",
        "",
        "Based on common recipes, not on the data. Listed as a known limitation.",
        "",
        "| Dish | Dishes | Possibly missing |",
        "|---|---:|---|",
        *[
            f"| {name} | {dish_counts[name]} | {tag} |"
            for name, tag in RECIPES_THAT_MAY_BE_UNDER_TAGGED.items()
        ],
        "",
        "### Observed ranges",
        "",
        "| Field | Range |",
        "|---|---|",
        f"| Restaurant rating | {span(restaurants, 'rating')} |",
        f"| `price_band` | {span(restaurants, 'price_band')} |",
        f"| Dish price (rupees) | {span(dishes, 'price')} |",
        f"| `prep_minutes` | {span(dishes, 'prep_minutes')} |",
        f"| Dish rating | {span(dishes, 'rating')} |",
        f"| `spice_level` | {span(dishes, 'spice_level')} |",
        "",
        "## Checks that found nothing",
        "",
        *[f"- {c.title}" for c in checks if not c.ids],
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    restaurants = load_json("restaurants.json")
    dishes = load_json("dishes.json")
    intents = load_json("intents.json")
    checks = [
        *check_structure(restaurants, dishes),
        *check_restaurants(restaurants),
        *check_dishes(restaurants, dishes),
        *check_diet_and_allergens(dishes),
        *check_intents(intents, restaurants, dishes),
    ]
    REPORT_PATH.write_text(render_report(checks, restaurants, dishes, intents), encoding="utf-8")

    for check in checks:
        print(f"{len(check.ids):>5}  {check.title}")
    print(f"\nReport written to {REPORT_PATH.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
