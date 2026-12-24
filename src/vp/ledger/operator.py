"""Operator decisions about paid calls whose outcome is unknown.

A paid call that was sent but whose answer was never recorded (a crash, a lost
connection) is never sent again automatically: the provider may already have
charged for it. The operator checks the provider's own records and settles it
here, with their name and what they saw. Nothing is assumed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from vp.db.models import LedgerEntry
from vp.ledger.service import LedgerService, LedgerState
from vp.profiles.targets import ResolvedTargets

UNKNOWN_STATES = (LedgerState.SUBMITTED.value, LedgerState.RECONCILING.value)
_ATTEMPT_SUFFIX = re.compile(r":(retry|att)_\d+$")


class SettleError(ValueError):
    """The decision cannot be recorded; nothing was changed."""


@dataclass(frozen=True)
class UnknownCall:
    entry_id: str
    provider_id: str
    stage: str
    state: str
    reserved_minor: int
    day: str
    idempotency_key: str
    evidence: str


def list_unknown(session: Session, job_id: str) -> list[UnknownCall]:
    rows = session.execute(
        select(LedgerEntry)
        .where(LedgerEntry.job_id == job_id, LedgerEntry.state.in_(UNKNOWN_STATES))
        .order_by(LedgerEntry.created_at)
    ).scalars()
    return [
        UnknownCall(
            entry_id=row.id,
            provider_id=row.provider_id,
            stage=row.stage or "",
            state=row.state,
            reserved_minor=int(row.reserved_minor or row.estimated_minor or 0),
            day=str(row.day),
            idempotency_key=row.idempotency_key,
            evidence=row.evidence or "",
        )
        for row in rows
    ]


def _note(kind: str, by: str, evidence: str) -> str:
    when = datetime.now(UTC).isoformat(timespec="seconds")
    return f"{kind} by {by} at {when}: {evidence}"


def settle_unknown(
    session: Session,
    *,
    job_id: str,
    entry_id: str,
    by: str,
    evidence: str,
    charged_minor: int | None = None,
    not_charged: bool = False,
    pay_again: bool = False,
) -> LedgerEntry:
    """Record what the provider's own records show. Exactly one decision per call."""
    if sum((charged_minor is not None, not_charged, pay_again)) != 1:
        raise SettleError("choose exactly one of --charged-cents, --not-charged, --pay-again")
    if not by.strip():
        raise SettleError("--by needs the name of the person deciding")
    if not evidence.strip():
        raise SettleError("--evidence needs what you saw in the provider's records")
    entry = session.get(LedgerEntry, entry_id)
    if entry is None or entry.job_id != job_id:
        raise SettleError(f"ledger entry {entry_id!r} is not part of job {job_id!r}")
    ledger = LedgerService(session, ResolvedTargets())

    if pay_again:
        return _pay_again(session, ledger, entry, by, evidence)
    if entry.state not in UNKNOWN_STATES:
        raise SettleError(
            f"ledger entry {entry_id!r} is {entry.state}, not an unknown paid call; nothing changed"
        )
    if charged_minor is not None:
        if charged_minor < 0:
            raise SettleError("--charged-cents cannot be negative")
        note = _note("OPERATOR charged", by, evidence)
        if entry.state == LedgerState.SUBMITTED.value:
            ledger.settle(entry.id, actual_minor=charged_minor, evidence=note)
        else:
            ledger.reconcile(
                entry.id, LedgerState.SETTLED, actual_minor=charged_minor, evidence=note
            )
    else:
        note = _note("OPERATOR not charged", by, evidence)
        if entry.state == LedgerState.SUBMITTED.value:
            ledger.fail(entry.id, reason=note)
        else:
            ledger.reconcile(entry.id, LedgerState.FAILED, evidence=note)
    session.flush()
    return entry


def _pay_again(
    session: Session, ledger: LedgerService, entry: LedgerEntry, by: str, evidence: str
) -> LedgerEntry:
    from vp.providers.http import PAY_AGAIN_MARK, load_stored_call

    if entry.state != LedgerState.SETTLED.value:
        raise SettleError(
            f"ledger entry {entry.id!r} is {entry.state}, not an unknown paid call; "
            "record the charge with --charged-cents first"
        )
    if str(entry.evidence or "").startswith(PAY_AGAIN_MARK):
        raise SettleError(f"ledger entry {entry.id!r} already allows one new attempt")
    base_key = _ATTEMPT_SUFFIX.sub("", entry.idempotency_key)
    if load_stored_call(ledger, entry.tenant_id, base_key) is not None:
        raise SettleError("this call's answer is saved, so a resume reuses it without paying again")
    entry.evidence = f"{_note(PAY_AGAIN_MARK, by, evidence)}\n{entry.evidence or ''}"
    session.flush()
    return entry
