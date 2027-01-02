"""Start one video from a sentence. Spend and both gates are answered in this session."""

from __future__ import annotations

import argparse
import sys
from datetime import UTC, datetime
from pathlib import Path

import yaml

from vp.going_on import write_result_page
from vp.session_driver import (
    SessionResult,
    StdinAnswers,
    go_on,
    interactive_terminal,
    parse_dollars,
    run_once,
)

ROOT = Path(__file__).resolve().parents[1]
_STOPPED = frozenset({"need_cap", "need_name", "stopped", "need_presenter", "capacity_unavailable"})


def _folder_line(work: Path, job_id: str | None) -> str:
    """Where this session's brief, approvals, logs, database and outputs are."""
    line = f"Work folder: {Path(work).resolve()}"
    return f"{line} (job {job_id})" if job_id else line


def _sentence(work: Path, prompt: str) -> str:
    """What the client wrote: now, or when the video in this folder began."""
    if prompt:
        return prompt
    try:
        brief = yaml.safe_load((work / "brief.yaml").read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError):
        return ""
    return str(brief.get("topic") or "") if isinstance(brief, dict) else ""


def _end(work: Path, prompt: str, result: SessionResult) -> int:
    """Say how it ended, on the screen and on one page, and give the exit code."""
    if result.status == "refused":  # the page of the video stays as it is
        print(result.message, file=sys.stderr)
        return 1
    page = write_result_page(
        work,
        sentence=_sentence(work, prompt),
        job_id=result.job_id,
        status=result.status,
        message=result.message,
        stopped=result.stopped,
        warnings=result.warnings,
    )
    out = sys.stdout if result.status == "delivered" else sys.stderr
    print(result.message, file=out)
    print(_folder_line(work, result.job_id), file=out)
    if page is not None:
        print(f"Result page: {page.resolve()}", file=out)
    if result.status == "delivered":
        return 0
    if result.status == "evidence_stopped":
        return 3
    if result.status == "waits":  # a test video that needs a person before it goes on
        return 4
    return 2 if result.status in _STOPPED else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Fill a brief from the local owner profile and drive vp run, resume, "
            "approvals show, and approve. A missing cap or a missing yes stops the session."
        )
    )
    parser.add_argument(
        "prompt",
        nargs="?",
        default="",
        help="Topic sentence. Overrides may sit in the same sentence.",
    )
    parser.add_argument(
        "--go-on",
        type=Path,
        default=None,
        help="Folder of a stopped test video: continue the same job instead of a new one.",
    )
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
    parser.add_argument(
        "--interrupted",
        action="store_true",
        help="With --go-on: the computer went down in the middle, and nothing works on it now.",
    )
    args = parser.parse_args(argv)
    if (args.go_on is None) == (not args.prompt):
        parser.error(
            "give the sentence for a new video, or --go-on with the folder of a stopped one"
        )
    if not interactive_terminal(sys.stdin, sys.stdout):
        print(
            "This session only accepts answers typed in a terminal. A pipe is not a yes.",
            file=sys.stderr,
        )
        return 2
    if args.go_on is not None:
        return _end(args.go_on, "", go_on(args.go_on, interrupted=args.interrupted))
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
    return _end(work, args.prompt, result)


if __name__ == "__main__":
    raise SystemExit(main())
