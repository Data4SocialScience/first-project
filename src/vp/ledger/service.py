"""Spend, cost and quota ledger (brief §5.11).

Transactional state machine:

    ESTIMATED → RESERVED → SUBMITTED → SETTLED
                             ↘ RECONCILING → SETTLED | RELEASED | FAILED

Hard caps per job/provider/day are enforced at reservation; the kill switch
blocks new paid submissions immediately while allowing reconciliation and
safe cancellation. Every logical paid operation carries an internal
idempotency key (unique per tenant). Lost responses enter RECONCILING and are
never blindly retried. Internal reservation release is not a provider refund;
charges that occur despite failed output are recorded as SETTLED.
"""

from __future__ import annotations

import contextlib
import sys
from datetime import UTC, date, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any, ClassVar

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from vp.db.models import KillSwitch, LedgerEntry
from vp.failures import FailureType, PipelineFailure
from vp.ids import new_id
from vp.ledger import made_pictures, shared
from vp.profiles.targets import ResolvedTargets

ACTIVE_STATES = ("RESERVED", "SUBMITTED", "RECONCILING")
TERMINAL_STATES = ("SETTLED", "RELEASED", "FAILED")


class LedgerState(StrEnum):
    ESTIMATED = "ESTIMATED"
    RESERVED = "RESERVED"
    SUBMITTED = "SUBMITTED"
    SETTLED = "SETTLED"
    RECONCILING = "RECONCILING"
    RELEASED = "RELEASED"
    FAILED = "FAILED"


_TRANSITIONS: dict[LedgerState, set[LedgerState]] = {
    LedgerState.ESTIMATED: {LedgerState.RESERVED, LedgerState.RELEASED},
    LedgerState.RESERVED: {LedgerState.SUBMITTED, LedgerState.RELEASED},
    LedgerState.SUBMITTED: {LedgerState.SETTLED, LedgerState.RECONCILING, LedgerState.FAILED},
    LedgerState.RECONCILING: {LedgerState.SETTLED, LedgerState.RELEASED, LedgerState.FAILED},
    LedgerState.SETTLED: set(),
    LedgerState.RELEASED: set(),
    LedgerState.FAILED: set(),
}


class InvalidTransition(Exception):
    pass


class LedgerService:
    _registry: ClassVar[dict[str, LedgerService]] = {}

    @classmethod
    def register_for_job(cls, job_id: str, ledger: LedgerService) -> None:
        cls._registry[job_id] = ledger

    @classmethod
    def unregister_for_job(cls, job_id: str) -> None:
        cls._registry.pop(job_id, None)

    @classmethod
    def clear_registry(cls) -> None:
        cls._registry.clear()

    @classmethod
    def for_job(cls, job_id: str) -> LedgerService | None:
        return cls._registry.get(job_id)

    @classmethod
    def get_active(cls) -> LedgerService | None:
        if len(cls._registry) == 1:
            return next(iter(cls._registry.values()))
        return None

    def __init__(
        self, session: Session, targets: ResolvedTargets, job_id: str | None = None
    ) -> None:
        self.session = session
        self.targets = targets
        self.job_id = job_id
        self._warned_day: date | None = None
        if job_id:
            LedgerService.register_for_job(job_id, self)

    # --- kill switch ---------------------------------------------------------

    def kill_switch_enabled(self) -> bool:
        """On when this job database's switch or the shared one (all sessions) is on.

        An unreadable shared record counts as on: no paid call without it.
        """
        row = self.session.get(KillSwitch, 1)
        return bool(row and row.enabled) or shared.kill_switch_enabled()

    def set_kill_switch(self, enabled: bool, reason: str = "") -> None:
        """Set this job database's switch and the shared one for every session."""
        row = self.session.get(KillSwitch, 1)
        if row is None:
            row = KillSwitch(id=1, enabled=enabled, reason=reason)
            self.session.add(row)
        else:
            row.enabled = enabled
            row.reason = reason
        shared.set_kill_switch(enabled, reason=reason, by="ledger")

    # --- core operations -----------------------------------------------------

    def estimate(
        self,
        *,
        tenant_id: str,
        job_id: str,
        provider_id: str,
        estimated_minor: int,
        currency: str,
        idempotency_key: str,
        day: date | None = None,
        stage: str = "",
    ) -> LedgerEntry:
        existing = self.session.execute(
            select(LedgerEntry).where(
                LedgerEntry.tenant_id == tenant_id,
                LedgerEntry.idempotency_key == idempotency_key,
            )
        ).scalar_one_or_none()
        if existing is not None:
            if stage and not existing.stage:
                existing.stage = stage
            return existing  # idempotent estimate: same logical operation
        entry = LedgerEntry(
            id=new_id("led"),
            tenant_id=tenant_id,
            job_id=job_id,
            provider_id=provider_id,
            idempotency_key=idempotency_key,
            state=LedgerState.ESTIMATED.value,
            currency=currency,
            estimated_minor=estimated_minor,
            day=day or self._today(),
            stage=stage or "",
        )
        self.session.add(entry)
        self.session.flush()
        return entry

    def reserve(self, entry_id: str) -> LedgerEntry:
        entry = self._get(entry_id)
        if LedgerState.RESERVED not in _TRANSITIONS[LedgerState(entry.state)]:
            raise InvalidTransition(f"illegal ledger transition {entry.state} → RESERVED")
        amount = entry.reserved_minor or entry.estimated_minor
        # Caps first: a refused reservation stays ESTIMATED, so it can never be
        # sent later as if it had been reserved.
        self._enforce_caps(entry, amount)
        # Then today's total across every session on this computer, checked and
        # reserved in one locked step (vp.ledger.shared).
        day_total = shared.reserve(
            entry_key=entry.id,
            job_id=entry.job_id,
            provider_id=entry.provider_id,
            amount_minor=amount,
            daily_cap_minor=self._owner_daily_limits()[0],
        )
        self._transition(entry, LedgerState.RESERVED)
        entry.reserved_minor = amount
        if amount > 0:
            self._warn_near_daily_cap(day_total)
        return entry

    def submit(self, entry_id: str) -> LedgerEntry:
        entry = self._get(entry_id)
        if self.kill_switch_enabled():
            # Refused before anything leaves this computer, so this reservation is
            # certainly unsent: the day gets its money back at once instead of
            # holding part of the daily cap until the next UTC day. The entry
            # stays RESERVED, so the same attempt can still be sent later, once.
            self.give_back_unsent(entry_id, "refused before sending: kill switch active")
            raise PipelineFailure(
                FailureType.POLICY_BLOCKED,
                "kill switch active: new paid submissions are blocked",
                {"entry_id": entry_id},
            )
        # Nothing is written to the shared record for an entry that cannot be
        # sent from here anyway, so the two never disagree about what was sent.
        if LedgerState.SUBMITTED not in _TRANSITIONS[LedgerState(entry.state)]:
            raise InvalidTransition(f"illegal ledger transition {entry.state} → SUBMITTED")
        # A reservation that was given back is counted again here, through the
        # same cap check, so nothing is ever sent without being counted.
        self._count_again_if_given_back(entry)
        # The shared record decides whether a call was sent. It is written first,
        # and a failure here stops the call: a row left at RESERVED reads as
        # "never sent", and `vp spend release` would give its money back after
        # the call had gone out. This also moves a reservation made on an earlier
        # UTC day onto today, where the money really leaves, and checks today's
        # limit before it does.
        if int(entry.estimated_minor or 0) > 0:
            # `sending_now` is true here by construction: this method is only
            # called to send a call, it has just checked that the entry is a live
            # reservation in this database, and the caller sends only after it
            # returns. So if the shared record already says SUBMITTED, an earlier
            # attempt wrote that down and stopped before anything left — and the
            # money has to count on today, the day it really goes out.
            day_total = shared.mark_submitted(
                entry.id,
                daily_cap_minor=self._owner_daily_limits()[0],
                sending_now=True,
            )
            self._warn_near_daily_cap(day_total)
        self._transition(entry, LedgerState.SUBMITTED)
        return entry

    def give_back_unsent(self, entry_id: str, reason: str) -> LedgerEntry:
        """Give a refused reservation back to the day. Nothing was sent for it.

        Only an entry still RESERVED is given back: that state is reached before
        any request leaves, so nothing can have been charged. SUBMITTED and
        RECONCILING may already have been charged and are left alone, to be
        settled by hand. The entry itself keeps its state; only the shared
        record stops counting it, and `submit` counts it again before anything
        is sent, so no release can make a sent call look free.
        """
        entry = self._get(entry_id)
        if entry.state != LedgerState.RESERVED.value:
            return entry
        if int(entry.estimated_minor or 0) > 0:
            try:
                shared.release(entry.id, by="ledger", reason=reason)
            except Exception as exc:  # a record that cannot be written keeps counting
                with contextlib.suppress(Exception):
                    print(
                        f"WARNING: the refused reservation {entry.id} was not given back "
                        f"to the day ({exc}). It still counts today; give it back with "
                        f"`vp spend release {entry.id} --by <name> --reason <why>`.",
                        file=sys.stderr,
                        flush=True,
                    )
        return entry

    def _count_again_if_given_back(self, entry: LedgerEntry) -> None:
        amount = int(entry.reserved_minor or entry.estimated_minor or 0)
        if amount <= 0:
            return
        shared.reserve(
            entry_key=entry.id,
            job_id=entry.job_id,
            provider_id=entry.provider_id,
            amount_minor=amount,
            daily_cap_minor=self._owner_daily_limits()[0],
        )

    def settle(self, entry_id: str, *, actual_minor: int, evidence: str) -> LedgerEntry:
        entry = self._get(entry_id)
        self._transition(entry, LedgerState.SETTLED)
        entry.reserved_minor = 0
        entry.settled_minor = actual_minor
        entry.evidence = evidence
        self._shared_update(entry, LedgerState.SETTLED.value, actual_minor)
        return entry

    def mark_unknown(self, entry_id: str, detail: str = "") -> LedgerEntry:
        entry = self._get(entry_id)
        self._transition(entry, LedgerState.RECONCILING)
        entry.evidence = detail or entry.evidence
        self._shared_update(entry, LedgerState.RECONCILING.value)
        return entry

    def reconcile(
        self,
        entry_id: str,
        outcome: LedgerState,
        *,
        actual_minor: int | None = None,
        evidence: str = "",
    ) -> LedgerEntry:
        if outcome not in (LedgerState.SETTLED, LedgerState.RELEASED, LedgerState.FAILED):
            raise InvalidTransition(f"reconcile outcome must be terminal, got {outcome}")
        entry = self._get(entry_id)
        self._transition(entry, outcome)
        if outcome is LedgerState.SETTLED:
            entry.settled_minor = actual_minor if actual_minor is not None else entry.reserved_minor
        entry.reserved_minor = 0
        if evidence:
            entry.evidence = evidence
        self._shared_update(
            entry,
            outcome.value,
            entry.settled_minor if outcome is LedgerState.SETTLED else None,
        )
        return entry

    def release(self, entry_id: str) -> LedgerEntry:
        entry = self._get(entry_id)
        self._transition(entry, LedgerState.RELEASED)
        self._shared_update(entry, LedgerState.RELEASED.value)
        return entry

    def fail(self, entry_id: str, reason: str = "") -> LedgerEntry:
        entry = self._get(entry_id)
        self._transition(entry, LedgerState.FAILED)
        if reason:
            entry.evidence = reason
        self._shared_update(entry, LedgerState.FAILED.value)
        return entry

    @staticmethod
    def _shared_update(entry: LedgerEntry, state: str, amount: int | None = None) -> None:
        # Only paid entries are in the shared record (a zero reservation is not).
        if int(entry.estimated_minor or 0) > 0:
            shared.update(entry.id, state, amount)

    # --- introspection -------------------------------------------------------

    def committed_for_job(self, tenant_id: str, job_id: str) -> int:
        return self._sum(tenant_id=tenant_id, job_id=job_id)

    def committed_for_provider_day(self, tenant_id: str, provider_id: str) -> int:
        return self._sum(tenant_id=tenant_id, provider_id=provider_id)

    def committed_for_day(self, tenant_id: str) -> int:
        return self._sum(tenant_id=tenant_id)

    # --- internals -----------------------------------------------------------

    def cap_for_job(self, job_id: str) -> int:
        long = entry_day_job_format(self.session, job_id) == "long_form"
        return self.targets.cost_cap_long_minor if long else self.targets.cost_cap_short_minor

    def _enforce_caps(self, entry: LedgerEntry, amount: int) -> None:
        made_pictures.refuse_above_the_limits(self.session, entry, amount)
        job_cap = self.cap_for_job(entry.job_id)
        if self.committed_for_job(entry.tenant_id, entry.job_id) + amount > job_cap:
            raise PipelineFailure(
                FailureType.BUDGET_BLOCKED,
                f"per-job cap exceeded: committed {self.committed_for_job(entry.tenant_id, entry.job_id)} + {amount} > {job_cap} minor",
                {"job_id": entry.job_id, "cap_minor": job_cap},
            )
        owner_cap, _ = self._owner_daily_limits()
        job_daily = self.targets.daily_spend_cap_minor
        if job_daily < owner_cap:
            # A brief lowered the daily limit for this job: it limits this job
            # only, and never turns the shared kill switch on.
            spent = self.committed_for_job(entry.tenant_id, entry.job_id)
            if spent + amount > job_daily:
                raise PipelineFailure(
                    FailureType.BUDGET_BLOCKED,
                    f"this job's own daily limit is reached: {spent} + {amount} > "
                    f"{job_daily} minor (the ${owner_cap / 100:.2f} daily cap is not)",
                    {"job_id": entry.job_id, "cap_minor": job_daily},
                )
        if shared.sprint_now():
            return  # the limit is not for a day: `shared` counts the sprint, for all sessions
        # The owner may have raised the limit for today; `shared` says so and counts by it.
        owner_cap = shared.daily_cap_today(owner_cap)
        if self.committed_for_provider_day(entry.tenant_id, entry.provider_id) + amount > owner_cap:
            raise PipelineFailure(
                FailureType.BUDGET_BLOCKED,
                "daily provider cap exceeded",
                {"provider_id": entry.provider_id},
            )
        if self.committed_for_day(entry.tenant_id) + amount > owner_cap:
            self.set_kill_switch(
                True, reason="global daily spend cap exceeded — kill switch triggers (§2.4)"
            )
            raise PipelineFailure(
                FailureType.BUDGET_BLOCKED,
                "global daily spend cap exceeded — kill switch triggers (§2.4)",
                {"cap_minor": owner_cap},
            )

    def _owner_daily_limits(self) -> tuple[int, int]:
        """The configured daily cap and warning, before any brief lowered them."""
        cap = getattr(self.targets, "owner_daily_spend_cap_minor", None)
        warn = getattr(self.targets, "owner_daily_spend_warn_minor", None)
        if not isinstance(cap, int):
            cap = self.targets.daily_spend_cap_minor
        if not isinstance(warn, int):
            warn = self.targets.daily_spend_warn_minor
        return cap, warn

    def _warn_near_daily_cap(self, day_total_minor: int) -> None:
        """Say clearly, once a day per job, when the spend passes the warning point."""
        cap, warn = self._owner_daily_limits()
        today = self._today()
        if day_total_minor <= warn or self._warned_day == today:
            return
        self._warned_day = today
        cap = shared.daily_cap_today(cap)
        sprint = shared.sprint_now()
        period = f"sprint {sprint['number']}" if sprint else "today"
        message = (
            f"WARNING: {period}'s spend reaches ${day_total_minor / 100:.2f} of the "
            f"${cap / 100:.2f} {'sprint' if sprint else 'daily'} cap (warning at "
            f"${warn / 100:.2f}); ${max(cap - day_total_minor, 0) / 100:.2f} left "
            f"{f'in {period} (all sessions)' if sprint else 'today (UTC day, all sessions)'}."
        )
        # A broken log or console must never stop a spend check.
        with contextlib.suppress(Exception):
            print(message, file=sys.stderr, flush=True)
        with contextlib.suppress(Exception):
            from vp.observability import get_logger

            get_logger("vp.ledger").warning(
                "ledger.daily_spend_warning",
                day_total_minor=day_total_minor,
                warn_minor=warn,
                cap_minor=cap,
            )

    def _sum(
        self,
        tenant_id: str,
        job_id: str | None = None,
        provider_id: str | None = None,
    ) -> int:
        day = self._today()
        from sqlalchemy import case

        amount_expr = case(
            (LedgerEntry.state == LedgerState.SETTLED.value, LedgerEntry.settled_minor),
            else_=LedgerEntry.reserved_minor,
        )
        q = select(func.coalesce(func.sum(amount_expr), 0)).where(
            LedgerEntry.tenant_id == tenant_id,
            LedgerEntry.state.in_((*ACTIVE_STATES, "SETTLED")),
        )
        # A job cap counts every day of that job. Daily caps stay on today's rows.
        if job_id is None:
            q = q.where(LedgerEntry.day == day)
        else:
            q = q.where(LedgerEntry.job_id == job_id)
        if provider_id is not None:
            q = q.where(LedgerEntry.provider_id == provider_id)
        return int(self.session.execute(q).scalar_one())

    def _get(self, entry_id: str) -> LedgerEntry:
        entry = self.session.get(LedgerEntry, entry_id)
        if entry is None:
            raise KeyError(f"unknown ledger entry {entry_id!r}")
        return entry

    def _transition(self, entry: LedgerEntry, to: LedgerState) -> None:
        current = LedgerState(entry.state)
        if to not in _TRANSITIONS[current]:
            raise InvalidTransition(f"illegal ledger transition {current} → {to}")
        entry.state = to.value

    @staticmethod
    def _today() -> date:
        return datetime.now(UTC).date()


def _charged_minor(row: LedgerEntry) -> int:
    """Settled amount when the call finished, otherwise the estimate that was reserved.

    A stage that fails after the call still counts. An unknown bill is the estimate,
    not a made-up settled invoice.
    """
    if row.state == LedgerState.SETTLED.value:
        return int(row.settled_minor or 0)
    if row.state == LedgerState.RELEASED.value:
        return 0
    return int(row.estimated_minor or 0)


def job_spend_usd(rows: list[LedgerEntry]) -> float:
    """Dollars already charged or still reserved. A missing cost column is not zero."""
    return round(sum(_charged_minor(row) for row in rows) / 100.0, 4)


def spend_by_stage(session: Session, job_id: str) -> dict[str, Any]:
    rows = session.execute(select(LedgerEntry).where(LedgerEntry.job_id == job_id)).scalars().all()
    grouped: dict[str, dict[str, Any]] = {}
    total = 0
    for row in rows:
        name = row.stage or "unassigned"
        bucket = grouped.setdefault(name, {"stage": name, "calls": 0, "minor": 0})
        amount = _charged_minor(row)
        bucket["calls"] += 1
        bucket["minor"] += amount
        total += amount
    return {"job_id": job_id, "total_minor": total, "stages": list(grouped.values())}


def spend_report_path(session: Session) -> Path | None:
    bind = session.get_bind()
    engine = bind.engine if hasattr(bind, "engine") else bind
    database = getattr(getattr(engine, "url", None), "database", None)
    if not database or database == ":memory:":
        return None
    return Path(str(database)).resolve().parent / "spend-stages.json"


def entry_day_job_format(session: Session, job_id: str) -> str:
    """Job format lookup for cap selection; defaults to long_form if unknown."""
    from vp.db.models import Job

    job = session.get(Job, job_id)
    return job.format if job and job.format in ("long_form", "shorts") else "long_form"
