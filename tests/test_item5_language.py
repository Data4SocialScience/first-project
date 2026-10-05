import subprocess
import json

def test_gate1_report_language():
    # Run the demo with --language ur and --wait-approvals
    res = subprocess.run(
        ["uv", "run", "vp", "demo", "offline-e2e", "--language", "ur", "--wait-approvals", "--duration", "10"],
        cwd="c:/Users/L14/Documents/content-engine-full-pipeline/video_pipeline",
        capture_output=True,
        text=True,
        encoding="utf-8"
    )
    # The output should contain JSON report with "language": "ur"
    assert '"language": "ur"' in res.stdout, f"Expected 'language': 'ur' in gate 1 report output, got:\n{res.stdout}"
