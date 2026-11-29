"""Automatic local preparation must reject changes before invoking a child."""

import json
from pathlib import Path
from unittest.mock import Mock

import pytest

from vp.adapters.lipsync_preparation import prepare_lipsync_options
from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import AvatarRequest
from vp.failures import FailureType, PipelineFailure
from vp.hashing import sha256_hex


@pytest.mark.parametrize(
    "fault,kind",
    [
        ("limits", FailureType.USER_INPUT),
        ("audio", FailureType.INTEGRITY_FAILED),
        ("source", FailureType.INTEGRITY_FAILED),
        ("long", FailureType.NOT_SUPPORTED),
    ],
)
def test_invalid_automatic_input_never_launches_package(tmp_path, monkeypatch, fault, kind):
    import vp.adapters.lipsync_preparation as module

    child = Mock(side_effect=AssertionError("Must not invoke the package"))
    monkeypatch.setattr(module.subprocess, "run", child)
    source = tmp_path / "presenter.mp4"
    source.write_bytes(b"source")
    backend = tmp_path / "backend.json"
    backend.write_text(json.dumps({"kind": "fake"}))
    ref = ArtifactRef(
        artifact_id="a",
        tenant_id="t",
        object_key="a",
        sha256=sha256_hex(b"audio"),
        media_type="audio/wav",
    )
    req = AvatarRequest(
        tenant_id="t",
        job_id="j",
        narration_ref=ref,
        timing_map_ref=ref,
        language="ur",
        duration_s=46 if fault == "long" else 1,
        aspect_ratio="16:9",
        continuity_group="main",
    )
    opts = {
        k: str(tmp_path / k) for k in ("package_root", "package_python", "store_root", "work_dir")
    }
    opts.update(
        source=str(source),
        source_sha256=sha256_hex(b"source"),
        backend_config=str(backend),
        limits={},
    )
    if fault == "limits":
        opts.pop("limits")
    if fault == "source":
        source.write_bytes(b"changed")
    store = Mock()
    store.get_bytes.return_value = b"changed" if fault == "audio" else b"audio"
    with pytest.raises(PipelineFailure) as error:
        prepare_lipsync_options(req, opts, store)
    assert error.value.failure_type == kind
    child.assert_not_called()


def test_prepare_keeps_venv_python_symlink(tmp_path, monkeypatch):
    """Do not Path.resolve() package_python — that escapes the venv via symlink."""
    import vp.adapters.lipsync_preparation as module

    real_py = tmp_path / "cpython-real"
    real_py.write_bytes(b"")
    venv_bin = tmp_path / ".venv" / "bin"
    venv_bin.mkdir(parents=True)
    venv_py = venv_bin / "python"
    try:
        venv_py.symlink_to(real_py)
    except OSError as exc:
        import sys

        if sys.platform == "win32" and getattr(exc, "winerror", None) == 1314:
            pytest.skip("Windows symlink privilege is unavailable")
        raise

    source = tmp_path / "presenter.mp4"
    source.write_bytes(b"source")
    backend = tmp_path / "backend.json"
    backend.write_text(json.dumps({"kind": "fake", "ffmpeg": "ffmpeg", "ffprobe": "ffprobe"}))
    work = tmp_path / "work"
    work.mkdir()
    audio = b"audio-bytes"
    identity = "a" * 64
    request_path = work / "j" / "request.json"
    intake = request_path.with_suffix(".intake.json")

    def fake_run(command, **_kwargs):
        assert command[0] == str(venv_py.absolute())
        assert Path(command[0]).resolve() == real_py.resolve()
        request_path.parent.mkdir(parents=True, exist_ok=True)
        request_path.write_text("{}")
        intake.write_text("{}")
        payload = {
            "identity": identity,
            "request_path": str(request_path),
            "request_sha256": sha256_hex(b"{}"),
            "intake_record": str(intake),
        }
        return Mock(returncode=0, stdout=json.dumps(payload).encode(), stderr=b"")

    monkeypatch.setattr(module.subprocess, "run", fake_run)
    ref = ArtifactRef(
        artifact_id="a",
        tenant_id="t",
        object_key="a",
        sha256=sha256_hex(audio),
        media_type="audio/wav",
    )
    req = AvatarRequest(
        tenant_id="t",
        job_id="j",
        narration_ref=ref,
        timing_map_ref=ref,
        language="ur",
        duration_s=1,
        aspect_ratio="16:9",
        continuity_group="main",
    )
    opts = {
        "package_root": str(tmp_path),
        "package_python": str(venv_py),
        "store_root": str(tmp_path / "store"),
        "work_dir": str(work),
        "source": str(source),
        "source_sha256": sha256_hex(b"source"),
        "backend_config": str(backend),
        "limits": {},
    }
    store = Mock()
    store.get_bytes.return_value = audio
    out = prepare_lipsync_options(req, opts, store)
    assert out["request_path"] == str(request_path)
    assert out["identity"] == identity
