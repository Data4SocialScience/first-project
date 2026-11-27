"""Relative audit paths must resolve against their directory descriptor."""

import os

import pytest

import conftest as guards


@pytest.mark.parametrize("protected", [False, True])
@pytest.mark.parametrize("event", ["os.remove", "os.mkdir", "os.rename"])
def test_audit_resolves_directory_descriptor_before_checking(
    tmp_path, monkeypatch, protected, event
):
    artifacts = tmp_path / "protected"
    base = artifacts if protected else tmp_path / "allowed"
    original = os.readlink

    def readlink(path, *args, **kwargs):
        if str(path) == "/proc/self/fd/42":
            return str(base)
        return original(path, *args, **kwargs)

    monkeypatch.setattr(guards, "_ARTIFACTS_DIR", artifacts)
    monkeypatch.setattr(guards, "_GUARD_ACTIVE", True)
    monkeypatch.setattr(os, "readlink", readlink)
    args = {
        "os.remove": ("test.db", 42),
        "os.mkdir": ("test.db", 0o700, 42),
        "os.rename": ("test.db", "other.db", 42, 42),
    }[event]
    if protected:
        with pytest.raises(RuntimeError, match="repository artifacts directory"):
            guards._audit_hook(event, args)
    else:
        guards._audit_hook(event, args)
