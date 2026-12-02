"""Check changed Python files without formatting or fixing repository history."""

import json
import os
import subprocess
import sys
from collections import Counter
from difflib import SequenceMatcher
from pathlib import Path


def git(*args: str) -> str:
    return subprocess.check_output(
        ["git", *args], text=True, encoding="utf-8", errors="replace"
    ).strip()


def commit_exists(revision: str) -> bool:
    return (
        subprocess.run(
            ["git", "cat-file", "-e", f"{revision}^{{commit}}"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        ).returncode
        == 0
    )


def base_revision() -> str:
    event_path = os.environ.get("GITHUB_EVENT_PATH")
    event = json.loads(Path(event_path).read_text(encoding="utf-8")) if event_path else {}
    if "pull_request" in event:
        base = event["pull_request"]["base"]["sha"]
        if commit_exists(base):
            return git("merge-base", base, "HEAD")
    elif event.get("before") and set(event["before"]) != {"0"}:
        before = event["before"]
        if commit_exists(before):
            return before
    # A new branch's push has an all-zero before SHA, and a force-push can
    # reference an old commit that is no longer fetched. Compare with main
    # rather than rechecking every legacy file.
    return git("merge-base", "origin/main", "HEAD")


def changed_python(revision: str | None = None) -> list[str]:
    revision = revision or base_revision()
    output = subprocess.check_output(
        ["git", "diff", "--name-only", "-z", "--diff-filter=ACMR", revision, "HEAD"]
    ).decode("utf-8", errors="replace")
    return [p for p in output.split("\0") if p.endswith(".py") and Path(p).is_file()]


def ruff(text: str, path: str, *args: str) -> str:
    proc = subprocess.run(
        [sys.executable, "-m", "ruff", *args, "--stdin-filename", path, "-"],
        input=text,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if proc.returncode > (1 if args[0] == "check" else 0):
        raise RuntimeError(proc.stderr or proc.stdout)
    return proc.stdout


def lint_problems(text: str, path: str) -> Counter[tuple[str, str, str]]:
    lines = text.splitlines()
    diagnostics = json.loads(ruff(text, path, "check", "--output-format", "json"))
    return Counter(
        (
            item.get("code") or "syntax",
            item["message"],
            lines[item["location"]["row"] - 1] if item["location"]["row"] <= len(lines) else "",
        )
        for item in diagnostics
    )


def formatting_problems(text: str, formatted: str) -> Counter[str]:
    original = text.splitlines(keepends=True)
    target = formatted.splitlines(keepends=True)
    # Compare exact offending source lines, retaining indentation. Counting
    # occurrences detects additional copies without treating shifted old lines
    # as new debt. New files have an empty baseline and must be entirely clean.
    bad: Counter[str] = Counter()
    for tag, start, end, _, _ in SequenceMatcher(None, original, target).get_opcodes():
        if tag != "equal":
            bad.update(original[start:end] or ["<missing final newline>"])
    return bad


def main() -> int:
    revision = base_revision()
    paths = changed_python(revision)
    if not paths:
        print("No changed Python files.")
        return 0
    failures = 0
    for path in paths:
        try:
            before = subprocess.check_output(
                ["git", "show", f"{revision}:{path}"],
                text=True,
                encoding="utf-8",
                errors="replace",
                stderr=subprocess.DEVNULL,
            )
        except subprocess.CalledProcessError:
            before = ""
        after = Path(path).read_text(encoding="utf-8")
        old_lint = lint_problems(before, path)
        new_lint = lint_problems(after, path) - old_lint
        old_format = formatting_problems(before, ruff(before, path, "format"))
        new_format = formatting_problems(after, ruff(after, path, "format")) - old_format
        for (code, message, source), count in new_lint.items():
            print(f"{path}: {code}: {message} ({count}): {source.strip()}")
        if new_format:
            print(f"{path}: new formatting issues; format the changed code")
        print(
            f"{path}: baseline debt retained: {sum(old_lint.values())} lint, "
            f"{sum(old_format.values())} formatting lines"
        )
        failures += sum(new_lint.values()) + sum(new_format.values())
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
