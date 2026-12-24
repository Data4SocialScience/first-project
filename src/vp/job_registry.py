"""Which database and work folder each job was created in.

One small file per job (`.vp_jobs/<job_id>.json`), written to a temporary file
and moved into place in one step. No job ever rewrites another job's record, so
jobs started at the same time cannot overwrite or wipe each other's entries,
and a half-written file is never read.

The single shared `.vp_jobs.json` used before 24 Dec 2026 is still read, never
written, so earlier jobs can be resumed.

`VP_JOBS_REGISTRY_DIR` moves the shared records (normally the current folder and
the repository) to one folder. The test suite sets it, so tests never touch or
delete real job records.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

REGISTRY_DIRNAME = ".vp_jobs"
LEGACY_FILENAME = ".vp_jobs.json"
REGISTRY_DIR_ENV = "VP_JOBS_REGISTRY_DIR"
_SAFE_JOB_ID = re.compile(r"^[A-Za-z0-9_.-]{1,128}$")


def _bases(root: Path, work_dir: Path | None) -> list[Path]:
    override = os.environ.get(REGISTRY_DIR_ENV, "").strip()
    shared = [Path(override)] if override else [Path.cwd(), root]
    bases = shared[:1] + ([work_dir] if work_dir else []) + shared[1:]
    seen: set[Path] = set()
    unique: list[Path] = []
    for base in bases:
        key = base.resolve()
        if key not in seen:
            seen.add(key)
            unique.append(base)
    return unique


def _record_path(base: Path, job_id: str) -> Path:
    if not _SAFE_JOB_ID.match(job_id):
        raise ValueError(f"unsafe job id for the job registry: {job_id!r}")
    return base / REGISTRY_DIRNAME / f"{job_id}.json"


def _write_atomic(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.stem}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def record(job_id: str, db_url: str, *, root: Path, work_dir: Path | None = None) -> list[Path]:
    """Write this job's record in every registry location; returns the files written.

    Raises if no location could be written: a job whose record is lost cannot
    be approved or resumed by id later.
    """
    entry = {
        "job_id": job_id,
        "db_url": db_url,
        "work_dir": str(work_dir.resolve().as_posix()) if work_dir else None,
        "recorded_at": datetime.now(UTC).isoformat(),
    }
    written: list[Path] = []
    errors: list[str] = []
    for base in _bases(root, work_dir):
        path = _record_path(base, job_id)
        try:
            _write_atomic(path, entry)
            written.append(path)
        except OSError as exc:
            errors.append(f"{path}: {exc}")
    if not written:
        raise OSError("job record could not be written anywhere: " + "; ".join(errors))
    return written


def lookup(job_id: str, *, root: Path, work_dir: Path | None = None) -> dict[str, Any] | None:
    """This job's record, or None. Per-job files first, then the old shared file."""
    if not _SAFE_JOB_ID.match(job_id):
        return None
    bases = _bases(root, work_dir)
    for base in bases:
        path = _record_path(base, job_id)
        if path.is_file():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if isinstance(data, dict) and data.get("job_id") == job_id:
                return data
    for base in bases:
        legacy = base / LEGACY_FILENAME
        if legacy.is_file():
            try:
                data = json.loads(legacy.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if isinstance(data, dict) and isinstance(data.get(job_id), dict):
                return dict(data[job_id])
    return None
