"""Paid dispatch rejects a mismatched engine before invoking its package CLI."""

import json
import subprocess
from pathlib import Path

import pytest

from vp.adapters.lipsync_preparation import verify_engine_checkout
from vp.failures import PipelineFailure

PIN = json.loads((Path(__file__).resolve().parents[1] / "config/lipsync_engine.json").read_text())[
    "commit"
]


@pytest.mark.parametrize("head,dirty", [("0" * 40, False), (PIN, True), (PIN, False)])
def test_pinned_engine_revision_and_source_cleanliness(tmp_path, monkeypatch, head, dirty):
    calls = []

    def git(command, **kwargs):
        calls.append(command)
        if command[0] != "git":
            return subprocess.CompletedProcess(
                command, 0, stdout=str(tmp_path / "src/lipsync/__init__.py"), stderr=""
            )
        if "rev-parse" in command:
            return subprocess.CompletedProcess(command, 0, stdout=head, stderr="")
        return subprocess.CompletedProcess(command, int(dirty), stdout=b"", stderr=b"")

    monkeypatch.setattr("vp.adapters.lipsync_preparation.subprocess.run", git)
    if head != PIN or dirty:
        with pytest.raises(PipelineFailure, match="clean pinned commit"):
            verify_engine_checkout({"package_root": str(tmp_path), "package_python": "python"})
    else:
        assert (
            verify_engine_checkout({"package_root": str(tmp_path), "package_python": "python"})
            == PIN
        )
    assert all(call[0] == "git" for call in calls[:2])
    assert len(calls) == (3 if head == PIN and not dirty else 2)
