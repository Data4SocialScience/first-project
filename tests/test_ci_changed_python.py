"""Changed-file CI handles pull requests, pushes and new branches without shells."""

import json
import runpy
from pathlib import Path

import pytest

MODULE = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts/ci_changed_python.py"))


@pytest.mark.parametrize(
    "event,expected",
    [
        ({"pull_request": {"base": {"sha": "a" * 40}}}, ["merge-base", "a" * 40, "HEAD"]),
        ({"before": "b" * 40}, None),
        ({"before": "0" * 40}, ["merge-base", "origin/main", "HEAD"]),
    ],
)
def test_changed_files_handles_event_and_path_boundaries(tmp_path, monkeypatch, event, expected):
    event_path = tmp_path / "event.json"
    event_path.write_text(json.dumps(event))
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event_path))
    monkeypatch.chdir(tmp_path)
    (tmp_path / "file with spaces.py").touch()
    (tmp_path / "notes.md").touch()
    calls = []

    def git_output(command, **kwargs):
        calls.append(command)
        if command[1] == "merge-base":
            return "c" * 40
        return b"file with spaces.py\0deleted.py\0notes.md\0"

    monkeypatch.setattr("subprocess.check_output", git_output)
    assert MODULE["changed_python"]() == ["file with spaces.py"]
    if expected:
        assert calls[0] == ["git", *expected]
    else:
        assert "b" * 40 in calls[0]


def test_format_baseline_retains_only_existing_debt():
    problems = MODULE["formatting_problems"]
    before = "old=1\n"
    old = problems(before, "old = 1\n")
    after = "new=2\nold=1\n"
    new = problems(after, "new = 2\nold = 1\n") - old
    assert list(new.elements()) == ["new=2\n"]
    assert not (problems("new = 2\nold=1\n", "new = 2\nold = 1\n") - old)


def test_lint_baseline_rejects_an_additional_unused_import():
    lint = MODULE["lint_problems"]
    before = lint("import os\n", "example.py")
    introduced = lint("import os\nimport sys\n", "example.py") - before
    assert any(code == "F401" and "sys" in message for code, message, _ in introduced)
    assert not any(code == "F401" and "os" in message for code, message, _ in introduced)
