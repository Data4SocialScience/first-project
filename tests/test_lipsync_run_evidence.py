"""Offline proof for consolidated lip-sync run evidence packs."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from vp.hashing import sha256_hex
from vp.lipsync_run_evidence import consolidate_lipsync_run_evidence

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "consolidate_lipsync_run_evidence.py"


def test_consolidate_lipsync_run_evidence_from_fixture_tree(tmp_path):
    job_id = "job_demo01"
    run_dir = tmp_path / "operator-run"
    work = run_dir / "pipeline"
    scene = run_dir / "scene-work" / "S1" / job_id
    store = run_dir / "avatar-store" / ("a" * 64)
    outputs = work / "outputs"
    for path in (scene, store, outputs, work / "objects" / "checkpoints"):
        path.mkdir(parents=True)

    (run_dir / "config_hashes.json").write_text(
        json.dumps({"audio_sha256": "b" * 64, "duration_s": 10}), encoding="utf-8"
    )
    backend = run_dir / "backend.json"
    backend.write_text(
        json.dumps({"kind": "fake", "root": str(run_dir / "fake")}), encoding="utf-8"
    )
    checkpoint = {
        "brief": {
            "supplied_narration": {
                "audio_sha256": "c" * 64,
                "transcript_sha256": "d" * 64,
                "timings_sha256": "e" * 64,
            },
            "lipsync": {
                "package_root": str(tmp_path),
                "backend_config": str(backend),
                "store_root": str(run_dir / "avatar-store"),
                "work_dir": str(run_dir / "scene-work"),
                "source_sha256": "f" * 64,
            },
        },
        "report_timings": {"asset_production_s": 1.5, "total_s": 9.0},
        "report_qc": {
            "proxy_technical": {"overall": "pass"},
            "master_technical": {"overall": "pass"},
        },
        "report_artifacts": {"avatar": "art_1"},
    }
    (work / "objects" / "checkpoints" / f"{job_id}.json").write_text(
        json.dumps(checkpoint), encoding="utf-8"
    )
    (scene / "request.json").write_text(
        json.dumps(
            {
                "scenes": [
                    {
                        "source_start_seconds": "0",
                        "source_end_seconds": "10",
                        "audio_sha256": "c" * 64,
                        "source_sha256": "f" * 64,
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    (store / "job.json").write_text(
        json.dumps({"job_id": "fake-" + "a" * 16, "submit_count": 1, "state": "COMPLETED"}),
        encoding="utf-8",
    )
    (scene / "bridge.json").write_text(
        json.dumps(
            {
                "identity": "a" * 64,
                "execution_attempt_id": "a" * 64,
                "operation": "render",
                "started_at_utc": "2026-11-24T17:00:00+00:00",
                "record_root": str(store),
                "status": {
                    "state": "SUCCESS",
                    "at_utc": "2026-11-24T17:00:05+00:00",
                    "simulated_backend": True,
                },
                "output_path": str(scene / "out.mp4"),
                "output_sha256": "1" * 64,
            }
        ),
        encoding="utf-8",
    )
    master = outputs / f"{job_id}_master.mp4"
    master.write_bytes(b"fake-master")
    vertical = outputs / f"{job_id}_vertical.mp4"
    vertical.write_bytes(b"fake-vertical")

    pack = consolidate_lipsync_run_evidence(job_id=job_id, work_dir=work, run_dir=run_dir)
    assert pack["job_id"] == job_id
    assert pack["input_hashes"]["audio_sha256"] == "c" * 64
    assert pack["input_hashes"]["backend_sha256"] == sha256_hex(backend.read_bytes())
    assert pack["batch_boundaries"][0]["segment_id"] == "S1"
    assert pack["component_timings"]["total_s"] == 9.0
    assert pack["provider_jobs"][0]["submit_count"] == 1
    assert pack["costs"]["provider_charge"] == "n/a"
    assert pack["qc"]["proxy_overall"] == "pass"
    assert {row["path"] for row in pack["outputs"]} == {str(master), str(vertical)}
    assert Path(pack["evidence_json"]).is_file()
    assert "consolidated" in Path(pack["evidence_md"]).read_text(encoding="utf-8").lower()


def test_consolidate_cli_rejects_placeholders():
    proc = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--job-id",
            "JOB_ID",
            "--work-dir",
            "…/pipeline",
            "--db-url",
            "…",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode != 0
    assert "placeholder" in (proc.stderr + proc.stdout).lower()


def test_consolidate_cli_resolves_job_and_db_path(tmp_path):
    job_id = "job_cli01"
    run_dir = tmp_path / "operator-run"
    work = run_dir / "pipeline"
    (work / "objects" / "checkpoints").mkdir(parents=True)
    (work / "outputs").mkdir(parents=True)
    (work / "objects" / "checkpoints" / f"{job_id}.json").write_text(
        json.dumps({"brief": {"lipsync": {}, "supplied_narration": {}}}),
        encoding="utf-8",
    )
    proc = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--job-id",
            "JOB_ID",
            "--work-dir",
            str(work),
            "--run-dir",
            str(run_dir),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    payload = json.loads(proc.stdout)
    assert payload["job_id"] == job_id
    assert Path(payload["evidence_json"]).is_file()
