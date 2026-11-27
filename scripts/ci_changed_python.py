"""Check changed Python files without formatting or fixing repository history."""

import json
import os
import subprocess
import sys
from pathlib import Path


def git(*args: str) -> str:
    return subprocess.check_output(["git", *args], text=True).strip()


def changed_python() -> list[str]:
    event_path = os.environ.get("GITHUB_EVENT_PATH")
    event = json.loads(Path(event_path).read_text()) if event_path else {}
    if "pull_request" in event:
        base = event["pull_request"]["base"]["sha"]
        revision = git("merge-base", base, "HEAD")
    elif event.get("before") and set(event["before"]) != {"0"}:
        revision = event["before"]
    else:
        # A new branch's push has an all-zero before SHA. Compare its changes
        # with main, rather than rechecking every legacy file.
        revision = git("merge-base", "origin/main", "HEAD")
    output = subprocess.check_output(
        ["git", "diff", "--name-only", "-z", "--diff-filter=ACMR", revision, "HEAD"]
    ).decode("utf-8")
    return [p for p in output.split("\0") if p.endswith(".py") and Path(p).is_file()]


def main() -> int:
    paths = changed_python()
    if not paths:
        print("No changed Python files.")
        return 0
    print("Checking:", *paths, sep="\n")
    lint = subprocess.run([sys.executable, "-m", "ruff", "check", "--", *paths], check=False)
    formatting = subprocess.run(
        [sys.executable, "-m", "ruff", "format", "--check", "--", *paths], check=False
    )
    return int(bool(lint.returncode or formatting.returncode))


if __name__ == "__main__":
    raise SystemExit(main())
