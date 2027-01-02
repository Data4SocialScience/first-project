"""A stopped test video can use an amount the owner approves after its start.

On 29 December 2026 the third run of test video 1 stopped with $0.72 left. Its spend file
kept the limit and the end time of its start, so a new yes from the owner would not have
reached it, and the paid script would have been lost.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from test_test_video_with_the_real_commands import _RealVp
from test_test_videos_run_without_stops import _approve, _profile_file, _reserve, _run
from vp.cli import app
from vp.failures import PipelineFailure
from vp.ledger import shared
from vp.providers.http import run_approval
from vp.session_driver import renew_test_spend_file

JOB = "job_0123456789ab"


def _iso(hours: float) -> str:
    return (datetime.now(UTC) + timedelta(hours=hours)).isoformat()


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


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    _approve(90)
    shared.register_test_run(JOB)
    _write(tmp_path)
    return tmp_path


def _write(folder: Path, **changed: Any) -> None:
    """The file of a job that began two hours ago with $0.90 and has used $0.18."""
    data = {
        "provider": "openai_elevenlabs_pixabay",
        "max_budget_minor": 90,
        "currency": "USD",
        "purpose": "Video run",
        "approved_by": "Test Person",
        "confirmed_with": "test-budget",
        "tty": True,
        "created_at": _iso(-2),
        "expires_at": _iso(-1),
        "consumed": True,
        "consumed_by_run": JOB,
        "spent_minor": 18,
    } | changed
    text = json.dumps({k: v for k, v in data.items() if v is not None})
    (folder / f"{JOB}.json").write_text(text, encoding="utf-8")


def _read(folder: Path) -> dict[str, Any]:
    return json.loads((folder / f"{JOB}.json").read_text(encoding="utf-8"))


def test_a_newer_amount_reaches_the_stopped_job(folder: Path, monkeypatch: Any) -> None:
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(folder))
    assert run_approval(JOB) is None  # its time is over: nothing could be paid
    shared.approve_test_budget(amount_minor=120, by="Test Person")
    said = renew_test_spend_file(folder, JOB)

    now = _read(folder)
    assert now["max_budget_minor"] == 18 + 120 and "$1.38" in said
    assert now["spent_minor"] == 18  # what was spent stays counted
    assert now["earlier_limits"][0]["max_budget_minor"] == 90
    assert run_approval(JOB) is not None
    assert not list(folder.glob("*.new"))


def test_only_what_other_test_videos_left_is_added(folder: Path) -> None:
    shared.approve_test_budget(amount_minor=120, by="Test Person")
    shared.register_test_run("job_other")
    _reserve("job_other", 50)
    renew_test_spend_file(folder, JOB)
    assert _read(folder)["max_budget_minor"] == 18 + 70


def test_the_record_still_refuses_what_is_beyond_the_owners_total(folder: Path) -> None:
    shared.approve_test_budget(amount_minor=20, by="Test Person")
    renew_test_spend_file(folder, JOB)
    _reserve(JOB, 20)
    with pytest.raises(PipelineFailure):
        _reserve(JOB, 1, entry_key="one_more")


def test_it_is_renewed_once_for_each_yes(folder: Path) -> None:
    shared.approve_test_budget(amount_minor=120, by="Test Person")
    assert renew_test_spend_file(folder, JOB)
    once = _read(folder)
    assert renew_test_spend_file(folder, JOB) == ""
    assert _read(folder) == once


def test_a_yes_from_the_chat_is_written_down_as_one(folder: Path) -> None:
    said_at = datetime.now(UTC).isoformat(timespec="seconds")
    shared.record_chat_yes(
        amount_minor=120, words="run the test", said_at=said_at,
        recorded_by="Platform lead", video_cap_minor=300,
    )  # fmt: skip
    renew_test_spend_file(folder, JOB)
    now = _read(folder)
    assert now["confirmed_with"] == "test-budget-chat" and now["tty"] is False
    assert now["owner_message"]["words"] == "run the test"


@pytest.mark.parametrize(
    "changed",
    [
        {"created_at": timedelta(hours=1)},  # the amount is older than the file
        {"finished": True},
        {"confirmed_with": "cap"},  # a real video, approved by itself
        {"consumed_by_run": "job_somebody_else"},
        {"created_at": None},
        {"created_at": "yesterday"},
        {"spent_minor": -500},
        {"spent_minor": "18"},
        {"max_budget_minor": None},
        {"presenter_max_minor": 50},
    ],
)
def test_the_limit_stays_when_anything_is_not_certain(folder: Path, changed: Any) -> None:
    shared.approve_test_budget(amount_minor=120, by="Test Person")
    _write(folder, **_clock(changed))
    before = _read(folder)
    renew_test_spend_file(folder, JOB)
    assert _read(folder) == before


def test_no_amount_and_no_test_mark_change_nothing(tmp_path: Path) -> None:
    _write(tmp_path)
    before = _read(tmp_path)
    assert renew_test_spend_file(tmp_path, JOB) == ""  # no record at all
    _approve(120)
    assert renew_test_spend_file(tmp_path, JOB) == ""  # an amount, but the job is no test video
    assert _read(tmp_path) == before


def test_the_real_resume_command_goes_on_with_it(tmp_path: Any, monkeypatch: Any) -> None:
    """The whole way: a started job, its time over, a new yes, then `vp resume`."""
    _approve(90)
    vp = _RealVp()
    result = _run(tmp_path, _profile_file(tmp_path, test_run=True), runner=vp)
    [path] = vp.files_before[1]
    data = json.loads(path.read_text(encoding="utf-8"))
    data |= {"created_at": _iso(-2), "expires_at": _iso(-1), "consumed": True}
    data |= {"consumed_by_run": result.job_id, "spent_minor": 18}
    path.write_text(json.dumps(data), encoding="utf-8")
    shared.approve_test_budget(amount_minor=120, by="Test Person")

    env = {"VP_RUN_APPROVALS_DIR": str(path.parent), "VP_NETWORK_POLICY": "deny"}
    waiting = [a for a in vp.calls[1] if a != "--auto-approve"]
    CliRunner().invoke(app, waiting, env=env)  # without the flag it is no test run going on
    assert json.loads(path.read_text(encoding="utf-8"))["max_budget_minor"] == 90
    said = CliRunner().invoke(app, vp.calls[1], env=env)
    assert json.loads(path.read_text(encoding="utf-8"))["max_budget_minor"] == 138
    assert "may now use up to $1.38" in said.output
