"""Top-level workflow: one per video (brief §5.2).

Deterministic orchestration only: activities do the I/O. Results pass as
small typed dicts (artifact references, never media bytes). Typed failures
drive bounded retries; UNKNOWN_OUTCOME routes to reconciliation instead of a
blind retry. Scene modules would run as bounded concurrent coroutines in the
full pipeline (M2+); the M1 skeleton executes the stage chain sequentially.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from temporalio import activity, workflow
from temporalio.common import RetryPolicy

from vp.orchestration.queues import WORKFLOW_TASK_QUEUE

with workflow.unsafe.imports_passed_through():
    from vp.orchestration.activities import (
        ACTIVITIES,
        deliver_activity,
        edit_assembly_activity,
        intake_activity,
        media_production_activity,
        qc_activity,
        queue_for_activity,
        research_activity,
        script_activity,
        voice_activity,
    )

RETRYABLE_TYPES = {"RETRYABLE", "RATE_LIMITED"}
MAX_STAGE_ATTEMPTS = 3

STAGE_SEQUENCE: tuple[tuple[str, Any], ...] = (
    ("intake", intake_activity),
    ("research", research_activity),
    ("script", script_activity),
    ("voice", voice_activity),
    ("media_production", media_production_activity),
    ("edit_assembly", edit_assembly_activity),
    ("qc", qc_activity),
    ("deliver", deliver_activity),
)


@workflow.defn
class VideoPipelineWorkflow:
    """One workflow instance per video job."""

    @workflow.run
    async def run(self, input: dict[str, Any]) -> dict[str, Any]:
        job_id = str(input.get("job_id", ""))
        results: dict[str, Any] = {"job_id": job_id, "stages": {}}
        # Stage outputs feed downstream inputs (artifact refs propagate; the
        # workflow itself stays deterministic — I/O happened in activities).
        context: dict[str, Any] = {}

        for stage_name, activity_fn in STAGE_SEQUENCE:
            payload = {**input, **context, "stage": stage_name}
            outcome: dict[str, Any] | None = None
            for attempt in range(1, MAX_STAGE_ATTEMPTS + 1):
                outcome = await workflow.execute_activity(
                    activity_fn,
                    payload,
                    start_to_close_timeout=timedelta(seconds=300),
                    retry_policy=RetryPolicy(maximum_attempts=1),  # bounded here, not by Temporal
                    task_queue=queue_for_activity(activity_fn.__name__),
                )
                if outcome.get("ok"):
                    break
                failure_type = outcome.get("failure_type") or "FATAL"
                if failure_type in RETRYABLE_TYPES and attempt < MAX_STAGE_ATTEMPTS:
                    continue
                if failure_type == "UNKNOWN_OUTCOME":
                    # Unknown paid-call outcomes enter reconciliation; never
                    # blindly retried (brief §5.11). The reconcile stage is an
                    # activity too (side effects live outside the workflow).
                    outcome = await workflow.execute_activity(
                        reconcile_activity,
                        {"job_id": job_id, "stage": stage_name, "detail": outcome},
                        start_to_close_timeout=timedelta(seconds=300),
                        retry_policy=RetryPolicy(maximum_attempts=1),
                        task_queue=queue_for_activity(reconcile_activity.__name__),
                    )
                    break
                break  # non-retryable failure: propagate
            assert outcome is not None
            results["stages"][stage_name] = outcome
            if not outcome.get("ok"):
                results["failed_stage"] = stage_name
                results["failure_type"] = outcome.get("failure_type")
                return results  # poisoned work enters quarantine upstream (M2+)
            context.update(outcome.get("detail") or {})

        return results


@workflow.defn
class ReconcileStubWorkflow:
    """Reconciliation runs as an activity inside the main workflow; this
    standalone stub exists for replay-safe testing of the reconcile path."""

    @workflow.run
    async def run(self, input: dict[str, Any]) -> dict[str, Any]:
        return await workflow.execute_activity(
            reconcile_activity,
            input,
            start_to_close_timeout=timedelta(seconds=300),
            retry_policy=RetryPolicy(maximum_attempts=1),
            task_queue=queue_for_activity(reconcile_activity.__name__),
        )


@activity.defn
async def reconcile_activity(input: dict[str, Any]) -> dict[str, Any]:
    """M1 stub: records the unknown outcome for reconciliation. The real
    implementation (M2+) queries provider request IDs via the provider HTTP
    client before any retry decision (brief §5.11)."""
    return {
        "stage": "reconcile",
        "ok": True,
        "failure_type": None,
        "artifacts": [],
        "detail": {"reconciled": input.get("stage"), "for_job": input.get("job_id")},
    }


ALL_WORKFLOWS = [VideoPipelineWorkflow, ReconcileStubWorkflow]
ALL_ACTIVITIES = [*ACTIVITIES, reconcile_activity]
WORKFLOW_TASK_QUEUE_NAME = WORKFLOW_TASK_QUEUE
