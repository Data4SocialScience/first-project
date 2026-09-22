"""Temporal workflow tests (brief §5.2/§7).

Uses the temporalio in-process time-skipping test environment (no external
services). If the test-server binary cannot be provisioned on this machine,
the test is SKIPPED with an explicit reason — never silently passed.
"""

from __future__ import annotations

import uuid

import pytest

pytest.importorskip("temporalio", reason="temporalio not installed")


@pytest.fixture()
async def env():
    from temporalio.testing import WorkflowEnvironment

    try:
        async with await WorkflowEnvironment.start_time_skipping() as environment:
            yield environment
    except Exception as exc:  # pragma: no cover - depends on host/network
        pytest.skip(f"temporal test server unavailable: {exc}")


async def _with_queue_workers(env, body):
    """One worker per task queue (§5.2 routing) + main workflow queue."""
    from temporalio.worker import Worker

    from vp.orchestration.activities import queue_for_activity
    from vp.orchestration.workflow import (
        ALL_ACTIVITIES,
        WORKFLOW_TASK_QUEUE_NAME,
        VideoPipelineWorkflow,
        reconcile_activity,
    )

    main = Worker(
        env.client,
        task_queue=WORKFLOW_TASK_QUEUE_NAME,
        workflows=[VideoPipelineWorkflow],
        activities=[reconcile_activity],
    )
    queue_workers = [
        Worker(
            env.client,
            task_queue=q,
            activities=[a for a in ALL_ACTIVITIES if queue_for_activity(a.__name__) == q],
        )
        for q in ("api", "media_cpu", "gpu", "delivery")
    ]
    import asyncio

    workers = [main, *queue_workers]
    tasks = [asyncio.create_task(w.run()) for w in workers]
    try:
        await body()
    finally:
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


STAGES = (
    "intake",
    "research",
    "script",
    "voice",
    "media_production",
    "edit_assembly",
    "qc",
    "deliver",
)


async def test_full_pipeline_completes_dry_run(env) -> None:
    from vp.orchestration.workflow import WORKFLOW_TASK_QUEUE_NAME, VideoPipelineWorkflow

    async def body() -> None:
        result = await env.client.execute_workflow(
            VideoPipelineWorkflow.run,
            {
                "job_id": "job_test",
                "brief": {"topic": "testing", "language": "en", "format": "long_form"},
                "dry_run": True,
            },
            id=f"vp-{uuid.uuid4()}",
            task_queue=WORKFLOW_TASK_QUEUE_NAME,
        )
        assert "failed_stage" not in result
        assert set(result["stages"]) == set(STAGES)
        assert result["stages"]["deliver"]["detail"]["dry_run"] is True

    await _with_queue_workers(env, body)


async def test_user_input_failure_stops_workflow_without_retry(env) -> None:
    from vp.orchestration.workflow import WORKFLOW_TASK_QUEUE_NAME, VideoPipelineWorkflow

    async def body() -> None:
        result = await env.client.execute_workflow(
            VideoPipelineWorkflow.run,
            {"job_id": "job_test", "brief": {"language": "en"}},  # topic/format missing
            id=f"vp-{uuid.uuid4()}",
            task_queue=WORKFLOW_TASK_QUEUE_NAME,
        )
        assert result["failed_stage"] == "intake"
        assert result["failure_type"] == "USER_INPUT"  # not retried (§5.2)

    await _with_queue_workers(env, body)


async def test_claim_bearing_research_runs(env) -> None:
    from vp.orchestration.workflow import WORKFLOW_TASK_QUEUE_NAME, VideoPipelineWorkflow

    async def body() -> None:
        result = await env.client.execute_workflow(
            VideoPipelineWorkflow.run,
            {
                "job_id": "job_test",
                "brief": {"topic": "t", "language": "en", "format": "long_form"},
                "claim_bearing": True,
                "dry_run": True,
            },
            id=f"vp-{uuid.uuid4()}",
            task_queue=WORKFLOW_TASK_QUEUE_NAME,
        )
        assert result["stages"]["research"]["ok"] is True

    await _with_queue_workers(env, body)
