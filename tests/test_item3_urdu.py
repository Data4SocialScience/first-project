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


def test_urdu_script_genuine(tmp_path: Path):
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
            "--language",
            "ur",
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

    m = re.search(r'"job_id": "(job_[a-z0-9]+)"', res.stdout)
    assert m, "Job ID not found in output"
    job_id = m.group(1)

    engine = make_engine(f"sqlite:///{db_path.as_posix()}")

    with session_scope(engine) as session:
        # Find script artifact
        stage = session.execute(
            select(StageRun).where(StageRun.job_id == job_id, StageRun.stage == "script")
        ).scalar_one()

        art = session.execute(
            select(ArtifactRow).where(ArtifactRow.produced_by_stage_run == stage.id)
        ).scalar_one()

        obj_path = work_dir / "objects" / art.object_key
        script_data = json.loads(obj_path.read_bytes().decode("utf-8"))

        # Verify genuine Urdu script (no English words in segments)
        for seg in script_data["segments"]:
            assert not re.search(r"[A-Za-z]", seg["text"]), (
                f"Segment contains Latin letters: {seg['text']}"
            )
