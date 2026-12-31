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


def test_a_marked_job_stays_marked_but_cannot_spend_any_more() -> None:
    """The mark is permanent; the money is held back in `reserve`, not here.

    An earlier version let the mark die with the amount. That stopped a test
    video which had run out of money one step before the end from ever being
    finished, although only free work was left, and threw away what it had
    already cost.
    """
    _approve(200, hours=-1)  # already past, so nothing new may start
    shared.init(by="Test Person")
    _approve(200)
    shared.register_test_run("job_test")
    _approve(200, hours=-1)

    assert shared.is_test_run("job_test") is True, "it is still a test video"
    with pytest.raises(PipelineFailure, match="ran out at"):
        _reserve("job_test", 10)


def test_a_used_up_amount_stops_the_spending_but_not_the_finishing() -> None:
    _approve(100)
    shared.register_test_run("job_test")
    _reserve("job_test", 100)

    assert shared.is_test_run("job_test") is True, "the free work left may still finish"
    with pytest.raises(PipelineFailure, match="0 cents left"):
        _reserve("job_test", 10)


def test_a_new_yes_is_that_much_more_and_carries_the_jobs_over() -> None:
    """The fault the coordinator found: the jobs were forgotten, not carried over.

    A test video that was running then had no total holding it back at all, and
    one that had stopped for lack of money could never be finished.
    """
    _approve(100)
    shared.register_test_run("job_test")
    _reserve("job_test", 100, entry_key="entry_first")
    assert shared.test_budget()["left_minor"] == 0  # type: ignore[index]

    written = _approve(300, by="Test Person")
    assert written["replaced"] == {"amount_minor": 100, "by": "Test Person"}
    assert written["carried_over"] == 1

    state = shared.test_budget()
    assert state is not None
    assert state["spent_minor"] == 0, "the new amount is this much more"
    assert (state["left_minor"], state["test_runs"]) == (300, 1)
    assert shared.is_test_run("job_test") is True, "the running job is still a test video"
    # And it is held by the new amount, not by nothing at all.
    assert _reserve("job_test", 250, entry_key="entry_second") == 350
    with pytest.raises(PipelineFailure, match="50 cents left"):
        _reserve("job_test", 60, entry_key="entry_third")


def test_a_running_test_video_is_never_let_loose_by_a_new_amount() -> None:
    """Fault 1: between the two amounts its next calls answered to no total."""
    _approve(200)
    shared.register_test_run("job_running")
    _reserve("job_running", 50, entry_key="entry_a")

    _approve(100, by="Test Person")  # the owner approves again, mid-run

    assert shared.is_test_run("job_running") is True
    assert _reserve("job_running", 100, entry_key="entry_b") == 150
    with pytest.raises(PipelineFailure, match="0 cents left"):
        _reserve("job_running", 10, entry_key="entry_c")


def test_a_stopped_test_video_can_be_finished_under_a_new_amount() -> None:
    """Fault 2: what it had already cost would otherwise be thrown away."""
    _approve(100)
    shared.register_test_run("job_half_done")
    _reserve("job_half_done", 100, entry_key="entry_paid")
    with pytest.raises(PipelineFailure):
        _reserve("job_half_done", 40, entry_key="entry_stopped")

    _approve(100, by="Test Person")

    assert shared.is_test_run("job_half_done") is True
    assert _reserve("job_half_done", 40, entry_key="entry_finish") == 140
    state = shared.test_budget()
    assert state is not None
    assert (state["spent_minor"], state["left_minor"]) == (40, 60)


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


def test_a_test_video_may_finish_its_free_work_after_the_yes_runs_out(
    session: Any, monkeypatch: Any
) -> None:
    """It can never be published, so letting it finish costs nothing and saves the run."""
    from vp.pipeline import _refuse_auto_approve_on_real_job

    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    _approve(500)
    job = _paid_real_job(session)
    shared.register_test_run(job.id)
    _approve(500, hours=-1)

    _refuse_auto_approve_on_real_job(session, job)  # the render and the checks may finish
    with pytest.raises(PipelineFailure, match="ran out at"):
        _reserve(job.id, 10)  # but nothing more is paid for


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


# --- one sentence, nobody in between ---------------------------------------------


class _Vp:
    """A `vp` that answers like the real one, and remembers how it was called."""

    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    def __call__(self, argv: list[str], env: dict[str, str]) -> Any:
        from vp.session_driver import CommandResult

        del env
        self.calls.append(list(argv))
        if argv[0] == "run":
            return CommandResult(0, "Job ID: job_test\n", "")
        if argv[0] == "resume":
            if "--auto-approve" not in argv:
                return CommandResult(0, "PAUSED approval1\n", "")  # would wait for a person
            import json

            body = json.dumps(
                {"status": "completed", "outputs": {"master": "/tmp/test-master.mp4"}}
            )
            return CommandResult(0, body + "\n", "")
        return CommandResult(1, "", f"unexpected {' '.join(argv)}")


def _profile_file(tmp_path: Any, **extra: object) -> Any:
    import yaml

    data = {
        "language": "ur",
        "audience_region": "Pakistan",
        "format": "long_form",
        "target_duration_s": 60,
        "stack_profile": "ollama_cloud_elevenlabs_pixabay",
        "script_style": "news",
        "style": "task15_news",
        "presenter": "off",
        "approver": "Test Person",
        **extra,
    }
    path = tmp_path / "owner_profile.yaml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    return path


def _ask_nothing() -> Any:
    from vp.session_driver import ScriptedAnswers

    class _Never(ScriptedAnswers):
        def ask(self, prompt: str) -> str:
            raise AssertionError(f"a test video must ask nothing, but it asked: {prompt}")

    return _Never([])


def _run(tmp_path: Any, profile: Any, answers: Any = None, runner: Any = None) -> Any:
    from vp.session_driver import run_once

    return run_once(
        "the impact of AI on society",
        profile_path=profile,
        work_dir=tmp_path / "work",
        answers=answers or _ask_nothing(),
        runner=runner or _Vp(),
        env={"VP_NETWORK_POLICY": "deny", "ELEVENLABS_API_KEY": "x"},
    )


def test_a_test_video_needs_the_owners_amount_first(tmp_path: Any) -> None:
    shared.init(by="Test Person")
    vp = _Vp()
    result = _run(tmp_path, _profile_file(tmp_path, test_run=True), runner=vp)
    assert result.status == "need_cap"
    assert "no amount is approved" in result.message
    assert vp.calls == [], "nothing was started"


def test_a_test_video_that_needs_a_person_ends_and_asks_nobody(tmp_path: Any) -> None:
    """Sentences that still sound written wait at approval 1. The session must not wait for a key."""
    from vp.session_driver import CommandResult

    _approve(300)
    job = "job_waits"
    shown = (
        "GATE approval1\n*** WARNING: THESE LINES SOUND WRITTEN, NOT SPOKEN ***\n"
        "  - یہ جملہ بہت لمبا ہے\n    Why: one sentence has 30 words\n\nSomething else\n"
    )
    calls: list[list[str]] = []

    def vp(argv: list[str], env: Any) -> CommandResult:
        calls.append(argv)
        if argv[0] == "run":
            return CommandResult(0, f"Job ID: {job}\n", "")
        if argv[0] == "resume":
            return CommandResult(0, f"PIPELINE PAUSED\n  vp approve {job} approval1\n", "")
        return CommandResult(0, shown, "")

    result = _run(tmp_path, _profile_file(tmp_path, test_run=True), runner=vp)
    assert result.status == "waits" and result.job_id == job
    assert [argv[0] for argv in calls] == ["run", "resume", "approvals"], "nobody approved it"
    assert "یہ جملہ بہت لمبا ہے" in result.message and "30 words" in result.message
    assert "Something else" not in result.message
    assert f"vp approve {job} approval1" in result.message


def test_one_sentence_runs_a_test_video_through_with_nobody_in_between(tmp_path: Any) -> None:
    _approve(300)
    vp = _Vp()
    result = _run(tmp_path, _profile_file(tmp_path, test_run=True), runner=vp)

    assert result.status == "delivered", result.message
    started = [argv for argv in vp.calls if argv[0] == "run"]
    # With the flag `vp run` goes on to the first paid call before the spend file exists.
    assert started and "--auto-approve" not in started[0]
    assert all("--auto-approve" in argv for argv in vp.calls if argv[0] == "resume")
    assert not [argv for argv in vp.calls if argv[0] == "approve"], "no gate was approved by hand"


def test_the_brief_says_it_is_a_test_video(tmp_path: Any) -> None:
    _approve(300)
    _run(tmp_path, _profile_file(tmp_path, test_run=True))
    import yaml

    brief = yaml.safe_load((tmp_path / "work" / "brief.yaml").read_text(encoding="utf-8"))
    assert brief["test_run"] is True


def test_the_test_video_may_spend_only_what_is_left(tmp_path: Any) -> None:
    _approve(300)
    shared.register_test_run("job_earlier")
    _reserve("job_earlier", 120)
    _run(tmp_path, _profile_file(tmp_path, test_run=True))

    import json

    spend = json.loads(
        (tmp_path / "work" / "run_approvals" / "job_test.json").read_text(encoding="utf-8")
    )
    assert spend["max_budget_minor"] == 180, "only what the approved amount still holds"
    assert spend["approved_by"] == "Test Person", "the name on the owner's amount"
    assert spend["confirmed_with"] == "test-budget", "not a typed cap"


def test_an_ordinary_video_still_asks_for_both(tmp_path: Any) -> None:
    """The limit that must not move: a real video waits for a person."""
    from vp.session_driver import ScriptedAnswers

    _approve(300)
    asked: list[str] = []

    class _Watch(ScriptedAnswers):
        def ask(self, prompt: str) -> str:
            asked.append(prompt)
            return ""  # answers nothing, so the session must stop

    vp = _Vp()
    result = _run(tmp_path, _profile_file(tmp_path), answers=_Watch([]), runner=vp)

    assert result.status == "need_cap", result.message
    assert asked, "it asked nothing at all"
    assert "cap" in asked[0].lower(), f"the first question was: {asked[0]}"
    assert vp.calls == [], "nothing was started without the yes"


def test_only_a_person_at_the_keyboard_can_approve_in_their_own_name() -> None:
    """A lead may write down a yes from the chat, but never as the owner's typing."""
    from typer.testing import CliRunner

    from vp.cli import app

    shared.init(by="Test Person")
    # CliRunner's stdin is a pipe, which is exactly what must be refused.
    result = CliRunner().invoke(
        app, ["spend", "test-budget", "--amount", "5.00", "--by", "Test Person"]
    )
    assert result.exit_code == 2
    assert "A pipe is not a yes" in result.output
    assert shared.test_budget() is None, "nothing was approved"


def test_the_amount_must_be_typed_back() -> None:
    """Typing the amount is the act; a name or a yes is not."""
    from typer.testing import CliRunner

    from vp.cli import app
    from vp.session_driver import spend_authorized

    shared.init(by="Test Person")
    assert spend_authorized("$5.00", "Test Person", 500) is True
    assert spend_authorized("yes", "Test Person", 500) is False
    assert spend_authorized("Test Person", "Test Person", 500) is False
    assert spend_authorized("$4.00", "Test Person", 500) is False

    runner = CliRunner()
    result = runner.invoke(app, ["spend", "test-budget"])  # showing it asks nothing
    assert result.exit_code == 0
    assert "No amount is approved" in result.output


# --- asking must cost nothing and change nothing ---------------------------------


def test_asking_about_a_test_video_never_touches_the_record() -> None:
    """A free practice run made these tables appear in the owner's own record."""
    shared.init(by="Test Person")
    record = shared.path()
    before = record.stat().st_mtime_ns

    assert shared.is_test_run("job_whatever") is False
    assert shared.test_budget() is None

    with sqlite3.connect(record) as conn:
        tables = {
            str(row[0])
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
    assert "test_runs" not in tables and "test_budget" not in tables
    assert record.stat().st_mtime_ns == before, "the question changed the record"


def test_a_free_run_needs_no_spend_record_at_all(tmp_path: Any, monkeypatch: Any) -> None:
    """Fault 2: is_test_run raised 'record unavailable' instead of answering no."""
    monkeypatch.setattr(shared, "SPEND_DB_PATH", tmp_path / "no-such-record.db")

    assert shared.is_test_run("job_offline") is False
    assert shared.test_budget() is None
    assert not (tmp_path / "no-such-record.db").exists(), "asking made a record"


def test_a_free_offline_run_still_passes_the_gate_without_a_record(
    session: Any, tmp_path: Any, monkeypatch: Any
) -> None:
    from vp.db.models import Job
    from vp.ids import new_id
    from vp.pipeline import _automatic_note, _refuse_auto_approve_on_real_job

    monkeypatch.setenv("VP_NETWORK_POLICY", "deny")
    monkeypatch.setattr(shared, "SPEND_DB_PATH", tmp_path / "no-such-record.db")
    job = Job(id=new_id("job"), tenant_id="t", format="long_form", stack_profile="offline_fake")
    session.add(job)
    session.flush()

    _refuse_auto_approve_on_real_job(session, job)  # no error, as before this change
    assert _automatic_note(session, job) == "offline test"


def test_an_ordinary_reservation_adds_no_test_tables() -> None:
    shared.init(by="Test Person")
    _reserve("job_ordinary", 100)
    with sqlite3.connect(shared.path()) as conn:
        tables = {
            str(row[0])
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
    assert "test_runs" not in tables, "an ordinary run gained the test tables"


def test_an_older_record_without_the_mark_column_is_read_not_broken() -> None:
    """The column arrived with this change; a record from before it must still answer."""
    _approve(200)
    with sqlite3.connect(shared.path()) as conn:
        conn.execute("ALTER TABLE test_budget RENAME TO test_budget_old")
        conn.execute(
            "CREATE TABLE test_budget (id INTEGER PRIMARY KEY CHECK (id = 1), "
            "amount_minor INTEGER NOT NULL, approved_by TEXT NOT NULL, "
            "approved_at TEXT NOT NULL, expires_at TEXT NOT NULL)"
        )
        conn.execute(
            "INSERT INTO test_budget SELECT id, amount_minor, approved_by, approved_at, "
            "expires_at FROM test_budget_old"
        )
        conn.execute("DROP TABLE test_budget_old")

    state = shared.test_budget()
    assert state is not None
    assert (state["amount_minor"], state["spent_minor"]) == (200, 0)
    # And approving again repairs the record rather than failing on it.
    assert shared.approve_test_budget(amount_minor=300, by="Test Person")["amount_minor"] == 300
    assert shared.test_budget()["left_minor"] == 300  # type: ignore[index]
