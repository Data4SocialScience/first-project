import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_gate1_report_language(tmp_path: Path):
    work_dir = tmp_path / "work"
    db_path = work_dir / "demo.db"
    env = os.environ.copy()
    env["VP_DATABASE_URL"] = f"sqlite:///{db_path.as_posix()}"
    # Run the demo with --language ur and --wait-approvals
    res = subprocess.run(
        [
            sys.executable,
            "-m",
            "vp.cli",
            "demo",
            "offline-e2e",
            "--language",
            "ur",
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
    # The output should contain JSON report with "language": "ur"
    assert '"language": "ur"' in res.stdout, (
        f"Expected 'language': 'ur' in gate 1 report output, got:\n{res.stdout}"
    )
