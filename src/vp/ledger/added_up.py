"""Small calls of one kind, booked at their exact cost added up and rounded up once.

A picture question costs about a quarter of a cent. Booked alone, each one became a whole
cent: on 29 December 2026 a video stopped with 24 cents booked for 6 cents really charged.

The ledger counts whole cents, so the exact cost is kept in the text of each entry, and a new
call books only what the running total still lacks. For a job and a UTC day the booked cents
are therefore never below the exact costs, and at most one cent above them. A question that is
still on its way counts at its own reserve until its answer is booked here.

What does not change: every call is reserved at its highest cost before it is sent, a call with
an unclear outcome or without a usable cost keeps its whole reserve, and an entry that was booked
in whole cents before stays as it is.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from sqlalchemy import select

from vp.db.models import LedgerEntry
from vp.ledger import booking

UNITS = 1_000_000  # a cent has a million units, so that adding never loses anything
UNITS_HEADER = "x-cost-units"  # set by our own transport, which removes any from outside
DAY_HEADER = "x-cost-day"
_KINDS = (("openrouter", "picture-"),)  # provider, start of the key
_NOTE = re.compile(r"exact cost (\d+) millionths of a cent on (\d{4}-\d{2}-\d{2})$")


def book(
    session: Any, entry: LedgerEntry, headers: Mapping[str, str], whole: int, evidence: str
) -> tuple[int, str]:
    """(cents to book, evidence) for a call that is about to be settled at `whole` cents."""
    units, day = str(headers.get(UNITS_HEADER, "")), str(headers.get(DAY_HEADER, ""))
    kind = next(
        (k for p, k in _KINDS if p == entry.provider_id and entry.idempotency_key.startswith(k)), ""
    )
    if not kind or not units.isdecimal() or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
        return whole, evidence
    exact, booked = int(units), 0
    others = session.scalars(
        select(LedgerEntry).where(
            LedgerEntry.tenant_id == entry.tenant_id,
            LedgerEntry.job_id == entry.job_id,
            LedgerEntry.provider_id == entry.provider_id,
            LedgerEntry.idempotency_key.like(f"{kind}%"),
            LedgerEntry.id != entry.id,
        )
    )
    for other in others:
        note = _NOTE.search(other.evidence or "")
        if other.state == "SETTLED" and note and note[2] == day:
            exact += int(note[1])
            booked += other.settled_minor
        elif other.state == "SUBMITTED" and not booking.is_on_its_way(other.id):
            # The program ended between the answer and its booking. The shared record may hold
            # less than the reserve for it, so the reserve is made up for here.
            exact += max(other.reserved_minor, other.estimated_minor) * UNITS
    lacking = max(0, -(-exact // UNITS) - booked)
    # Never more than was reserved for this call; what is still lacking comes with the next one.
    minor = min(lacking, max(whole, entry.reserved_minor))
    return (
        minor,
        f"{evidence}; added up, {minor} booked; exact cost {units} millionths of a cent on {day}",
    )
