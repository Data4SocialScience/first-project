"""Pictures made by an AI model: what one costs and how many a video may order.

The owner wants made pictures in test video 3 (31 December 2026). Two fixed limits for a video
stand here, and `LedgerService.reserve` refuses what passes them, whoever sends it: the number
of orders and their cents. Second tries count. A refused order counts for nothing. An order that
was lost to a server error keeps its cents, for it may have been charged, but not its place
among the orders: in test video 3 it cost the film its last picture (owner, 1 January 2027).

A film never needs a made picture. So `orders_left` is asked before an order, and it keeps back
the money for what the film does need: the voice, the last look, the edit plan and the title.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select

from vp.db.models import LedgerEntry
from vp.failures import FailureType, PipelineFailure
from vp.ledger import booking
from vp.ledger.estimate import UnknownPrice, elevenlabs_minor, openrouter_minor
from vp.ledger.room import minor_left
from vp.ledger.shared import COUNTED_STATES

PROVIDER = "openrouter"
KEY = "picture-made"  # how the key of every order begins

# Dollars for one picture, OpenRouter's list of 31 December 2026. Another model is refused.
PRICES_USD = {
    "recraft/recraft-v4.1-flash-v2": 0.007,
    "black-forest-labs/flux-3-image-klein": 0.014,  # at 2K
    # Paid by the token, and it thinks first: 0.044 to 0.053 in nine orders of 2 January 2027.
    "google/gemini-nano-banana-3": 0.056,  # at 1K
}
# The owner's answers of 2 January 2027: it led on the opening pages, klein on the later one.
FOR_THE_OPENING = "google/gemini-nano-banana-3"
MOST_ORDERS = 12
# Cents, decided by the coordinator on 2 January 2027. Three openings with both tries and six other
# pictures really cost about 39. A film with a speaking person is then calculated at $2.98 at most,
# and no video may pass $3.00. What an order holds until its cost is booked counts too, so the last
# second try of an opening may be refused; the model of the other pictures then makes it.
MOST_MINOR = 40

_VOICE_TRIES = 2  # the voice may be read a second time after its check
_KEPT_FOR_THE_LAST_LOOK = 12  # as in `vp.visuals.picture_questions`
_KEPT_FOR_TEXTS = 20  # edit plan, title and description, and the check of the made pictures


def opening_model(model: str, aspect_ratio: str) -> str:
    """Who makes the first pictures of a film in which `model` makes the others.

    An upright film keeps its model: the better one would be 756 wide there, too small for a film.
    """
    wide, high = (int(n) for n in (aspect_ratio or "16:9").split(":"))
    return FOR_THE_OPENING if wide > high else model


def reserve_minor(model: str) -> int:
    """Cents that are held for one order, with the credit fee, rounded up."""
    if model not in PRICES_USD:
        raise UnknownPrice(f"no price entry for picture model {model!r}")
    return openrouter_minor(PRICES_USD[model])


def is_order(entry: LedgerEntry) -> bool:
    return entry.provider_id == PROVIDER and entry.idempotency_key.startswith(KEY)


def _orders(session: Any, job_id: str) -> list[LedgerEntry]:
    """The orders of this video that were sent or may still be, without the refused ones."""
    return list(
        session.scalars(
            select(LedgerEntry).where(
                LedgerEntry.job_id == job_id,
                LedgerEntry.provider_id == PROVIDER,
                LedgerEntry.idempotency_key.like(f"{KEY}%"),
                LedgerEntry.state.in_(COUNTED_STATES),
            )
        )
    )


def _places(orders: list[LedgerEntry]) -> int:
    """How many of the orders count: all but the lost ones."""
    return sum(order.state != "RECONCILING" for order in orders)


def _minor(orders: list[LedgerEntry]) -> int:
    return sum(
        o.settled_minor if o.state == "SETTLED" else max(o.reserved_minor, o.estimated_minor)
        for o in orders
    )


def refuse_above_the_limits(session: Any, entry: LedgerEntry, amount: int) -> None:
    """The gate for a new order. The same order asked again is answered before it gets here."""
    if not is_order(entry):
        return
    others = [o for o in _orders(session, entry.job_id) if o.id != entry.id]
    if _places(others) >= MOST_ORDERS or _minor(others) + amount > MOST_MINOR:
        raise PipelineFailure(
            FailureType.BUDGET_BLOCKED,
            f"the limit for made pictures is reached: {_places(others)} orders for {_minor(others)} "
            f"cents, at most {MOST_ORDERS} orders and {MOST_MINOR} cents for one video",
            {"job_id": entry.job_id, "orders": _places(others), "most_minor": MOST_MINOR},
        )


@booking.one_at_a_time
def orders_left(
    client: Any,
    run_id: str,
    model: str,
    *,
    key: str = "",
    before_voice_chars: int = 0,
    last_look: bool = False,
) -> int:
    """How many more pictures this video may order now. Ask and send in one `booking.held()`.

    `key` is the key of the order to be sent. When it is in the record already, the answer is at
    least 1: a video that goes on gets the picture it has paid for, also when a limit is reached.
    `before_voice_chars` are the characters the voice still has to read, 0 when it is paid.
    """
    each = reserve_minor(model)
    ledger = client._get_ledger()
    if ledger is None:
        return 0
    orders = _orders(ledger.session, run_id)
    again = int(bool(key) and any(o.idempotency_key.startswith(key) for o in orders))
    needed = _KEPT_FOR_TEXTS + _VOICE_TRIES * elevenlabs_minor(before_voice_chars)
    needed += 0 if last_look else _KEPT_FOR_THE_LAST_LOOK
    cents = min(MOST_MINOR - _minor(orders), minor_left(client, run_id) - needed)
    return max(again, min(MOST_ORDERS - _places(orders), cents // each))
