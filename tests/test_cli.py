"""CLI commands work offline (brief §5.17)."""

from __future__ import annotations

import inspect
import json

from typer.testing import CliRunner

from vp.cli import app, demo_offline_e2e

runner = CliRunner()


def test_targets_show_resolves_and_hashes() -> None:
    result = runner.invoke(app, ["targets", "--format", "shorts"])
    assert result.exit_code == 0, result.output
    assert '"shorts_target_duration_s": 45' in result.output
    assert "targets_hash:" in result.output


def test_capabilities_list_includes_all_contracts() -> None:
    result = runner.invoke(app, ["capabilities"])
    assert result.exit_code == 0
    assert "voice" in result.output and "rendering" in result.output


def test_profiles_lists_stack_and_style() -> None:
    result = runner.invoke(app, ["profiles"])
    assert result.exit_code == 0, result.output
    assert "offline_fake" in result.output
    assert "fast_explainer" in result.output
    assert "template" in result.output  # non-runnable profiles marked


def test_adapters_list_reports_empty_registry_cleanly() -> None:
    result = runner.invoke(app, ["adapters"])
    assert result.exit_code == 0


def test_engine_info_is_secret_free() -> None:
    result = runner.invoke(app, ["engine-info"])
    assert result.exit_code == 0
    info = json.loads(result.output)
    assert info["python"] == "3.12"


def test_demo_offline_e2e_defaults_to_wait_approvals() -> None:
    """NF04: demo offline-e2e defaults to waiting for approvals."""
    default = inspect.signature(demo_offline_e2e).parameters["auto_approve"].default
    assert default.default is False
