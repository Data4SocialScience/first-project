"""A film pays for the speaking person's lips once, whatever happens before it is finished."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest

import test_presenter_in_a_video as person
from test_presenter_in_a_video import (  # noqa: F401  (offline films with a speaking person)
    FakeEngine,
    allowed,
    make,
    set_up,
    spend_file,
    studio,
)
from vp import visual_story
from vp.adapters.builtins import BUILTIN_ADAPTERS
from vp.adapters.lipsync_person import appearances_in, lips_sent, refuse_other_lips
from vp.db.models import Approval, Job, LedgerEntry, TimelineVersionRow, utcnow
from vp.failures import FailureType, PipelineFailure

# Enough money for three times the lips, so an amount of the owner never hides a second purchase.
PLENTY = {"max_budget_minor": 390, "presenter_max_minor": 280}


def _plan(pipe: Any, report: Any) -> dict[str, Any]:
    return dict(json.loads(pipe.store.get_bytes(report.artifacts["edit_plan"])))


def _seconds(pipe: Any, report: Any) -> list[dict[str, Any]]:
    return appearances_in(_plan(pipe, report), 1000.0)


def _pictures(pipe: Any, report: Any) -> set[str]:
    timeline = json.loads(pipe.store.get_bytes(report.artifacts["timeline"]))
    return {c["artifact"]["artifact_id"] for c in timeline["video_clips"]} - {
        report.artifacts["avatar"]
    }


def _another_film_is_approved(session: Any, job: Job, starts: list[float]) -> None:
    session.add(Job(id="other", tenant_id=job.tenant_id, state="done"))
    session.flush()
    clips = [{"timeline_start_s": s} for s in starts]
    row = {"id": "tl_other", "tenant_id": job.tenant_id, "job_id": "other", "version": 1}
    content = {"duration_s": 40.0, "video_clips": clips}
    session.add(TimelineVersionRow(**row, timeline_hash="other", content_json=content))
    session.add(
        Approval(
            id="ap_other",
            tenant_id=job.tenant_id,
            job_id="other",
            kind="approval2",
            decision="approved",
            decided_at=utcnow() - timedelta(seconds=1),
        )
    )
    session.flush()


def _new_version(pipe: Any, adapter: str) -> None:
    old = pipe.registry._by_id[adapter]
    new = old.manifest.model_copy(update={"version": "99.0.0"})
    pipe.registry._by_id[adapter] = replace(old, manifest=new, version=new.version)


def _paid_plan(pipe: Any, job_id: str) -> dict[str, Any]:
    note = json.loads(pipe.store.objects.get(f"checkpoints/{job_id}.lips.json"))
    return dict(json.loads(pipe.store.get_bytes(note["edit_plan_ref"]["artifact_id"])))


def _starts(plan: dict[str, Any]) -> list[float]:
    return [s["timeline_start_s"] for s in plan["scenes"]]


def _a_new_planner(
    pipe: Any, monkeypatch: pytest.MonkeyPatch, paid_plan: dict[str, Any]
) -> list[int]:
    """A planner of a later version that cuts in another way than it did for the paid lips."""
    story, asked = visual_story.story_plan, []

    def other_story(scenes: Any, params: Any) -> Any:
        asked.append(1)
        unlike = [*params["recent_changes_s"], _starts(paid_plan)[1:]]
        return story(scenes, {**params, "recent_changes_s": unlike})

    monkeypatch.setattr(visual_story, "story_plan", other_story)
    _new_version(pipe, "edit_planner")
    return asked


def _stops_after_the_lips(approve: Any, job_id: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """The first try: the lips are paid, then the film fails before it is put together."""

    def broken(self: Any, request: Any) -> Any:
        raise PipelineFailure(FailureType.FATAL, "the PC was switched off")

    with monkeypatch.context() as patch:
        patch.setattr(BUILTIN_ADAPTERS["edit_plan_compiler"], "execute", broken)
        with pytest.raises(PipelineFailure, match="switched off"):
            approve(job_id, "approval1")
    assert (len(FakeEngine.sent), person._total()) == (1, 90)


def test_a_film_with_paid_lips_never_buys_them_again(
    studio: Any,  # noqa: F811
    session: Any,
    tmp_path: Path,
    allowed: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pipe, start, approve = studio
    job_id = start(set_up(tmp_path)).job_id
    spend_file(allowed, job_id, **PLENTY)

    _stops_after_the_lips(approve, job_id, monkeypatch)

    # Meanwhile another film of this client is approved and the planner has a new version.
    paid_plan = _paid_plan(pipe, job_id)
    _another_film_is_approved(session, session.get(Job, job_id), _starts(paid_plan))
    asked = _a_new_planner(pipe, monkeypatch, paid_plan)
    try:
        report = pipe.resume(job_id)
    finally:  # money first, whatever the checks say about the film
        assert (len(FakeEngine.sent), person._total()) == (1, 90)
    assert report.status == "waiting_approval" and report.approvals["approval2"], report.errors
    assert _seconds(pipe, report) == appearances_in(paid_plan, 1000.0) and asked == []
    assert report.qc["edit"]["overall"] == report.qc["proxy_technical"]["overall"] == "pass"

    # The owner looks at the preview and wants other pictures: only the pictures are new.
    before, film = _pictures(pipe, report), person.film
    new = {"0xC03030": "0x806020", "0x3030C0": "0x208080", "0xD0D0D0": "0x404040"}
    monkeypatch.setattr(
        person, "film", lambda path, frames, colour: film(path, frames, new[colour])
    )
    _new_version(pipe, "pixabay_stock")  # the stand-in has no clip numbers that could be refused
    report = pipe.resume(job_id, retry_edit=True)
    assert report.status == "waiting_approval" and report.approvals["approval2"], report.errors
    assert not before & _pictures(pipe, report)
    assert (len(FakeEngine.sent), person._total()) == (1, 90)
    assert _seconds(pipe, report) == appearances_in(paid_plan, 1000.0) and asked == []

    report = approve(job_id, "approval2")
    assert report.outputs["master"] and report.outputs["vertical"], report.errors
    assert report.qc["policy"]["publishing_blocked"] is False, report.qc["policy"]
    assert (len(FakeEngine.sent), person._total()) == (1, 90)


def test_a_fault_in_the_paid_plan_is_the_owners_decision(
    studio: Any,  # noqa: F811
    session: Any,
    tmp_path: Path,
    allowed: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pipe, start, approve = studio
    job_id = start(set_up(tmp_path)).job_id
    spend_file(allowed, job_id, **PLENTY)
    _stops_after_the_lips(approve, job_id, monkeypatch)

    # The plan the lips were made for is found to be wrong, and a right one needs other seconds.
    monkeypatch.setattr("vp.pipeline.planned_share", lambda *_: 0.34)
    asked = _a_new_planner(pipe, monkeypatch, _paid_plan(pipe, job_id))
    with pytest.raises(PipelineFailure) as told:
        pipe.resume(job_id)
    assert asked and told.value.failure_type == FailureType.POLICY_BLOCKED
    for part in (
        "own words only 34%",
        "count 90 cents",
        "up to 90 cents more",
        "the owner's decision",
    ):
        assert part in told.value.message, told.value.message
    assert (len(FakeEngine.sent), person._total()) == (1, 90)
    assert session.get(Job, job_id).state == "failed", "it can still go on"


def test_the_presenter_itself_refuses_other_lips_for_the_same_video(
    make: Any,  # noqa: F811
    allowed: Path,  # noqa: F811
    session: Any,
    tmp_path: Path,
) -> None:
    """The last line, when nobody noted the plan: the ledger knows what was sent."""
    spend_file(allowed, "job", **PLENTY)
    make()
    make()  # the same seconds again are only fetched
    assert (len(FakeEngine.sent), person._total()) == (1, 90)
    [sent] = lips_sent(session, "job")
    assert sent == FakeEngine.sent[0]

    state = tmp_path / "state"
    other = {"identity": "f" * 64, "highest_cost_cents": 70}
    with pytest.raises(PipelineFailure, match=r"count 90 cents.* up to 70 cents"):
        refuse_other_lips(session, "job", [other], state)
    # A long film with two jobs of which one was sent goes on with the second.
    refuse_other_lips(session, "job", [{**other, "identity": sent}, other], state)
    # What the engine refused never left this PC, and what was given back is not paid.
    entry = session.query(LedgerEntry).one()
    entry.state = "SUBMITTED"
    (state / sent / "invoked.json").unlink()
    refuse_other_lips(session, "job", [other], state)
    (state / sent).rename(state / "gone")  # now nobody knows whether it was sent
    with pytest.raises(PipelineFailure, match="already sent"):
        refuse_other_lips(session, "job", [other], state)
    entry.state, entry.settled_minor = "SETTLED", 40
    with pytest.raises(PipelineFailure, match="count 40 cents"):
        refuse_other_lips(session, "job", [other], state)
    for state_now, cents in (("SETTLED", 0), ("RELEASED", 0)):
        entry.state, entry.settled_minor = state_now, cents
        session.flush()
        assert lips_sent(session, "job") == {}
