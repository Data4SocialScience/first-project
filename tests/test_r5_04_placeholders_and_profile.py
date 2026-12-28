"""Tests for Requirement 4: Placeholder removal, stack profile, and vp run entry point (§4, NF05, Task 5).

- Placeholders (Bearer <from-secret-store>, example.api.local) removed from production code and config.
- ollama_cloud_elevenlabs_pixabay stack profile is valid, runnable, and binds Gemma + ElevenLabs + Pixabay.
- vp run reads UTF-8 brief file, rejects non-UTF-8, pauses at human approval, and prints required approval file.
"""

from __future__ import annotations

import json
from pathlib import Path
import pytest
from typer.testing import CliRunner

from vp.cli import ROOT, app
from vp.profiles.stack_profile import load_stack_profile

runner = CliRunner()


def test_no_placeholders_in_source_or_config():
    src_dir = ROOT / "src"
    config_dir = ROOT / "config"

    for folder in (src_dir, config_dir):
        for p in folder.rglob("*"):
            if p.suffix in (".py", ".yaml", ".yml") and p.is_file():
                content = p.read_text(encoding="utf-8", errors="ignore")
                assert "Bearer <from-secret-store>" not in content, f"Found placeholder in {p}"
                assert "example.api.local" not in content, f"Found example.api.local in {p}"


def test_ollama_cloud_elevenlabs_pixabay_profile():
    profile_path = ROOT / "config" / "profiles" / "ollama_cloud_elevenlabs_pixabay.yaml"
    assert profile_path.exists()

    doc = load_stack_profile(profile_path)
    assert doc.name == "ollama_cloud_elevenlabs_pixabay"
    assert doc.runnable is True

    bindings = doc.bindings
    # Text capabilities bound to Ollama Cloud with Gemma
    for cap in ("research", "script_writing", "script_review", "shot_planning", "metadata_thumbnail"):
        assert cap in bindings
        assert "ollama_cloud" in bindings[cap].adapter
        assert bindings[cap].model == "gemma4:31b"

    # Voice bound to ElevenLabs with owner voice ID
    assert "voice" in bindings
    assert bindings["voice"].adapter == "elevenlabs_voice"
    assert bindings["voice"].model == "eleven_v4"
    assert bindings["voice"].voice_id == "vH5LP38dcYJ3CIbC2rKX"

    # Stock bound to Pixabay
    assert "stock_broll" in bindings
    assert bindings["stock_broll"].adapter == "pixabay_stock"

    # Secret refs name env vars only
    assert doc.secret_refs.get("ollama_api_key") == "OLLAMA_API_KEY"
    assert doc.secret_refs.get("elevenlabs_api_key") == "ELEVENLABS_API_KEY"
    assert doc.secret_refs.get("pixabay_api_key") == "PIXABAY_API_KEY"


def test_sample_news_brief_file_exists():
    brief_file = ROOT / "examples" / "news_middle_east_oil_urdu.yaml"
    assert brief_file.exists()
    content = brief_file.read_text(encoding="utf-8")
    assert "مشرق وسطی" in content
    assert "ollama_cloud_elevenlabs_pixabay" in content


def test_vp_run_rejects_invalid_utf8(tmp_path):
    bad_file = tmp_path / "bad.yaml"
    # Write invalid UTF-8 byte sequence
    bad_file.write_bytes(b"\xff\xfe\x00\x00invalid_utf8")

    result = runner.invoke(app, ["run", str(bad_file)])
    assert result.exit_code != 0
    assert "valid UTF-8" in result.output or "Error" in result.output


def test_vp_run_creates_job_and_prints_approval_requirements(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    approvals_dir = tmp_path / "approvals"
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(approvals_dir))

    brief_file = ROOT / "examples" / "news_middle_east_oil_urdu.yaml"
    db_path = tmp_path / "run_test.db"

    result = runner.invoke(
        app,
        [
            "run",
            str(brief_file),
            "--db-url",
            f"sqlite:///{db_path.resolve()}",
            "--work-dir",
            str(tmp_path / "work"),
        ],
    )

    assert result.exit_code == 0
    assert "STARTING PRODUCTION VIDEO RUN" in result.output
    assert "JOB CREATED & WAITING FOR HUMAN APPROVAL" in result.output
    assert "Job ID:" in result.output
    assert "Required run approval file path:" in result.output
    assert "Next commands to run:" in result.output
