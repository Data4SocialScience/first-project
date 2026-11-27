"""Long narration orchestration through existing single-scene lip-sync gates."""

import io
import json
import math
import sys
import tempfile
import wave
from array import array
from itertools import pairwise
from pathlib import Path
from typing import Any, Protocol

from vp.adapters.context import AdapterRunContext
from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import AvatarRequest, AvatarResult
from vp.failures import FailureType, PipelineFailure
from vp.hashing import canonical_hash, sha256_hex


class _BatchAdapter(Protocol):
    adapter_id: str
    version: str
    ctx: AdapterRunContext | None

    def execute(self, request: AvatarRequest) -> dict[str, Any]: ...


def _silence_cuts(total: int, rate: int, channels: int, pcm: bytes) -> list[int]:
    """Choose balanced, frame-aligned cuts at detected pauses in PCM16 audio."""
    samples_per_frame = rate // 25
    values = array("h")
    values.frombytes(pcm)
    if sys.byteorder != "little":
        values.byteswap()
    if len(values) != total * channels:
        raise PipelineFailure(FailureType.USER_INPUT, "Complete PCM16 narration required")

    quiet_limit_sq = (32768 * 10 ** (-38 / 20)) ** 2
    quiet_frames = []
    for frame_start in range(0, total, samples_per_frame):
        frame_end = min(total, frame_start + samples_per_frame)
        start, end = frame_start * channels, frame_end * channels
        chunk = values[start:end]
        rms_sq = sum(sample * sample for sample in chunk) / len(chunk)
        quiet_frames.append(rms_sq <= quiet_limit_sq)

    # A pause must last at least 200 ms. Use the midpoint, rounded to a video frame.
    runs = []
    run_start: int | None = None
    min_run = math.ceil(0.2 * 25)
    for i, quiet in enumerate((*quiet_frames, False)):
        if quiet and run_start is None:
            run_start = i
        elif not quiet and run_start is not None:
            if i - run_start >= min_run:
                runs.append(((run_start + i) // 2) * samples_per_frame)
            run_start = None

    if not runs:
        raise PipelineFailure(
            FailureType.USER_INPUT,
            "No silence boundary found; provide reviewed word timings or split_samples",
        )

    max_samples = 45 * rate
    segment_count = math.ceil(total / max_samples)
    cuts = []
    cursor = 0
    for index in range(1, segment_count):
        remaining_segments = segment_count - index
        lower = max(cursor + 1, total - remaining_segments * max_samples)
        upper = min(cursor + max_samples, total - remaining_segments)
        target = total * index / segment_count
        candidates = [cut for cut in runs if lower <= cut <= upper]
        if not candidates:
            raise PipelineFailure(
                FailureType.USER_INPUT,
                "No usable silence boundary for a 45-second segment; provide reviewed split_samples",
            )
        cursor = min(candidates, key=lambda cut: (abs(cut - target), cut))
        cuts.append(cursor)
    return cuts


def segment_bounds(
    total: int,
    rate: int,
    timings: list[dict[str, Any]],
    split_samples: list[int] | None = None,
    *,
    channels: int | None = None,
    pcm: bytes | None = None,
) -> list[tuple[int, int]]:
    """Internal cuts lie on video frames, so joining adds no rounded-frame drift."""
    if not isinstance(timings, list):
        raise PipelineFailure(FailureType.USER_INPUT, "Word timings must be a list")
    previous = 0.0
    for word in timings:
        if not isinstance(word, dict):
            raise PipelineFailure(FailureType.USER_INPUT, "Invalid word timing fields")
        start, end = word.get("start_s"), word.get("end_s")
        if not (
            isinstance(start, (int, float))
            and not isinstance(start, bool)
            and isinstance(end, (int, float))
            and not isinstance(end, bool)
            and math.isfinite(start)
            and math.isfinite(end)
            and previous <= start < end <= total / rate
        ):
            raise PipelineFailure(FailureType.USER_INPUT, "Invalid or overlapping word timings")
        previous = end
    frame = rate // 25
    if split_samples is not None:
        cuts = list(split_samples)
    elif not timings and pcm is not None and channels is not None:
        cuts = _silence_cuts(total, rate, channels, pcm)
    else:
        cuts = []
        cursor = 0
        while total - cursor > 45 * rate:
            candidates = []
            for i, word in enumerate(timings):
                end = float(word["end_s"])
                boundary = math.ceil(end * 25) * frame
                next_start = (
                    float(timings[i + 1]["start_s"]) if i + 1 < len(timings) else total / rate
                )
                if cursor < boundary <= cursor + 45 * rate and boundary / rate <= next_start:
                    candidates.append(boundary)
            if not candidates:
                raise PipelineFailure(
                    FailureType.USER_INPUT,
                    "No word-safe frame boundary within 45 seconds; supply reviewed split_samples",
                )
            cursor = max(candidates)
            cuts.append(cursor)
    bounds = [0, *cuts, total]
    if any(type(x) is not int for x in bounds) or any(x % frame for x in cuts):
        raise PipelineFailure(
            FailureType.USER_INPUT,
            "Internal lip-sync cuts must be integer samples on 25fps boundaries",
        )
    if any(not 0 < b - a <= 45 * rate for a, b in pairwise(bounds)):
        raise PipelineFailure(
            FailureType.USER_INPUT,
            "Lip-sync cuts must cover audio in ordered intervals of at most 45 seconds",
        )
    return list(pairwise(bounds))


def bind_batch(request: AvatarRequest, options: dict[str, Any], store: Any) -> AvatarRequest:
    from vp.adapters.lipsync_inputs import bind_lipsync_inputs

    raw = store.get_bytes(request.narration_ref.artifact_id)
    if sha256_hex(raw) != request.narration_ref.sha256:
        raise PipelineFailure(FailureType.INTEGRITY_FAILED, "Canonical narration changed")
    try:
        with wave.open(io.BytesIO(raw)) as w:
            rate, channels, width, total = (
                w.getframerate(),
                w.getnchannels(),
                w.getsampwidth(),
                w.getnframes(),
            )
            pcm = w.readframes(total)
    except (wave.Error, EOFError) as exc:
        raise PipelineFailure(
            FailureType.USER_INPUT, "Narration must be a valid PCM16 WAV"
        ) from exc
    if (
        rate not in (16000, 24000, 44100, 48000)
        or width != 2
        or channels not in (1, 2)
        or len(pcm) != total * width * channels
    ):
        raise PipelineFailure(FailureType.USER_INPUT, "Complete PCM16 narration required")
    if abs(request.duration_s - total / rate) > 0.001:
        raise PipelineFailure(FailureType.INTEGRITY_FAILED, "Narration duration differs from WAV")
    timing_raw = store.get_bytes(request.timing_map_ref.artifact_id)
    if sha256_hex(timing_raw) != request.timing_map_ref.sha256:
        raise PipelineFailure(FailureType.INTEGRITY_FAILED, "Canonical word timings changed")
    try:
        timing_data = json.loads(timing_raw)
    except (ValueError, UnicodeDecodeError) as exc:
        raise PipelineFailure(
            FailureType.USER_INPUT, "Word timings must be valid UTF-8 JSON"
        ) from exc
    timings = timing_data.get("word_timings", []) if isinstance(timing_data, dict) else timing_data
    intervals = segment_bounds(
        total,
        rate,
        timings,
        options.get("split_samples"),
        channels=channels,
        pcm=pcm,
    )
    overrides = options.get("segments", {})
    children: list[dict[str, Any]] = []
    for i, (a, b) in enumerate(intervals, 1):
        sid = f"S{i}"
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as w:
            w.setparams((channels, width, rate, 0, "NONE", "not compressed"))
            w.writeframes(pcm[a * channels * width : b * channels * width])
        row = store.put(
            tenant_id=request.tenant_id,
            job_id=request.job_id,
            data=buffer.getvalue(),
            media_type="audio/wav",
            adapter_id="lipsync_audio_slice",
            adapter_version="1.0.0",
            parent_ids=(request.narration_ref.artifact_id,),
        )
        audio_ref = ArtifactRef.model_validate(store.ref_dict(row.artifact_id))
        child_options = {
            k: v
            for k, v in options.items()
            if k
            not in (
                "segments",
                "split_samples",
                "request_path",
                "identity",
                "bridge_record",
                "approval_id",
                "segment_manifest",
            )
        }
        child_options.update(overrides.get(sid, {}))
        child_options["work_dir"] = str(Path(options["work_dir"]).resolve() / sid)
        child_options["source_start_s"] = float(options.get("source_start_s", 0)) + a / rate
        child = request.model_copy(
            update={"narration_ref": audio_ref, "duration_s": (b - a) / rate}
        )
        child = bind_lipsync_inputs(child, child_options, store)
        children.append(
            {
                "segment_id": sid,
                "start_sample": a,
                "end_sample": b,
                "request": child.model_dump(mode="json"),
            }
        )
    # A single-scene adapter retains each part's own owner approval and recovery identity.
    paid = [
        c
        for c in children
        if json.loads(Path(c["request"]["params"]["lipsync"]["backend_config"]).read_text())["kind"]
        == "hf-jobs"
    ]
    if paid:
        required = 180 * len(paid)
        if (
            type(options.get("max_total_budget_minor")) is not int
            or options["max_total_budget_minor"] < required
        ):
            raise PipelineFailure(
                FailureType.BUDGET_BLOCKED,
                f"Batch needs explicit aggregate allowance of at least {required} USD cents under current adapter policy",
            )
        ids = [c["request"]["params"]["lipsync"]["approval_id"] for c in paid]
        if len(set(ids)) != len(ids):
            raise PipelineFailure(
                FailureType.POLICY_BLOCKED, "Each paid segment needs a distinct approval identity"
            )
    return request.model_copy(
        update={
            "identity_refs": tuple(
                ArtifactRef.model_validate(c["request"]["identity_refs"][0]) for c in children
            ),
            "params": {
                **request.params,
                "lipsync": {
                    "batch": children,
                    "sample_rate": rate,
                    "total_samples": total,
                    "max_total_budget_minor": options.get("max_total_budget_minor"),
                },
            },
        }
    )


def execute_batch(adapter: _BatchAdapter, request: AvatarRequest) -> dict[str, Any]:
    from vp.media.ffmpeg import ffprobe, run_ffmpeg

    ctx = adapter.ctx
    if ctx is None:
        raise PipelineFailure(FailureType.INTEGRITY_FAILED, "Adapter context required")
    options = request.params["lipsync"]
    children = options["batch"]
    if not isinstance(children, list) or not children:
        raise PipelineFailure(FailureType.USER_INPUT, "Empty lip-sync batch")
    # Check every paid part's owner approval/review before starting the first one.
    from vp.adapters.presenter_review import require_presenter_review
    from vp.providers.http import network_policy, run_approval

    paid_count = 0
    for c in children:
        opts = c["request"]["params"]["lipsync"]
        config_bytes = Path(opts["backend_config"]).read_bytes()
        if sha256_hex(config_bytes) != opts["backend_sha256"]:
            raise PipelineFailure(FailureType.INTEGRITY_FAILED, "Batch backend changed")
        config = json.loads(config_bytes)
        if config["kind"] != "hf-jobs":
            continue
        paid_count += 1
        attempt = config.get("execution_attempt_id", opts["identity"])
        approval = run_approval(opts["approval_id"], for_run=request.job_id)
        if (
            network_policy() != "allow_listed"
            or not approval
            or approval.get("provider") != "huggingface_jobs"
            or approval.get("currency") != "USD"
            or approval.get("max_budget_minor") != 180
            or approval.get("package_identity") != opts["identity"]
            or approval.get("maximum_paid_jobs") != 1
            or approval.get("execution_attempt_id", opts["identity"]) != attempt
        ):
            raise PipelineFailure(
                FailureType.POLICY_BLOCKED,
                "Every paid segment needs its own matching approval before batch execution",
            )
        scene = json.loads(Path(opts["request_path"]).read_text())["scenes"][0]
        require_presenter_review(scene, opts)
    if paid_count and (
        type(options.get("max_total_budget_minor")) is not int
        or options["max_total_budget_minor"] < paid_count * 180
    ):
        raise PipelineFailure(FailureType.BUDGET_BLOCKED, "Aggregate paid batch allowance missing")
    results = []
    cursor = 0
    rate = options["sample_rate"]
    for c in children:
        child = AvatarRequest.model_validate(c["request"])
        if (
            c["start_sample"] != cursor
            or abs(child.duration_s - (c["end_sample"] - cursor) / rate) > 1e-8
        ):
            raise PipelineFailure(FailureType.INTEGRITY_FAILED, "Invalid batch coverage")
        cursor = c["end_sample"]
    if cursor != options["total_samples"]:
        raise PipelineFailure(FailureType.INTEGRITY_FAILED, "Incomplete batch coverage")
    for c in children:
        child = AvatarRequest.model_validate(c["request"])
        checkpoint = Path(child.params["lipsync"]["bridge_record"]).with_suffix(".result.json")
        binding = canonical_hash(child.model_dump(mode="json"))
        if checkpoint.exists():
            saved = json.loads(checkpoint.read_text(encoding="utf-8"))
            if saved.get("request_hash") != binding:
                raise PipelineFailure(
                    FailureType.INTEGRITY_FAILED, "Completed batch segment inputs changed"
                )
            result = AvatarResult.model_validate(saved["result"])
            for ref in result.artifacts:
                if sha256_hex(ctx.read_bytes(ref.artifact_id)) != ref.sha256:
                    raise PipelineFailure(
                        FailureType.INTEGRITY_FAILED, "Completed batch segment artifact changed"
                    )
        else:
            result = AvatarResult.model_validate(adapter.execute(child))
            # Persist artifact rows before the checkpoint can claim completion.
            ctx.store.session.commit()
            checkpoint.parent.mkdir(parents=True, exist_ok=True)
            with checkpoint.open("x", encoding="utf-8") as handle:
                json.dump(
                    {"request_hash": binding, "result": result.model_dump(mode="json")}, handle
                )
                handle.flush()
                import os

                os.fsync(handle.fileno())
        results.append(result)
    child_videos = [result.video for result in results]
    if any(video is None for video in child_videos):
        raise PipelineFailure(FailureType.INTEGRITY_FAILED, "Batch segment has no video artifact")
    with tempfile.TemporaryDirectory() as td:
        work = Path(td)
        for i, video_ref in enumerate(child_videos):
            assert video_ref is not None
            (work / f"{i}.mp4").write_bytes(ctx.read_bytes(video_ref.artifact_id))
        (work / "list.txt").write_text("".join(f"file '{i}.mp4'\n" for i in range(len(results))))
        output = work / "joined.mp4"
        run_ffmpeg(
            [
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(work / "list.txt"),
                "-map",
                "0:v:0",
                "-an",
                "-c:v",
                "copy",
                str(output),
            ]
        )
        probe = ffprobe(output)
        if abs(probe.duration_s - options["total_samples"] / rate) > 0.041:
            raise PipelineFailure(FailureType.INTEGRITY_FAILED, "Joined avatar duration mismatch")
        if not request.identity_refs:
            raise PipelineFailure(FailureType.INTEGRITY_FAILED, "Batch source artifact is missing")
        fake = all(
            json.loads(Path(c["request"]["params"]["lipsync"]["backend_config"]).read_text())[
                "kind"
            ]
            == "fake"
            for c in children
        )
        params = {
            "simulated_backend": fake,
            "source_sha256": request.identity_refs[0].sha256,
            "processing": "ordered batch; frame-aligned joins; silent presenter master",
        }
        parents = (
            *(video.artifact_id for video in child_videos if video is not None),
            request.narration_ref.artifact_id,
        )
        video = ArtifactRef.model_validate(
            ctx.write_artifact(
                output.read_bytes(),
                media_type="video/mp4",
                parent_ids=parents,
                adapter_id=adapter.adapter_id,
                adapter_version=adapter.version,
                exact_params=params,
            )
        )
    evidence = ArtifactRef.model_validate(
        ctx.write_artifact(
            json.dumps(
                {"segments": children, "results": [r.model_dump(mode="json") for r in results]}
            ).encode(),
            media_type="application/json",
            parent_ids=parents,
            adapter_id=adapter.adapter_id,
            adapter_version=adapter.version,
        )
    )
    return AvatarResult(
        request_id="batch_" + video.sha256[:20],
        adapter_id=adapter.adapter_id,
        adapter_version=adapter.version,
        artifacts=(video, evidence),
        video=video,
        native_width=probe.width,
        native_height=probe.height,
        native_fps=25,
        codec="h264",
    ).model_dump(mode="json")
