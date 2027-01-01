"""How many cents a video may still book, by every limit that would refuse the next call.

Only a question: it reserves nothing. The gate itself stays `LedgerService.reserve`.
"""

from __future__ import annotations

import sqlite3
from typing import Any

from vp.failures import PipelineFailure
from vp.ledger import booking, shared


@booking.one_at_a_time
def minor_left(client: Any, run_id: str) -> int:
    """The least that the approved amount, the video, the day and the test amount leave over.

    Calls on their way count with their whole reserve. Without a record or an approval: nothing.
    """
    from vp.providers.http import run_approval

    approval = run_approval(run_id, for_run=run_id)
    ledger = client._get_ledger()
    if ledger is None or approval is None:
        return 0
    try:
        day = int(shared.status(*ledger._owner_daily_limits())["left_minor"])
    except (PipelineFailure, sqlite3.Error):
        return 0  # the record cannot be read: the step meets that itself
    video = min(
        int(approval["max_budget_minor"]),
        ledger.cap_for_job(run_id),
        ledger.targets.daily_spend_cap_minor,  # a brief may lower it for its own video
    )
    left: int = min(video - client.get_cumulative_spend(), day)
    if shared.is_test_run(run_id):  # what the owner approved for all test videos together
        room = None if shared.test_run_problem(run_id) else shared.test_budget()
        left = min(left, 0 if room is None else int(room["left_minor"]))
    return left
