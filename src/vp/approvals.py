"""Hash-bound approvals (§2.1 approval 1/2, §5.13 stale-approval rule).

An approval binds to the exact hash of the bundle it reviews (timeline hash +
config hashes). Downstream invalidation: any recorded hash change makes a
previously granted approval stale — it must be re-decided before continuing.

Every decision also records whose it is (`approver_role`):

- `owner`: recorded only when the person says so explicitly (`vp approve
  --as-owner`, or `approver_role: owner` in the gitignored owner profile).
- `developer_test`: any other named person. Marked TEST wherever it is shown;
  such a job can never be published.
- `automatic_test`: `--auto-approve`, which only offline jobs may use.
- `lead_final`: a test video whose marked sentences are about style only, in a
  text that the Script lead called final (owner's rule, 1 Jan 2027). Never
  the owner's; such a job can never be published.
- `policy_check`: the automatic rejection when policy QC blocks publishing.
- `unknown`: decided before 24 Dec 2026. Not the owner's.

There is no login yet, so `owner` means "the person at the keyboard said they
are the owner". That stays open until there is an owner login or signature.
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


OWNER = "owner"
DEVELOPER_TEST = "developer_test"
AUTOMATIC_TEST = "automatic_test"
LEAD_FINAL = "lead_final"  # approval 1 of a test video only
POLICY_CHECK = "policy_check"  # automatic rejection only
UNKNOWN = "unknown"
DECIDING_ROLES = frozenset({OWNER, DEVELOPER_TEST, AUTOMATIC_TEST, LEAD_FINAL, POLICY_CHECK})
# Not "offline": a marked test video is a real, paid run that no person
# approved. The name has to be true for both (owner, 28 Dec).
AUTOMATIC_NAME = "automatic (test run)"
POLICY_CHECK_NAME = "policy check"

# Words that are not a person's name; an approval must name a person.
_NOT_A_NAME = frozenset(
    {
        "",
        "owner",
        "the owner",
        "channel owner",
        "admin",
        "system",
        "cli",
        "cli:auto",
        "auto",
        "automatic",
        "test",
        "user",
        "wrapper",
        "driver",
        "session-driver",
        "the wrapper",
        "your name",
        "<your-name>",
        "<name>",
    }
)


def approver_name_problem(name: str) -> str:
    """Why this is not a person's name, or '' when it is."""
    cleaned = " ".join(name.split()).lower()
    if cleaned in _NOT_A_NAME:
        return (
            f"{name!r} is not a person's name. Give your own name with --by; "
            "add --as-owner only if you are the owner."
        )
    return ""


def role_label(role: str) -> str:
    return {
        OWNER: "OWNER",
        DEVELOPER_TEST: "DEVELOPER TEST: this job can never be published",
        AUTOMATIC_TEST: "AUTOMATIC TEST: nobody approved this; it can never be published",
        LEAD_FINAL: "FINAL OF THE LEAD IN CHARGE, not the owner's: a test video, never published",
        POLICY_CHECK: "AUTOMATIC POLICY REJECTION",
    }.get(role, "UNKNOWN ROLE: recorded before 24 Dec 2026, not the owner's")


def describe(row: Approval) -> str:
    """How an approval is shown everywhere: the decision, the name and whose it is."""
    if row.decision == "pending":
        return "pending"
    return f"{row.decision} by {row.decided_by or '-'} [{role_label(row.approver_role)}]"


def owner_approved(session: Session, job_id: str) -> bool:
    """Both gates approved, and both by the owner."""
    for kind in ("approval1", "approval2"):
        row = latest(session, job_id=job_id, kind=kind)
        if row is None or row.decision != "approved" or row.approver_role != OWNER:
            return False
    return True


def require_owner_approvals_for_publish(session: Session, job_id: str) -> None:
    if not owner_approved(session, job_id):
        shown = []
        for kind in ("approval1", "approval2"):
            row = latest(session, job_id=job_id, kind=kind)
            shown.append(f"{kind}: {describe(row) if row else 'missing'}")
        raise ApprovalError(
            "Not published: both approvals must be the owner's. " + "; ".join(shown)
        )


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
    approver_role: str,
    notes: str = "",
    bundle_hash: str | None = None,
) -> Approval:
    """Record a decision. The role is always stated by the caller; there is no default."""
    if approver_role not in DECIDING_ROLES:
        raise ApprovalError(f"unknown approver role {approver_role!r}")
    if approver_role == POLICY_CHECK and decision != "rejected":
        raise ApprovalError("the policy check can only reject")
    if approver_role == AUTOMATIC_TEST:
        decided_by = AUTOMATIC_NAME
    elif approver_role == POLICY_CHECK:
        decided_by = POLICY_CHECK_NAME
    else:
        problem = approver_name_problem(decided_by)
        if problem:
            raise ApprovalError(problem)
    row = session.get(Approval, approval_id)
    if row is None:
        raise ApprovalError(f"unknown approval {approval_id!r}")
    if bundle_hash is not None and bundle_hash != row.required_config_hash:
        raise ApprovalError(
            "bundle hash mismatch: the reviewed bundle changed; this approval "
            "attempt is stale and was not recorded"
        )
    if approver_role == LEAD_FINAL and (row.kind, decision) != ("approval1", "approved"):
        raise ApprovalError("the final of a lead counts for the script at approval 1 only")
    row.decision = decision
    row.decided_by = decided_by
    row.approver_role = approver_role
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
