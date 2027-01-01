"""A test video goes on when sentences only sound written, and lists them for the owner.

The owner, 1 January 2027, asked "May test videos go on by themselves when sentences only sound too
written?": "Yes, let them go on". Everything else about a text, and every other video, still waits.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from tests.test_text_for_the_ear import LONG, _VoiceNext
from tests.test_the_script_lead_says_final import (
    _another_reason,
    _approval,
    _change,
    _video,
    ready,
)

from vp.approvals import (
    AUTOMATIC_NAME,
    AUTOMATIC_TEST,
    ApprovalError,
    owner_approved,
    require_owner_approvals_for_publish,
)
from vp.db.models import Approval
from vp.ledger import shared
from vp.pipeline import PipelineReport
from vp.scripting.ready import LEAD, say_final

__all__ = ["ready"]


@pytest.fixture
def marked_as_test(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shared, "is_test_run", lambda _job: True)


def test_it_goes_on_lists_the_sentences_and_is_nobodys_approval(
    ready: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, marked_as_test: None
) -> None:
    reports: list[PipelineReport] = []
    made = PipelineReport.__init__

    def keep(self: PipelineReport, *args: Any, **kwargs: Any) -> None:
        made(self, *args, **kwargs)
        reports.append(self)

    monkeypatch.setattr(PipelineReport, "__init__", keep)
    with pytest.raises(_VoiceNext):
        _video(tmp_path, monkeypatch)
    listed = [w for w in reports[0].warnings if w.startswith("This sentence still sounds written")]
    assert len(listed) == 1 and LONG in listed[0]

    def look(session: Any, row: Approval) -> None:
        assert (row.kind, row.decision) == ("approval1", "approved")
        assert (row.decided_by, row.approver_role) == (AUTOMATIC_NAME, AUTOMATIC_TEST)
        assert "1 sentence(s) that only sound written" in row.notes
        assert not owner_approved(session, row.job_id)
        with pytest.raises(ApprovalError, match="must be the owner's"):
            require_owner_approvals_for_publish(session, row.job_id)

    _approval(tmp_path, look)


def _a_fact_too(data: dict[str, Any]) -> None:
    late = {"item_id": "s03", "text": "x", "reason": "the fact check refused this"}
    data["script"]["for_readers"].append(late)


def _from_an_older_program(data: dict[str, Any]) -> None:
    del data["script"]["style_only"]


@pytest.mark.parametrize("change", [_a_fact_too, _from_an_older_program])
def test_a_mark_about_anything_else_still_waits(
    ready: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, marked_as_test: None, change: Any
) -> None:
    _change(ready, change)
    assert _video(tmp_path, monkeypatch).status == "waiting_approval"
    assert _approval(tmp_path, lambda _, row: row.decision) == "pending"


def test_a_final_for_another_text_still_waits(
    ready: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, marked_as_test: None
) -> None:
    say_final(ready, LEAD)
    _change(ready, _another_reason)
    assert _video(tmp_path, monkeypatch).status == "waiting_approval"


@pytest.mark.parametrize(("test_video", "approve"), [(False, True), (True, False)])
def test_every_other_video_still_waits(
    ready: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, test_video: bool, approve: bool
) -> None:
    monkeypatch.setattr(shared, "is_test_run", lambda _job: test_video)
    assert _video(tmp_path, monkeypatch, approve=approve).status == "waiting_approval"
    assert _approval(tmp_path, lambda _, row: row.decision) == "pending"
