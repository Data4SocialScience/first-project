"""Hash-bound approvals (§2.1 approval 1/2, §5.13 stale-approval rule).

An approval binds to the exact hash of the bundle it reviews (timeline hash +
config hashes). Downstream invalidation: any recorded hash change makes a
previously granted approval stale — it must be re-decided before continuing.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from vp.db.base import utcnow
from vp.db.models import Approval
from vp.hashing import canonical_hash
from vp.ids import new_id


def bundle_decision_error(*, stored_hash: str, bundle: dict[str, Any], seen_hash: str = "") -> str:
    """Refuse an approval when the stored bundle, or the hash on screen, has changed."""
    current = canonical_hash(bundle)
    if current != stored_hash:
        return "The approval bundle changed. This approval was not recorded."
    if seen_hash and seen_hash != current:
        return (
            "The hash on screen does not match the current bundle. This approval was not recorded."
        )
    return ""


class ApprovalError(Exception):
    pass


def create_approval(
    session: Session,
    *,
    tenant_id: str,
    job_id: str,
    kind: str,  # approval1 | approval2
    bundle: dict[str, Any],
) -> Approval:
    """bundle is hashed; the approval only ever matches this exact content."""
    row = Approval(
        id=new_id("apr"),
        tenant_id=tenant_id,
        job_id=job_id,
        kind=kind,
        required_config_hash=canonical_hash(bundle),
        decision="pending",
    )
    session.add(row)
    session.flush()
    return row


def decide(
    session: Session,
    *,
    approval_id: str,
    decision: str,  # approved | rejected
    decided_by: str,
    notes: str = "",
    bundle_hash: str | None = None,
) -> Approval:
    row = session.get(Approval, approval_id)
    if row is None:
        raise ApprovalError(f"unknown approval {approval_id!r}")
    if bundle_hash is not None and bundle_hash != row.required_config_hash:
        raise ApprovalError(
            "bundle hash mismatch: the reviewed bundle changed; this approval "
            "attempt is stale and was not recorded"
        )
    row.decision = decision
    row.decided_by = decided_by
    row.notes = notes
    row.decided_at = utcnow()
    return row


def latest(session: Session, *, job_id: str, kind: str) -> Approval | None:
    return (
        session.execute(
            select(Approval)
            .where(Approval.job_id == job_id, Approval.kind == kind)
            .order_by(
                (Approval.decision == "pending").desc(),
                Approval.decided_at.desc(),
                Approval.id.desc(),
            )
        )
        .scalars()
        .first()
    )


def require_approved(
    session: Session, *, job_id: str, kind: str, current_bundle_hash: str
) -> Approval:
    """Gate helper: the latest decision must be 'approved' for the CURRENT
    bundle hash — a stale approval does not pass."""
    row = latest(session, job_id=job_id, kind=kind)
    if row is None:
        raise ApprovalError(f"{kind} has not been requested for {job_id}")
    if row.decision != "approved":
        raise ApprovalError(f"{kind} is {row.decision}, not approved")
    if row.required_config_hash != current_bundle_hash:
        raise ApprovalError(
            f"{kind} was granted for a different bundle (hash mismatch); "
            "re-approval required after downstream invalidation"
        )
    return row
