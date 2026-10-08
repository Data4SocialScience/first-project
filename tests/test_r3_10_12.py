import os
import re
from pathlib import Path
import pytest
from pydantic import ValidationError
from typer.testing import CliRunner

from vp.cli import app
from vp.domain.timeline import InsertTreatment

runner = CliRunner()


def test_r3_10_insert_treatment_accepts_clip_audio_and_duck_under_narration():
    """R3-10: Documented audio treatments 'clip_audio' and 'duck_under_narration'
    must be accepted by InsertTreatment schema."""
    t_clip = InsertTreatment(audio="clip_audio")
    assert t_clip.audio == "clip_audio"

    t_duck = InsertTreatment(audio="duck_under_narration")
    assert t_duck.audio == "duck_under_narration"


def test_r3_12_resume_banner_suggests_approval1_when_approval1_blocks(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """R3-12: When approval1 is blocking, vp resume must suggest approving approval1, not approval2."""
    work_dir = tmp_path / "work"
    db_file = tmp_path / "test.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    monkeypatch.setenv("VP_DATABASE_URL", db_url)

    # Run demo offline-e2e which pauses at approval1
    res_demo = runner.invoke(app, ["demo", "offline-e2e", "--wait-approvals", "--work-dir", str(work_dir)])
    assert res_demo.exit_code == 0, res_demo.output
    m = re.search(r"Job ID:\s*(\S+)", res_demo.output)
    assert m, f"Job ID not found in demo output:\n{res_demo.output}"
    job_id = m.group(1).strip()

    # Resume without approving approval1: must refuse and banner must suggest approval1
    res_resume = runner.invoke(app, ["resume", job_id, "--work-dir", str(work_dir)])
    assert res_resume.exit_code == 0, res_resume.output
    assert "PIPELINE PAUSED: PENDING HUMAN APPROVAL" in res_resume.output
    # Must suggest approving approval1, not approval2
    assert f"vp approve {job_id} approval1" in res_resume.output
    assert "approval2" not in res_resume.output
