"""The owner approves one total amount for test videos, and it really holds.

A test video runs through without waiting at approval 1 and 2 (the owner's
decision of 28 Dec), so nobody is watching while it spends. The amount the owner
approves beforehand is what stands in its way, and it is checked inside the same
locked transaction as the reservation itself. An ordinary run is untouched: no
amount, no marking, nothing changes for it.
"""

from __future__ import annotations

import sqlite3
from typing import Any

import pytest

from vp.failures import PipelineFailure
from vp.ledger import shared

CAP = 400  # the day's shared limit, in cents


def _approve(amount: int = 200, by: str = "Test Person", hours: int = 24) -> dict[str, Any]:
    shared.init(by=by)
    return shared.approve_test_budget(amount_minor=amount, by=by, hours=hours)


def _reserve(job_id: str, amount: int, entry_key: str = "") -> int:
    return shared.reserve(
        entry_key=entry_key or f"entry_{job_id}_{amount}",
        job_id=job_id,
        provider_id="elevenlabs",
        amount_minor=amount,
        daily_cap_minor=CAP,
    )


# --- the owner's yes ----------------------------------------------------------


def test_nothing_runs_as_a_test_until_the_owner_approves_an_amount() -> None:
    shared.init(by="Test Person")
    assert shared.test_budget() is None
    assert "no amount is approved" in shared.test_run_problem("job_one")
    with pytest.raises(PipelineFailure, match="no amount is approved"):
        shared.register_test_run("job_one")
    assert shared.is_test_run("job_one") is False


def test_the_amount_needs_a_real_name() -> None:
    shared.init(by="Test Person")
    for name in ("", "   ", "owner", "the wrapper"):
        with pytest.raises(ValueError):
            shared.approve_test_budget(amount_minor=200, by=name)
    assert shared.test_budget() is None


def test_an_amount_of_nothing_is_not_an_approval() -> None:
    shared.init(by="Test Person")
    for amount in (0, -50):
        with pytest.raises(ValueError, match="more than nothing"):
            shared.approve_test_budget(amount_minor=amount, by="Test Person")


def test_the_owners_yes_is_written_down_with_the_name_and_a_time() -> None:
    written = _approve(250)
    state = shared.test_budget()
    assert state is not None
    assert (state["amount_minor"], state["approved_by"]) == (250, "Test Person")
    assert state["spent_minor"] == 0 and state["left_minor"] == 250
    assert state["expired"] is False
    assert written["expires_at"] == state["expires_at"]


# --- the amount is a real cap ---------------------------------------------------


def test_a_test_video_may_spend_up_to_the_amount() -> None:
    _approve(200)
    shared.register_test_run("job_test")
    assert _reserve("job_test", 120) == 120
    state = shared.test_budget()
    assert state is not None
    assert (state["spent_minor"], state["left_minor"]) == (120, 80)


def test_a_test_video_is_refused_the_call_that_would_pass_the_amount() -> None:
    _approve(200)
    shared.register_test_run("job_test")
    _reserve("job_test", 150)

    with pytest.raises(PipelineFailure, match="50 cents left") as caught:
        _reserve("job_test", 60)

    assert caught.value.failure_type.value == "BUDGET_BLOCKED"
    state = shared.test_budget()
    assert state is not None
    assert state["spent_minor"] == 150, "the refused call is not counted"
    assert shared.status(CAP, CAP)["total_minor"] == 150


def test_running_out_of_test_money_does_not_stop_everybody_else() -> None:
    """The day's limit turns the kill switch on; this must not."""
    _approve(100)
    shared.register_test_run("job_test")
    _reserve("job_test", 100)
    with pytest.raises(PipelineFailure):
        _reserve("job_test", 50)
    assert shared.kill_switch_enabled() is False
    assert _reserve("job_ordinary", 50) == 150, "an ordinary run carries on"


def test_several_test_videos_share_the_one_amount() -> None:
    _approve(200)
    for job in ("job_one", "job_two", "job_three"):
        shared.register_test_run(job)
    _reserve("job_one", 90)
    _reserve("job_two", 90)
    with pytest.raises(PipelineFailure, match="20 cents left"):
        _reserve("job_three", 90)
    state = shared.test_budget()
    assert state is not None
    assert (state["spent_minor"], state["test_runs"]) == (180, 3)


def test_money_given_back_is_free_for_the_next_test_video() -> None:
    _approve(200)
    shared.register_test_run("job_test")
    _reserve("job_test", 150, entry_key="entry_one")
    shared.release("entry_one", by="Test Person", reason="not sent")
    assert shared.test_budget()["spent_minor"] == 0  # type: ignore[index]
    assert _reserve("job_test", 150, entry_key="entry_two") == 150


# --- the yes runs out ------------------------------------------------------------


def test_an_amount_that_has_run_out_starts_nothing_new() -> None:
    _approve(200, hours=-1)  # already past
    state = shared.test_budget()
    assert state is not None and state["expired"] is True
    assert "ran out at" in shared.test_run_problem("job_test")
    with pytest.raises(PipelineFailure, match="ran out at"):
        shared.register_test_run("job_test")


def test_a_job_stops_being_a_test_when_the_yes_runs_out() -> None:
    """Otherwise a job registered yesterday would still skip today's approvals."""
    _approve(200)
    shared.register_test_run("job_test")
    assert shared.is_test_run("job_test") is True

    _approve(200, hours=-1)
    assert shared.is_test_run("job_test") is False


def test_a_used_up_amount_stops_the_skipping_too() -> None:
    _approve(100)
    shared.register_test_run("job_test")
    _reserve("job_test", 100)
    assert shared.is_test_run("job_test") is False


def test_a_new_yes_starts_the_counting_again() -> None:
    _approve(100)
    shared.register_test_run("job_test")
    _reserve("job_test", 100)
    assert shared.test_budget()["left_minor"] == 0  # type: ignore[index]

    written = _approve(300, by="Test Person")
    assert written["replaced"] == {"amount_minor": 100, "by": "Test Person"}
    state = shared.test_budget()
    assert state is not None
    assert (state["spent_minor"], state["left_minor"], state["test_runs"]) == (0, 300, 0)
    assert shared.is_test_run("job_test") is False, "the old job is not under the new yes"


# --- an ordinary run is untouched --------------------------------------------------


def test_an_ordinary_job_never_becomes_a_test() -> None:
    _approve(200)
    assert shared.is_test_run("job_ordinary") is False
    assert _reserve("job_ordinary", 350) == 350, "it answers to the day's limit, not the amount"
    state = shared.test_budget()
    assert state is not None
    assert state["spent_minor"] == 0, "an ordinary run does not eat the test amount"


def test_an_ordinary_job_is_refused_only_by_the_days_limit() -> None:
    shared.init(by="Test Person")  # no test amount at all
    assert _reserve("job_ordinary", 390) == 390
    with pytest.raises(PipelineFailure, match="daily spend cap"):
        _reserve("job_ordinary", 50)


def test_a_record_written_before_test_videos_existed_still_works() -> None:
    """An older record has no test tables; they are made when first needed."""
    shared.init(by="Test Person")
    with sqlite3.connect(shared.path()) as conn:
        conn.execute("DROP TABLE IF EXISTS test_budget")
        conn.execute("DROP TABLE IF EXISTS test_runs")
    assert shared.test_budget() is None
    assert shared.is_test_run("job_test") is False
    assert _reserve("job_ordinary", 100) == 100
    assert shared.approve_test_budget(amount_minor=200, by="Test Person")["amount_minor"] == 200


# --- the gates: a test video runs through, a real video does not ------------------


def _paid_real_job(session: Any) -> Any:
    """A job that looks exactly like a paid, real-provider run."""
    from vp.db.models import Job, LedgerEntry
    from vp.ids import new_id

    job = Job(
        id=new_id("job"),
        tenant_id="t",
        format="long_form",
        stack_profile="ollama_cloud_elevenlabs_pixabay",
    )
    session.add(job)
    session.flush()
    session.add(
        LedgerEntry(
            id=new_id("led"),
            tenant_id="t",
            job_id=job.id,
            provider_id="elevenlabs",
            idempotency_key=new_id("idem"),
            state="SETTLED",
            estimated_minor=29,
            reserved_minor=0,
            settled_minor=29,
        )
    )
    session.flush()
    return job


def test_a_real_video_still_waits_for_a_person(session: Any, monkeypatch: Any) -> None:
    """The whole point of the limit: nothing here may loosen a real video."""
    from vp.pipeline import _refuse_auto_approve_on_real_job

    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    _approve(500)  # an approved amount exists, but this job is not a test video
    job = _paid_real_job(session)

    with pytest.raises(PipelineFailure, match="automatic approval is not allowed"):
        _refuse_auto_approve_on_real_job(session, job)


def test_a_marked_test_video_runs_through(session: Any, monkeypatch: Any) -> None:
    from vp.pipeline import _refuse_auto_approve_on_real_job

    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    _approve(500)
    job = _paid_real_job(session)
    shared.register_test_run(job.id)

    _refuse_auto_approve_on_real_job(session, job)  # no error: it may run on


def test_the_mark_dies_with_the_owners_yes(session: Any, monkeypatch: Any) -> None:
    """A job registered under an amount that has run out waits for a person again."""
    from vp.pipeline import _refuse_auto_approve_on_real_job

    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    _approve(500)
    job = _paid_real_job(session)
    shared.register_test_run(job.id)
    _approve(500, hours=-1)

    with pytest.raises(PipelineFailure, match="automatic approval is not allowed"):
        _refuse_auto_approve_on_real_job(session, job)


def test_the_approval_record_says_it_was_a_test_video(session: Any, monkeypatch: Any) -> None:
    """Never a person's name, and the note says what it really was."""
    from vp.pipeline import _automatic_note

    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    _approve(500)
    job = _paid_real_job(session)
    assert _automatic_note(session, job) == "offline test"
    shared.register_test_run(job.id)
    assert _automatic_note(session, job) == "test video, never publishable"


def test_a_test_video_can_never_be_published(session: Any) -> None:
    """`require_owner_approvals_for_publish` sees an automatic approval, not an owner."""
    from vp.approvals import (
        AUTOMATIC_TEST,
        ApprovalError,
        create_approval,
        decide,
        require_owner_approvals_for_publish,
    )

    _approve(500)
    job = _paid_real_job(session)
    shared.register_test_run(job.id)
    for kind in ("approval1", "approval2"):
        row = create_approval(session, tenant_id="t", job_id=job.id, kind=kind, bundle={"k": kind})
        decide(
            session,
            approval_id=row.id,
            decision="approved",
            decided_by="cli:auto",
            approver_role=AUTOMATIC_TEST,
            notes=f"{kind} approved automatically (test video, never publishable)",
            bundle_hash=row.required_config_hash,
        )
    session.flush()

    with pytest.raises(ApprovalError, match="both approvals must be the owner"):
        require_owner_approvals_for_publish(session, job.id)
