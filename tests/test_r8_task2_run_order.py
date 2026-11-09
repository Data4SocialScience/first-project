"""Test for Task 8 Item 2: vp run prints real instruction sequence.

Requirements:
At src/vp/cli.py:693 (now around line 900+), vp run tells the owner to run
vp approve ... approval1 before vp resume. Planning actually runs on the first
vp resume, and approval 1 only exists after it. Print the real sequence:

1. Create the approval file.
2. vp resume (runs planning, then stops at approval 1).
3. vp approvals show.
4. vp approve.
5. vp resume.
"""

from __future__ import annotations

from pathlib import Path

import yaml
from typer.testing import CliRunner

from vp.cli import app

runner = CliRunner()


def test_vp_run_instruction_sequence_order(tmp_path: Path) -> None:
    work = tmp_path / "work"
    work.mkdir(parents=True, exist_ok=True)
    db_path = work / "test.db"
    db_url = f"sqlite:///{db_path.resolve()}"
    approvals_dir = tmp_path / "run_approvals"
    approvals_dir.mkdir(parents=True, exist_ok=True)

    brief_data = {
        "topic": "Urdu news test",
        "language": "ur",
        "format": "long_form",
        "duration": 150,
        "style_profile": "fast_explainer",
        "stack_profile": "production_us_east4",
        "topic_category": "international_conflict",
    }
    brief_file = tmp_path / "brief.yaml"
    brief_file.write_text(yaml.safe_dump(brief_data), encoding="utf-8")

    result = runner.invoke(
        app,
        [
            "run",
            str(brief_file),
            "--work-dir",
            str(work),
            "--db-url",
            db_url,
        ],
        env={"VP_RUN_APPROVALS_DIR": str(approvals_dir)},
    )
    assert result.exit_code == 0, f"vp run failed: {result.output}"
    out = result.output

    # Find the positions of each step in stdout
    pos_step1 = out.find("  1. ")
    pos_step2 = out.find("  2. ")
    pos_step3 = out.find("  3. ")
    pos_step4 = out.find("  4. ")
    pos_step5 = out.find("  5. ")

    assert pos_step1 != -1, f"Step 1 not found in output:\n{out}"
    assert pos_step2 != -1, f"Step 2 not found in output:\n{out}"
    assert pos_step3 != -1, f"Step 3 not found in output:\n{out}"
    assert pos_step4 != -1, f"Step 4 not found in output:\n{out}"
    assert pos_step5 != -1, f"Step 5 not found in output:\n{out}"

    # Order must be 1 < 2 < 3 < 4 < 5
    assert pos_step1 < pos_step2 < pos_step3 < pos_step4 < pos_step5

    step1_text = out[pos_step1:pos_step2]
    step2_text = out[pos_step2:pos_step3]
    step3_text = out[pos_step3:pos_step4]
    step4_text = out[pos_step4:pos_step5]
    step5_text = out[pos_step5:]

    # Step 1: Create approval file
    assert "approval file" in step1_text.lower()
    # Step 2: vp resume (runs planning, then stops at approval 1)
    assert "vp resume" in step2_text
    assert "planning" in step2_text.lower()
    assert "approval 1" in step2_text.lower() or "approval1" in step2_text.lower()
    # Step 3: vp approvals show
    assert "vp approvals show" in step3_text
    # Step 4: vp approve
    assert "vp approve" in step4_text
    # Step 5: vp resume
    assert "vp resume" in step5_text
