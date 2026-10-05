import subprocess
import json
import re
from pathlib import Path
from sqlalchemy import select
from vp.db.session import make_engine, session_scope
from vp.db.models import Job, ArtifactRow, StageRun

def test_urdu_script_genuine():
    res = subprocess.run(
        ["uv", "run", "vp", "demo", "offline-e2e", "--language", "ur", "--auto-approve", "--duration", "10"],
        cwd="c:/Users/L14/Documents/content-engine-full-pipeline/video_pipeline",
        capture_output=True,
        text=True,
        encoding="utf-8"
    )
    assert res.returncode == 0, res.stderr
    
    m = re.search(r'"job_id": "(job_[a-z0-9]+)"', res.stdout)
    assert m, "Job ID not found in output"
    job_id = m.group(1)
    
    db_path = Path("c:/Users/L14/Documents/content-engine-full-pipeline/video_pipeline/artifacts/demo/demo.db")
    engine = make_engine(f"sqlite:///{db_path}")
    
    with session_scope(engine) as session:
        # Find script artifact
        stage = session.execute(
            select(StageRun).where(StageRun.job_id == job_id, StageRun.stage == "script")
        ).scalar_one()
        
        art = session.execute(
            select(ArtifactRow).where(ArtifactRow.produced_by_stage_run == stage.id)
        ).scalar_one()
        
        obj_path = Path("c:/Users/L14/Documents/content-engine-full-pipeline/video_pipeline/artifacts/demo/objects") / art.object_key
        script_data = json.loads(obj_path.read_bytes().decode("utf-8"))
        
        # Verify genuine Urdu script (no English words in segments)
        for seg in script_data["segments"]:
            assert not re.search(r"[A-Za-z]", seg["text"]), f"Segment contains Latin letters: {seg['text']}"
