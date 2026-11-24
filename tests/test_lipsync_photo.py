from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from vp.adapters.lipsync_inputs import bind_lipsync_inputs
from vp.adapters.lipsync_photo import bind_photo_source
from vp.failures import PipelineFailure
from vp.hashing import sha256_hex
from vp.media.ffmpeg import ffprobe, run_ffmpeg


@pytest.mark.parametrize("duration", [2, 46])
def test_photo_source_and_long_batch_routing(tmp_path, monkeypatch, duration):
    photo = tmp_path / "photo.png"
    run_ffmpeg(["-f", "lavfi", "-i", "color=blue:s=64x64", "-frames:v", "1", str(photo)])
    options = {
        "photo": str(photo),
        "photo_sha256": sha256_hex(photo.read_bytes()),
        "work_dir": str(tmp_path / "work"),
    }
    bound = bind_photo_source(duration, options)
    probe = ffprobe(bound["source"])
    assert (probe.width, probe.height) == (1920, 1080)
    assert not probe.has_audio and abs(probe.duration_s - duration) < 0.041
    assert bind_photo_source(duration, options) == bound
    assert (
        "photo" not in bound
    )  # child batch requests use video intake, not recursive photo preparation
    if duration > 45:
        batch = Mock(return_value="batch-request")
        monkeypatch.setattr("vp.adapters.lipsync_batch.bind_batch", batch)
        assert (
            bind_lipsync_inputs(SimpleNamespace(duration_s=duration), options, None)
            == "batch-request"
        )
        assert batch.call_args.args[1]["source"] == bound["source"]
    photo.write_bytes(b"changed")
    with pytest.raises(PipelineFailure, match="Presenter photo changed"):
        bind_photo_source(duration, options)


@pytest.mark.parametrize("field,value", [("frames", 999), ("photo_sha256", "0" * 64)])
def test_resume_rejects_mismatched_photo_record(tmp_path, field, value):
    import json
    from pathlib import Path

    photo = tmp_path / "photo.png"
    run_ffmpeg(["-f", "lavfi", "-i", "color=blue:s=64x64", "-frames:v", "1", str(photo)])
    options = {
        "photo": str(photo),
        "photo_sha256": sha256_hex(photo.read_bytes()),
        "work_dir": str(tmp_path / "work"),
    }
    bound = bind_photo_source(1, options)
    source = Path(bound["source"])
    original = source.read_bytes()
    record = source.with_suffix(".json")
    data = json.loads(record.read_text())
    data[field] = value
    record.write_text(json.dumps(data))
    with pytest.raises(PipelineFailure, match="Prepared photo record changed"):
        bind_photo_source(1, options)
    assert source.read_bytes() == original
    assert not (source.parent / "prepare.lock").exists()
