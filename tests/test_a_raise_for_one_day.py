"""The owner may allow more spending for one day, and only for that day.

The owner's decision of 28 Dec 2026 ("Daily limit, exceptions"). What matters is that the
raise is in the one shared record, ends by itself, and moves no other limit.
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
WORDS = "Ok, you can use $7.50 today in all."
NOON = datetime(2026, 12, 30, 12, 0, tzinfo=UTC)
TODAY, TOMORROW = "2026-12-30", "2026-12-31"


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


def _raise(**changes: Any) -> dict[str, Any]:
    given: dict[str, Any] = {
        "cap_minor": 750,
        "words": WORDS,
        "said_at": (NOON - timedelta(minutes=5)).isoformat(),
        "recorded_by": "Platform lead",
        "normal_minor": NORMAL,
    }
    return shared.record_day_raise(**(given | changes))


def _pay(key: str, cents: int, job: str = "job_a") -> int:
    return shared.reserve(
        entry_key=key,
        job_id=job,
        provider_id="openrouter",
        amount_minor=cents,
        daily_cap_minor=NORMAL,
    )


def test_the_day_may_cost_more_and_not_a_cent_beyond() -> None:
    _pay("one", 400)
    _raise()
    assert _pay("two", 350) == 750
    with pytest.raises(PipelineFailure, match="750 \\+ 1 > 750"):
        _pay("three", 1)
    assert shared.kill_switch_enabled(), "the raised limit stops everybody, as the normal one"


def test_the_next_day_has_the_normal_limit_again(monkeypatch: pytest.MonkeyPatch) -> None:
    _raise()
    monkeypatch.setattr(_Clock, "at", datetime(2026, 12, 31, 0, 0, tzinfo=UTC))
    assert shared.status(NORMAL, 300)["cap_minor"] == NORMAL
    _pay("one", 400)
    with pytest.raises(PipelineFailure, match="400 \\+ 1 > 400"):
        _pay("two", 1)


def test_money_kept_from_the_raised_day_has_to_fit_the_normal_one(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _raise()
    _pay("one", 500)
    monkeypatch.setattr(_Clock, "at", NOON + timedelta(days=1))
    with pytest.raises(PipelineFailure, match="0 \\+ 500 > 400"):
        shared.mark_submitted("one", daily_cap_minor=NORMAL)


def test_a_reservation_of_yesterday_is_sent_within_the_raise(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _pay("one", 300)
    monkeypatch.setattr(_Clock, "at", NOON + timedelta(days=1))
    _raise(said_at=(NOON + timedelta(days=1)).isoformat())
    _pay("two", 300)
    assert shared.mark_submitted("one", daily_cap_minor=NORMAL) == 600


def test_it_can_be_given_for_the_next_day(monkeypatch: pytest.MonkeyPatch) -> None:
    _raise(words="Tomorrow $7.50 please", day=TOMORROW)
    assert shared.daily_cap_today(NORMAL) == NORMAL
    monkeypatch.setattr(_Clock, "at", NOON + timedelta(days=1))
    assert shared.daily_cap_today(NORMAL) == 750


@pytest.mark.parametrize(
    ("changes", "why"),
    [
        ({"words": "Run the test, at most $7.50"}, "about the day"),
        ({"words": "You can use more today"}, "does not stand"),
        ({"cap_minor": 800}, "does not stand"),
        ({"cap_minor": 400, "words": "$4 today"}, "already"),
        ({"cap_minor": 7500, "words": "$75 today"}, "at most"),
        ({"recorded_by": " "}, "who wrote"),
        ({"day": "2027-01-05"}, "or the next one"),
        ({"day": "2026-12-29"}, "or the next one"),
        ({"said_at": "2026-12-30T11:00:00"}, "time zone"),
        ({"said_at": (NOON + timedelta(hours=1)).isoformat()}, "future"),
        ({"said_at": (NOON - timedelta(hours=13)).isoformat()}, "is over"),
    ],
)
def test_what_is_not_the_owners_clear_word_raises_nothing(
    changes: dict[str, Any], why: str
) -> None:
    with pytest.raises(ValueError, match=why):
        _raise(**changes)
    assert shared.daily_cap_today(NORMAL) == NORMAL


def test_one_message_counts_once_and_the_newest_holds() -> None:
    _raise()
    with pytest.raises(ValueError, match="already used"):
        _raise(cap_minor=750, words="$7.50 today again")
    _raise(cap_minor=600, words="No, only $6 today", said_at=NOON.isoformat())
    assert shared.daily_cap_today(NORMAL) == 600
    with sqlite3.connect(shared.path()) as conn:
        assert conn.execute("SELECT COUNT(*) FROM day_raise").fetchone() == (2,), "both are kept"


def test_the_other_limits_do_not_move(tmp_path) -> None:
    """A raised day still stops one video at $3.00, and test videos at the owner's amount."""
    _raise()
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
            # The second video passes $4.00: the job's own database must know the raise too.
            _reserve_in_session(session, ledger, "job_b", 300)
    finally:
        engine.dispose()
    shared.approve_test_budget(amount_minor=20, by="Test Person")
    shared.register_test_run("job_test")
    with pytest.raises(PipelineFailure, match="test videos have 20 cents left"):
        _pay("test", 21, job="job_test")


def test_a_kill_switch_that_is_on_stays_on() -> None:
    _pay("one", 400)
    with pytest.raises(PipelineFailure):
        _pay("two", 1)
    _raise()
    assert shared.kill_switch_enabled()


def test_asking_never_makes_a_table() -> None:
    assert shared.daily_cap_today(NORMAL) == NORMAL
    assert shared.status(NORMAL, 300)["raised"] is None
    _pay("one", 1)
    with sqlite3.connect(shared.path()) as conn:
        assert not conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'day_raise'").fetchall()


def test_the_command_says_from_when_to_when() -> None:
    run = CliRunner().invoke
    given = ["--chat-words", WORDS, "--chat-time", NOON.isoformat(), "--recorded-by", "Lead"]
    done = run(app, ["spend", "raise-day", "--to", "7.50", *given])
    assert done.exit_code == 0, done.output
    assert "$7.50 in all from 30 Dec 05:00 to 31 Dec 05:00 Pakistan time" in done.output
    assert "Then $4.00 a day holds again" in done.output
    shown = run(app, ["spend", "status"]).output
    assert "Daily cap:        $7.50" in shown and WORDS in shown
    refused = run(app, ["spend", "raise-day", "--to", "9", *given])
    assert refused.exit_code == 1 and "Not raised" in refused.output
