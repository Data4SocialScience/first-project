"""The coordinator approves test runs without the owner, up to $5.00 in a sprint.

The owner, 1 Jan 2027: "the coordinator can approve up to $5 per sprint. No need to ask the
owner and to type the owner word." What matters is that the record never calls such an approval
the owner's, that it passes no limit, that it is good for one run only, and that the owner's own
words work as before.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from test_test_videos_run_without_stops import _approve, _profile_file, _run
from vp.cli import app
from vp.failures import PipelineFailure
from vp.ledger import shared
from vp.session_driver import renew_test_spend_file

SPRINT = 500
VIDEO = 300


def _ago(**how: float) -> str:
    return (datetime.now(UTC) - timedelta(**how)).isoformat()


def _said(cents: int, what: str = "test video 3") -> str:
    return f"APPROVED by the coordinator: {what}, at most ${cents / 100:.2f}"


def _sprint(**ago: float) -> None:
    shared.begin_sprint(
        words="Start a new sprint", said_at=_ago(**(ago or {"hours": 3})), recorded_by="Coordinator"
    )


def _yes(cents: int = 190, **changes: Any) -> dict[str, Any]:
    given = {
        "amount_minor": cents,
        "words": _said(cents),
        "said_at": _ago(minutes=5),
        "recorded_by": "Platform lead",
        "video_cap_minor": VIDEO,
        "sprint_cap_minor": SPRINT,
    }
    return shared.record_coordinator_yes(**(given | changes))


def _owner(cents: int = 120, **changes: Any) -> dict[str, Any]:
    given = {
        "amount_minor": cents,
        "words": "Run the test",
        "said_at": _ago(minutes=5),
        "recorded_by": "Platform lead",
        "video_cap_minor": VIDEO,
    }
    return shared.record_chat_yes(**(given | changes))


def _pay(job: str, cents: int, key: str = "", provider: str = "openrouter") -> int:
    return shared.reserve(
        entry_key=key or f"{job}_{cents}",
        job_id=job,
        provider_id=provider,
        amount_minor=cents,
        daily_cap_minor=SPRINT,
    )


def _rows(table: str) -> int:
    with sqlite3.connect(shared.path()) as conn:
        if not conn.execute("SELECT 1 FROM sqlite_master WHERE name = ?", (table,)).fetchone():
            return 0
        return int(conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])


@pytest.fixture(autouse=True)
def _record() -> None:
    shared.init(by="Test Person")


# --- what the record says -----------------------------------------------------


def test_the_command_writes_it_down_as_the_coordinators() -> None:
    _sprint()
    done = CliRunner().invoke(
        app,
        [
            *("spend", "test-budget", "--amount", "1.90", "--coordinator-words", _said(190)),
            *("--chat-time", _ago(minutes=5), "--recorded-by", "Platform lead"),
        ],
    )
    assert done.exit_code == 0, done.output
    state = shared.test_budget()
    assert state is not None
    assert state["approved_by"] == "the coordinator, under the owner's rule of 1 Jan 2027"
    assert state["chat"] is None and _rows("test_chat_yes") == 0, "no words of the owner"
    assert state["coordinator"]["words"] == _said(190)
    assert state["coordinator"]["recorded_by"] == "Platform lead"
    for shown in (done.output, CliRunner().invoke(app, ["spend", "test-budget"]).output):
        assert "Coordinator said:" in shown and "for one run, not used yet" in shown
        assert "Their message" not in shown


def test_it_starts_a_test_video_and_the_spend_file_is_truthful(tmp_path: Any) -> None:
    _sprint()
    _yes(190)
    result = _run(tmp_path, _profile_file(tmp_path, test_run=True))
    assert result.status == "delivered", result.message
    path = tmp_path / "work" / "run_approvals" / "job_test.json"
    spend = json.loads(path.read_text(encoding="utf-8"))
    assert spend["max_budget_minor"] == 190
    assert spend["approved_by"] == shared.COORDINATOR_APPROVER
    assert spend["confirmed_with"] == "test-budget-coordinator"
    assert spend["tty"] is False, "nobody typed this in a terminal"
    assert spend["coordinator_message"]["words"] == _said(190)
    assert "owner_message" not in spend


def test_a_real_video_gets_nothing_from_it(tmp_path: Any) -> None:
    _sprint()
    _yes()
    with pytest.raises(AssertionError, match="it asked"):
        _run(tmp_path, _profile_file(tmp_path))


def test_a_program_from_before_the_rule_does_not_take_it_for_the_owners() -> None:
    """It looks for the owner's words under the number in the amount, and must find none."""
    _sprint()
    _owner(50)
    _yes(190)
    with sqlite3.connect(shared.path()) as conn:
        number = conn.execute("SELECT chat_yes_id FROM test_budget").fetchone()[0]
        assert number < 0
        assert not conn.execute("SELECT 1 FROM test_chat_yes WHERE id = ?", (number,)).fetchall()
        conn.execute("DELETE FROM test_coordinator_yes")
    assert shared.test_budget() is None, "an approval whose words are gone is none"


# --- its limits ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("changes", "why"),
    [
        ({"words": "Run the test, at most $1.90"}, "APPROVED by the coordinator"),
        ({"words": "APPROVED by the coordinator: test video 3"}, "must say"),
        ({"words": _said(150)}, "must say"),
        ({"words": _said(190) + ", later at most $3.00"}, "must say"),
        ({"amount_minor": 0, "words": _said(0)}, "more than nothing"),
        ({"amount_minor": 301, "words": _said(301)}, "limit for one video"),
        ({"recorded_by": " "}, "who wrote"),
        ({"said_at": "yesterday"}, "not clear"),
        ({"said_at": "2027-01-01T09:00:00"}, "time zone"),
        ({"said_at": timedelta(hours=1)}, "future"),
        ({"said_at": timedelta(hours=-25)}, "older than 24 hours"),
        ({"said_at": timedelta(hours=-4)}, "before sprint 1 began"),
    ],
)
def test_an_unclear_or_too_large_approval_is_refused(changes: dict[str, Any], why: str) -> None:
    _sprint(hours=3)
    if isinstance(changes.get("said_at"), timedelta):  # a time now, not when it was collected
        changes = changes | {"said_at": (datetime.now(UTC) + changes["said_at"]).isoformat()}
    with pytest.raises(ValueError, match=why):
        _yes(**changes)
    assert shared.test_budget() is None and _rows("test_coordinator_yes") == 0


def test_without_a_sprint_the_coordinator_approves_nothing() -> None:
    with pytest.raises(ValueError, match="only the owner begins one"):
        _yes()


def test_all_leads_together_stay_inside_five_dollars() -> None:
    _sprint()
    _pay("job_of_script", 85)
    _pay("job_of_voice", 250)
    with pytest.raises(ValueError, match=r"has used \$3.35; \$1.66 more does not fit"):
        _yes(166)
    assert _yes(165)["left_minor"] == 165


def test_more_for_a_sprint_is_the_owners_to_use_not_the_coordinators() -> None:
    _sprint()
    shared.record_sprint_raise(
        cap_minor=800,
        words="You can use $8 in this sprint",
        said_at=_ago(minutes=9),
        recorded_by="Coordinator",
        normal_minor=SPRINT,
    )
    _pay("one", 300)
    _pay("two", 150)
    with pytest.raises(ValueError, match=r"up to \$5.00 in a sprint"):
        _yes(100)
    assert _owner(300)["left_minor"] == 300


def test_a_lower_limit_of_the_sprint_holds_for_the_coordinator_too() -> None:
    _sprint()
    with pytest.raises(ValueError, match=r"up to \$1.00 in a sprint"):
        _yes(190, sprint_cap_minor=100)


def test_all_test_videos_together_still_stop_at_ten_dollars() -> None:
    _sprint(hours=5)
    _approve(1000)
    shared.register_test_run("job_old")
    for number in range(3):
        shared.reserve(
            entry_key=f"old{number}",
            job_id="job_old",
            provider_id="openrouter",
            amount_minor=300,
            daily_cap_minor=5000,
        )
        shared.mark_submitted(f"old{number}", daily_cap_minor=5000)
    _sprint(seconds=0)
    with sqlite3.connect(shared.path()) as conn:
        conn.execute("UPDATE test_budget SET expires_at = '2020-01-01T00:00:00+00:00'")
        conn.execute("UPDATE spend SET updated_at = '2026-12-01T00:00:00+00:00'")
        conn.execute("DELETE FROM sprint_before")
        conn.execute(
            "INSERT INTO sprint_before SELECT (SELECT MAX(id) FROM sprint), entry_key, "
            "amount_minor FROM spend"
        )
    assert shared.status(SPRINT, 300)["total_minor"] == 0
    with pytest.raises(ValueError, match=r"all test videos together may use \$10.00"):
        _yes(101, said_at=_ago(seconds=0))
    assert _yes(100, said_at=_ago(seconds=0))["left_minor"] == 100


def test_the_sprints_limit_and_the_kill_switch_still_stop_the_run() -> None:
    _sprint()
    _yes(190)
    shared.register_test_run("job_a")
    _pay("another_lead", 400)
    with pytest.raises(PipelineFailure, match=r"400 \+ 101 > 500 minor, sprint 1"):
        _pay("job_a", 101)
    assert shared.kill_switch_enabled()


# --- one approval, one run ----------------------------------------------------


def test_one_message_counts_once() -> None:
    _sprint()
    said = _ago(minutes=5)
    _yes(100, said_at=said)
    shared.register_test_run("job_a")
    with pytest.raises(ValueError, match="already used for a test; ask the coordinator again"):
        _yes(100, said_at=said)


def test_what_one_run_left_over_starts_no_second_one(tmp_path: Any) -> None:
    _sprint()
    _yes(190)
    shared.register_test_run("job_a")
    _pay("job_a", 40)
    shared.register_test_run("job_a")  # the same run may go on
    _pay("job_a", 41)
    with pytest.raises(PipelineFailure, match="was for one run and job_a uses it"):
        shared.register_test_run("job_b")
    assert not shared.is_test_run("job_b")
    result = _run(tmp_path, _profile_file(tmp_path, test_run=True))
    assert result.status == "need_cap" and "for one run" in result.message


def test_a_new_approval_is_for_the_next_run_and_the_first_gets_none_of_it() -> None:
    _sprint()
    _yes(190, said_at=_ago(minutes=9))
    shared.register_test_run("job_a")
    _pay("job_a", 40)
    _yes(100)  # although $1.50 of the first is left: that belongs to job_a
    shared.register_test_run("job_b")
    _pay("job_b", 60)
    with pytest.raises(PipelineFailure, match="job_b uses it"):
        _pay("job_a", 1)


def test_an_approval_that_no_run_uses_yet_is_not_given_twice() -> None:
    _sprint()
    _yes(190, said_at=_ago(minutes=9))
    with pytest.raises(ValueError, match="already approved and still good"):
        _yes(100)


def _stopped(folder: Path, job: str) -> None:
    data = {
        "max_budget_minor": 50,
        "approved_by": shared.COORDINATOR_APPROVER,
        "confirmed_with": "test-budget-coordinator",
        "tty": False,
        "created_at": _ago(hours=2),
        "expires_at": _ago(hours=1),
        "consumed_by_run": job,
        "spent_minor": 48,
        "coordinator_message": {"words": _said(50)},
    }
    (folder / f"{job}.json").write_text(json.dumps(data), encoding="utf-8")


def test_a_stopped_run_goes_on_with_a_new_approval_of_its_own(tmp_path: Path) -> None:
    _sprint()
    _yes(50, said_at=_ago(minutes=30))
    for job in ("job_a", "job_b"):
        _stopped(tmp_path, job)
    shared.register_test_run("job_a")
    _pay("job_a", 48)
    _approve(1)
    shared.register_test_run("job_b")
    _yes(100)
    said = renew_test_spend_file(tmp_path, "job_a")
    now = json.loads((tmp_path / "job_a.json").read_text(encoding="utf-8"))
    assert now["max_budget_minor"] == 148 and "the coordinator" in said
    assert now["confirmed_with"] == "test-budget-coordinator" and now["tty"] is False
    assert now["coordinator_message"]["words"] == _said(100)
    assert now["earlier_limits"][0]["coordinator_message"]["words"] == _said(50)
    _pay("job_a", 20)
    assert renew_test_spend_file(tmp_path, "job_b") == "", "job_a uses this approval"
    with pytest.raises(PipelineFailure, match="job_a uses it"):
        _pay("job_b", 1)


# --- the owner's own words ----------------------------------------------------


@pytest.mark.parametrize("used", [False, True])
def test_the_owners_words_go_before_an_approval_of_the_coordinator(used: bool) -> None:
    _sprint()
    _yes(190)
    if used:
        shared.register_test_run("job_a")
    state = _owner(120)
    assert state["approved_by"] == shared.CHAT_YES_APPROVER
    assert state["chat"]["words"] == "Run the test" and state["coordinator"] is None
    shared.register_test_run("job_b")
    shared.register_test_run("job_c")  # the owner's amount is for all test videos, as before


def test_old_words_of_the_owner_are_not_used_for_the_next_run() -> None:
    """Test video 3 stopped with $1.73 left of the owner's message for that run."""
    _sprint()
    _owner(190, said_at=_ago(hours=2))
    with pytest.raises(ValueError, match="already approved and still good"):
        _yes(150)  # no run has used the owner's message yet
    shared.register_test_run("job_a")
    _pay("job_a", 17)
    state = _yes(150)
    assert state["approved_by"] == shared.COORDINATOR_APPROVER and state["left_minor"] == 150


def test_an_amount_the_owner_typed_for_all_test_videos_stays() -> None:
    _sprint()
    _approve(500)
    shared.register_test_run("job_a")
    with pytest.raises(ValueError, match="already approved and still good"):
        _yes(150)
    state = shared.test_budget()
    assert state is not None and state["approved_by"] == "Test Person"


@pytest.mark.parametrize("amount", [100, 250])
def test_what_the_owner_set_aside_for_a_person_is_not_replaced(amount: int) -> None:
    _sprint()
    _owner(
        amount,
        presenter_minor=80,
        words=f"Run the test, at most ${amount / 100:.2f}, $0.80 of it for the speaking person",
    )
    shared.register_test_run("job_a")
    with pytest.raises(ValueError, match="only the owner replaces it"):
        _yes(190)


@pytest.mark.parametrize(
    "extra",
    [
        ("--presenter", "1.00"),
        ("--chat-words", "Run the test"),
        ("--by", "Test Person"),
        ("--hours", "240"),
    ],
)
def test_the_command_takes_nothing_of_the_owner_with_it(extra: tuple[str, str]) -> None:
    _sprint()
    done = CliRunner().invoke(
        app,
        [
            *("spend", "test-budget", "--amount", "1.90", "--coordinator-words", _said(190)),
            *("--chat-time", _ago(minutes=5), "--recorded-by", "Platform lead", *extra),
        ],
    )
    assert done.exit_code == 1 and shared.test_budget() is None


def test_a_video_with_a_speaking_person_needs_the_owner(tmp_path: Any) -> None:
    _sprint()
    _yes(300)
    state = shared.test_budget()
    assert state is not None and state["presenter_left_minor"] == 0
    shared.register_test_run("job_a")
    with pytest.raises(PipelineFailure, match="speaking person has 0 cents left"):
        _pay("job_a", 75, provider="huggingface_jobs")


def test_the_coordinator_begins_no_sprint() -> None:
    _sprint()
    with pytest.raises(ValueError, match="new sprint"):
        shared.begin_sprint(words=_said(500, "sprint 2"), said_at=_ago(), recorded_by="Coordinator")
