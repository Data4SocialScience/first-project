"""A yes from the chat can also carry the speaking person's part, and no limit moves.

The part is the owner's own figure. A lead writes it down, so it has to stand in the
owner's words, and the shared record counts it once for all test videos together.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from typer.testing import CliRunner

from test_a_stopped_test_video_goes_on import JOB, _read, _write
from vp.adapters.lipsync_person import RunPresenterJob
from vp.cli import app
from vp.failures import PipelineFailure
from vp.ledger import shared
from vp.session_driver import renew_test_spend_file

WORDS = (
    "Run the test: the video with Zeeshan speaking, at most $2.10, of that at most $1.00 for the "
    "speaking person. He agrees to the upload to our private storage and to another voice."
)
LIPS, VOICE = "huggingface_jobs", "elevenlabs"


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
        "amount_minor": 210,
        "presenter_minor": 100,
        "words": WORDS,
        "said_at": _ago(minutes=5),
        "recorded_by": "Platform lead",
        "video_cap_minor": 300,
    }
    return shared.record_chat_yes(**(given | changes))


def _pay(job: str, cents: int, provider: str = LIPS, key: str = "") -> None:
    shared.reserve(
        entry_key=key or f"{job}-{provider}-{cents}",
        job_id=job,
        provider_id=provider,
        amount_minor=cents,
        daily_cap_minor=400,
    )


@pytest.fixture(autouse=True)
def _record() -> None:
    shared.init(by="Test Person")


def test_the_command_writes_both_figures_down() -> None:
    result = CliRunner().invoke(
        app,
        [
            *("spend", "test-budget", "--amount", "2.10", "--presenter", "1.00"),
            *("--chat-words", WORDS, "--chat-time", _ago(minutes=5)),
            *("--recorded-by", "Platform lead"),
        ],
    )
    assert result.exit_code == 0, result.output
    state = shared.test_budget()
    assert state is not None
    assert (state["amount_minor"], state["presenter_minor"]) == (210, 100)
    assert state["approved_by"] == "the owner, in the chat"
    assert "$1.00 of that amount" in result.output


@pytest.mark.parametrize(
    ("changes", "why"),
    [
        ({"presenter_minor": 110}, "person's part, .1.10, does not stand"),
        ({"amount_minor": 200}, "whole amount, .2.00, does not stand"),
        ({"presenter_minor": 211}, "more than the whole"),
        ({"presenter_minor": 74}, "too little"),
        ({"presenter_minor": -100}, "too little"),
        ({"presenter_minor": 210}, "person's part, .2.10, does not stand"),
        ({"words": "Run the test, at most $2.10 and $1.00"}, "for the speaking person"),
        ({"words": "Run the test 1 speaking person, at most $2.10"}, "does not stand"),
        ({"words": "Run the test video 100, person speaking, $2.10"}, "does not stand"),
        ({"words": WORDS.replace("Run the test", "Good")}, "run the test"),
        ({"amount_minor": 301}, "limit for one video"),
        ({"said_at": timedelta(hours=-25)}, "older than 24 hours"),
    ],
)
def test_what_the_owner_did_not_say_is_refused(changes: dict[str, Any], why: str) -> None:
    with pytest.raises(ValueError, match=why):
        _chat(**_clock(changes))
    assert shared.test_budget() is None, "nothing was approved"


@pytest.mark.parametrize("figure", ["nonsense", "0", "-1.00"])
def test_an_unclear_figure_for_the_person_approves_nothing(figure: str) -> None:
    result = CliRunner().invoke(
        app,
        [
            *("spend", "test-budget", "--amount", "2.10", f"--presenter={figure}"),
            *("--chat-words", WORDS, "--chat-time", _ago(minutes=5), "--recorded-by", "Lead"),
        ],
    )
    assert result.exit_code == 1
    assert shared.test_budget() is None


def test_a_yes_without_a_person_gives_the_person_nothing() -> None:
    _chat(presenter_minor=0, words="run the test")
    shared.register_test_run("job_a")
    with pytest.raises(PipelineFailure, match="speaking person has 0 cents"):
        _pay("job_a", 75)
    _pay("job_a", 75, VOICE)  # everything else goes on


def test_two_videos_share_one_part_for_the_person() -> None:
    """Both spend files may say $1.00; the owner said it once."""
    _chat()
    for job in ("job_a", "job_b"):
        shared.register_test_run(job)
    _pay("job_a", 80)
    with pytest.raises(PipelineFailure, match="speaking person has 20 cents left"):
        _pay("job_b", 80)
    assert not shared.kill_switch_enabled(), "nobody else is stopped by it"
    _pay("job_b", 80, VOICE)


def test_an_ordinary_video_is_not_touched_by_the_part() -> None:
    _chat()
    _pay("job_ordinary", 150)


def test_the_same_job_is_not_counted_twice() -> None:
    _chat()
    shared.register_test_run("job_a")
    _pay("job_a", 100, key="lips")
    _pay("job_a", 100, key="lips")
    state = shared.test_budget()
    assert state is not None and state["presenter_left_minor"] == 0


@pytest.fixture
def stopped(tmp_path: Path) -> Path:
    """A video with a person that began on a yes of long ago and stopped."""
    shared.approve_test_budget(amount_minor=90, by="Test Person", presenter_minor=80, hours=-1)
    with shared._connect() as conn:  # it began while that amount was good
        shared._test_tables(conn)
        conn.execute("INSERT INTO test_runs VALUES (?, 'then', 'then')", (JOB,))
    return tmp_path


def test_a_stopped_video_before_the_lips_goes_on(stopped: Path) -> None:
    _write(stopped, presenter_max_minor=80)
    _chat()
    assert "$2.28" in renew_test_spend_file(stopped, JOB)
    now = _read(stopped)
    assert (now["max_budget_minor"], now["presenter_max_minor"]) == (18 + 210, 100)
    assert now["earlier_limits"][0]["presenter_max_minor"] == 80
    assert now["confirmed_with"] == "test-budget-chat" and now["tty"] is False


def test_lips_already_counted_stay_counted(stopped: Path) -> None:
    _write(stopped, presenter_max_minor=80, presenter_jobs={"first": 75}, spent_minor=93)
    _chat()
    shared.register_test_run("job_other")
    _pay("job_other", 76)
    renew_test_spend_file(stopped, JOB)
    now = _read(stopped)
    assert (now["max_budget_minor"], now["presenter_max_minor"]) == (93 + 134, 75 + 24)
    with pytest.raises(PipelineFailure, match="24 cents left"):
        _pay(JOB, 25, key="second")


def test_lips_settled_for_less_do_not_lower_the_new_part(stopped: Path, monkeypatch: Any) -> None:
    """The presenter step adds up the highest costs in the spend file, not what was charged."""
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(stopped))
    _chat(said_at=_ago(minutes=9))
    _pay(JOB, 75, key="first")
    shared.mark_submitted("first", daily_cap_minor=400)
    shared.update("first", "SETTLED", 40)
    with shared._connect() as conn:  # that amount has ended
        conn.execute("UPDATE test_budget SET expires_at = '2026-01-01T00:00:00+00:00'")
    _write(stopped, presenter_max_minor=80, presenter_jobs={"first": 75}, spent_minor=93)
    _chat()
    renew_test_spend_file(stopped, JOB)
    now = _read(stopped)
    assert (now["presenter_jobs"], now["spent_minor"]) == ({"first": 75}, 93), "both stay"
    assert now["presenter_max_minor"] == 75 + 100
    job: Any = SimpleNamespace(run_id=JOB, identity="second")
    assert RunPresenterJob._approval(job, {"highest_cost_cents": 100})
    with pytest.raises(PipelineFailure, match="the owner allowed"):
        RunPresenterJob._approval(job, {"highest_cost_cents": 101})


def test_the_part_is_never_more_than_what_is_left_of_the_whole(stopped: Path) -> None:
    _write(stopped, presenter_max_minor=80)
    _chat()
    shared.register_test_run("job_other")
    _pay("job_other", 150, VOICE)
    renew_test_spend_file(stopped, JOB)
    assert _read(stopped)["presenter_max_minor"] == 60


def test_paid_lips_let_the_rest_go_on_but_no_new_lips(stopped: Path) -> None:
    _write(stopped, presenter_max_minor=80, presenter_jobs={"first": 75}, spent_minor=93)
    _chat(presenter_minor=0, amount_minor=20, words="run the test")
    renew_test_spend_file(stopped, JOB)
    now = _read(stopped)
    assert (now["max_budget_minor"], now["presenter_max_minor"]) == (113, 75)
    with pytest.raises(PipelineFailure, match="0 cents left"):
        _pay(JOB, 10, key="second")


@pytest.mark.parametrize(
    "jobs", [["first"], {"first": "75"}, {"first": -75}, {"first": True}, "75"]
)
def test_an_unreadable_count_for_the_person_changes_nothing(stopped: Path, jobs: Any) -> None:
    _write(stopped, presenter_max_minor=80, presenter_jobs=jobs)
    _chat()
    before = _read(stopped)
    assert renew_test_spend_file(stopped, JOB) == ""
    assert _read(stopped) == before


def test_a_yes_without_a_person_does_not_carry_a_video_that_still_needs_one(stopped: Path) -> None:
    _write(stopped, presenter_max_minor=80)
    _chat(presenter_minor=0, words="run the test")
    before = json.dumps(_read(stopped))
    assert "nothing for the speaking person" in renew_test_spend_file(stopped, JOB)
    assert json.dumps(_read(stopped)) == before
