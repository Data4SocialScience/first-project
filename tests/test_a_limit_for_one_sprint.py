"""The spend limit holds for one sprint, however many days it lasts.

The owner, 1 Jan 2027: "Now the rule is $4 per sprint. Disregard of the day." What matters is
that no clock and no lead gives the money back, that nothing paid in the sprint is missed, and
that without a sprint the limit for the day holds as before.
"""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from typer.testing import CliRunner

from test_shared_daily_cap import _reserve as _reserve_in_session
from test_shared_daily_cap import _session_db, _targets
from vp.cli import app
from vp.db.models import Job
from vp.db.session import session_scope
from vp.failures import PipelineFailure
from vp.ledger import shared
from vp.ledger.service import LedgerService

NORMAL = 400
WORDS = "Now the rule is $4 per sprint. Disregard of the day."
NEXT = "Start the next sprint"
NOON = datetime(2026, 12, 30, 12, 0, tzinfo=UTC)


class _Clock(datetime):
    at = NOON

    @classmethod
    def now(cls, tz: Any = None) -> datetime:
        return cls.at.astimezone(tz)


@pytest.fixture(autouse=True)
def _record(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(_Clock, "at", NOON)
    monkeypatch.setattr(shared, "datetime", _Clock)
    shared.init(by="Test Person")


def _later(**how: float) -> None:
    _Clock.at += timedelta(**how)


def _begin(words: str = WORDS, **changes: Any) -> dict[str, Any]:
    given = {"words": words, "said_at": _Clock.at.isoformat(), "recorded_by": "Coordinator"}
    return shared.begin_sprint(**(given | changes))


def _reserve(key: str, cents: int, job: str = "job_a") -> int:
    return shared.reserve(
        entry_key=key,
        job_id=job,
        provider_id="openrouter",
        amount_minor=cents,
        daily_cap_minor=NORMAL,
    )


def _send(key: str, **how: bool) -> int:
    return shared.mark_submitted(key, daily_cap_minor=NORMAL, **how)


def _pay(key: str, cents: int) -> int:
    _reserve(key, cents)
    total = _send(key)
    shared.update(key, "SETTLED", cents)
    return total


def _spent() -> int:
    return int(shared.status(NORMAL, 300)["total_minor"])


def test_a_new_day_gives_no_new_money() -> None:
    _begin()
    _pay("one", 250)
    _later(days=3)
    assert _pay("two", 150) == 400
    _later(days=1)
    with pytest.raises(PipelineFailure, match="400 \\+ 1 > 400 minor, sprint 1"):
        _pay("three", 1)
    status = shared.status(NORMAL, 300)
    assert status["kill_switch"] and status["kill_reason"] == "limit $4.00 of sprint 1 reached"


def test_without_a_sprint_the_day_counts_as_before() -> None:
    _pay("one", 400)
    _later(days=1)
    assert _pay("two", 400) == 400
    assert shared.status(NORMAL, 300)["sprint"] is None


def test_a_sprint_begins_at_nothing_and_with_the_owners_message() -> None:
    _pay("long before", 380)
    _later(minutes=10)
    said = _Clock.at
    _later(minutes=2)
    _pay("after the message, before anybody wrote it down", 17)
    _later(hours=3)
    assert _begin(said_at=said.isoformat())["number"] == 1
    assert _spent() == 17, "the video that began in between belongs to the sprint"


def test_only_the_owners_next_message_begins_the_next_one() -> None:
    _begin()
    _pay("one", 400)
    _later(days=2)
    assert _spent() == 400
    assert _begin(NEXT)["number"] == 2
    assert _spent() == 0 and _pay("two", 400) == 400


def test_an_old_call_that_is_settled_later_makes_no_room() -> None:
    _reserve("old", 200)
    _send("old")
    _later(minutes=1)
    _begin()
    _pay("new", 100)
    shared.update("old", "SETTLED", 50)
    assert _spent() == 100, "cheaper than booked: nothing comes back into this sprint"
    shared.update("old", "SETTLED", 230)
    assert _spent() == 130, "dearer than booked: the difference counts now"


def test_what_was_reserved_before_and_never_sent_counts_and_must_fit() -> None:
    _reserve("waiting", 300)
    _later(minutes=1)
    _begin()
    assert _spent() == 300
    assert [r["entry_key"] for r in shared.status(NORMAL, 300)["reserved_unsent"]] == ["waiting"]
    with pytest.raises(PipelineFailure, match="300 \\+ 101 > 400"):
        _reserve("new", 101)
    assert _send("waiting") == 300, "sent once, counted once"


def test_too_many_old_reservations_cannot_be_sent_past_the_limit() -> None:
    _reserve("one", 300)
    _later(days=1)
    _reserve("two", 300)
    _later(minutes=1)
    _begin()
    with pytest.raises(PipelineFailure, match="300 \\+ 300 > 400 minor, sprint 1"):
        _send("one")
    assert shared.kill_switch_enabled()


def test_an_attempt_that_stopped_before_the_sprint_counts_when_it_is_sent() -> None:
    _reserve("one", 90)
    _send("one")  # written down as sent, then the program stopped before anything left
    _later(minutes=1)
    _begin()
    assert _spent() == 0
    assert _send("one", sending_now=True) == 90 and _spent() == 90


def test_a_reservation_given_back_can_be_counted_again() -> None:
    _begin()
    _reserve("one", 400)
    assert shared.release("one", by="Test", reason="never sent")["total_minor"] == 0
    assert _reserve("one", 400) == 400


@pytest.mark.parametrize(
    ("changes", "why"),
    [
        ({"words": "Start test video 4"}, "speak of a sprint"),
        ({"recorded_by": " "}, "who wrote"),
        ({"said_at": "2026-12-30T11:00:00"}, "time zone"),
        ({"said_at": (NOON + timedelta(hours=1)).isoformat()}, "future"),
        ({"said_at": (NOON - timedelta(hours=25)).isoformat()}, "older than"),
    ],
)
def test_what_is_not_the_owners_clear_word_begins_nothing(
    changes: dict[str, Any], why: str
) -> None:
    with pytest.raises(ValueError, match=why):
        _begin(**changes)
    assert shared.sprint_now() is None


def test_talking_about_the_sprint_does_not_begin_another() -> None:
    _begin()
    _later(hours=1)
    with pytest.raises(ValueError, match="new sprint"):
        _begin("How much is left in this sprint?")
    with pytest.raises(ValueError, match="not newer"):
        _begin(NEXT, said_at=NOON.isoformat())
    now = shared.sprint_now()
    assert now is not None and now["number"] == 1


def test_a_raise_is_for_this_sprint_only() -> None:
    _begin()
    _later(hours=1)
    given = {"recorded_by": "Coordinator", "normal_minor": NORMAL}
    said = _Clock.at.isoformat()
    with pytest.raises(ValueError, match="raise-sprint"):
        shared.record_day_raise(cap_minor=750, words="$7.50 today", said_at=said, **given)
    words = "The limit for this sprint may go up to $6"
    with pytest.raises(ValueError, match="does not stand"):
        shared.record_sprint_raise(cap_minor=700, words=words, said_at=said, **given)
    early = (NOON - timedelta(minutes=1)).isoformat()
    with pytest.raises(ValueError, match="before sprint 1"):
        shared.record_sprint_raise(cap_minor=600, words=words, said_at=early, **given)
    shared.record_sprint_raise(cap_minor=600, words=words, said_at=said, **given)
    _later(days=2)
    assert _pay("one", 600) == 600
    _begin(NEXT)
    assert shared.daily_cap_today(NORMAL) == NORMAL
    with pytest.raises(PipelineFailure, match="0 \\+ 401 > 400"):
        _reserve("two", 401)


def test_a_raise_needs_a_sprint() -> None:
    with pytest.raises(ValueError, match="no sprint has begun"):
        shared.record_sprint_raise(
            cap_minor=600,
            words="$6 for the sprint",
            said_at=NOON.isoformat(),
            recorded_by="Coordinator",
            normal_minor=NORMAL,
        )


def test_the_other_limits_do_not_move(tmp_path) -> None:
    """One video still ends at $3.00, test videos at the owner's amount, and the switch stays."""
    _begin()
    engine = _session_db(tmp_path, "one")
    try:
        with session_scope(engine) as session:
            for job in ("job_a", "job_b"):
                session.add(Job(id=job, tenant_id="tenant_default", format="long_form"))
            session.flush()
            ledger = LedgerService(session, _targets())
            _reserve_in_session(session, ledger, "job_a", 300)
            with pytest.raises(PipelineFailure, match="per-job cap"):
                _reserve_in_session(session, ledger, "job_a", 1)
            _later(minutes=1)
            with pytest.raises(PipelineFailure, match="300 \\+ 101 > 400 minor, sprint 1"):
                _reserve_in_session(session, ledger, "job_b", 101)
    finally:
        engine.dispose()
    _begin(NEXT)
    assert shared.kill_switch_enabled(), "a new sprint does not turn the kill switch off"
    shared.set_kill_switch(False, reason="looked at", by="Test Person")
    shared.approve_test_budget(amount_minor=20, by="Test Person")
    shared.register_test_run("job_test")
    with pytest.raises(PipelineFailure, match="test videos have 20 cents left"):
        _reserve("test", 21, job="job_test")


def test_the_jobs_own_database_does_not_hold_a_new_sprint_back(tmp_path) -> None:
    """It counts by the day; the money of the sprint before, on the same day, is not in the way."""
    _begin()
    engine = _session_db(tmp_path, "one")
    try:
        with session_scope(engine) as session:
            for job in ("job_a", "job_b"):
                session.add(Job(id=job, tenant_id="tenant_default", format="long_form"))
            session.flush()
            ledger = LedgerService(session, _targets())
            entry = _reserve_in_session(session, ledger, "job_a", 300)
            ledger.submit(entry.id)
            _later(minutes=1)
            _begin(NEXT)
            _reserve_in_session(session, ledger, "job_b", 300)
    finally:
        engine.dispose()
    assert _spent() == 300 and not shared.kill_switch_enabled()


def test_asking_never_makes_a_table() -> None:
    assert shared.sprint_now() is None and shared.status(NORMAL, 300)["sprint"] is None
    _pay("one", 1)
    with sqlite3.connect(shared.path()) as conn:
        found = conn.execute("SELECT 1 FROM sqlite_master WHERE name LIKE 'sprint%'").fetchall()
    assert found == []


def test_the_commands_say_which_sprint_since_when_and_what_is_left() -> None:
    run = CliRunner().invoke
    said = ["--chat-time", NOON.isoformat(), "--recorded-by", "Coordinator"]
    done = run(app, ["spend", "new-sprint", "--chat-words", WORDS, *said])
    assert done.exit_code == 0, done.output
    assert "Sprint 1 counts since 30 Dec 17:00 Pakistan time" in done.output
    _pay("one", 125)
    raised = ["--to", "6", "--chat-words", "Up to $6 for this sprint", *said]
    assert run(app, ["spend", "raise-sprint", *raised]).exit_code == 0
    shown = run(app, ["spend", "status"]).output
    for text in (
        "Sprint:           1, since 30 Dec 17:00 Pakistan time",
        WORDS,
        "Spent in it:      $1.25 across 1 paid calls",
        "Sprint limit:     $6.00",
        "Left in it:       $4.75",
    ):
        assert text in shown, shown
    assert "today" not in shown.lower()
    refused = run(app, ["spend", "new-sprint", "--chat-words", "ok", *said])
    assert refused.exit_code == 1 and "No new sprint" in refused.output
