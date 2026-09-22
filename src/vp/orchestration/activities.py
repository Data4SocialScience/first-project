"""Activity implementations (M1: deterministic fakes).

Workflows contain deterministic orchestration only; network, filesystem,
clock, random and database operations belong in activities (brief §5.2).
M1 fakes return typed results with zero side effects; M2 replaces them with
offline fake adapters backed by the artifact store. Media bytes never cross
the workflow boundary — results carry artifact references only.
"""

from __future__ import annotations

from typing import Any, TypedDict

from temporalio import activity

from vp.hashing import canonical_hash


class StageOutcome(TypedDict):
    stage: str
    ok: bool
    failure_type: str | None  # FailureType value when not ok
    artifacts: list[dict[str, Any]]
    detail: dict[str, Any]


def _ok(stage: str, detail: dict[str, Any] | None = None) -> StageOutcome:
    return {
        "stage": stage,
        "ok": True,
        "failure_type": None,
        "artifacts": [],
        "detail": detail or {},
    }


def _fail(stage: str, failure_type: str, message: str) -> StageOutcome:
    return {
        "stage": stage,
        "ok": False,
        "failure_type": failure_type,
        "artifacts": [],
        "detail": {"message": message},
    }


@activity.defn
async def intake_activity(input: dict[str, Any]) -> StageOutcome:
    """Normalize the brief; validates required fields deterministically."""
    brief = input.get("brief") or {}
    missing = [k for k in ("topic", "language", "format") if not brief.get(k)]
    if missing:
        return _fail("intake", "USER_INPUT", f"brief missing fields: {missing}")
    return _ok("intake", {"normalized": canonical_hash(brief)})


@activity.defn
async def research_activity(input: dict[str, Any]) -> StageOutcome:
    """Fake research: no network. Format policy decides if research is needed."""
    if not input.get("claim_bearing", False):
        return _ok("research", {"skipped": "format marked claim-free"})
    return _ok("research", {"sources": 0, "fake": True})


@activity.defn
async def script_activity(input: dict[str, Any]) -> StageOutcome:
    topic = (input.get("brief") or {}).get("topic") or input.get("topic")
    if not topic:
        return _fail("script", "USER_INPUT", "topic required")
    return _ok("script", {"script_ref": f"art_script_{input.get('job_id', 'x')}", "fake": True})


@activity.defn
async def voice_activity(input: dict[str, Any]) -> StageOutcome:
    if not input.get("script_ref"):
        return _fail("voice", "USER_INPUT", "script_ref required")
    return _ok(
        "voice", {"narration_ref": f"art_narration_{input.get('job_id', 'x')}", "fake": True}
    )


@activity.defn
async def media_production_activity(input: dict[str, Any]) -> StageOutcome:
    """Stand-in for the parallel asset production stage (avatar/stock/gen/owner)."""
    if not input.get("narration_ref"):
        return _fail("media_production", "USER_INPUT", "narration_ref required")
    return _ok(
        "media_production",
        {"edit_plan_ref": f"art_edit_plan_{input.get('job_id', 'x')}", "fake": True},
    )


@activity.defn
async def edit_assembly_activity(input: dict[str, Any]) -> StageOutcome:
    if not input.get("edit_plan_ref"):
        return _fail("edit_assembly", "USER_INPUT", "edit_plan_ref required")
    return _ok("edit_assembly", {"fake": True})


@activity.defn
async def qc_activity(input: dict[str, Any]) -> StageOutcome:
    return _ok("qc", {"fake": True})


@activity.defn
async def deliver_activity(input: dict[str, Any]) -> StageOutcome:
    """Dry-run delivery only. Live upload requires runtime policy flag AND
    run-specific human approval (brief §5.15) — the workflow never passes
    dry_run=False in M1."""
    if not input.get("dry_run", True):
        return _fail("deliver", "POLICY_BLOCKED", "live publishing is gated (§5.15)")
    return _ok("deliver", {"dry_run": True})


ACTIVITIES = [
    intake_activity,
    research_activity,
    script_activity,
    voice_activity,
    media_production_activity,
    edit_assembly_activity,
    qc_activity,
    deliver_activity,
]


def queue_for_activity(name: str) -> str:
    """Static routing per §5.2; independent configs per queue."""
    return {
        "intake_activity": "api",
        "research_activity": "api",
        "script_activity": "api",
        "voice_activity": "api",
        "media_production_activity": "gpu",
        "edit_assembly_activity": "media_cpu",
        "qc_activity": "media_cpu",
        "deliver_activity": "delivery",
    }.get(name, "api")
