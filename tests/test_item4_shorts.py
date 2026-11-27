import json
import os
import re
import subprocess
import sys
from pathlib import Path

from sqlalchemy import select

from vp.db.models import ArtifactRow, StageRun
from vp.db.session import make_engine, session_scope

ROOT = Path(__file__).resolve().parents[1]


def test_shorts_captions_layout(tmp_path):
    work_dir = tmp_path / "work"
    db_path = work_dir / "demo.db"
    env = os.environ.copy()
    env["VP_DATABASE_URL"] = f"sqlite:///{db_path.as_posix()}"
    res = subprocess.run(
        [
            sys.executable,
            "-m",
            "vp.cli",
            "demo",
            "offline-e2e",
            "--auto-approve",
            "--duration",
            "10",
            "--work-dir",
            str(work_dir),
        ],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert res.returncode == 0, res.stderr

    # Extract job ID
    m = re.search(r'"job_id": "(job_[a-z0-9]+)"', res.stdout)
    assert m, "Job ID not found in output"
    job_id = m.group(1)

    engine = make_engine(f"sqlite:///{db_path.as_posix()}")

    with session_scope(engine) as session:
        # Find the vertical timeline artifact
        # Look for reframing stage run
        stage = session.execute(
            select(StageRun).where(StageRun.job_id == job_id, StageRun.stage == "reframing")
        ).scalar_one()

        # Get artifact produced by this stage
        art = session.execute(
            select(ArtifactRow).where(ArtifactRow.produced_by_stage_run == stage.id)
        ).scalar_one()

        # Read file from objects dir
        obj_path = work_dir / "objects" / art.object_key
        timeline = json.loads(obj_path.read_bytes().decode("utf-8"))

        # Verify caption clips have font_size_px = 96 and position = center (from shorts_captions in fast_explainer)
        assert timeline["caption_clips"], "No caption clips found in timeline"
        for c in timeline["caption_clips"]:
            assert c.get("font_size_px") == 96, f"Expected 96, got {c.get('font_size_px')}"
            assert c.get("position") == "center", f"Expected center, got {c.get('position')}"
