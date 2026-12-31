"""The one-prompt driver stops without a cap or a yes, and never passes --auto-approve."""

from __future__ import annotations

import io
import json
import os
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from vp.approvals import bundle_decision_error
from vp.cli import app
from vp.hashing import canonical_hash
from vp.providers.http import ProviderHTTPClient
from vp.session_driver import (
    CommandResult,
    InjectedAnswersError,
    ScriptedAnswers,
    _authorization_status,
    _brief_yaml,
    _failure_text,
    _gate_summary,
    _resolve,
    _Resolved,
    exact_yes,
    gate_accepted,
    gate_choice,
    interactive_terminal,
    run_once,
    spend_authorized,
    subprocess_runner,
)

ROOT = Path(__file__).resolve().parents[1]


def _profile(path: Path, **overrides: object) -> Path:
    data: dict[str, object] = {
        "language": "ur",
        "audience_region": "Pakistan",
        "format": "long_form",
        "target_duration_s": 90,
        "stack_profile": "ollama_cloud_elevenlabs_pixabay",
        "script_style": "news",
        "style": "task15_news",
        "presenter": "off",
        "approver": "Shoaib",
        "max_budget_minor": 200,
    }
    data.update(overrides)
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    return path


def _paused(job: str, gate: str) -> CommandResult:
    text = (
        '{"status": "waiting_approval"}\n'
        "PIPELINE PAUSED: PENDING HUMAN APPROVAL\n"
        f"Job ID: {job}\n"
        f"  vp approve {job} {gate} --by <your-name>\n"
    )
    return CommandResult(0, text, "")


class _FakeVp:
    def __init__(self, job: str = "job_test") -> None:
        self.job = job
        self.calls: list[list[str]] = []
        self.approved: set[str] = set()
        self.fail_capacity = False

    def __call__(self, argv: list[str], env: dict[str, str]) -> CommandResult:
        del env
        self.calls.append(list(argv))
        command = argv[0]
        if command in {"run", "rehearse"}:
            return CommandResult(0, f"Job ID: {self.job}\n", "")
        if command == "approvals":
            return CommandResult(0, f"GATE {argv[3]}\n", "")
        if command == "approve":
            if argv[2] not in self.approved and self.fail_capacity and argv[2] == "approval1":
                pass
            self.approved.add(argv[2])
            return CommandResult(0, f"Approved {argv[2]}\n", "")
        if command == "resume":
            if "--retry-edit" in argv:
                return _paused(self.job, "approval2")
            if "approval1" not in self.approved:
                return _paused(self.job, "approval1")
            if self.fail_capacity and "approval2" not in self.approved:
                return CommandResult(0, "CAPACITY_UNAVAILABLE\n", "")
            if "approval2" not in self.approved:
                return _paused(self.job, "approval2")
            body = json.dumps(
                {"status": "completed", "outputs": {"master": "/tmp/session-master.mp4"}}
            )
            return CommandResult(0, body + "\n", "")
        return CommandResult(1, "", f"unexpected {' '.join(argv)}")


def _no_auto(argv_lists: list[list[str]]) -> None:
    assert all("--auto-approve" not in argv for argv in argv_lists)


def test_missing_cap_does_not_start_a_job(tmp_path: Path) -> None:
    profile = _profile(tmp_path / "owner.yaml", max_budget_minor=None)
    fake = _FakeVp()
    result = run_once(
        "Green tea harvest",
        profile_path=profile,
        work_dir=tmp_path / "work",
        answers=ScriptedAnswers([]),
        runner=fake,
        env={"VP_NETWORK_POLICY": "deny"},
    )
    assert result.status == "need_cap"
    assert result.commands == []
    assert fake.calls == []
    assert not (tmp_path / "work" / "run_approvals").exists()


def test_missing_brief_yes_writes_no_spend_file(tmp_path: Path) -> None:
    profile = _profile(tmp_path / "owner.yaml")
    fake = _FakeVp()
    result = run_once(
        "Green tea harvest",
        profile_path=profile,
        work_dir=tmp_path / "work",
        answers=ScriptedAnswers(["no"]),
        runner=fake,
        env={"VP_NETWORK_POLICY": "deny"},
    )
    assert result.status == "stopped"
    assert result.commands == []
    assert list((tmp_path / "work").glob("**/run_approvals/*.json")) == []


def test_missing_approval_yes_does_not_approve_or_auto_approve(tmp_path: Path) -> None:
    profile = _profile(tmp_path / "owner.yaml")
    fake = _FakeVp()
    result = run_once(
        "Green tea harvest",
        profile_path=profile,
        work_dir=tmp_path / "work",
        answers=ScriptedAnswers(["yes", "$2.00", ""]),
        runner=fake,
        env={"VP_NETWORK_POLICY": "deny"},
    )
    assert result.status == "stopped"
    assert result.correction == ""
    assert "not accepted" in result.message
    assert not any(argv[0] == "approve" for argv in result.commands)
    _no_auto(result.commands)
    assert [argv[0] for argv in result.commands] == ["run", "resume", "approvals"]


def test_happy_path_records_the_person_and_never_auto_approves(tmp_path: Path) -> None:
    profile = _profile(tmp_path / "owner.yaml")
    fake = _FakeVp()
    result = run_once(
        "60s, english, shorts, audience Pakistan | A video about green tea",
        profile_path=profile,
        work_dir=tmp_path / "work",
        answers=ScriptedAnswers(["yes", "$2.00", "yes", "yes"]),
        runner=fake,
        env={"VP_NETWORK_POLICY": "deny"},
    )
    assert result.status == "delivered"
    assert result.master_path == "/tmp/session-master.mp4"
    _no_auto(result.commands)
    assert [argv[0] for argv in result.commands] == [
        "run",
        "resume",
        "approvals",
        "approve",
        "resume",
        "approvals",
        "approve",
        "resume",
    ]
    spend = json.loads(Path(result.spend_path).read_text(encoding="utf-8"))
    assert spend["approved_by"] == "Shoaib"
    assert spend["max_budget_minor"] == 200
    assert spend["confirmed_with"] == "cap"
    assert spend["tty"] is True
    assert spend["text_provider"] == ""
    assert spend["text_model"] == ""
    created = datetime.fromisoformat(spend["created_at"].replace("Z", "+00:00"))
    expires = datetime.fromisoformat(spend["expires_at"].replace("Z", "+00:00"))
    assert expires - created == timedelta(hours=3)
    assert spend["provider"] == "ollama_cloud_elevenlabs_pixabay"
    assert spend["currency"] == "USD"
    brief = yaml.safe_load((tmp_path / "work" / "brief.yaml").read_text(encoding="utf-8"))
    assert brief["language"] == "en"
    assert brief["format"] == "shorts"
    assert brief["target_duration_s"] == 60
    assert "green tea" in brief["topic"]
    assert "artifacts" not in Path(result.spend_path).parts


def test_picture_change_retries_the_edit_without_auto_approve(tmp_path: Path) -> None:
    profile = _profile(tmp_path / "owner.yaml")
    fake = _FakeVp()
    result = run_once(
        "Green tea harvest",
        profile_path=profile,
        work_dir=tmp_path / "work",
        answers=ScriptedAnswers(["yes", "$2.00", "yes", "change the pictures", "yes"]),
        runner=fake,
        env={"VP_NETWORK_POLICY": "deny"},
    )
    assert result.status == "delivered"
    retry = [argv for argv in result.commands if "--retry-edit" in argv]
    assert len(retry) == 1
    assert retry[0][0] == "resume"
    _no_auto(result.commands)


def test_approval1_correction_needs_a_new_yes(tmp_path: Path) -> None:
    profile = _profile(tmp_path / "owner.yaml")
    fake = _FakeVp()
    result = run_once(
        "Green tea harvest",
        profile_path=profile,
        work_dir=tmp_path / "work",
        answers=ScriptedAnswers(["yes", "$2.00", "c", "shorter opening", "no"]),
        runner=fake,
        env={"VP_NETWORK_POLICY": "deny"},
    )
    assert result.status == "stopped"
    assert [argv[0] for argv in result.commands].count("run") == 1
    assert not any(argv[0] == "approve" for argv in result.commands)


def test_a_single_word_typo_at_approval1_does_not_start_another_job(tmp_path: Path) -> None:
    """`ues` for `yes` must stop, not become a topic amendment and a second 4¢ run."""
    profile = _profile(tmp_path / "owner.yaml")
    fake = _FakeVp()
    result = run_once(
        "Green tea harvest",
        profile_path=profile,
        work_dir=tmp_path / "work",
        answers=ScriptedAnswers(["yes", "$2.00", "ues", "no"]),
        runner=fake,
        env={"VP_NETWORK_POLICY": "deny"},
    )
    assert result.status == "stopped"
    assert [argv[0] for argv in result.commands].count("run") == 1
    assert not any(argv[0] == "approve" for argv in result.commands)


def test_face_profile_stops_without_presenter_yes(tmp_path: Path) -> None:
    profile = _profile(
        tmp_path / "owner.yaml",
        stack_profile="ollama_cloud_elevenlabs_pixabay_lipsync",
    )
    fake = _FakeVp()
    result = run_once(
        "Green tea harvest",
        profile_path=profile,
        work_dir=tmp_path / "work",
        answers=ScriptedAnswers(["yes", "$2.00", "yes", "no"]),
        runner=fake,
        env={"VP_NETWORK_POLICY": "deny"},
    )
    assert result.status == "need_presenter"
    resumes = [argv for argv in result.commands if argv[0] == "resume"]
    assert len(resumes) == 1
    _no_auto(result.commands)


def test_capacity_failure_does_not_submit_another_job(tmp_path: Path) -> None:
    # The lip-sync profile still has the presenter gate; asking for a presenter by
    # name is refused earlier (see the test below).
    profile = _profile(
        tmp_path / "owner.yaml", stack_profile="ollama_cloud_elevenlabs_pixabay_lipsync"
    )
    fake = _FakeVp()
    fake.fail_capacity = True
    result = run_once(
        "Green tea harvest",
        profile_path=profile,
        work_dir=tmp_path / "work",
        answers=ScriptedAnswers(["yes", "$2.00", "yes", "yes"]),
        runner=fake,
        env={"VP_NETWORK_POLICY": "deny"},
    )
    assert result.status == "capacity_unavailable"
    assert [argv[0] for argv in result.commands].count("run") == 1
    _no_auto(result.commands)


@pytest.mark.parametrize(
    ("prompt", "changes"),
    [
        ("presenter footage | Green tea harvest", {}),
        ("Presenter Photo, 60 seconds | Green tea harvest", {}),
        ("Green tea harvest", {"presenter": "footage"}),
        ("Green tea harvest", {"presenter": "photo"}),
        (
            "presenter photo | Green tea harvest",
            {"stack_profile": "ollama_cloud_elevenlabs_pixabay_lipsync"},
        ),
        # Without the bar the words are part of the topic, and were silently ignored.
        ("Green tea harvest, presenter photo", {}),
    ],
)
def test_a_presenter_is_refused_before_anything_is_paid(
    tmp_path: Path, prompt: str, changes: dict[str, object]
) -> None:
    """The session cannot hand over the person's video or photo, so it must not start."""
    fake = _FakeVp()
    result = run_once(
        prompt,
        profile_path=_profile(tmp_path / "owner.yaml", **changes),
        work_dir=tmp_path / "work",
        answers=ScriptedAnswers(["yes", "$2.00", "yes", "yes", "yes"]),
        runner=fake,
        env={"VP_NETWORK_POLICY": "deny"},
    )
    assert result.status == "stopped"
    assert "not connected" in result.message
    assert "without the person" in result.message
    assert fake.calls == [] and result.commands == []


def test_a_presenter_typed_as_a_correction_stops_too(tmp_path: Path) -> None:
    fake = _FakeVp()
    result = run_once(
        "Green tea harvest",
        profile_path=_profile(tmp_path / "owner.yaml"),
        work_dir=tmp_path / "work",
        answers=ScriptedAnswers(
            ["yes", "$2.00", "c", "use a presenter photo", "yes", "$2.00", "yes", "yes"]
        ),
        runner=fake,
        env={"VP_NETWORK_POLICY": "deny"},
    )
    assert result.status == "stopped"
    assert "not connected" in result.message
    assert [argv[0] for argv in fake.calls].count("run") == 1  # no second paid job


@pytest.mark.parametrize(
    ("prompt", "changes", "command"),
    [
        ("presenter off | Old TV presenter footage found", {}, "run"),
        ("presenter off | Green tea harvest", {"presenter": "photo"}, "run"),
        ("presenter photo | Green tea harvest", {"offline": True}, "demo"),
        (
            "presenter photo | Green tea harvest",
            {"stack_profile": "offline_lipsync_rehearsal"},
            "rehearse",
        ),
    ],
)
def test_presenter_off_and_offline_runs_still_start(
    tmp_path: Path, prompt: str, changes: dict[str, object], command: str
) -> None:
    seen: list[str] = []

    def runner(argv: list[str], env: dict[str, str]) -> CommandResult:
        del env
        seen.append(argv[0])
        return CommandResult(2, "", "stop after the start")

    run_once(
        prompt,
        profile_path=_profile(tmp_path / "owner.yaml", **changes),
        work_dir=tmp_path / "work",
        answers=ScriptedAnswers(["yes", "$2.00"]),
        runner=runner,
        env={"VP_NETWORK_POLICY": "deny"},
    )
    assert seen[0] == command
    brief = yaml.safe_load((tmp_path / "work" / "brief.yaml").read_text(encoding="utf-8"))
    assert brief["presenter"] == ("off" if command == "run" else "photo")


def test_rehearsal_requires_deny_and_uses_rehearse(tmp_path: Path) -> None:
    profile = _profile(tmp_path / "owner.yaml", stack_profile="offline_lipsync_rehearsal")
    blocked = run_once(
        "Green tea harvest",
        profile_path=profile,
        work_dir=tmp_path / "blocked",
        answers=ScriptedAnswers(["yes"]),
        runner=_FakeVp(),
        env={"VP_NETWORK_POLICY": "allow_listed"},
    )
    assert blocked.status == "failed"
    assert blocked.commands == []

    fake = _FakeVp()

    def fail_rehearse(argv: list[str], env: dict[str, str]) -> CommandResult:
        if argv[0] == "rehearse":
            fake.calls.append(argv)
            return CommandResult(2, "", "rehearsal stopped in the test")
        return fake(argv, env)

    allowed = run_once(
        "Green tea harvest",
        profile_path=profile,
        work_dir=tmp_path / "allowed",
        answers=ScriptedAnswers(["yes"]),
        runner=fail_rehearse,
        env={"VP_NETWORK_POLICY": "deny"},
    )
    assert allowed.status == "failed"
    assert fake.calls[0][0] == "rehearse"
    assert "--auto-approve" not in fake.calls[0]
    assert list((tmp_path / "allowed").glob("run_approvals/*.json")) == []


def test_offline_profile_uses_fixtures_and_strips_paid_keys(tmp_path: Path) -> None:
    profile = _profile(tmp_path / "owner.yaml", offline=True)
    seen: dict[str, object] = {}

    def recording(argv: list[str], env: dict[str, str]) -> CommandResult:
        seen["argv"] = list(argv)
        seen["env"] = dict(env)
        return CommandResult(2, "", "error: stopped before any fixture stage\n")

    result = run_once(
        "Green tea harvest in Hunza",
        profile_path=profile,
        work_dir=tmp_path / "work",
        answers=ScriptedAnswers(["yes"]),
        runner=recording,
        env={
            "VP_NETWORK_POLICY": "allow_listed",
            "VP_M1_PROVIDER": "openai",
            "VP_M1_MODEL": "gpt-4o",
            "OPENAI_API_KEY": "sk-test",
            "ELEVENLABS_API_KEY": "voice",
            "PIXABAY_API_KEY": "stock",
            "OPENROUTER_API_KEY": "router",
        },
    )
    argv = seen["argv"]
    env = seen["env"]
    assert isinstance(argv, list)
    assert isinstance(env, dict)
    assert argv[:2] == ["demo", "offline-e2e"]
    assert "--topic" in argv and "Green tea harvest in Hunza" in argv
    assert "--no-shorts" in argv
    assert "--auto-approve" not in argv
    assert env["VP_NETWORK_POLICY"] == "deny"
    assert "VP_M1_PROVIDER" not in env
    assert "OPENAI_API_KEY" not in env
    assert "ELEVENLABS_API_KEY" not in env
    assert "PIXABAY_API_KEY" not in env
    assert "OPENROUTER_API_KEY" not in env
    assert result.status == "failed"
    assert "stopped before any fixture stage" in result.message
    assert list((tmp_path / "work").glob("run_approvals/*.json")) == []


def test_production_run_uses_allow_listed_when_the_shell_denies_network(tmp_path: Path) -> None:
    profile = _profile(tmp_path / "owner.yaml", stack_profile="openai_elevenlabs_pixabay")
    seen: dict[str, str] = {}

    def runner(argv: list[str], env: dict[str, str]) -> CommandResult:
        seen["policy"] = env["VP_NETWORK_POLICY"]
        seen["provider"] = env["VP_M1_PROVIDER"]
        seen["model"] = env["VP_M1_MODEL"]
        seen["command"] = argv[0]
        return CommandResult(2, "", "stop after the policy is set")

    result = run_once(
        "Green tea harvest in Hunza",
        profile_path=profile,
        work_dir=tmp_path / "work",
        answers=ScriptedAnswers(["yes", "$2.00"]),
        runner=runner,
        env={"VP_NETWORK_POLICY": "deny", "VP_M1_PROVIDER": "ollama", "VP_M1_MODEL": "gemma4:31b"},
    )
    assert result.status == "failed"
    assert seen["command"] == "run"
    assert seen["policy"] == "allow_listed"
    assert seen["provider"] == "openrouter"
    assert seen["model"] == "openai/gpt-6-luna"


def test_unquoted_presenter_off_is_written_as_the_word_off(tmp_path: Path) -> None:
    profile = tmp_path / "owner.yaml"
    profile.write_text(
        "language: ur\n"
        "format: long_form\n"
        "target_duration_s: 90\n"
        "stack_profile: ollama_cloud_elevenlabs_pixabay\n"
        "style: task15_news\n"
        "script_style: news\n"
        "presenter: off\n"
        "approver: Shoaib\n"
        "max_budget_minor: 180\n",
        encoding="utf-8",
    )
    seen: dict[str, object] = {}

    def runner(argv: list[str], env: dict[str, str]) -> CommandResult:
        del env
        if argv[0] == "run":
            seen["brief"] = yaml.safe_load(Path(argv[1]).read_text(encoding="utf-8"))
            return CommandResult(2, "", "stop after the brief")
        return CommandResult(1, "", "unexpected")

    result = run_once(
        "Green tea harvest in Hunza",
        profile_path=profile,
        work_dir=tmp_path / "plain",
        answers=ScriptedAnswers(["yes", "$1.80"]),
        runner=runner,
        env={"VP_NETWORK_POLICY": "deny"},
    )
    brief = seen["brief"]
    assert isinstance(brief, dict)
    assert brief["presenter"] == "off"
    assert isinstance(brief["presenter"], str)
    assert result.status == "failed"


def test_failure_text_prefers_the_stage_error_lines() -> None:
    message = _failure_text(
        CommandResult(
            1,
            "",
            "Evidence review: failed after 1.2s (ollama_cloud_evidence_review)\n"
            "error: Evidence review failed closed: 3 unsupported, 0 conflicting claims\n"
            "error: Claim c2 is unsupported: no source for the harvest figure\n"
            "Traceback (most recent call last):\n"
            '  File "pipeline.py", line 1, in run\n',
        )
    )
    assert "3 unsupported, 0 conflicting claims" in message
    assert "Claim c2 is unsupported: no source for the harvest figure" in message
    assert "Traceback" not in message
    assert "pipeline.py" not in message


def test_failure_text_keeps_the_unsupported_claims() -> None:
    message = _failure_text(
        CommandResult(
            1,
            "",
            "PipelineFailure: Evidence review failed closed: 6 unsupported\n"
            "Claim c2 is unsupported: no source for the harvest figure\n"
            "Traceback (most recent call last):\n",
        )
    )
    assert "6 unsupported" in message
    assert "Claim c2 is unsupported: no source for the harvest figure" in message


def test_a_qualified_yes_does_not_start_the_job(tmp_path: Path) -> None:
    profile = _profile(tmp_path / "owner.yaml")
    fake = _FakeVp()
    for replies in ([], [""], ["yes, but remove the price"]):
        result = run_once(
            "Green tea harvest",
            profile_path=profile,
            work_dir=tmp_path / "work",
            answers=ScriptedAnswers(list(replies)),
            runner=fake,
            env={"VP_NETWORK_POLICY": "deny"},
        )
        assert result.status == "stopped"
        assert result.commands == []
        assert not (tmp_path / "work" / "run_approvals").exists()


def test_typing_yes_does_not_authorize_the_spend(tmp_path: Path) -> None:
    profile = _profile(tmp_path / "owner.yaml")
    fake = _FakeVp()
    result = run_once(
        "Green tea harvest",
        profile_path=profile,
        work_dir=tmp_path / "work",
        answers=ScriptedAnswers(["yes", "yes"]),
        runner=fake,
        env={"VP_NETWORK_POLICY": "deny"},
    )
    assert result.status == "stopped"
    assert "not authorized" in result.message
    assert result.commands == []


def test_typing_the_cap_authorizes_the_spend(tmp_path: Path) -> None:
    profile = _profile(tmp_path / "owner.yaml")
    fake = _FakeVp()
    result = run_once(
        "Green tea harvest",
        profile_path=profile,
        work_dir=tmp_path / "work",
        answers=ScriptedAnswers(["yes", "$2.00", ""]),
        runner=fake,
        env={"VP_NETWORK_POLICY": "deny"},
    )
    assert result.commands[0][0] == "run"
    spend = json.loads(Path(result.spend_path).read_text(encoding="utf-8"))
    assert spend["confirmed_with"] == "cap"
    assert spend["max_budget_minor"] == 200


def test_yes_but_at_the_gate_is_a_correction(tmp_path: Path) -> None:
    profile = _profile(tmp_path / "owner.yaml")
    fake = _FakeVp()
    result = run_once(
        "Green tea harvest",
        profile_path=profile,
        work_dir=tmp_path / "work",
        answers=ScriptedAnswers(["yes", "$2.00", "yes, but cut the opening"]),
        runner=fake,
        env={"VP_NETWORK_POLICY": "deny"},
    )
    assert result.status == "stopped"
    assert not any(argv[0] == "approve" for argv in result.commands)
    assert [argv[0] for argv in result.commands].count("run") == 1


def test_exact_yes_and_spend_match_only_the_typed_value() -> None:
    assert exact_yes("yes")
    assert exact_yes("  Y \n")
    assert not exact_yes("yes, but remove X")
    assert not exact_yes("")
    assert spend_authorized("$2.00", "Shoaib", 200)
    assert not spend_authorized("$2", "Shoaib", 200)
    assert not spend_authorized("$2.0", "Shoaib", 200)
    assert not spend_authorized("Shoaib", "Shoaib", 200)
    assert not spend_authorized("2.00", "Shoaib", 200)
    assert not spend_authorized("yes", "Shoaib", 200)
    assert not spend_authorized("", "Shoaib", 200)
    assert gate_accepted("y", "Approve the preview? yes")
    assert gate_accepted("yes", "WARNING  only 12 of 34")
    assert not gate_accepted("y", "WARNING  only 12 of 34")
    # A stray backtick once turned an approval into a topic amendment and a second
    # paid job. Punctuation around the word is a typo, not a correction.
    assert exact_yes("`yes")
    assert exact_yes("yes.")
    assert exact_yes("'Y'")
    assert gate_accepted("`yes", "WARNING  only 12 of 34")
    assert not exact_yes("`yes, but remove the hook")
    # Approval 1 is single-key: only c opens text entry, so a chatty yes or a
    # typo cannot become a correction and a second paid run.
    assert gate_choice("yes please") == "other"
    assert gate_choice("ues") == "other"
    assert gate_choice("`yes`") == "yes"
    assert gate_choice("") == "no"
    assert gate_choice("c") == "correct"
    assert gate_choice("correct") == "correct"


def test_a_pipe_is_not_a_terminal() -> None:
    assert interactive_terminal(io.StringIO("yes\n"), io.StringIO()) is False


def test_vp_run_creates_no_stage_before_the_spend_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[str] = []

    def refuse_provider(self: ProviderHTTPClient, method: str, url: str, **kwargs: object) -> None:
        del self, kwargs
        calls.append(f"{method} {url}")
        raise AssertionError("a provider call ran before any spend file")

    monkeypatch.setattr(ProviderHTTPClient, "request", refuse_provider)
    monkeypatch.setenv("VP_NETWORK_POLICY", "deny")
    work = tmp_path / "work"
    brief = tmp_path / "brief.yaml"
    brief.write_text(
        "topic: Oil market spike\n"
        "language: en\n"
        "format: long_form\n"
        "target_duration_s: 30\n"
        "profile: ollama_cloud_elevenlabs_pixabay\n"
        "style: fast_explainer\n"
        "script_style: news\n"
        'presenter: "off"\n',
        encoding="utf-8",
    )
    db = work / "jobs.db"
    result = CliRunner().invoke(
        app,
        ["run", str(brief), "--work-dir", str(work), "--db-url", f"sqlite:///{db.resolve()}"],
    )
    assert result.exit_code == 0, result.output
    assert "Job ID:" in result.output
    assert calls == []
    assert list(work.glob("run_approvals/*.json")) == []
    connection = sqlite3.connect(db)
    try:
        stages = connection.execute("select count(*) from stage_runs").fetchone()
        jobs = connection.execute("select count(*) from jobs").fetchone()
    finally:
        connection.close()
    assert stages is not None and stages[0] == 0
    assert jobs is not None and jobs[0] == 1


def test_a_dollar_amount_in_the_topic_does_not_set_the_cap(tmp_path: Path) -> None:
    profile = _profile(tmp_path / "owner.yaml")
    fake = _FakeVp()
    result = run_once(
        "The $5 billion IMF loan",
        profile_path=profile,
        work_dir=tmp_path / "work",
        answers=ScriptedAnswers(["yes", "$2.00", "yes", "yes"]),
        runner=fake,
        env={"VP_NETWORK_POLICY": "deny"},
    )
    assert result.status == "delivered"
    spend = json.loads(Path(result.spend_path).read_text(encoding="utf-8"))
    assert spend["max_budget_minor"] == 200
    brief = yaml.safe_load((tmp_path / "work" / "brief.yaml").read_text(encoding="utf-8"))
    assert brief["topic"] == "The $5 billion IMF loan"
    assert brief["format"] == "long_form"
    assert brief["render_short"] is False
    assert brief["language"] == "ur"


def test_english_inside_the_topic_is_not_a_language_override(tmp_path: Path) -> None:
    profile = _profile(tmp_path / "owner.yaml", offline=True)
    result = run_once(
        "English Premier League title race",
        profile_path=profile,
        work_dir=tmp_path / "work",
        answers=ScriptedAnswers(["no"]),
        runner=_FakeVp(),
        env={"VP_NETWORK_POLICY": "deny"},
    )
    assert result.status == "stopped"
    log_path = tmp_path / "work" / "session.jsonl"
    log = log_path.read_text(encoding="utf-8")
    assert "From your sentence: none" in log
    assert "Language: ur" in log
    # Windows stores no Unix permission bits, so 0600 cannot show up in st_mode there.
    if os.name != "nt":
        assert log_path.stat().st_mode & 0o777 == 0o600


def test_overrides_before_the_delimiter_are_kept(tmp_path: Path) -> None:
    profile = _profile(tmp_path / "owner.yaml", offline=True)
    result = run_once(
        "english | English Premier League title race",
        profile_path=profile,
        work_dir=tmp_path / "work",
        answers=ScriptedAnswers(["no"]),
        runner=_FakeVp(),
        env={"VP_NETWORK_POLICY": "deny"},
    )
    assert result.status == "stopped"
    log = (tmp_path / "work" / "session.jsonl").read_text(encoding="utf-8")
    assert "From your sentence: language en" in log
    assert "English Premier League title race" in log


def test_an_unknown_profile_does_not_start(tmp_path: Path) -> None:
    profile = _profile(tmp_path / "owner.yaml", stack_profile="youtube_public")
    result = run_once(
        "Green tea harvest",
        profile_path=profile,
        work_dir=tmp_path / "work",
        answers=ScriptedAnswers(["yes"]),
        runner=_FakeVp(),
        env={"VP_NETWORK_POLICY": "deny"},
    )
    assert result.status == "stopped"
    assert result.commands == []
    assert "allowlist" in result.message


def test_example_profile_does_not_grant_a_cap_or_a_name() -> None:
    data = yaml.safe_load((ROOT / "config/owner_profile.example.yaml").read_text(encoding="utf-8"))
    assert "max_budget_minor" not in data
    assert data["approver"] == "Your Name"


def test_bundle_decision_compares_the_hash_on_screen() -> None:
    bundle = {"kind": "approval2", "timeline_hash": "abc"}
    current = canonical_hash(bundle)
    assert bundle_decision_error(stored_hash=current, bundle=bundle, seen_hash=current) == ""
    assert "on screen" in bundle_decision_error(
        stored_hash=current, bundle=bundle, seen_hash="0" * 64
    )
    assert "changed" in bundle_decision_error(
        stored_hash="0" * 64, bundle=bundle, seen_hash=current
    )


def test_scripted_answers_cannot_start_a_paid_subprocess(tmp_path: Path) -> None:
    profile = _profile(tmp_path / "owner.yaml")
    with pytest.raises(InjectedAnswersError, match="paid"):
        run_once(
            "Green tea harvest",
            profile_path=profile,
            work_dir=tmp_path / "work",
            answers=ScriptedAnswers(["yes", "$2.00", "yes", "yes"]),
            runner=subprocess_runner,
            env={"VP_NETWORK_POLICY": "deny"},
        )
    assert not (tmp_path / "work" / "jobs.db").exists()


def test_a_style_word_before_the_delimiter_sets_script_style(tmp_path: Path) -> None:
    profile = _profile(tmp_path / "owner.yaml", offline=True, script_style="explainer")
    result = run_once(
        "english news profile openai_elevenlabs_pixabay | Wheat support price",
        profile_path=profile,
        work_dir=tmp_path / "work",
        answers=ScriptedAnswers(["no"]),
        runner=_FakeVp(),
        env={"VP_NETWORK_POLICY": "deny"},
    )
    assert result.status == "stopped"
    assert result.commands == []
    log = (tmp_path / "work" / "session.jsonl").read_text(encoding="utf-8")
    assert "script style news" in log
    assert "language en" in log
    assert "Script style: news" in log
    assert "Wheat support price" in log


@pytest.mark.parametrize("speaking", ["friend", ""])
def test_the_speaking_style_of_the_settings_file_reaches_the_brief(
    tmp_path: Path, speaking: str
) -> None:
    profile = _profile(tmp_path / "owner.yaml", offline=True, speaking_style=speaking)
    run_once(
        "Green tea harvest",
        profile_path=profile,
        work_dir=tmp_path / "work",
        answers=ScriptedAnswers(["yes"] * 4),
        runner=_FakeVp(),
        env={"VP_NETWORK_POLICY": "deny"},
    )
    (brief,) = (tmp_path / "work").rglob("*brief*.yaml")
    saved = yaml.safe_load(brief.read_text(encoding="utf-8"))
    # Without a choice the brief stays as it was, so saved steps are found again.
    assert saved.get("speaking_style") == (speaking or None)
    log = (tmp_path / "work" / "session.jsonl").read_text(encoding="utf-8")
    assert f"Speaking style: {speaking or 'unset'}" in log


def test_a_style_word_inside_the_topic_stays_in_the_topic(tmp_path: Path) -> None:
    profile = _profile(tmp_path / "owner.yaml", offline=True, script_style="explainer")
    result = run_once(
        "english | news about the wheat support price",
        profile_path=profile,
        work_dir=tmp_path / "work",
        answers=ScriptedAnswers(["no"]),
        runner=_FakeVp(),
        env={"VP_NETWORK_POLICY": "deny"},
    )
    assert result.status == "stopped"
    log = (tmp_path / "work" / "session.jsonl").read_text(encoding="utf-8")
    assert "script style" not in log
    assert "Script style: explainer" in log
    assert "news about the wheat support price" in log


def test_two_style_words_before_the_delimiter_start_no_job(tmp_path: Path) -> None:
    profile = _profile(tmp_path / "owner.yaml", offline=True)
    result = run_once(
        "news explainer | Wheat support price",
        profile_path=profile,
        work_dir=tmp_path / "work",
        answers=ScriptedAnswers(["yes"]),
        runner=_FakeVp(),
        env={"VP_NETWORK_POLICY": "deny"},
    )
    assert result.status == "failed"
    assert result.commands == []
    assert "more than one script style" in result.message


def test_marketing_without_an_offer_starts_no_job(tmp_path: Path) -> None:
    profile = _profile(tmp_path / "owner.yaml", offline=True)
    result = run_once(
        "english marketing | Noor Tea Co. monthly green tea box",
        profile_path=profile,
        work_dir=tmp_path / "work",
        answers=ScriptedAnswers(["yes"]),
        runner=_FakeVp(),
        env={"VP_NETWORK_POLICY": "deny"},
    )
    assert result.status == "failed"
    assert result.commands == []
    assert "offer" in result.message


def test_marketing_offer_facts_are_written_on_the_brief(tmp_path: Path) -> None:
    profile = yaml.safe_load(
        _profile(tmp_path / "owner.yaml", offline=True).read_text(encoding="utf-8")
    )
    resolved, error = _resolve(
        "english marketing 45s | Noor Tea Co. monthly green tea box"
        " || The first box ships free"
        " || cta: Start your first box at example.com/noor",
        profile,
    )
    assert error == ""
    assert resolved is not None
    brief = yaml.safe_load(_brief_yaml(resolved, resolved.topic))
    assert brief["script_style"] == "marketing"
    assert brief["target_duration_s"] == 45
    assert brief["offer_facts"] == ["The first box ships free"]
    assert brief["cta"] == "Start your first box at example.com/noor"
    assert brief["topic"] == "Noor Tea Co. monthly green tea box"


def test_an_angle_bracket_topic_starts_no_job(tmp_path: Path) -> None:
    profile = _profile(tmp_path / "owner.yaml", offline=True)
    result = run_once(
        "english news | <that topic>",
        profile_path=profile,
        work_dir=tmp_path / "work",
        answers=ScriptedAnswers(["yes"]),
        runner=_FakeVp(),
        env={"VP_NETWORK_POLICY": "deny"},
    )
    assert result.status == "failed"
    assert result.commands == []
    assert "placeholder" in result.message


def test_an_unrecognized_lead_is_rejected(tmp_path: Path) -> None:
    profile = _profile(tmp_path / "owner.yaml", offline=True)
    result = run_once(
        "Imran | Khan",
        profile_path=profile,
        work_dir=tmp_path / "work",
        answers=ScriptedAnswers(["yes"]),
        runner=_FakeVp(),
        env={"VP_NETWORK_POLICY": "deny"},
    )
    assert result.status == "failed"
    assert result.commands == []
    assert "not a recognized override" in result.message
    assert "Put the topic after |" in result.message
    assert "Imran" in result.message


def test_the_seen_bundle_hash_is_sent_to_approve(tmp_path: Path) -> None:
    digest = "ab" * 32
    fake = _FakeVp()

    def runner(argv: list[str], env: dict[str, str]) -> CommandResult:
        if argv[0] == "approvals":
            fake.calls.append(list(argv))
            return CommandResult(0, f"Bundle hash: {digest}\n", "")
        return fake(argv, env)

    result = run_once(
        "Green tea harvest",
        profile_path=_profile(tmp_path / "owner.yaml"),
        work_dir=tmp_path / "work",
        answers=ScriptedAnswers(["yes", "$2.00", "yes", "yes"]),
        runner=runner,
        env={"VP_NETWORK_POLICY": "deny"},
    )
    assert result.status == "delivered"
    approved = [argv for argv in result.commands if argv[0] == "approve"]
    assert approved
    assert approved[0][approved[0].index("--seen-hash") + 1] == digest


def test_approval2_summary_names_the_proxy_and_the_warning(tmp_path: Path) -> None:
    shown = "\n".join(
        [
            "Proxy Video Path: /tmp/proxy.mp4",
            "Proxy duration s: 91.2",
            "Proxy SHA256: 4be1aaaa",
            "Timeline hash: abcdef019999",
            "Distinct Clips Count: 12",
            "Scenes Matching Own Query Count: 12/34",
            "Proxy QC: pass (12/12)",
            "Edit QC: pass (50/50)",
            "Policy QC: pass (8/8)",
            "  Licence:          fixture, no Pixabay licence",
        ]
    )
    resolved = _Resolved(
        topic="tea",
        language="en",
        format="long_form",
        duration_s=90,
        stack_profile="offline_fake",
        style="fast_explainer",
        script_style="",
        audience_region="",
        presenter="off",
        cap_minor=None,
        approver="Shoaib",
        offline=True,
    )
    text = _gate_summary(
        "approval2",
        "job_test",
        shown,
        tmp_path / "approval2.md",
        resolved,
        None,
        "Spend authorization has 151 minutes left.",
    )
    assert "Watch    /tmp/proxy.mp4" in text
    assert "sha 4be1aaaa" in text
    assert "QC       proxy 12/12 · edit 50/50 · policy 8/8 passed" in text
    assert "12 downloaded for 34 scenes" in text
    assert "WARNING  only 12 of 34 stock scenes" in text
    assert "needs 17" in text
    assert "type the word yes" in text
    assert "⚠" not in text


def test_an_unsupported_fixture_stops_the_driver(tmp_path: Path) -> None:
    work = tmp_path / "work"

    def runner(argv: list[str], env: dict[str, str]) -> CommandResult:
        del env
        if argv[0] == "demo":
            return CommandResult(0, "Job ID: job_ev\n", "")
        if argv[0] == "resume":
            (work / "evidence-claims.json").write_text(
                json.dumps(
                    {
                        "claims": [
                            {
                                "statement": "The fixture claim has no source.",
                                "note": "fixture unsupported",
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            return CommandResult(
                1, "", "error: EVIDENCE_UNVERIFIED: evidence review failed closed\n"
            )
        return CommandResult(1, "", "unexpected")

    result = run_once(
        "Green tea harvest",
        profile_path=_profile(tmp_path / "owner.yaml", offline=True),
        work_dir=work,
        answers=ScriptedAnswers(["yes"]),
        runner=runner,
        env={"VP_NETWORK_POLICY": "deny"},
    )
    assert result.status == "evidence_stopped"
    assert "The fixture claim has no source." in result.message
    assert "fixture unsupported" in result.message


def test_dropping_unsupported_claims_archives_the_report_and_starts_a_new_job(
    tmp_path: Path,
) -> None:
    work = tmp_path / "work"
    report = {
        "code": "EVIDENCE_UNVERIFIED",
        "unsupported_count": 1,
        "conflicting_count": 0,
        "repair_attempt": 2,
        "claims": [
            {
                "claim_id": "c1",
                "statement": "The fixture claim has no source.",
                "status": "unsupported",
                "note": "fixture unsupported",
            }
        ],
    }
    original = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    topics: list[str] = []
    jobs = iter(["job_ev1", "job_ev2"])

    def runner(argv: list[str], env: dict[str, str]) -> CommandResult:
        del env
        if argv[0] == "run":
            brief = yaml.safe_load(Path(argv[1]).read_text(encoding="utf-8"))
            topics.append(str(brief["topic"]))
            return CommandResult(0, f"Job ID: {next(jobs)}\n", "")
        if argv[0] == "resume":
            if argv[1] == "job_ev1":
                (work / "evidence-claims.json").write_text(original, encoding="utf-8")
                return CommandResult(
                    1, "", "error: EVIDENCE_UNVERIFIED: evidence review failed closed\n"
                )
            return CommandResult(
                0,
                json.dumps({"status": "completed", "outputs": {"master": "/tmp/after-drop.mp4"}})
                + "\n",
                "",
            )
        return CommandResult(1, "", "unexpected")

    result = run_once(
        "Green tea harvest",
        profile_path=_profile(tmp_path / "owner.yaml"),
        work_dir=work,
        answers=ScriptedAnswers(["yes", "$2.00", " YES ", "yes", "$2.00"]),
        runner=runner,
        env={"VP_NETWORK_POLICY": "deny"},
    )
    assert result.status == "delivered"
    assert result.master_path == "/tmp/after-drop.mp4"
    assert len(topics) == 2
    assert "Leave out these claims:" in topics[1]
    assert "The fixture claim has no source." in topics[1]
    archived = work / "evidence-claims.job_ev1.json"
    assert archived.read_text(encoding="utf-8") == original
    decision = json.loads((work / "evidence-drop.job_ev1.json").read_text(encoding="utf-8"))
    assert decision["old_job_id"] == "job_ev1"
    assert decision["decided_by"] == "Shoaib"
    assert decision["answer"] == " YES "
    assert decision["archived_report"] == "evidence-claims.job_ev1.json"
    assert decision["dropped_claims"] == report["claims"]
    assert decision["created_at"].endswith("Z")
    assert (work / "run_approvals" / "job_ev1.json").is_file()
    assert "job_ev1" in result.message
    assert "evidence-claims.job_ev1.json" in result.message
    _no_auto(result.commands)


def test_anything_but_yes_keeps_the_evidence_stop_and_the_report(tmp_path: Path) -> None:
    work = tmp_path / "work"
    creates: list[list[str]] = []

    def runner(argv: list[str], env: dict[str, str]) -> CommandResult:
        del env
        if argv[0] == "demo":
            creates.append(list(argv))
            return CommandResult(0, "Job ID: job_ev1\n", "")
        if argv[0] == "resume":
            (work / "evidence-claims.json").write_text(
                json.dumps(
                    {
                        "claims": [
                            {
                                "claim_id": "c1",
                                "statement": "The fixture claim has no source.",
                                "status": "unsupported",
                                "note": "fixture unsupported",
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            return CommandResult(
                1, "", "error: EVIDENCE_UNVERIFIED: evidence review failed closed\n"
            )
        return CommandResult(1, "", "unexpected")

    result = run_once(
        "Green tea harvest",
        profile_path=_profile(tmp_path / "owner.yaml", offline=True),
        work_dir=work,
        answers=ScriptedAnswers(["yes", "Yes please"]),
        runner=runner,
        env={"VP_NETWORK_POLICY": "deny"},
    )
    assert result.status == "evidence_stopped"
    assert "The fixture claim has no source." in result.message
    assert len(creates) == 1
    assert (work / "evidence-claims.json").is_file()
    assert list(work.glob("evidence-claims.*.json")) == []
    assert list(work.glob("evidence-drop.*.json")) == []


def test_a_second_evidence_failure_gets_only_one_drop_offer(tmp_path: Path) -> None:
    work = tmp_path / "work"
    creates: list[list[str]] = []
    jobs = iter(["job_ev1", "job_ev2"])

    class RecordingAnswers(ScriptedAnswers):
        def __init__(self, replies: list[str]) -> None:
            super().__init__(replies)
            self.prompts: list[str] = []

        def ask(self, prompt: str) -> str:
            self.prompts.append(prompt)
            return super().ask(prompt)

    def runner(argv: list[str], env: dict[str, str]) -> CommandResult:
        del env
        if argv[0] == "demo":
            creates.append(list(argv))
            return CommandResult(0, f"Job ID: {next(jobs)}\n", "")
        if argv[0] == "resume":
            statement = (
                "The first fixture claim has no source."
                if argv[1] == "job_ev1"
                else "The second fixture claim has no source."
            )
            (work / "evidence-claims.json").write_text(
                json.dumps({"claims": [{"claim_id": "c1", "statement": statement}]}),
                encoding="utf-8",
            )
            return CommandResult(
                1, "", "error: EVIDENCE_UNVERIFIED: evidence review failed closed\n"
            )
        return CommandResult(1, "", "unexpected")

    answers = RecordingAnswers(["yes", "yes", "yes"])
    result = run_once(
        "Green tea harvest",
        profile_path=_profile(tmp_path / "owner.yaml", offline=True),
        work_dir=work,
        answers=answers,
        runner=runner,
        env={"VP_NETWORK_POLICY": "deny"},
    )
    assert result.status == "evidence_stopped"
    assert len(creates) == 2
    offers = [prompt for prompt in answers.prompts if prompt.startswith("Drop these")]
    assert len(offers) == 1
    archived = json.loads((work / "evidence-claims.job_ev1.json").read_text(encoding="utf-8"))
    assert archived["claims"][0]["statement"] == "The first fixture claim has no source."
    current = json.loads((work / "evidence-claims.json").read_text(encoding="utf-8"))
    assert current["claims"][0]["statement"] == "The second fixture claim has no source."
    assert not (work / "evidence-drop.job_ev2.json").exists()
    assert "job_ev1" in result.message
    assert "evidence-claims.job_ev1.json" in result.message


def test_dropping_claims_refuses_to_overwrite_an_existing_archive(tmp_path: Path) -> None:
    work = tmp_path / "work"
    work.mkdir()
    archived = work / "evidence-claims.job_ev1.json"
    archived.write_text("already archived", encoding="utf-8")
    creates: list[list[str]] = []

    def runner(argv: list[str], env: dict[str, str]) -> CommandResult:
        del env
        if argv[0] == "demo":
            creates.append(list(argv))
            return CommandResult(0, "Job ID: job_ev1\n", "")
        if argv[0] == "resume":
            (work / "evidence-claims.json").write_text(
                json.dumps(
                    {"claims": [{"claim_id": "c1", "statement": "A claim without a source."}]}
                ),
                encoding="utf-8",
            )
            return CommandResult(
                1, "", "error: EVIDENCE_UNVERIFIED: evidence review failed closed\n"
            )
        return CommandResult(1, "", "unexpected")

    result = run_once(
        "Green tea harvest",
        profile_path=_profile(tmp_path / "owner.yaml", offline=True),
        work_dir=work,
        answers=ScriptedAnswers(["yes", "yes"]),
        runner=runner,
        env={"VP_NETWORK_POLICY": "deny"},
    )
    assert result.status == "failed"
    assert "overwrite" in result.message
    assert archived.read_text(encoding="utf-8") == "already archived"
    assert (work / "evidence-claims.json").is_file()
    assert not (work / "evidence-drop.job_ev1.json").exists()
    assert len(creates) == 1


def test_approval1_summary_names_the_hook_and_flagged_claims(tmp_path: Path) -> None:
    shown = "\n".join(
        [
            "[1] Segment ID: seg_1 | Kind: hook",
            "    Tea prices rose overnight.",
            "Single-source factual claims: 1",
            "  - [c1] One paper reported the rise.",
            "Sources Used:",
            "  - Daily: https://example.test",
            "*** WARNING: UNSUPPORTED CLAIMS DETECTED ***",
            "  - [c2] Shipping stayed open.",
            "    Failure Reason: no source",
            "Claim 1:",
            "  Statement:        Tea prices rose overnight.",
            "  Status:           NO SOURCE",
        ]
    )
    text = _gate_summary(
        "approval1",
        "job_test",
        shown,
        tmp_path / "approval1.md",
        _resolved(),
        None,
        "",
    )
    assert "Hook     Tea prices rose overnight." in text
    assert "[c1] One paper reported the rise." in text
    assert "[c2] Shipping stayed open." in text
    assert "Tea prices rose overnight. (NO SOURCE)" in text
    assert "https://example.test" not in text
    assert "type the word yes" in text


def test_approval1_cost_line_reads_the_job_ledger(tmp_path: Path) -> None:
    import sqlite3

    work = tmp_path / "work"
    work.mkdir()
    with sqlite3.connect(work / "jobs.db") as conn:
        conn.execute(
            "create table ledger_entries "
            "(job_id text, settled_minor integer, reserved_minor integer)"
        )
        conn.executemany(
            "insert into ledger_entries values (?, ?, ?)",
            [("job_cost", 20, 0), ("job_cost", 13, 0), ("job_cost", 0, 7), ("job_other", 99, 0)],
        )
    shown = "\n".join(["[1] Segment ID: seg_1 | Kind: hook", "    Tea prices rose."])
    resolved = _Resolved(
        topic="tea",
        language="en",
        format="long_form",
        duration_s=90,
        stack_profile="openai_elevenlabs_pixabay",
        style="fast_explainer",
        script_style="news",
        audience_region="",
        presenter="off",
        cap_minor=100,
        approver="Shoaib",
    )
    text = _gate_summary(
        "approval1",
        "job_cost",
        shown,
        work / "approval1.md",
        resolved,
        100,
        "",
        work,
    )
    assert "Cost     settled 33¢, reserved 7¢ of $1.00 cap" in text


def test_a_warning_rejects_a_bare_y(tmp_path: Path) -> None:
    shown = "\n".join(
        [
            "[1] Segment ID: seg_1 | Kind: hook",
            "    Tea prices rose overnight.",
            "NO SOURCE",
        ]
    )

    def runner(argv: list[str], env: dict[str, str]) -> CommandResult:
        del env
        if argv[0] == "demo":
            return CommandResult(0, "Job ID: job_warn\n", "")
        if argv[0] == "approvals":
            return CommandResult(0, shown, "")
        if argv[0] == "resume":
            return _paused("job_warn", "approval1")
        return CommandResult(1, "", "unexpected")

    result = run_once(
        "Green tea harvest",
        profile_path=_profile(tmp_path / "owner.yaml", offline=True),
        work_dir=tmp_path / "work",
        answers=ScriptedAnswers(["yes", "y"]),
        runner=runner,
        env={"VP_NETWORK_POLICY": "deny"},
    )
    assert result.status == "stopped"
    assert "Type the word yes" in result.message


def test_spend_under_twenty_minutes_stops_the_next_command(tmp_path: Path) -> None:
    soon = tmp_path / "job.json"
    soon.write_text(
        json.dumps({"expires_at": (datetime.now(UTC) + timedelta(minutes=10)).isoformat()}),
        encoding="utf-8",
    )
    note, error = _authorization_status(soon)
    assert note == ""
    assert "20 minutes" in error
    later = tmp_path / "later.json"
    later.write_text(
        json.dumps({"expires_at": (datetime.now(UTC) + timedelta(hours=2)).isoformat()}),
        encoding="utf-8",
    )
    note, error = _authorization_status(later)
    assert error == ""
    assert "minutes left" in note
    offline = tmp_path / "offline.txt"
    offline.write_text("offline", encoding="utf-8")
    assert _authorization_status(offline) == ("", "")


def _resolved() -> _Resolved:
    return _Resolved(
        topic="tea",
        language="en",
        format="long_form",
        duration_s=90,
        stack_profile="offline_fake",
        style="fast_explainer",
        script_style="",
        audience_region="",
        presenter="off",
        cap_minor=None,
        approver="Shoaib",
        offline=True,
    )


def test_approval1_lists_brief_claims_without_a_warning() -> None:
    from vp.session_driver import _approval1_review_lines

    shown = "\n".join(
        [
            "Claim 1:",
            "  Statement:        Every value is encrypted.",
            "  Status:           FROM BRIEF",
            "Claim 2:",
            "  Statement:        It is popular.",
            "  Status:           NO SOURCE",
        ]
    )
    text = "\n".join(_approval1_review_lines(shown))
    assert "Flagged  It is popular. (NO SOURCE)" in text
    assert "Brief    Every value is encrypted." in text
    assert "Every value is encrypted. (" not in text


def test_failure_text_reads_the_readable_stopped_block() -> None:
    from vp.session_driver import CommandResult, _failure_text

    stderr = "\n".join(
        [
            "Stock footage: failed after 2.0s (pixabay_stock)",
            "Stopped: No precise unique video/photo/card for scene scene_4",
            "  Type: INTEGRITY_FAILED",
            "  scene_id: scene_4",
            "  Full log: /w/vp-log.jsonl",
        ]
    )
    text = _failure_text(CommandResult(1, "", stderr))
    assert text.splitlines() == [
        "No precise unique video/photo/card for scene scene_4",
        "Type: INTEGRITY_FAILED",
        "scene_id: scene_4",
        "Full log: /w/vp-log.jsonl",
    ]


def _owner_media_dir(tmp_path: Path) -> Path:
    media = tmp_path / "media"
    media.mkdir()
    (media / "screen.png").write_bytes(b"png")
    (media / "clip.mp4").write_bytes(b"mp4")
    (media / "notes.txt").write_text("ignored", encoding="utf-8")
    (media / "nested").mkdir()
    (media / "nested" / "hidden.jpg").write_bytes(b"jpg")
    return media


def test_media_with_files_asks_the_rights_question_first(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    profile = _profile(tmp_path / "owner.yaml")
    media = _owner_media_dir(tmp_path)
    fake = _FakeVp()
    result = run_once(
        "Green tea harvest",
        profile_path=profile,
        work_dir=tmp_path / "work",
        answers=ScriptedAnswers(["yes", "yes", "$2.00", "yes", "yes"]),
        runner=fake,
        env={"VP_NETWORK_POLICY": "deny"},
        media_dir=media,
    )
    assert result.status == "delivered"
    assert f"Your media: 2 files from {media.resolve()}" in capsys.readouterr().out
    events = [
        json.loads(line)
        for line in (tmp_path / "work" / "session.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    prompts = [event["text"] for event in events if event["event"] == "prompt"]
    assert prompts[0] == (
        "Do you own these files or have the right to use them commercially? Type yes."
    )
    assert prompts[1].endswith("Start this run? yes/no")
    brief = yaml.safe_load((tmp_path / "work" / "brief.yaml").read_text(encoding="utf-8"))
    assert brief["owner_stock_dir"] == str(media.resolve())
    assert brief["owner_stock_rights_confirmed_by"] == "Shoaib"


def test_media_rights_no_stops_before_any_vp_command(tmp_path: Path) -> None:
    profile = _profile(tmp_path / "owner.yaml")
    media = _owner_media_dir(tmp_path)
    fake = _FakeVp()
    result = run_once(
        "Green tea harvest",
        profile_path=profile,
        work_dir=tmp_path / "work",
        answers=ScriptedAnswers(["no"]),
        runner=fake,
        env={"VP_NETWORK_POLICY": "deny"},
        media_dir=media,
    )
    assert result.status == "stopped"
    assert fake.calls == []
    assert list((tmp_path / "work").glob("**/run_approvals/*.json")) == []
    assert not (tmp_path / "work" / "brief.yaml").exists()
    log = (tmp_path / "work" / "session.jsonl").read_text(encoding="utf-8")
    assert "Do you own these files or have the right to use them commercially? Type yes." in log


def test_media_folder_inside_artifacts_is_refused(tmp_path: Path) -> None:
    profile = _profile(tmp_path / "owner.yaml")
    media = tmp_path / "artifacts" / "media"
    fake = _FakeVp()
    result = run_once(
        "Green tea harvest",
        profile_path=profile,
        work_dir=tmp_path / "work",
        answers=ScriptedAnswers(["yes"]),
        runner=fake,
        env={"VP_NETWORK_POLICY": "deny"},
        media_dir=media,
    )
    assert result.status == "failed"
    assert "artifacts" in result.message
    assert fake.calls == []
    assert not (tmp_path / "work" / "brief.yaml").exists()


def test_media_folder_without_supported_files_continues_without_owner_media(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    profile = _profile(tmp_path / "owner.yaml")
    media = tmp_path / "empty_media"
    media.mkdir()
    (media / "notes.txt").write_text("ignored", encoding="utf-8")
    result = run_once(
        "Green tea harvest",
        profile_path=profile,
        work_dir=tmp_path / "work",
        answers=ScriptedAnswers(["no"]),
        runner=_FakeVp(),
        env={"VP_NETWORK_POLICY": "deny"},
        media_dir=media,
    )
    assert result.status == "stopped"
    assert "No supported media files found" in capsys.readouterr().out
    events = [
        json.loads(line)
        for line in (tmp_path / "work" / "session.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    prompts = [event["text"] for event in events if event["event"] == "prompt"]
    assert prompts[0].endswith("Start this run? yes/no")
    assert not (tmp_path / "work" / "brief.yaml").exists()


def test_marketing_runs_use_the_marketing_visual_style() -> None:
    from vp.session_driver import _visual_style

    profile = {"style": "task15_news"}
    assert _visual_style(profile, "marketing") == "task16_news"
    assert _visual_style({**profile, "marketing_style": "calm_documentary"}, "marketing") == (
        "calm_documentary"
    )
    # News keeps the owner's style.
    assert _visual_style(profile, "news") == "task15_news"


def _write_approval1_shots(work: Path, job_id: str, scenes: list[dict[str, object]]) -> None:
    objects = work / "objects"
    (objects / "checkpoints").mkdir(parents=True, exist_ok=True)
    key = f"{job_id}-shots.json"
    (objects / key).write_text(json.dumps({"scenes": scenes}), encoding="utf-8")
    checkpoint = {"approval1_bundle": {"shots_ref": {"object_key": key}}}
    (objects / "checkpoints" / f"{job_id}.json").write_text(
        json.dumps(checkpoint), encoding="utf-8"
    )


def test_approval1_warns_when_one_subject_repeats_over_forty_percent(tmp_path: Path) -> None:
    fixtures = ROOT / "tests" / "fixtures" / "coffee_run"
    script = json.loads((fixtures / "script.json").read_text(encoding="utf-8"))
    plan = json.loads((fixtures / "shot_plan_reply.json").read_text(encoding="utf-8"))["scenes"]
    scenes: list[dict[str, object]] = []
    shown_lines: list[str] = []
    repeated = {0, 2, 4, 5}
    for index, segment in enumerate(script["segments"]):
        seg_id = segment["segment_id"]
        shown_lines.append(f"[{index + 1}] Segment ID: {seg_id} | Kind: {segment.get('kind')}")
        subject = "coffee beans" if index in repeated else plan[index]["main_subject"]
        for size in ("wide", "medium", "close"):
            scenes.append(
                {
                    "scene_id": f"scene_{len(scenes) + 1}",
                    "beat_id": f"beat_{index + 1}",
                    "main_subject": subject,
                    "shot_size": size,
                    "script_segment_ids": [seg_id],
                }
            )
    work = tmp_path / "work"
    job_id = "job_coffee"
    _write_approval1_shots(work, job_id, scenes)
    text = _gate_summary(
        "approval1",
        job_id,
        "\n".join(shown_lines),
        work / "approval1.md",
        _resolved(),
        None,
        "",
        work,
    )
    assert '  WARNING  repeat: "coffee beans" on 4 of 6 lines (seg_1, seg_3, seg_5, seg_6)' in text
    assert "type the word yes" in text
    assert not gate_accepted("y", text)


def test_approval1_repeat_warning_ignores_exactly_forty_percent(tmp_path: Path) -> None:
    scenes = [
        {
            "scene_id": f"scene_{index}",
            "beat_id": f"beat_{index}",
            "main_subject": "coffee beans" if index <= 2 else f"other {index}",
            "script_segment_ids": [f"seg_{index}"],
        }
        for index in range(1, 6)
    ]
    work = tmp_path / "work"
    job_id = "job_edge"
    _write_approval1_shots(work, job_id, scenes)
    text = _gate_summary(
        "approval1",
        job_id,
        "\n".join(f"[{i}] Segment ID: seg_{i}" for i in range(1, 6)),
        work / "approval1.md",
        _resolved(),
        None,
        "",
        work,
    )
    assert "WARNING  repeat" not in text
