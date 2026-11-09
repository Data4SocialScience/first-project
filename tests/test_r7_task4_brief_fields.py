"""Tests for NEXT_DEV_TASK_7 Item 4: vp run preserves brief fields.

Requirements:
- Preserves topic_category and representation_rules in brief payload so they reach research, shot planning, and stock search.
- Reads synthetic_disclosure from brief file instead of hard-coding True.
- If synthetic_disclosure is absent from brief file, policy QC stops publishing.
- examples/news_middle_east_oil_urdu.yaml explicitly sets synthetic_disclosure: true.
"""

from __future__ import annotations

import json
from pathlib import Path

import yaml
from typer.testing import CliRunner

from vp.cli import app

ROOT = Path(__file__).resolve().parents[1]


def test_news_middle_east_oil_urdu_yaml_has_synthetic_disclosure():
    """examples/news_middle_east_oil_urdu.yaml must explicitly set synthetic_disclosure: true."""
    brief_path = ROOT / "examples" / "news_middle_east_oil_urdu.yaml"
    data = yaml.safe_load(brief_path.read_text(encoding="utf-8"))
    assert "synthetic_disclosure" in data
    assert data["synthetic_disclosure"] is True


def test_vp_run_preserves_topic_category_and_representation_rules_and_reads_disclosure(
    tmp_path: Path,
):
    """vp run must preserve topic_category and representation_rules, and read synthetic_disclosure from file."""
    runner = CliRunner()
    brief_file = tmp_path / "custom_brief.yaml"
    brief_file.write_text(
        "topic: Oil market spike\n"
        "language: ur\n"
        "format: long_form\n"
        "profile: ollama_cloud_elevenlabs_pixabay\n"
        "style: fast_explainer\n"
        "topic_category: conflict_news\n"
        "representation_rules:\n"
        "  stock_must_be_representational: true\n"
        "synthetic_disclosure: false\n",
        encoding="utf-8",
    )

    db_file = tmp_path / "test.db"
    db_url = f"sqlite:///{db_file.resolve()}"
    work_dir = tmp_path / "work"
    result = runner.invoke(
        app,
        ["run", str(brief_file), "--work-dir", str(work_dir), "--db-url", db_url],
    )
    assert result.exit_code == 0

    # Read saved checkpoint
    checkpoints = list((work_dir / "objects" / "checkpoints").glob("*.json"))
    assert checkpoints, "Expected checkpoint to be saved"
    ckpt = json.loads(checkpoints[0].read_text(encoding="utf-8"))
    brief = ckpt["brief"]

    assert brief.get("topic_category") == "conflict_news"
    assert brief.get("representation_rules") == {"stock_must_be_representational": True}
    assert brief.get("synthetic_disclosure") is False, (
        "synthetic_disclosure must not be hardcoded to True"
    )


def test_vp_run_without_synthetic_disclosure_omits_it_from_brief(tmp_path: Path):
    """If synthetic_disclosure is absent from brief file, it is omitted from brief so policy QC stops publishing."""
    runner = CliRunner()
    brief_file = tmp_path / "no_disclosure.yaml"
    brief_file.write_text(
        "topic: Oil market spike\n"
        "language: ur\n"
        "format: long_form\n"
        "profile: ollama_cloud_elevenlabs_pixabay\n"
        "style: fast_explainer\n",
        encoding="utf-8",
    )
    db_file = tmp_path / "test.db"
    db_url = f"sqlite:///{db_file.resolve()}"
    work_dir = tmp_path / "work"
    result = runner.invoke(
        app,
        ["run", str(brief_file), "--work-dir", str(work_dir), "--db-url", db_url],
    )
    assert result.exit_code == 0
    checkpoints = list((work_dir / "objects" / "checkpoints").glob("*.json"))
    assert checkpoints
    ckpt = json.loads(checkpoints[0].read_text(encoding="utf-8"))
    assert "synthetic_disclosure" not in ckpt["brief"]
