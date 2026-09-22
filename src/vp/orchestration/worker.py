"""Worker assembly: one deployment per queue, capped concurrency (brief §5.2)."""

from __future__ import annotations

from typing import Any

from temporalio.client import Client
from temporalio.worker import Worker

from vp.orchestration.queues import WORKFLOW_TASK_QUEUE
from vp.orchestration.workflow import ALL_ACTIVITIES, ALL_WORKFLOWS

QUEUE_TO_ACTIVITIES: dict[str, list[Any]] = {
    "api": [],
    "media_cpu": [],
    "gpu": [],
    "delivery": [],
}
for _fn in ALL_ACTIVITIES:
    from vp.orchestration.activities import queue_for_activity

    QUEUE_TO_ACTIVITIES.setdefault(queue_for_activity(_fn.__name__), []).append(_fn)


async def run_worker(client: Client, queue: str, *, max_concurrent_activities: int = 4) -> Worker:
    """Start a worker for one task queue. Caller stops it on shutdown."""
    activities = QUEUE_TO_ACTIVITIES.get(queue, [])
    return Worker(
        client,
        task_queue=WORKFLOW_TASK_QUEUE if queue == "vp-main" else queue,
        workflows=[w for w in ALL_WORKFLOWS if queue == WORKFLOW_TASK_QUEUE],
        activities=activities,
        max_concurrent_activities=max_concurrent_activities,
    )
