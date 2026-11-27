"""Relative audit paths must resolve against their directory descriptor."""

import os

import conftest as guards
import pytest


@pytest.mark.parametrize("protected", [False, True])
def test_audit_resolves_directory_descriptor_before_checking(tmp_path, monkeypatch, protected):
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
    if protected:
        with pytest.raises(RuntimeError, match="repository artifacts directory"):
            guards._audit_hook("os.remove", ("test.db", 42))
    else:
        guards._audit_hook("os.remove", ("test.db", 42))
