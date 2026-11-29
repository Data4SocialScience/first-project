"""Offline long-narration boundary, assembly and same-identity recovery proof."""

import io
import json
import os
import wave
from array import array
from pathlib import Path

import pytest

from vp.adapters.context import AdapterRunContext, StageContext
from vp.adapters.lipsync_avatar import LipsyncAvatarAdapter
from vp.adapters.lipsync_batch import bind_batch, execute_batch, segment_bounds
from vp.adapters.lipsync_inputs import bind_lipsync_inputs
from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import AvatarRequest
from vp.failures import FailureType, PipelineFailure
from vp.hashing import sha256_hex
from vp.media.ffmpeg import ffprobe, run_ffmpeg
from vp.storage import ArtifactStore, FilesystemObjectStore


def test_long_narration_frame_boundaries():
    words = [{"start_s": i * 2, "end_s": i * 2 + 1} for i in range(26)]
    parts = segment_bounds(52 * 44100, 44100, words)
    assert parts == [(0, 45 * 44100), (45 * 44100, 52 * 44100)]
    assert segment_bounds(52 * 44100, 44100, [], [1171296]) == [(0, 1171296), (1171296, 52 * 44100)]
    with pytest.raises(PipelineFailure):
        segment_bounds(52 * 44100, 44100, [], [1171297])
    with pytest.raises(PipelineFailure):
        segment_bounds(52 * 44100, 44100, [])


def test_long_narration_uses_silence_when_word_timings_are_missing():
    rate = 44100
    samples_per_frame = rate // 25
    total = 52 * rate
    pcm = array("h", [1000]) * total
    # A 320 ms pause centered at 26.56s, aligned to the 25 fps sample grid.
    start = 660 * samples_per_frame
    end = 668 * samples_per_frame
    pcm[start:end] = array("h", [0]) * (end - start)
    parts = segment_bounds(total, rate, [], channels=1, pcm=pcm.tobytes())
    cut = 664 * samples_per_frame
    assert parts == [(0, cut), (cut, total)]


def test_long_stereo_narration_uses_balanced_silence_cuts():
    rate = 16000
    samples_per_frame = rate // 25
    total = 100 * rate
    pcm = array("h", [1000]) * (total * 2)
    for frame in (830, 1670):
        start = frame * samples_per_frame * 2
        end = (frame + 8) * samples_per_frame * 2
        pcm[start:end] = array("h", [0]) * (end - start)

    parts = segment_bounds(total, rate, [], channels=2, pcm=pcm.tobytes())

    assert [end - start for start, end in parts] == [
        33_360 * rate // 1000,
        33_600 * rate // 1000,
        33_040 * rate // 1000,
    ]
    assert all(end - start <= 45 * rate for start, end in parts)


def test_long_narration_without_a_silence_boundary_fails_closed():
    rate = 16000
    total = 50 * rate
    pcm = array("h", [1000]) * total

    with pytest.raises(PipelineFailure, match="No silence boundary found"):
        segment_bounds(total, rate, [], channels=1, pcm=pcm.tobytes())


@pytest.mark.parametrize(
    "timings",
    [
        None,
        {},
        [None],
        [{}],
        [{"start_s": True, "end_s": 2}],
        [{"start_s": 0, "end_s": float("nan")}],
        [{"start_s": 0, "end_s": 53}],
        [{"start_s": 0, "end_s": 2}, {"start_s": 1, "end_s": 3}],
    ],
)
def test_bad_timings_fail_even_with_manual_splits(timings):
    with pytest.raises(PipelineFailure) as failure:
        segment_bounds(52 * 16000, 16000, timings, [26 * 16000])
    assert failure.value.failure_type == FailureType.USER_INPUT


@pytest.mark.parametrize("audio", [b"", b"not a WAV", b"RIFF\x00\x00\x00\x00WAVE"])
def test_invalid_batch_wav_fails_before_child_preparation(audio, monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import Mock

    from vp.hashing import sha256_hex

    child = Mock()
    monkeypatch.setattr("vp.adapters.lipsync_inputs.bind_lipsync_inputs", child)
    request = SimpleNamespace(
        narration_ref=SimpleNamespace(artifact_id="audio", sha256=sha256_hex(audio))
    )
    store = Mock()
    store.get_bytes.return_value = audio
    with pytest.raises(PipelineFailure, match="valid PCM16 WAV") as failure:
        bind_batch(request, {}, store)
    assert failure.value.failure_type == FailureType.USER_INPUT
    child.assert_not_called()
    store.put.assert_not_called()


@pytest.mark.parametrize("duration", [2, 46])
def test_bridge_batch_join_and_resume(session, tmp_path, monkeypatch, duration):
    package = os.environ.get("VP_TEST_AVATAR_ROOT")
    python = os.environ.get("VP_TEST_AVATAR_PYTHON")
    if not package or not python:
        pytest.skip("Set VP_TEST_AVATAR_ROOT and VP_TEST_AVATAR_PYTHON for real offline bridge")
    monkeypatch.setenv("PYTHONPATH", str(Path(package) / "src"))
    source = tmp_path / "source.mp4"
    run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            f"testsrc2=size=1920x1080:rate=25:duration={duration}",
            "-an",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-crf",
            "35",
            str(source),
        ]
    )
    buf = io.BytesIO()
    pcm = array("h", [1000]) * (duration * 16000)
    samples_per_frame = 16000 // 25
    pause_start = int((duration / 2 - 0.16) * 25) * samples_per_frame
    pause_end = int((duration / 2 + 0.16) * 25) * samples_per_frame
    pcm[pause_start:pause_end] = array("h", [0]) * (pause_end - pause_start)
    with wave.open(buf, "wb") as w:
        w.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        w.writeframes(pcm.tobytes())
    store = ArtifactStore(session, FilesystemObjectStore(tmp_path / "objects"))

    def put(data, media):
        row = store.put(tenant_id="t", job_id="j", data=data, media_type=media)
        return ArtifactRef.model_validate(store.ref_dict(row.artifact_id))

    audio = put(buf.getvalue(), "audio/wav")
    timing = put(b'{"word_timings":[]}', "application/json")
    req = AvatarRequest(
        tenant_id="t",
        job_id="j",
        narration_ref=audio,
        timing_map_ref=timing,
        language="ur",
        duration_s=duration,
        aspect_ratio="16:9",
        continuity_group="main",
    )
    backend = tmp_path / "backend.json"
    backend.write_text(
        json.dumps(
            {
                "kind": "fake",
                "root": str(tmp_path / "provider"),
                "ffmpeg": "ffmpeg",
                "ffprobe": "ffprobe",
            }
        )
    )
    import hashlib

    opts = {
        "package_root": package,
        "package_python": python,
        "backend_config": str(backend),
        "store_root": str(tmp_path / "engine"),
        "work_dir": str(tmp_path / "work"),
        "source": str(source),
        "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "limits": {},
    }
    bound = bind_lipsync_inputs(req, opts, store) if duration > 45 else bind_batch(req, opts, store)
    batch = bound.params["lipsync"]["batch"]
    assert len(batch) == (2 if duration > 45 else 1)
    if duration > 45:
        assert batch[0]["end_sample"] == int(duration / 2 * 25) * samples_per_frame
    adapter = LipsyncAvatarAdapter(
        AdapterRunContext(StageContext("t", "j", "avatar", store, {}), "stage")
    )
    execute = adapter.execute
    failed = [False]

    def lose_second(child):
        if "batch" in child.params["lipsync"]:
            return execute(child)
        if (
            child.params["lipsync"]["identity"]
            == bound.params["lipsync"]["batch"][1]["request"]["params"]["lipsync"]["identity"]
            and not failed[0]
        ):
            failed[0] = True
            raise PipelineFailure(
                FailureType.UNKNOWN_OUTCOME, "test interruption before second dispatch"
            )
        return execute(child)

    if len(batch) > 1:
        monkeypatch.setattr(adapter, "execute", lose_second)
        with pytest.raises(PipelineFailure):
            execute_batch(adapter, bound)
        result = adapter.execute(bound)
    else:
        result = execute_batch(adapter, bound)
    output = tmp_path / "joined.mp4"
    output.write_bytes(store.get_bytes(result["video"]["artifact_id"]))
    probe = ffprobe(output)
    assert probe.has_video and not probe.has_audio and abs(probe.duration_s - duration) < 0.041
    jobs = list((tmp_path / "provider").glob("*/job.json"))
    assert len(jobs) == len(batch)
    assert all(json.loads(p.read_text())["submit_count"] == 1 for p in jobs)
    assert store.get_bytes(audio.artifact_id) == buf.getvalue()


def test_missing_later_paid_approval_blocks_entire_batch(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import Mock

    from vp.hashing import sha256_hex

    configs = []
    for i, kind in enumerate(("fake", "hf-jobs")):
        path = tmp_path / f"{i}.json"
        path.write_text(json.dumps({"kind": kind}))
        configs.append(
            {
                "request": {
                    "params": {
                        "lipsync": {
                            "backend_config": str(path),
                            "backend_sha256": sha256_hex(path.read_bytes()),
                            "identity": "a" * 64,
                            "approval_id": "part2",
                        }
                    }
                }
            }
        )
    monkeypatch.setattr("vp.adapters.lipsync_avatar.run_approval", lambda *a, **k: None)
    monkeypatch.setattr("vp.adapters.lipsync_avatar.network_policy", lambda: "allow_listed")
    adapter = Mock()
    request = SimpleNamespace(job_id="job", params={"lipsync": {"batch": configs}})
    with pytest.raises(PipelineFailure) as failure:
        execute_batch(adapter, request)
    assert failure.value.failure_type == FailureType.POLICY_BLOCKED
    adapter.execute.assert_not_called()


@pytest.mark.parametrize("allowance", [None, 359, True, 360])
def test_paid_batch_preserves_aggregate_allowance(session, tmp_path, monkeypatch, allowance):
    """Preparation must retain the allowance execution checks after serialization."""
    store = ArtifactStore(session, FilesystemObjectStore(tmp_path / "objects"))
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        wav.writeframes(bytes(46 * 16000 * 2))

    def put(data, media_type):
        row = store.put(tenant_id="t", job_id="j", data=data, media_type=media_type)
        return ArtifactRef.model_validate(store.ref_dict(row.artifact_id))

    request = AvatarRequest(
        tenant_id="t",
        job_id="j",
        language="ur",
        duration_s=46,
        narration_ref=put(buffer.getvalue(), "audio/wav"),
        timing_map_ref=put(b'{"word_timings": []}', "application/json"),
        aspect_ratio="16:9",
        continuity_group="main",
    )
    backend = tmp_path / "paid.json"
    backend.write_text(json.dumps({"kind": "hf-jobs"}))

    def bind_child(child, options, _store):
        return child.model_copy(
            update={
                "identity_refs": (child.narration_ref,),
                "params": {
                    "lipsync": {
                        "backend_config": str(backend),
                        "approval_id": Path(options["work_dir"]).name,
                    }
                },
            }
        )

    monkeypatch.setattr("vp.adapters.lipsync_inputs.bind_lipsync_inputs", bind_child)
    options = {"work_dir": str(tmp_path / "work"), "split_samples": [23 * 16000]}
    if allowance is not None:
        options["max_total_budget_minor"] = allowance
    if type(allowance) is not int or allowance < 360:
        with pytest.raises(PipelineFailure) as failure:
            bind_batch(request, options, store)
        assert failure.value.failure_type == FailureType.BUDGET_BLOCKED
    else:
        bound = bind_batch(request, options, store)
        restored = AvatarRequest.model_validate_json(bound.model_dump_json())
        assert restored.params["lipsync"]["max_total_budget_minor"] == allowance


def test_batch_prep_interrupt_retries_without_replacing_first_part(session, tmp_path, monkeypatch):
    """Crash after S1 bind; retry must finish S2 and keep the first child identity stable."""
    store = ArtifactStore(session, FilesystemObjectStore(tmp_path / "objects"))
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        wav.writeframes(bytes(46 * 16000 * 2))

    def put(data, media_type):
        row = store.put(tenant_id="t", job_id="j", data=data, media_type=media_type)
        return ArtifactRef.model_validate(store.ref_dict(row.artifact_id))

    request = AvatarRequest(
        tenant_id="t",
        job_id="j",
        language="ur",
        duration_s=46,
        narration_ref=put(buffer.getvalue(), "audio/wav"),
        timing_map_ref=put(b'{"word_timings": []}', "application/json"),
        aspect_ratio="16:9",
        continuity_group="main",
    )
    backend = tmp_path / "fake.json"
    backend.write_text(json.dumps({"kind": "fake"}))
    calls: list[str] = []
    first_identity = "1" * 64
    second_identity = "2" * 64
    interrupted = {"done": False}

    def bind_child(child, options, _store):
        sid = Path(options["work_dir"]).name
        calls.append(sid)
        if sid == "S2" and not interrupted["done"]:
            interrupted["done"] = True
            raise PipelineFailure(FailureType.USER_INPUT, "simulated batch prep interrupt")
        identity = first_identity if sid == "S1" else second_identity
        work = Path(options["work_dir"])
        work.mkdir(parents=True, exist_ok=True)
        (work / "marker.txt").write_text(identity, encoding="utf-8")
        return child.model_copy(
            update={
                "identity_refs": (child.narration_ref,),
                "params": {
                    "lipsync": {
                        "backend_config": str(backend),
                        "backend_sha256": sha256_hex(backend.read_bytes()),
                        "identity": identity,
                        "approval_id": sid,
                        "work_dir": str(work),
                    }
                },
            }
        )

    monkeypatch.setattr("vp.adapters.lipsync_inputs.bind_lipsync_inputs", bind_child)
    options = {
        "work_dir": str(tmp_path / "work"),
        "split_samples": [23 * 16000],
        "source": str(tmp_path / "unused.mp4"),
        "source_sha256": "0" * 64,
    }
    with pytest.raises(PipelineFailure, match="simulated batch prep interrupt"):
        bind_batch(request, options, store)
    assert calls == ["S1", "S2"]
    assert (tmp_path / "work" / "S1" / "marker.txt").read_text(encoding="utf-8") == first_identity
    assert not (tmp_path / "work" / "S2" / "marker.txt").exists()

    bound = bind_batch(request, options, store)
    batch = bound.params["lipsync"]["batch"]
    assert [c["segment_id"] for c in batch] == ["S1", "S2"]
    assert batch[0]["request"]["params"]["lipsync"]["identity"] == first_identity
    assert batch[1]["request"]["params"]["lipsync"]["identity"] == second_identity
    assert (tmp_path / "work" / "S1" / "marker.txt").read_text(encoding="utf-8") == first_identity
    assert (tmp_path / "work" / "S2" / "marker.txt").read_text(encoding="utf-8") == second_identity
    assert calls.count("S1") == 2 and calls.count("S2") == 2


def test_batch_join_interrupt_resumes_without_duplicate_submit(session, tmp_path, monkeypatch):
    """After all parts succeed, a failed concat must resume without a second provider job."""
    package = os.environ.get("VP_TEST_AVATAR_ROOT")
    python = os.environ.get("VP_TEST_AVATAR_PYTHON")
    if not package or not python:
        pytest.skip("Set VP_TEST_AVATAR_ROOT and VP_TEST_AVATAR_PYTHON for real offline bridge")
    monkeypatch.setenv("PYTHONPATH", str(Path(package) / "src"))
    duration = 46
    source = tmp_path / "source.mp4"
    run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            f"testsrc2=size=1920x1080:rate=25:duration={duration}",
            "-an",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-crf",
            "35",
            str(source),
        ]
    )
    buf = io.BytesIO()
    pcm = array("h", [1000]) * (duration * 16000)
    samples_per_frame = 16000 // 25
    pause_start = int((duration / 2 - 0.16) * 25) * samples_per_frame
    pause_end = int((duration / 2 + 0.16) * 25) * samples_per_frame
    pcm[pause_start:pause_end] = array("h", [0]) * (pause_end - pause_start)
    with wave.open(buf, "wb") as w:
        w.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        w.writeframes(pcm.tobytes())
    store = ArtifactStore(session, FilesystemObjectStore(tmp_path / "objects"))

    def put(data, media):
        row = store.put(tenant_id="t", job_id="j", data=data, media_type=media)
        return ArtifactRef.model_validate(store.ref_dict(row.artifact_id))

    import hashlib

    audio = put(buf.getvalue(), "audio/wav")
    timing = put(b'{"word_timings":[]}', "application/json")
    req = AvatarRequest(
        tenant_id="t",
        job_id="j",
        narration_ref=audio,
        timing_map_ref=timing,
        language="ur",
        duration_s=duration,
        aspect_ratio="16:9",
        continuity_group="main",
    )
    backend = tmp_path / "backend.json"
    backend.write_text(
        json.dumps(
            {
                "kind": "fake",
                "root": str(tmp_path / "provider"),
                "ffmpeg": "ffmpeg",
                "ffprobe": "ffprobe",
            }
        )
    )
    opts = {
        "package_root": package,
        "package_python": python,
        "backend_config": str(backend),
        "store_root": str(tmp_path / "engine"),
        "work_dir": str(tmp_path / "work"),
        "source": str(source),
        "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "limits": {},
    }
    bound = bind_lipsync_inputs(req, opts, store)
    batch = bound.params["lipsync"]["batch"]
    assert len(batch) == 2
    adapter = LipsyncAvatarAdapter(
        AdapterRunContext(StageContext("t", "j", "avatar", store, {}), "stage")
    )
    real_ffmpeg = run_ffmpeg
    interrupted = {"done": False}

    def fail_first_concat(args, *a, **k):
        if "concat" in args and not interrupted["done"]:
            interrupted["done"] = True
            raise PipelineFailure(FailureType.UNKNOWN_OUTCOME, "simulated join interrupt")
        return real_ffmpeg(args, *a, **k)

    monkeypatch.setattr("vp.media.ffmpeg.run_ffmpeg", fail_first_concat)
    with pytest.raises(PipelineFailure, match="simulated join interrupt"):
        execute_batch(adapter, bound)
    original_execute = adapter.execute

    def no_completed_child_dispatch(request):
        assert "batch" in request.params["lipsync"], "Completed child must not rerun"
        return original_execute(request)

    monkeypatch.setattr(adapter, "execute", no_completed_child_dispatch)
    result = adapter.execute(bound)
    output = tmp_path / "joined.mp4"
    output.write_bytes(store.get_bytes(result["video"]["artifact_id"]))
    probe = ffprobe(output)
    assert probe.has_video and not probe.has_audio and abs(probe.duration_s - duration) < 0.041
    jobs = list((tmp_path / "provider").glob("*/job.json"))
    assert len(jobs) == len(batch)
    assert all(json.loads(p.read_text())["submit_count"] == 1 for p in jobs)
