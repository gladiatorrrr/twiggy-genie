"""A total limit the user stated in the chat ("under 350"), enforced by Genie's code (C29).

The model does not add up a cart reliably: in eval #35 it took "under 350" as a price per dish,
then added a second dish after "you choose" and previewed ₹415. So before add_to_cart,
preview_order and place_order run, this code works out the cart total and refuses the call if
it would go over the chat's limit (ChatRules.max_total). A refused add says what is left and
offers cheaper dishes from the same menu. The limit belongs to this conversation, so the MCP
server is not asked to know it: like the confirmation gate, it lives in Genie's code.
"""

from typing import Any

from app.genie import store
from app.genie.gate import PendingPreview

CODE = "OVER_CHAT_LIMIT"
CHECKED = {"add_to_cart", "preview_order", "place_order"}
OPTIONS = 3


def cart_lines(cart: dict[str, Any]) -> dict[str, tuple[int, int]]:
    """dish id -> (quantity, price)."""
    return {
        line["dish"]["id"]: (int(line["quantity"]), int(line["dish"]["price"]))
        for line in cart.get("items") or []
    }


def total_after_add(
    cart: dict[str, Any], dish: dict[str, Any], arguments: dict[str, Any]
) -> tuple[int, int, int] | None:
    """(cart total now, cart total after this add_to_cart, new quantity of the dish), the way
    cart.change_cart works it out. None when the call is left to the server: a removal, or a
    dish from another restaurant without replace_cart, which the server refuses anyway."""
    quantity = int(arguments.get("quantity", 1) or 0)
    if quantity == 0:
        return None
    lines = cart_lines(cart)
    total = sum(q * p for q, p in lines.values())
    cart_restaurant = (cart.get("restaurant") or {}).get("id")
    if lines and cart_restaurant != dish["restaurant_id"]:
        if not arguments.get("replace_cart"):
            return None
        lines, total_base = {}, 0  # the cart is emptied first
    else:
        total_base = total
    have = lines.get(dish["id"], (0, dish["price"]))[0]
    new_quantity = quantity if arguments.get("mode") == "set" else have + quantity
    after = total_base - have * dish["price"] + new_quantity * dish["price"]
    return total, after, new_quantity


async def cheaper_options(
    tools, rules, restaurant_id: str, skip: str, budget: int, quantity: int
) -> list[str]:
    """Allowed dishes on the same menu that fit what is left, best rated first."""
    is_error, menu = await tools.call(
        "get_menu", rules.tool_arguments({"restaurant_id": restaurant_id})
    )
    if is_error:
        return []
    fitting = [
        d for d in menu.get("dishes") or []
        if d.get("allowed") is not False and d["id"] != skip
        and d["price"] * max(quantity, 1) <= budget
    ]  # fmt: skip
    fitting.sort(key=lambda d: (-(d.get("rating") or 0), d["price"]))
    return [f"{d['name']} [{d['id']}] ₹{d['price']}" for d in fitting[:OPTIONS]]


async def check(
    name: str, arguments: dict[str, Any], rules, tools, pending: PendingPreview | None, db
) -> str | None:
    """The reason to refuse this call, or None to let it run."""
    limit = rules.max_total
    if not limit or name not in CHECKED:
        return None
    if name == "place_order":
        if pending is not None and pending.total > limit:
            return (
                f"Not ordered: the preview total ₹{pending.total} is over the ₹{limit} limit the "
                "user set for this order in the chat. Change the cart and preview it again."
            )
        return None
    is_error, cart = await tools.call("view_cart", {})
    if is_error:
        return None  # the tool itself will report the problem
    if name == "preview_order":
        total = int(cart.get("total") or 0)
        if total > limit:
            return (
                f"Not previewed: the cart total is ₹{total}, over the ₹{limit} limit the user set "
                "for this order in the chat. Change the cart first (add_to_cart with mode='set'; "
                "quantity 0 removes a dish), then preview again. Never ask the user to accept "
                "more unless they raise the limit themselves."
            )
        return None
    dish = await db(store.dish_facts, str(arguments.get("dish_id", "")))
    if dish is None:
        return None  # the server says the dish does not exist
    worked_out = total_after_add(cart, dish, arguments)
    if worked_out is None:
        return None
    now, after, quantity = worked_out
    if after <= limit or after <= now:  # within the limit, or making the cart smaller
        return None
    others = after - quantity * dish["price"]  # the rest of the cart
    left = max(limit - others, 0)
    fits = left // dish["price"]
    reason = (
        f"Not added: the cart would total ₹{after}, over the ₹{limit} limit the user set for "
        f"this order in the chat. ₹{left} is left for this dish."
    )
    if 0 < fits < quantity:
        reason += f" {fits} x {dish['name']} [{dish['id']}] would fit."
    options = await cheaper_options(tools, rules, dish["restaurant_id"], dish["id"], left, 1)
    if options:
        reason += f" Cheaper dishes on this menu that fit: {'; '.join(options)}."
    return reason + " Offer these. Never go over the limit unless the user raises it."
