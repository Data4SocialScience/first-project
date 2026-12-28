"""A test video through the real `vp run` and `vp resume`, not a stand-in for them.

The first real start (28 Dec 2026) stopped before its first call. The session
gave `vp run` the flag that makes it go straight on, so the first call looked for
a spend file that did not exist yet. Behind that, `vp run` dropped the mark of a
test video, so the script would have been paid for and approval 1 would then
have refused the run. The tests before used a stand-in for `vp` and saw neither.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from test_test_videos_run_without_stops import _approve, _profile_file, _run
from vp.cli import app
from vp.ledger import shared

_CLOSED = {"VP_NETWORK_POLICY": "deny", "OLLAMA_API_KEY": "stand-in"}


class _RealVp:
    """The real commands in this process, with the network closed."""

    def __init__(self) -> None:
        self.calls: list[list[str]] = []
        self.files_before: list[list[Path]] = []

    def __call__(self, argv: list[str], env: dict[str, str]) -> Any:
        from vp.session_driver import CommandResult

        self.calls.append(list(argv))
        folder = Path(env["VP_RUN_APPROVALS_DIR"])
        self.files_before.append(sorted(folder.glob("*.json")))
        result = CliRunner().invoke(app, argv, env={**env, **_CLOSED})
        problem = "" if result.exception is None else str(result.exception)
        return CommandResult(result.exit_code, result.stdout, result.stderr + problem)


def test_the_spend_file_is_there_before_anything_can_be_paid(tmp_path: Any) -> None:
    _approve(120)
    vp = _RealVp()
    result = _run(tmp_path, _profile_file(tmp_path, test_run=True), runner=vp)

    assert [argv[0] for argv in vp.calls] == ["run", "resume"], result.message
    assert vp.files_before[0] == []
    [spend_file] = vp.files_before[1]
    assert json.loads(spend_file.read_text(encoding="utf-8"))["max_budget_minor"] == 120
    # Only the closed network stops it now.
    assert "no run approval record" not in result.message
    assert "deny" in result.message or "network" in result.message.lower(), result.message


def test_the_job_is_written_down_as_a_test_video(tmp_path: Any) -> None:
    _approve(120)
    result = _run(tmp_path, _profile_file(tmp_path, test_run=True), runner=_RealVp())
    assert result.job_id and shared.is_test_run(result.job_id)


@pytest.mark.parametrize("value", ["yes please", 1])
def test_the_mark_must_be_a_clear_yes_or_no(tmp_path: Any, value: object) -> None:
    import yaml

    brief = tmp_path / "brief.yaml"
    brief.write_text(yaml.safe_dump({"topic": "AI", "test_run": value}), encoding="utf-8")
    result = CliRunner().invoke(app, ["run", str(brief), "--work-dir", str(tmp_path / "w")])
    assert result.exit_code == 1
    assert "'test_run' must be boolean" in result.output


def test_an_ordinary_job_is_never_marked(tmp_path: Any) -> None:
    import yaml

    _approve(120)
    brief = tmp_path / "brief.yaml"
    brief.write_text(
        yaml.safe_dump({"topic": "AI", "profile": "ollama_cloud_elevenlabs_pixabay"}),
        encoding="utf-8",
    )
    work = tmp_path / "w"
    url = f"sqlite:///{(tmp_path / 'jobs.db').as_posix()}"
    made = CliRunner().invoke(app, ["run", str(brief), "--db-url", url, "--work-dir", str(work)])
    assert made.exit_code == 0, made.output
    job_id = made.stdout.split("Job ID: ")[1].split()[0]
    CliRunner().invoke(app, ["resume", job_id, "--db-url", url, "--work-dir", str(work)])
    assert not shared.is_test_run(job_id)
