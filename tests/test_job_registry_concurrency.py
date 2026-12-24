"""Job records survive jobs that start at the same time (Batch A item 4).

Before 24 Dec 2026 every job rewrote one shared `.vp_jobs.json`; 8 processes
recording 200 jobs kept only 21 to 38 of them, and `vp approve` then could not
find a job's approval bundle.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from multiprocessing import get_context
from pathlib import Path

import pytest

from vp import job_registry

ROOT = Path(__file__).resolve().parents[1]


def _record_many(args: tuple[str, int, int]) -> None:
    registry, worker, count = args
    os.environ["VP_JOBS_REGISTRY_DIR"] = registry
    os.chdir(registry)
    import vp.cli as cli

    cli.ROOT = Path(registry)  # keep the repository untouched even on old code
    for i in range(count):
        cli.record_job_db(f"job_{worker:02d}_{i:03d}", f"sqlite:///{registry}/db_{worker}.db")


def test_eight_processes_recording_200_jobs_lose_none(tmp_path: Path) -> None:
    registry = str(tmp_path)
    with get_context("spawn").Pool(8) as pool:
        pool.map(_record_many, [(registry, w, 25) for w in range(8)])
    import vp.cli as cli

    old_root = cli.ROOT
    os.environ["VP_JOBS_REGISTRY_DIR"] = registry
    try:
        cli.ROOT = Path(registry)
        found = {
            f"job_{w:02d}_{i:03d}": cli.get_recorded_job_info(f"job_{w:02d}_{i:03d}")
            for w in range(8)
            for i in range(25)
        }
    finally:
        cli.ROOT = old_root
    missing = [job for job, rec in found.items() if rec is None]
    assert missing == [], f"{len(missing)} of 200 job records were lost"
    assert found["job_03_007"]["db_url"].endswith("db_3.db")


def test_a_damaged_record_of_another_job_does_not_hide_this_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("VP_JOBS_REGISTRY_DIR", str(tmp_path))
    job_registry.record("job_good", "sqlite:///good.db", root=tmp_path)
    (tmp_path / ".vp_jobs" / "job_bad.json").write_text("{half writ", encoding="utf-8")
    assert job_registry.lookup("job_good", root=tmp_path)["db_url"] == "sqlite:///good.db"
    assert job_registry.lookup("job_bad", root=tmp_path) is None


def test_records_from_the_old_shared_file_are_still_found(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("VP_JOBS_REGISTRY_DIR", str(tmp_path))
    (tmp_path / ".vp_jobs.json").write_text(
        json.dumps({"job_old": {"db_url": "sqlite:///old.db", "work_dir": None}}),
        encoding="utf-8",
    )
    assert job_registry.lookup("job_old", root=tmp_path)["db_url"] == "sqlite:///old.db"
    # A new record never rewrites the old shared file.
    job_registry.record("job_new", "sqlite:///new.db", root=tmp_path)
    assert "job_new" not in (tmp_path / ".vp_jobs.json").read_text(encoding="utf-8")


@pytest.mark.parametrize("job_id", ["../escape", "job/one", "", "x" * 200])
def test_a_job_id_cannot_write_outside_the_registry(tmp_path: Path, job_id: str) -> None:
    with pytest.raises(ValueError):
        job_registry.record(job_id, "sqlite:///x.db", root=tmp_path)
    assert job_registry.lookup(job_id, root=tmp_path) is None


def test_the_test_session_keeps_its_records_out_of_the_repository() -> None:
    registry = Path(os.environ["VP_JOBS_REGISTRY_DIR"])
    assert ROOT not in registry.resolve().parents


def _job_until_approval(tmp_path: Path, name: str) -> tuple[str, dict[str, str], Path]:
    env = dict(os.environ)
    env["VP_TENANT_ID"] = "tenant_test"
    env["VP_DATABASE_URL"] = f"sqlite:///{(tmp_path / f'{name}.db').as_posix()}"
    work = tmp_path / f"work_{name}"
    run = subprocess.run(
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
            str(work),
        ],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=600,
    )
    match = re.search(r"vp approve (job_[a-z0-9]+) approval1", run.stdout)
    assert match, run.stdout[-2000:] + run.stderr[-2000:]
    return match.group(1), env, work


def test_two_jobs_started_together_are_each_approved_and_resumed(tmp_path: Path) -> None:
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = list(pool.map(lambda n: _job_until_approval(tmp_path, n), ["a", "b"]))

    def approve_and_resume(job: tuple[str, dict[str, str], Path]) -> tuple[int, int, str]:
        job_id, env, work = job
        # No --work-dir: `vp approve` finds the approval bundle through the record.
        approve = subprocess.run(
            [sys.executable, "-m", "vp.cli", "approve", job_id, "approval1", "--by", "test_user"],
            cwd=ROOT,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=300,
        )
        resume = subprocess.run(
            [sys.executable, "-m", "vp.cli", "resume", job_id, "--work-dir", str(work)],
            cwd=ROOT,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=600,
        )
        return approve.returncode, resume.returncode, approve.stderr + resume.stderr

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(approve_and_resume, jobs))
    for approve_rc, resume_rc, err in results:
        assert approve_rc == 0, err
        assert resume_rc == 0, err
    for job_id, _, work in jobs:
        log = (work / "vp-log.jsonl").read_text(encoding="utf-8")
        assert '"stage": "voice"' in log, f"{job_id} did not continue after approval"
