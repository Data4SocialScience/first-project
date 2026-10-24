"""A real narration measurement can calibrate one job without changing other jobs."""

import json
import re
from pathlib import Path

import pytest
from typer.testing import CliRunner

import vp.cli as cli
from vp.adapters.builtins import BUILTIN_ADAPTERS
from vp.adapters.registry import AdapterRegistry
from vp.contracts.capabilities import ScriptWritingRequest
from vp.pipeline import OfflinePipeline, PipelinePaths, PipelineReport
from vp.profiles.style_profile import load_style_profile
from vp.storage import FilesystemObjectStore


def test_run_cli_preserves_job_speaking_rate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("VP_DATABASE_URL", f"sqlite:///{(tmp_path / 'run.db').as_posix()}")
    monkeypatch.setenv("VP_NETWORK_POLICY", "deny")
    monkeypatch.setattr(cli, "record_job_db", lambda *args, **kwargs: None)
    brief = tmp_path / "brief.yaml"
    brief.write_text(
        "topic: Oil market\nlanguage: ur\nformat: long_form\ntarget_duration_s: 80\n"
        "target_overrides:\n  urdu_chars_per_second: 16.0\n"
        "stock_curation:\n  allowed_pixabay_ids: ['88697', '23544']\n"
        "  allow_reuse: true\n",
        encoding="utf-8",
    )

    result = CliRunner().invoke(cli.app, ["run", str(brief)])
    assert result.exit_code == 0, result.output
    match = re.search(r"Job ID:\s+(job_[a-f0-9]+)", result.output)
    assert match, result.output
    checkpoint = tmp_path / "objects" / "checkpoints" / f"{match.group(1)}.json"
    saved = json.loads(checkpoint.read_text(encoding="utf-8"))
    assert saved["brief"]["target_overrides"]["urdu_chars_per_second"] == 16.0
    assert saved["stock_curation"] == {
        "allowed_pixabay_ids": ["88697", "23544"],
        "allow_reuse": True,
    }
    assert "stock_curation" not in saved["brief"]

    observed: dict[str, object] = {}

    def capture_resume_run(self, **kwargs):
        observed.update(kwargs)
        return PipelineReport(job_id=match.group(1), status="waiting_approval")

    monkeypatch.setattr(OfflinePipeline, "run", capture_resume_run)
    resumed = CliRunner().invoke(cli.app, ["resume", match.group(1)])
    assert resumed.exit_code == 0, resumed.output
    assert observed["stock_curation"] == saved["stock_curation"]
    assert "stock_curation" not in observed["brief"]


def test_pipeline_passes_job_rate_to_script(
    session, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    registry = AdapterRegistry()
    for adapter in BUILTIN_ADAPTERS.values():
        registry.register(adapter.manifest(), adapter)
    pipeline = OfflinePipeline(
        session,
        registry,
        FilesystemObjectStore(tmp_path / "objects"),
        PipelinePaths(work_dir=tmp_path, font_dir=cli.ROOT / "config" / "fonts"),
    )
    style = load_style_profile(cli.ROOT / "config" / "style_profiles" / "fast_explainer.yaml")
    observed: dict[str, object] = {}
    original_run = pipeline._run

    class ReachedScript(Exception):
        pass

    def stop_at_script(*args, **kwargs):
        request = kwargs.get("request")
        if isinstance(request, ScriptWritingRequest):
            observed.update(request.params)
            raise ReachedScript()
        return original_run(*args, **kwargs)

    monkeypatch.setattr(pipeline, "_run", stop_at_script)
    monkeypatch.setattr(pipeline, "_record_job_failure", lambda *args, **kwargs: None)
    with pytest.raises(ReachedScript):
        pipeline.run(
            brief={
                "topic": "Oil market",
                "language": "ur",
                "format": "long_form",
                "target_duration_s": 80,
                "target_overrides": {"urdu_chars_per_second": 16.0},
            },
            owner_inserts=[],
            style=style,
            stack_profile="offline_fake",
        )
    assert observed["urdu_chars_per_second"] == 16.0
    assert observed["spoken_duration_tolerance_pct"] == 0.15
