"""The owner's "run the test" in a chat starts a test video, and the record says so.

Decision 19 (28 Dec 2026). A lead writes the yes down, so what matters is that
the record never passes it off as the owner's typing, and that no limit moves.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from typer.testing import CliRunner

from test_test_videos_run_without_stops import _approve, _profile_file, _reserve, _run
from vp.cli import app
from vp.failures import PipelineFailure
from vp.ledger import shared

WORDS = "Ok, run the test"


def _ago(**kw: float) -> str:
    return (datetime.now(UTC) - timedelta(**kw)).isoformat()


def _clock(changes: dict[str, Any]) -> dict[str, Any]:
    """A distance in a list of cases becomes a time now, when the test runs.

    The list itself is read when the tests are collected, and a full run takes longer
    than an hour: "in one hour", worked out there, is in the past when its turn comes.
    """
    now = datetime.now(UTC)
    return {
        key: (now + value).isoformat() if isinstance(value, timedelta) else value
        for key, value in changes.items()
    }


def _chat(**changes: Any) -> dict[str, Any]:
    given = {
        "amount_minor": 120,
        "words": WORDS,
        "said_at": _ago(minutes=5),
        "recorded_by": "Platform lead",
        "video_cap_minor": 300,
    }
    return shared.record_chat_yes(**(given | changes))


def _command(*extra: str) -> Any:
    return CliRunner().invoke(app, ["spend", "test-budget", *extra])


@pytest.fixture(autouse=True)
def _record() -> None:
    shared.init(by="Test Person")


def test_the_record_says_it_came_from_the_chat() -> None:
    said = _ago(minutes=5)
    result = _command(
        *("--amount", "1.20", "--chat-words", WORDS),
        *("--chat-time", said, "--recorded-by", "Platform lead"),
    )
    assert result.exit_code == 0, result.output
    state = shared.test_budget()
    assert state is not None
    assert state["amount_minor"] == 120
    assert state["approved_by"] == "the owner, in the chat", "no name was given, so none is kept"
    assert state["chat"]["words"] == WORDS
    assert state["chat"]["recorded_by"] == "Platform lead"
    kept = datetime.fromisoformat(state["chat"]["said_at"])
    assert abs(kept - datetime.fromisoformat(said)) < timedelta(seconds=1)
    shown = _command().output
    assert WORDS in shown and "written down by Platform lead" in shown


def test_it_starts_a_test_video_and_the_spend_file_is_truthful(tmp_path: Any) -> None:
    _chat()
    result = _run(tmp_path, _profile_file(tmp_path, test_run=True))
    assert result.status == "delivered", result.message
    spend = json.loads(
        (tmp_path / "work" / "run_approvals" / "job_test.json").read_text(encoding="utf-8")
    )
    assert spend["max_budget_minor"] == 120
    assert spend["confirmed_with"] == "test-budget-chat"
    assert spend["tty"] is False, "nobody typed this in a terminal"
    assert spend["owner_message"]["words"] == WORDS


def test_a_typed_amount_is_recorded_as_before(tmp_path: Any) -> None:
    _approve(120)
    _run(tmp_path, _profile_file(tmp_path, test_run=True))
    spend = json.loads(
        (tmp_path / "work" / "run_approvals" / "job_test.json").read_text(encoding="utf-8")
    )
    assert (spend["confirmed_with"], spend["tty"]) == ("test-budget", True)
    assert "owner_message" not in spend


def test_a_real_video_gets_nothing_from_a_yes_in_the_chat(tmp_path: Any) -> None:
    _chat()
    with pytest.raises(AssertionError, match="it asked"):
        _run(tmp_path, _profile_file(tmp_path))  # not a test video: it asks as always


@pytest.mark.parametrize(
    ("changes", "why"),
    [
        ({"words": "looks good"}, "run the test"),
        ({"words": ""}, "run the test"),
        ({"recorded_by": " "}, "who wrote"),
        ({"amount_minor": 0}, "more than nothing"),
        ({"amount_minor": 301}, "limit for one video"),
        ({"said_at": "yesterday"}, "not clear"),
        ({"said_at": "2026-12-28T21:40:00"}, "time zone"),
        ({"said_at": timedelta(hours=1)}, "future"),
        ({"said_at": timedelta(hours=-25)}, "older than 24 hours"),
    ],
)
def test_an_unclear_or_too_large_yes_is_refused(changes: dict[str, Any], why: str) -> None:
    with pytest.raises(ValueError, match=why):
        _chat(**_clock(changes))
    assert shared.test_budget() is None, "nothing was approved"


def test_it_ends_24_hours_after_the_message_not_after_the_writing() -> None:
    state = _chat(said_at=_ago(hours=20))
    left = datetime.fromisoformat(state["expires_at"]) - datetime.now(UTC)
    assert timedelta(hours=3, minutes=58) < left < timedelta(hours=4, minutes=1)


def test_one_message_is_one_yes() -> None:
    said = _ago(minutes=5)
    _chat(said_at=said)
    shared.register_test_run("job_a")
    _reserve("job_a", 120)
    with pytest.raises(ValueError, match="already used"):
        _chat(said_at=said)
    assert _chat(said_at=_ago(minutes=1))["left_minor"] == 120, "a new message is a new yes"


def test_an_amount_with_enough_room_stays_in_force() -> None:
    _approve(200)
    with pytest.raises(ValueError, match="already approved"):
        _chat()
    state = shared.test_budget()
    assert state is not None and state["approved_by"] == "Test Person"


def test_money_set_aside_for_the_person_is_never_replaced() -> None:
    shared.approve_test_budget(amount_minor=100, by="Test Person", presenter_minor=80)
    with pytest.raises(ValueError, match="only the owner replaces it"):
        _chat()


def test_all_test_videos_together_stop_at_ten_dollars() -> None:
    _approve(1000)
    shared.register_test_run("job_a")
    for day in range(3):  # the day's limit is another matter; this counts across days
        shared.reserve(
            entry_key=f"e{day}",
            job_id="job_a",
            provider_id="elevenlabs",
            amount_minor=300,
            daily_cap_minor=5000,
        )
    with sqlite3.connect(shared.path()) as conn:
        conn.execute("UPDATE test_budget SET expires_at = '2020-01-01T00:00:00+00:00'")
    with pytest.raises(ValueError, match="does not fit"):
        _chat()
    assert _chat(amount_minor=100)["left_minor"] == 100


def test_the_days_limit_still_stops_it() -> None:
    _reserve("job_ordinary", 350)
    _chat()
    shared.register_test_run("job_a")
    with pytest.raises(PipelineFailure):
        _reserve("job_a", 60)


@pytest.mark.parametrize(
    "extra", [("--by", "Test Person"), ("--presenter", "1.00"), ("--hours", "240")]
)
def test_a_lead_cannot_add_what_only_the_owner_types(extra: tuple[str, str]) -> None:
    result = _command(
        *("--amount", "1.20", "--chat-words", WORDS, "--chat-time", _ago(minutes=5)),
        *("--recorded-by", "Platform lead", *extra),
    )
    assert result.exit_code == 1
    assert shared.test_budget() is None


def test_a_typed_amount_afterwards_is_the_owners_own_again() -> None:
    _chat()
    _approve(200)
    state = shared.test_budget()
    assert state is not None
    assert (state["approved_by"], state["chat"]) == ("Test Person", None)


def test_a_record_from_before_this_change_still_answers_and_takes_a_yes() -> None:
    _approve(50)
    with sqlite3.connect(shared.path()) as conn:
        conn.execute("ALTER TABLE test_budget DROP COLUMN chat_yes_id")
    state = shared.test_budget()
    assert state is not None and state["chat"] is None
    assert _chat()["chat"]["words"] == WORDS
