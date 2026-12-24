"""Readable CLI output: concise failures and structured logs off the console."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import typer
from typer.testing import CliRunner

from vp.cli import app
from vp.failures import FailureType, PipelineFailure
from vp.observability import get_logger


def _output(result: object) -> str:
    stdout = getattr(result, "output", "") or ""
    stderr = getattr(result, "stderr", "") or ""
    return stdout if stderr in stdout else stdout + stderr


def test_pipeline_failure_prints_stopped_block_without_traceback(
    monkeypatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("VP_LOG_FILE", raising=False)
    test_app = copy.deepcopy(app)

    @test_app.command("boom")
    def boom() -> None:
        raise PipelineFailure(
            FailureType.INTEGRITY_FAILED,
            "integrity broke",
            {"provider": "pixabay", "long": "x" * 300},
        )

    result = CliRunner().invoke(test_app, ["boom"])
    output = _output(result)

    assert result.exit_code == 1
    assert "Traceback" not in output
    assert "Stopped: integrity broke" in output
    assert "Type: INTEGRITY_FAILED" in output
    assert "  provider: pixabay" in output
    assert "  long: " + "x" * 200 in output
    assert "x" * 201 not in output


def test_work_dir_routes_structlog_events_to_json_file(
    monkeypatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("VP_LOG_FILE", raising=False)
    test_app = copy.deepcopy(app)

    @test_app.command("logtest")
    def logtest(
        work_dir: Path | None = typer.Option(  # noqa: B008
            None, "--work-dir", help="Work directory"
        ),
    ) -> None:
        logger = get_logger("test.readable")
        logger.info("stage.started", adapter_id="pixabay_stock", stage="stock")
        logger.debug("stage.debug", detail="kept")

    result = CliRunner().invoke(test_app, ["logtest", "--work-dir", str(tmp_path)])
    output = _output(result)

    assert result.exit_code == 0
    assert "stage.started" not in output
    assert "stage.debug" not in output
    log_file = tmp_path / "vp-log.jsonl"
    assert log_file.exists()
    events = [
        json.loads(line)
        for line in log_file.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    by_event = {event["event"]: event for event in events}
    assert by_event["stage.started"]["adapter_id"] == "pixabay_stock"
    assert by_event["stage.started"]["stage"] == "stock"
    assert by_event["stage.debug"]["detail"] == "kept"


def test_vp_log_file_overrides_work_dir(monkeypatch, tmp_path: Path) -> None:
    log_file = tmp_path / "custom" / "events.jsonl"
    work_dir = tmp_path / "work"
    work_dir.mkdir()
    monkeypatch.setenv("VP_LOG_FILE", str(log_file))
    test_app = copy.deepcopy(app)

    @test_app.command("logtest")
    def logtest(
        work_dir: Path | None = typer.Option(  # noqa: B008
            None, "--work-dir", help="Work directory"
        ),
    ) -> None:
        get_logger("test.readable").info("event.custom", widget="value")

    result = CliRunner().invoke(test_app, ["logtest", "--work-dir", str(work_dir)])

    assert result.exit_code == 0
    assert "event.custom" not in _output(result)
    assert log_file.exists()
    assert not (work_dir / "vp-log.jsonl").exists()
    events = [
        json.loads(line)
        for line in log_file.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert any(
        event["event"] == "event.custom" and event["widget"] == "value"
        for event in events
    )


def test_no_work_dir_shows_only_short_warning_lines(
    monkeypatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("VP_LOG_FILE", raising=False)
    test_app = copy.deepcopy(app)

    @test_app.command("warnonly")
    def warnonly() -> None:
        logger = get_logger("test.readable")
        logger.info("event.hidden", key="not-shown")
        logger.warning("event.warned", stage="shown")

    result = CliRunner().invoke(test_app, ["warnonly"])
    output = _output(result)

    assert result.exit_code == 0
    assert "event.hidden" not in output
    assert "warning: event.warned stage=shown" in output
