"""Start one video from a sentence. Spend and both gates are answered in this session."""

from __future__ import annotations

import argparse
import sys
from datetime import UTC, datetime
from pathlib import Path

from vp.session_driver import StdinAnswers, interactive_terminal, parse_dollars, run_once

ROOT = Path(__file__).resolve().parents[1]
_STOPPED = frozenset({"need_cap", "need_name", "stopped", "need_presenter", "capacity_unavailable"})


def _folder_line(work: Path, job_id: str | None) -> str:
    """Where this session's brief, approvals, logs, database and outputs are."""
    line = f"Work folder: {Path(work).resolve()}"
    return f"{line} (job {job_id})" if job_id else line


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Fill a brief from the local owner profile and drive vp run, resume, "
            "approvals show, and approve. A missing cap or a missing yes stops the session."
        )
    )
    parser.add_argument("prompt", help="Topic sentence. Overrides may sit in the same sentence.")
    parser.add_argument(
        "--profile",
        type=Path,
        default=ROOT / "config" / "owner_profile.yaml",
        help="Local owner profile. Copy config/owner_profile.example.yaml.",
    )
    parser.add_argument(
        "--cap",
        default=None,
        help="Spend cap in USD, for example 2.00. A number in the topic is not a cap.",
    )
    parser.add_argument(
        "--work-dir",
        type=Path,
        default=None,
        help="Job directory. Defaults to once-runs/<timestamp> under the repository.",
    )
    parser.add_argument(
        "--media",
        type=Path,
        default=None,
        help="Folder of owner pictures/clips to try before stock footage.",
    )
    args = parser.parse_args(argv)
    if not interactive_terminal(sys.stdin, sys.stdout):
        print(
            "This session only accepts answers typed in a terminal. A pipe is not a yes.",
            file=sys.stderr,
        )
        return 2
    work = args.work_dir
    if work is None:
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        work = ROOT / "once-runs" / stamp
    cap_minor = None
    if args.cap is not None:
        cap_minor = parse_dollars(str(args.cap))
        if cap_minor is None:
            print("The --cap value is not a clear USD amount.", file=sys.stderr)
            return 2
    result = run_once(
        args.prompt,
        profile_path=args.profile,
        work_dir=work,
        answers=StdinAnswers(),
        cap_minor=cap_minor,
        media_dir=args.media,
    )
    folder = _folder_line(work, result.job_id)
    if result.status == "delivered":
        print(result.message)
        print(folder)
        return 0
    print(result.message, file=sys.stderr)
    print(folder, file=sys.stderr)
    if result.status == "evidence_stopped":
        return 3
    if result.status == "waits":  # a test video that needs a person before it goes on
        return 4
    if result.status in _STOPPED:
        return 2
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
