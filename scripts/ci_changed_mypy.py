"""Type-check changed source modules without letting unrelated legacy debt block CI."""

import json
import os
import subprocess
import sys
from pathlib import Path


def git(*args: str) -> str:
    return subprocess.check_output(
        ["git", *args], text=True, encoding="utf-8", errors="replace"
    ).strip()


def base_revision() -> str:
    event_path = os.environ.get("GITHUB_EVENT_PATH")
    event = json.loads(Path(event_path).read_text(encoding="utf-8")) if event_path else {}
    if "pull_request" in event:
        return git("merge-base", event["pull_request"]["base"]["sha"], "HEAD")
    before = event.get("before", "")
    if before and set(before) != {"0"}:
        return before
    return git("merge-base", "origin/main", "HEAD")


def main() -> int:
    revision = base_revision()
    changed = subprocess.check_output(
        [
            "git",
            "diff",
            "--name-only",
            "-z",
            "--diff-filter=ACMR",
            revision,
            "HEAD",
            "--",
            "src",
        ]
    ).decode("utf-8", errors="replace")
    paths = [
        path
        for path in changed.split("\0")
        if path.endswith(".py") and Path(path).is_file()
    ]
    if not paths:
        print("No changed source modules; full-project legacy mypy debt is not a CI gate.")
        return 0

    print(f"Type-checking {len(paths)} changed source module(s):")
    print("\n".join(paths))
    return subprocess.run(
        [sys.executable, "-m", "mypy", "--follow-imports=silent", *paths],
        check=False,
    ).returncode


if __name__ == "__main__":
    raise SystemExit(main())
