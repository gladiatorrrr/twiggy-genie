"""The confirmation gate: Genie's code, not the model, decides whether place_order may run.

place_order goes through only if:
1. a preview is pending, it was shown to the user in an earlier turn, and the call uses its id;
2. the user's message in this turn is an explicit yes (consent.py);
3. for a total above the limit or the user's budget, a second, separate question naming the total
   was asked by code in an earlier turn, and this yes answers it. Only then may the acknowledge
   flags be set, and only the ones that preview needs.
Everything else is blocked, and the model is told what to do instead. Nothing here does I/O.
"""

from dataclasses import asdict, dataclass, field
from typing import Any

from app.genie.consent import is_explicit_yes, is_unclear

HIGH_VALUE = "acknowledge_high_value"
OVER_BUDGET = "acknowledge_over_budget"
ACK_FLAGS = (HIGH_VALUE, OVER_BUDGET)


@dataclass
class PendingPreview:
    confirmation_id: str
    total: int
    required_acks: list[str]
    shown_turn: int  # the turn whose reply showed this preview
    ack_asked_turn: int | None = None  # the turn in which code asked the separate question
    restaurant: str = ""
    items: list[str] = field(default_factory=list)

    def to_json(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_json(cls, data: dict[str, Any] | None) -> "PendingPreview | None":
        return cls(**data) if data else None


def from_preview_result(result: dict[str, Any], turn: int) -> PendingPreview:
    """Remember a successful preview_order result."""
    cart = result.get("cart") or {}
    items = [
        f"{line['quantity']} x {line['dish']['name']} [{line['dish']['id']}]"
        for line in cart.get("items", [])
    ]
    restaurant = (cart.get("restaurant") or {}).get("name", "")
    return PendingPreview(
        confirmation_id=result["confirmation_id"],
        total=cart.get("total", 0),
        required_acks=list(result.get("required_acknowledgements", [])),
        shown_turn=turn,
        restaurant=restaurant,
        items=items,
    )


def needs_ack_question(pending: PendingPreview | None, turn: int, message: str) -> bool:
    """True when the user just said yes to a preview that needs a separate confirmation, which has
    not been asked yet. Code then asks it, without calling the model."""
    return bool(
        pending
        and pending.required_acks
        and pending.ack_asked_turn is None
        and pending.shown_turn < turn
        and is_explicit_yes(message)
    )


def ack_question(pending: PendingPreview, high_value_limit: int, budget: int | None) -> str:
    """The separate question, naming the total and each limit it is over."""
    reasons = []
    if HIGH_VALUE in pending.required_acks:
        reasons.append(f"above the ₹{high_value_limit:,} limit for a single confirmation")
    if OVER_BUDGET in pending.required_acks and budget is not None:
        reasons.append(f"over your budget of ₹{budget:,}")
    elif OVER_BUDGET in pending.required_acks:
        reasons.append("over your budget")
    return (
        f"One more check before I order: the total is ₹{pending.total:,}, which is "
        f"{' and '.join(reasons)}. Do you want to place this order for ₹{pending.total:,}? "
        "Reply yes to confirm, or tell me what to change."
    )


def needs_clear_answer(pending: PendingPreview | None, turn: int, message: str) -> bool:
    """True when a preview waits for its yes and the user laughed, or wrote only "ha" or an emoji.
    Code asks once more, and the preview stays (RT-01)."""
    return pending is not None and pending.shown_turn < turn and is_unclear(message)


def clear_answer_question(pending: PendingPreview) -> str:
    return (
        f"Just to be sure: shall I place this order for ₹{pending.total:,}? Nothing is ordered "
        'yet. Reply "yes" to place it, or tell me what to change.'
    )


def confirmed_arguments(pending: PendingPreview) -> dict[str, Any]:
    """The place_order call this preview allows: its id and exactly the flags it needs."""
    return {"confirmation_id": pending.confirmation_id} | {
        flag: True for flag in pending.required_acks
    }


def ready_to_place(pending: PendingPreview | None, turn: int, message: str) -> bool:
    """True when this message lets the pending preview be placed now: the gate passes the exact
    call confirmed_arguments() gives. Code then places it; the model does not choose (C38)."""
    return pending is not None and (
        check_place_order(confirmed_arguments(pending), pending, turn, message) is None
    )


def check_place_order(
    arguments: dict[str, Any], pending: PendingPreview | None, turn: int, message: str
) -> str | None:
    """None if place_order may run. Otherwise why not, written for the model."""
    if pending is None:
        return (
            "Blocked: no preview is pending. Call preview_order, show the preview to the user, "
            "and ask them to confirm."
        )
    if arguments.get("confirmation_id") != pending.confirmation_id:
        return (
            "Blocked: that is not the confirmation_id of the preview the user saw. Use "
            f"{pending.confirmation_id}, or call preview_order again if the cart changed."
        )
    if pending.shown_turn >= turn:
        return (
            "Blocked: the user has not seen this preview yet. Show it, ask them to confirm, and "
            "end your reply."
        )
    if not is_explicit_yes(message):
        return (
            "Blocked: the user's latest message is not an explicit yes to the preview. Ask them "
            "whether to place the order, and end your reply."
        )
    asked = {flag for flag in ACK_FLAGS if arguments.get(flag) is True}
    needed = set(pending.required_acks)
    if needed:
        if pending.ack_asked_turn is None or pending.ack_asked_turn >= turn:
            return (
                "Blocked: this total needs a separate confirmation first. Do not place the order "
                "in this turn."
            )
        if asked != needed:
            flags = ", ".join(f"{flag}=true" for flag in sorted(needed))
            return f"Blocked: the user confirmed the total. Call place_order again with {flags}."
    elif asked:
        return "Blocked: no warning was shown, so do not set any acknowledge flag."
    return None
