import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_gate1_before_paid_production(tmp_path):
    env = os.environ.copy()
    env["VP_TENANT_ID"] = "tenant_test"
    db_file = tmp_path / "test.db"
    env["VP_DATABASE_URL"] = f"sqlite:///{db_file.as_posix()}"
    work_dir = tmp_path / "work"

    # Run the CLI up to approval 1
    res = subprocess.run(
        [
            sys.executable,
            "-m",
            "vp.cli",
            "demo",
            "offline-e2e",
            "--wait-approvals",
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
    # the job pauses at approval 1. We need to assert that no `voice` or `video_gen` stage has run.
    assert "Paused at Approval 1" in res.stdout or "Paused at Approval 1" in res.stderr

    import re

    m = re.search(r"vp approve (job_[a-z0-9]+) approval1", res.stdout)
    assert m, "Job ID not found in output"
    job_id = m.group(1)

    # Stage logs go to the work folder's JSON log, not to stdout.
    log_path = work_dir / "vp-log.jsonl"
    before = log_path.read_text(encoding="utf-8") if log_path.exists() else ""
    assert '"stage": "voice"' not in before, "Voice stage ran before Approval 1!"
    assert '"stage": "video_gen"' not in before, "Video gen stage ran before Approval 1!"

    # Approve and resume
    res_approve = subprocess.run(
        [sys.executable, "-m", "vp.cli", "approve", job_id, "approval1", "--by", "test_user"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    assert res_approve.returncode == 0, res_approve.stderr
    res_resume = subprocess.run(
        [sys.executable, "-m", "vp.cli", "resume", job_id, "--work-dir", str(work_dir)],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    after = log_path.read_text(encoding="utf-8")[len(before):]
    if '"stage": "voice"' not in after:
        print("RESUME STDOUT:", res_resume.stdout)
        print("RESUME STDERR:", res_resume.stderr)
    assert '"stage": "voice"' in after, "Voice stage did not run after resume!"
    assert '"stage": "video_gen"' in after, "Video gen stage did not run after resume!"
