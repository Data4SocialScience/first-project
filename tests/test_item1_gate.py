import os
import subprocess


def test_gate1_before_paid_production(tmp_path):
    env = os.environ.copy()
    env["VP_TENANT_ID"] = "tenant_test"
    db_file = tmp_path / "test.db"
    env["VP_DATABASE_URL"] = f"sqlite:///{db_file.as_posix()}"
    work_dir = tmp_path / "work"

    # Run the CLI up to approval 1
    res = subprocess.run(
        [
            "uv",
            "run",
            "vp",
            "demo",
            "offline-e2e",
            "--wait-approvals",
            "--duration",
            "10",
            "--work-dir",
            str(work_dir),
        ],
        cwd="c:/Users/L14/Documents/content-engine-full-pipeline/video_pipeline",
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

    assert "stage=voice" not in res.stdout, "Voice stage ran before Approval 1!"
    assert "stage=video_gen" not in res.stdout, "Video gen stage ran before Approval 1!"

    # Approve and resume
    _res_approve = subprocess.run(
        ["uv", "run", "vp", "approve", job_id, "approval1", "--by", "test_user"],
        cwd="c:/Users/L14/Documents/content-engine-full-pipeline/video_pipeline",
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    res_resume = subprocess.run(
        ["uv", "run", "vp", "resume", job_id, "--work-dir", str(work_dir)],
        cwd="c:/Users/L14/Documents/content-engine-full-pipeline/video_pipeline",
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if "stage=voice" not in res_resume.stdout:
        print("RESUME STDOUT:", res_resume.stdout)
        print("RESUME STDERR:", res_resume.stderr)
    assert "stage=voice" in res_resume.stdout, "Voice stage did not run after resume!"
    assert "stage=video_gen" in res_resume.stdout, "Video gen stage did not run after resume!"
