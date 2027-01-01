"""One sentence in, nobody watching: what goes on by itself, what never does, and what is said."""

from __future__ import annotations

import importlib.util
import json
import sqlite3
from pathlib import Path
from typing import Any

import httpx
import pytest

from test_picture_questions import _reply, desk  # noqa: F401
from test_test_videos_run_without_stops import _approve, _profile_file, _run, _Vp
from vp import going_on
from vp.going_on import passes_by_itself, resume_with_patience, why_and_what, write_result_page
from vp.ledger import shared
from vp.session_driver import CommandResult, go_on, run_once


def _stop(kind: str, message: str = "the service is busy", *more: str) -> CommandResult:
    lines = [f"Stopped: {message}", f"  Type: {kind}", *(f"  {line}" for line in more)]
    return CommandResult(1, "", "\n".join(lines) + "\n")


def _film() -> CommandResult:
    report = {
        "status": "completed",
        "outputs": {"master": "/tmp/m.mp4"},
        "warnings": ["a <b> idea"],
    }
    return CommandResult(0, json.dumps(report) + "\n", "")


class _Stops(_Vp):
    """A `vp` whose resume ends as told, one after the other."""

    def __init__(self, *ends: CommandResult) -> None:
        super().__init__()
        self.ends = list(ends)

    def __call__(self, argv: list[str], env: Any) -> Any:
        if argv[0] != "resume":
            return super().__call__(argv, env)
        self.calls.append(list(argv))
        return self.ends.pop(0)


@pytest.fixture(autouse=True)
def waited(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """Nobody waits in a test; the waits are written down."""
    seconds: list[float] = []
    plain = going_on.resume_with_patience

    def quick(resume: Any, **more: Any) -> Any:
        return plain(resume, **{"wait": seconds.append, **more})

    monkeypatch.setattr("vp.session_driver.resume_with_patience", quick)
    return seconds


def test_a_busy_service_does_not_end_the_video(tmp_path: Path, waited: list[float]) -> None:
    _approve(300)
    vp = _Stops(_stop("RETRYABLE"), _stop("RATE_LIMITED"), _film())
    result = _run(tmp_path, _profile_file(tmp_path, test_run=True), runner=vp)
    assert result.status == "delivered" and result.warnings == ["a <b> idea"]
    assert waited == [30.0, 120.0]
    resumes = [argv for argv in vp.calls if argv[0] == "resume"]
    assert len(resumes) == 3 and len({argv[1] for argv in resumes}) == 1, "always the same job"
    assert [argv[0] for argv in vp.calls].count("run") == 1, "never a second job"


@pytest.mark.parametrize(
    "kind",
    [
        "UNKNOWN_OUTCOME",
        "BUDGET_BLOCKED",
        "POLICY_BLOCKED",
        "INTEGRITY_FAILED",
        "FATAL",
        "USER_INPUT",
    ],
)
def test_everything_else_stops_at_once(tmp_path: Path, waited: list[float], kind: str) -> None:
    _approve(300)
    vp = _Stops(_stop(kind))  # a second resume would find no answer here
    result = _run(tmp_path, _profile_file(tmp_path, test_run=True), runner=vp)
    assert result.status == "failed" and waited == []


def test_it_ends_after_three_more_tries(tmp_path: Path, waited: list[float]) -> None:
    _approve(300)
    vp = _Stops(*[_stop("RETRYABLE") for _ in range(4)])
    result = _run(tmp_path, _profile_file(tmp_path, test_run=True), runner=vp)
    assert result.status == "failed" and len(waited) == 3 and vp.ends == []
    assert "still busy" in why_and_what(result.status, result.stopped)[0]


def test_it_does_not_go_on_when_the_time_of_the_amount_is_over() -> None:
    ends = [_stop("RETRYABLE")]
    ended = resume_with_patience(
        lambda: ends.pop(0), may_go_on=lambda: False, wait=lambda _: None, say=lambda _: None
    )
    assert ended.returncode == 1 and ends == []


def test_a_video_that_a_person_starts_is_not_repeated(tmp_path: Path, waited: list[float]) -> None:
    from vp.session_driver import ScriptedAnswers

    vp = _Stops(_stop("RETRYABLE"))
    result = run_once(
        "the impact of AI on society",
        profile_path=_profile_file(tmp_path),
        work_dir=tmp_path / "work",
        answers=ScriptedAnswers(["yes", "$1.00"]),
        runner=vp,
        env={"VP_NETWORK_POLICY": "deny"},
        cap_minor=100,
    )
    assert result.status == "failed" and waited == []


def test_a_word_in_a_message_does_not_count_as_the_type() -> None:
    assert not passes_by_itself("Stopped: RETRYABLE in the text\n  Type: FATAL\n")
    assert not passes_by_itself("a crash without any block")


def test_a_request_that_was_never_sent_may_be_sent_again(desk) -> None:  # noqa: F811
    desk.replies.append(httpx.ConnectError("no internet"))
    assert desk.ask("one")[1] == ""
    desk.replies.append(_reply(usage={"cost": 0.0025}))
    assert desk.ask("one")[1] != ""
    first, second = desk.entries()
    assert (first.state, first.settled_minor) == ("FAILED", 0)
    assert (second.state, second.settled_minor) == ("SETTLED", 1)


def test_a_lost_answer_is_still_never_repeated(desk) -> None:  # noqa: F811
    desk.replies.append(httpx.ReadTimeout("lost"))
    desk.ask("one")
    desk.replies.append(_reply(usage={"cost": 0.0025}))
    desk.ask("one")
    assert [entry.state for entry in desk.entries()] == ["RECONCILING"]
    assert len(desk.replies) == 1, "nothing was sent the second time"


def test_only_never_sent_requests_pass_by_themselves() -> None:
    assert passes_by_itself(_stop("UNKNOWN_OUTCOME", "no connection", "not_sent: True").stderr)
    assert not passes_by_itself(_stop("UNKNOWN_OUTCOME", "failed ambiguously").stderr)


# --- going on after a stop ------------------------------------------------------------


def _stopped(tmp_path: Path) -> Path:
    _approve(300)
    shared.register_test_run("job_test")
    result = _run(tmp_path, _profile_file(tmp_path, test_run=True), runner=_Stops(_stop("FATAL")))
    assert result.status == "failed"
    folder = tmp_path / "work"
    _jobs(folder, "failed")  # the stand-in writes none
    return folder


def _jobs(folder: Path, state: str) -> None:
    with sqlite3.connect(folder / "jobs.db") as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS jobs (id TEXT, state TEXT)")
        conn.execute("DELETE FROM jobs")
        conn.execute("INSERT INTO jobs VALUES ('job_test', ?)", (state,))


def _state(folder: Path) -> str:
    with sqlite3.connect(folder / "jobs.db") as conn:
        return str(conn.execute("SELECT state FROM jobs").fetchone()[0])


def test_a_finished_video_is_left_alone(tmp_path: Path) -> None:
    folder = _stopped(tmp_path)
    _jobs(folder, "delivered_dry_run")
    vp = _Stops()
    result = go_on(folder, interrupted=True, runner=vp, env={})
    assert result.status == "refused" and "finished" in result.message and vp.calls == []


def test_after_a_power_cut_it_goes_on_only_when_somebody_says_so(tmp_path: Path) -> None:
    folder = _stopped(tmp_path)
    _jobs(folder, "running")
    vp = _Stops(_film())
    assert "--interrupted" in go_on(folder, runner=vp, env={}).message
    assert vp.calls == [] and _state(folder) == "running"
    assert go_on(folder, interrupted=True, runner=vp, env={}).status == "delivered"
    assert _state(folder) == "failed", "the real program takes it from there"


def test_a_stopped_video_goes_on_as_the_same_job(tmp_path: Path) -> None:
    folder = _stopped(tmp_path)
    vp = _Stops(_stop("RETRYABLE"), _film())
    result = go_on(folder, runner=vp, env={})
    assert (result.status, result.job_id) == ("delivered", "job_test")
    assert {argv[0] for argv in vp.calls} == {"resume"}, "no new job"


def test_going_on_still_waits_for_a_person(tmp_path: Path) -> None:
    folder = _stopped(tmp_path)
    paused = CommandResult(0, "PIPELINE PAUSED\n  vp approve job_test approval1\n", "")
    calls: list[str] = []

    def vp(argv: list[str], env: Any) -> CommandResult:
        del env
        calls.append(argv[0])
        return paused if argv[0] == "resume" else CommandResult(0, "GATE approval1\n", "")

    assert go_on(folder, runner=vp, env={}).status == "waits"
    assert calls == ["resume", "approvals"], "nobody approved it"


def test_only_a_marked_test_video_goes_on(tmp_path: Path) -> None:
    (tmp_path / "run_approvals").mkdir()
    (tmp_path / "run_approvals" / "job_real.json").write_text("{}", encoding="utf-8")
    (tmp_path / "jobs.db").touch()
    vp = _Stops()
    assert "not a test video" in go_on(tmp_path, runner=vp, env={}).message
    assert vp.calls == []


# --- the page -------------------------------------------------------------------------


def test_the_page_shows_both_films_and_what_was_left_out(tmp_path: Path) -> None:
    (tmp_path / "outputs").mkdir()
    for name in ("master", "vertical"):
        (tmp_path / "outputs" / f"job_x_{name}.mp4").touch()
    page = write_result_page(
        tmp_path,
        sentence="آنلائن پیسے <کمائیں>",
        job_id="job_x",
        status="delivered",
        message="",
        warnings=["a <b> idea"],
    )
    text = page.read_text(encoding="utf-8")  # type: ignore[union-attr]
    assert "outputs/job_x_master.mp4" in text and "outputs/job_x_vertical.mp4" in text
    assert "a &lt;b&gt; idea" in text and "&lt;کمائیں&gt;" in text


def test_the_page_says_why_and_what_to_do(tmp_path: Path) -> None:
    stopped = _stop("INTEGRITY_FAILED", "12 of 18 shots have no picture that fits; stopping").stderr
    page = write_result_page(
        tmp_path, sentence="x", job_id="job_x", status="failed", message="m", stopped=stopped
    )
    text = page.read_text(encoding="utf-8")  # type: ignore[union-attr]
    assert "Too few pictures fit" in text and "Never start it as a new video" in text


@pytest.mark.parametrize(
    ("kind", "message", "said"),
    [
        ("POLICY_BLOCKED", "kill switch active: new paid submissions are blocked", "kill switch"),
        ("FATAL", "openrouter client error HTTP 402", "no credit"),
        ("FATAL", "elevenlabs client error HTTP 401", "the key"),
        ("BUDGET_BLOCKED", "50 cents left", "approved amount"),
        ("UNKNOWN_OUTCOME", "provider call failed ambiguously", "may have been charged"),
        ("FATAL", "KeyError('x')", "does not know"),
    ],
)
def test_each_stop_has_a_plain_reason(kind: str, message: str, said: str) -> None:
    why, what = why_and_what("failed", _stop(kind, message).stderr)
    assert said in why and what


# --- the program that is started --------------------------------------------------------


def _once() -> Any:
    path = Path(__file__).resolve().parents[1] / "scripts" / "vp_once.py"
    spec = importlib.util.spec_from_file_location("vp_once_here", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_start_takes_a_sentence_or_a_stopped_video_never_both(tmp_path: Path) -> None:
    once = _once()
    for words in ([], ["a topic", "--go-on", str(tmp_path)]):
        with pytest.raises(SystemExit) as caught:
            once.main(words)
        assert caught.value.code == 2


def test_the_end_writes_the_page_and_keeps_the_exit_codes(tmp_path: Path) -> None:
    from vp.session_driver import SessionResult

    once = _once()
    assert once._end(tmp_path, "", SessionResult("refused", "it is still being made")) == 1
    assert not (tmp_path / going_on.PAGE).exists(), "the page of the video stays as it is"
    codes = {"delivered": 0, "failed": 1, "need_cap": 2, "evidence_stopped": 3, "waits": 4}
    for status, code in codes.items():
        assert once._end(tmp_path, "a topic", SessionResult(status, "m", job_id="job_x")) == code
        assert "a topic" in (tmp_path / going_on.PAGE).read_text(encoding="utf-8")


def test_the_way_of_speaking_can_stand_before_the_sentence(tmp_path: Path) -> None:
    from vp.session_driver import _resolve, load_owner_profile

    profile = load_owner_profile(_profile_file(tmp_path, speaking_style="teacher"))
    assert _resolve("friend, English | saving water", profile)[0].speaking_style == "friend"  # type: ignore[union-attr]
    assert _resolve("my friend the teacher", profile)[0].speaking_style == "teacher"  # type: ignore[union-attr]
    assert "both" in _resolve("friend teacher | saving water", profile)[1]
