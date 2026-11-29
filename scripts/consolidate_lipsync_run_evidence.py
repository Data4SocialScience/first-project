#!/usr/bin/env python3
"""Fill a private run_evidence.json/.md pack from one Content Engine lip-sync job."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from vp.lipsync_run_evidence import consolidate_lipsync_run_evidence  # noqa: E402

_PLACEHOLDERS = frozenset({"", "…", "...", "JOB_ID", "DB_URL", "<db-url>", "<job-id>"})


def _normalize_db_url(raw: str | None) -> str | None:
    if raw is None:
        return None
    value = raw.strip()
    if value in _PLACEHOLDERS or "…" in value:
        raise SystemExit(
            "error: --db-url still has a placeholder. Copy the real URL from the run "
            "COMMANDS.sh (example: sqlite:////tmp/lipsync-operator-smoke/pipeline.db), "
            "or omit --db-url to skip stage/approval rows."
        )
    path = Path(value).expanduser()
    if value.endswith(".db") or (not value.startswith("sqlite:") and path.suffix == ".db"):
        absolute = path if path.is_absolute() else path.absolute()
        # Absolute paths need sqlite:////abs/... (four slashes).
        return f"sqlite:///{absolute}"
    if not value.startswith("sqlite:") and "://" not in value:
        raise SystemExit(
            f"error: --db-url is not a SQLAlchemy URL: {raw!r}. "
            "Use sqlite:////absolute/path/pipeline.db or pass the .db file path."
        )
    return value


def _resolve_job_id(job_id: str, work_dir: Path) -> str:
    value = job_id.strip()
    if value not in _PLACEHOLDERS and "…" not in value:
        return value
    checkpoints = sorted((work_dir / "objects" / "checkpoints").glob("*.json"))
    if len(checkpoints) == 1:
        return checkpoints[0].stem
    names = ", ".join(p.stem for p in checkpoints) or "(none)"
    raise SystemExit(
        "error: --job-id still has a placeholder. Replace JOB_ID with the id from "
        f"`uv run vp run` / status output. Checkpoints found: {names}"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--job-id",
        required=True,
        help="Pipeline job ID (or JOB_ID placeholder if exactly one checkpoint exists)",
    )
    parser.add_argument(
        "--work-dir",
        required=True,
        help="Pipeline work directory (contains objects/ and outputs/)",
    )
    parser.add_argument(
        "--db-url",
        default=None,
        help="Database URL or path to pipeline.db (optional)",
    )
    parser.add_argument(
        "--run-dir",
        default=None,
        help="Private operator run directory (default: parent of --work-dir)",
    )
    parser.add_argument("--output-json", default=None, help="Override run_evidence.json path")
    parser.add_argument("--output-md", default=None, help="Override run_evidence.md path")
    args = parser.parse_args(argv)

    work_dir = Path(args.work_dir.strip())
    if "…" in args.work_dir or args.work_dir.strip() in _PLACEHOLDERS:
        raise SystemExit(
            "error: --work-dir still has a placeholder. Use the prepared run's "
            "pipeline directory (example: /tmp/lipsync-operator-smoke/pipeline)."
        )
    if not work_dir.is_dir():
        raise SystemExit(f"error: --work-dir does not exist: {work_dir}")

    job_id = _resolve_job_id(args.job_id, work_dir)
    db_url = _normalize_db_url(args.db_url)

    try:
        pack = consolidate_lipsync_run_evidence(
            job_id=job_id,
            work_dir=work_dir,
            db_url=db_url,
            run_dir=Path(args.run_dir) if args.run_dir else None,
            output_json=Path(args.output_json) if args.output_json else None,
            output_md=Path(args.output_md) if args.output_md else None,
        )
    except Exception as exc:
        from sqlalchemy.exc import ArgumentError

        if isinstance(exc, ArgumentError):
            raise SystemExit(
                f"error: could not parse --db-url {db_url!r}. "
                "Use sqlite:////absolute/path/pipeline.db or omit --db-url."
            ) from exc
        raise
    print(
        json.dumps(
            {
                "job_id": pack["job_id"],
                "evidence_json": pack["evidence_json"],
                "evidence_md": pack["evidence_md"],
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
