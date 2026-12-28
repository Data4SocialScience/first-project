"""Offline proof that the operator example kit drives the normal vp CLI."""

from __future__ import annotations

import json
import os
import re
import runpy
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from vp.cli import app

ROOT = Path(__file__).resolve().parents[1]
PREPARE = ROOT / "scripts" / "prepare_lipsync_operator_run.py"


def _require_avatar_env() -> tuple[str, str]:
    root = os.environ.get("VP_TEST_AVATAR_ROOT")
    python = os.environ.get("VP_TEST_AVATAR_PYTHON")
    if not root or not python:
        pytest.skip(
            "Set VP_TEST_AVATAR_ROOT and VP_TEST_AVATAR_PYTHON for the operator example proof"
        )
    return root, python


def _job_id(output: str) -> str:
    match = re.search(r"Job ID:\s+(\S+)", output)
    assert match, output
    return match.group(1)


def _prepare(destination: Path, avatar_root: str, avatar_python: str, presenter: str) -> None:
    argv = sys.argv[:]
    try:
        sys.argv = [
            str(PREPARE),
            "--destination",
            str(destination),
            "--avatar-root",
            avatar_root,
            "--avatar-python",
            avatar_python,
            "--presenter",
            presenter,
            "--duration",
            "10",
            "--topic",
            "operator-example-offline",
        ]
        runpy.run_path(str(PREPARE), run_name="__main__")
    except SystemExit as exc:
        assert exc.code in (0, None), exc
    finally:
        sys.argv = argv


@pytest.mark.parametrize("presenter", ["video", "photo"])
def test_operator_example_prepare_and_cli_approvals(tmp_path, monkeypatch, presenter):
    avatar_root, avatar_python = _require_avatar_env()
    monkeypatch.setenv("VP_NETWORK_POLICY", "deny")
    monkeypatch.setenv("VP_ALLOW_OWNER_MEDIA_EGRESS", "1")
    monkeypatch.setenv("PYTHONPATH", str(Path(avatar_root) / "src"))

    destination = tmp_path / "operator-run"
    _prepare(destination, avatar_root, avatar_python, presenter)

    brief = destination / "brief.yaml"
    assert brief.is_file()
    assert (destination / "stack.yaml").is_file()
    assert (destination / "backend.json").is_file()
    assert (destination / "COMMANDS.sh").is_file()
    assert (destination / "run_evidence.md").is_file()
    hashes = json.loads((destination / "config_hashes.json").read_text(encoding="utf-8"))
    assert hashes["presenter_kind"] == presenter
    assert hashes["duration_s"] == 10

    db_url = f"sqlite:///{destination / 'pipeline.db'}"
    work = destination / "pipeline"
    approvals_dir = destination / "run_approvals"
    monkeypatch.setenv("VP_DATABASE_URL", db_url)
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(approvals_dir))

    runner = CliRunner()
    created = runner.invoke(
        app,
        [
            "rehearse",
            str(brief),
            "--work-dir",
            str(work),
            "--db-url",
            db_url,
            "--wait-approvals",
        ],
    )
    assert created.exit_code == 0, created.output
    assert "JOB CREATED & WAITING FOR HUMAN APPROVAL" in created.output
    job_id = _job_id(created.output)

    gate1 = runner.invoke(
        app,
        [
            "resume",
            job_id,
            "--wait-approvals",
            "--db-url",
            db_url,
            "--work-dir",
            str(work),
        ],
    )
    assert gate1.exit_code == 0, gate1.output
    assert "waiting_approval" in gate1.output or "PIPELINE PAUSED" in gate1.output

    approve1 = runner.invoke(
        app,
        [
            "approve",
            job_id,
            "approval1",
            "--by",
            "operator-example",
            "--db-url",
            db_url,
            "--work-dir",
            str(work),
        ],
    )
    assert approve1.exit_code == 0, approve1.output

    gate2 = runner.invoke(
        app,
        [
            "resume",
            job_id,
            "--wait-approvals",
            "--db-url",
            db_url,
            "--work-dir",
            str(work),
        ],
    )
    assert gate2.exit_code == 0, gate2.output
    assert "waiting_approval" in gate2.output or "PIPELINE PAUSED" in gate2.output

    approve2 = runner.invoke(
        app,
        [
            "approve",
            job_id,
            "approval2",
            "--by",
            "operator-example",
            "--db-url",
            db_url,
            "--work-dir",
            str(work),
        ],
    )
    assert approve2.exit_code == 0, approve2.output

    finished = runner.invoke(
        app,
        [
            "resume",
            job_id,
            "--wait-approvals",
            "--db-url",
            db_url,
            "--work-dir",
            str(work),
        ],
    )
    assert finished.exit_code == 0, finished.output
    assert '"status": "completed"' in finished.output or '"status":"completed"' in finished.output

    status = runner.invoke(app, ["status", job_id, "--db-url", db_url])
    assert status.exit_code == 0, status.output

    # A finished video is no proof on its own: the presenter must have been made, once.
    sent = list((destination / "fake-provider").glob("*/job.json"))
    assert len(sent) == 1
    assert json.loads(sent[0].read_text(encoding="utf-8"))["submit_count"] == 1

    outputs = list((work / "outputs").rglob("*.mp4")) if (work / "outputs").exists() else []
    if not outputs:
        outputs = list(work.rglob("*master*.mp4")) + list(work.rglob("*vertical*.mp4"))
    assert outputs, f"No delivered mp4 under {work}; status={status.output}"
