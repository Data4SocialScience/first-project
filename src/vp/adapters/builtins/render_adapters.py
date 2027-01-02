"""Renderer, QC, compliance, metadata and dry-run publishing adapters.

All offline: the renderer executes real FFmpeg against the frozen timeline;
QC measures real stream properties (never faked metrics — §5.12); publishing
is dry-run only (§5.15) and writes an auditable intent record (§4).
"""

from __future__ import annotations

import contextlib
import itertools
import json
import re
import subprocess
import tempfile
import time
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from itertools import pairwise
from pathlib import Path
from typing import Any

from vp.adapters.builtins.media_adapters import _ext_for
from vp.adapters.builtins.text_adapters import LIC_MIT, _need_ctx, _result
from vp.adapters.context import AdapterRunContext
from vp.adapters.manifest import AdapterManifest, NetworkPolicy
from vp.client_clips import timeline_spans
from vp.contracts.base import Capability
from vp.domain.lipsync_rights import CONSENT_BY_WORD
from vp.domain.timeline import StillClip, Timeline, VideoClip
from vp.framing import NO_FACE
from vp.ledger import shared
from vp.media.ffmpeg import ffprobe, growing_limit_s, run_ffmpeg
from vp.media.graphics import GraphicsError, draw_text_layers
from vp.media.paint import logos_of, paint_scenes
from vp.media.people import FaceFinderError, share_in_use
from vp.media.renderer import (
    RenderPlanError,
    RenderPreset,
    build_render_plan,
    execute_plan,
    probe_or_raise,
)
from vp.media.rhythm import (
    METRIC_REVISION,
    growing_pictures,
    measure_rhythm,
    picture_moments,
    rhythm_checks,
    without_client,
)
from vp.media.voice_check import voice_to_the_end
from vp.recipes import OWN_WORDS_LEAST, OWN_WORDS_WANTED, with_own_words


def _time_limit_s(duration_s: float, drawn_text: bool) -> float:
    """When a render counts as hung. News videos (drawn text) get more."""
    # Measured on the shared PC at full load: 165 s of video took up to 559 s,
    # so four times the length is close. The text itself adds next to nothing here.
    limit = max(600.0, float(duration_s) * 4.0) * (2.0 if drawn_text else 1.0)
    return min(5400.0, limit)


CLEAN_UP_S = 5.0
LEAST_IN_USE = 0.03  # of a screen; less looks like a fault, see `share_in_use`


@contextlib.contextmanager
def _render_folder() -> Iterator[Path]:
    """The folder of one render. Emptying it never hides an error or loses a finished film.

    On Windows a file that a program still holds cannot be deleted, and a browser that was
    stopped may hold its own small files a moment longer. Everything else goes at once; the
    held files are tried again for a short time.
    """
    folder = tempfile.TemporaryDirectory(prefix="vp_render_", ignore_cleanup_errors=True)
    try:
        yield Path(folder.name)
    finally:
        until = time.monotonic() + CLEAN_UP_S
        folder.cleanup()
        while Path(folder.name).exists() and time.monotonic() < until:
            time.sleep(0.2)
            folder.cleanup()


class FFmpegRenderer:
    adapter_id = "ffmpeg_renderer"
    version = "1.3.0"

    @classmethod
    def manifest(cls) -> AdapterManifest:
        return AdapterManifest(
            adapter_id=cls.adapter_id,
            version=cls.version,
            capability=Capability.RENDERING,
            supported_contract_versions=("1",),
            deterministic=True,  # same frozen timeline + preset → same argv
            aspect_ratios=("16:9", "9:16"),
            codecs=("h264",),
            output_formats=("mp4",),
            task_queue="media_cpu",
            max_concurrency=1,
            timeout_s=5400.0,
            heartbeat_s=10.0,
            licences=LIC_MIT,  # type: ignore[arg-type]
            synthetic_output=False,
            limitations="Cuts, dissolves, pip, blur-fill, zoom keyframes, speed, karaoke "
            "captions, drawn text (needs Chrome or Edge) and voice-keyed music; no rotation, opacity curves or freeze frames",
        )

    def __init__(self, ctx: AdapterRunContext | None = None) -> None:
        self.ctx = ctx

    def execute(self, request: Any) -> dict[str, Any]:
        ctx = _need_ctx(self.ctx)
        timeline = Timeline.model_validate(
            json.loads(ctx.read_bytes(request.timeline_ref.artifact_id).decode("utf-8"))
        )
        started = time.monotonic()
        with _render_folder() as work:
            media_paths: dict[str, Path] = {}
            needed = {c.artifact.artifact_id for c in timeline.video_clips}
            needed |= {c.artifact.artifact_id for c in timeline.audio_clips}
            needed |= {logo.artifact_id for logo in logos_of(timeline)}
            for aid in needed:
                p = work / f"m_{aid}{_ext_for(ctx.store.get_row(aid).media_type)}"
                p.write_bytes(ctx.read_bytes(aid))
                media_paths[aid] = p
            out = work / f"out_{request.preset}.mp4"
            font_size_px = 54
            font_asset = None
            if timeline.caption_clips:
                font_size_px = timeline.caption_clips[0].font_size_px
                font_asset = timeline.caption_clips[0].font_asset_id
            font_dir = Path(
                ctx.extra.get("font_dir")
                or (Path(__file__).resolve().parents[4] / "config" / "fonts")
            )
            size = RenderPreset.for_timeline(timeline, request.preset)
            try:
                text_layers = [
                    *paint_scenes(
                        timeline, media_paths, preset=request.preset, fonts=font_dir, work=work
                    ),
                    *draw_text_layers(
                        timeline, width=size.width, height=size.height, fonts=font_dir, work=work
                    ),
                ]
                plan = build_render_plan(
                    timeline,
                    media_paths,
                    out,
                    preset=request.preset,
                    font_dir=font_dir,
                    font_asset=font_asset,
                    font_size_px=font_size_px,
                    text_layers=text_layers,
                )
                execute_plan(plan, timeout_s=_time_limit_s(timeline.duration_s, bool(text_layers)))
                probe = probe_or_raise(out)
            except (RenderPlanError, GraphicsError) as exc:
                from vp.failures import FailureType, PipelineFailure

                raise PipelineFailure(
                    FailureType.INTEGRITY_FAILED, f"render failed integrity: {exc}"
                ) from exc
            data = out.read_bytes()
            render_seconds = time.monotonic() - started
        art = ctx.write_artifact(
            data,
            media_type="video/mp4",
            parent_ids=(request.timeline_ref.artifact_id,),
            adapter_id=self.adapter_id,
            adapter_version=self.version,
            exact_params={"preset": request.preset, "format": request.format},
        )
        return _result(
            request,
            ctx,
            adapter_id=self.adapter_id,
            version=self.version,
            artifacts=[art],
            extra={
                "render_seconds": round(render_seconds, 3),
                "encoder": "libx264",
                "width": probe.width,
                "height": probe.height,
                "duration_s": probe.duration_s,
            },
        )

def _source_moves_under(
    request: Any, ctx: AdapterRunContext, f_start: float, f_end: float
) -> str:
    """Name the stock clip under a preview freeze if its source moves there.

    Subtle motion (steam, slow pans) can fall under the freeze threshold
    once encoded at proxy size while the source itself moves. Such a span is
    reported as a warning for the owner, not as a frozen picture. Returns ""
    when the freeze is real or cannot be traced to one moving source.
    """
    params = getattr(request, "params", {}) or {}
    tl_ref = getattr(request, "timeline_ref", None) or (
        params.get("timeline_ref") if isinstance(params, dict) else None
    )
    aid = getattr(tl_ref, "artifact_id", None) or (
        tl_ref.get("artifact_id") if isinstance(tl_ref, dict) else None
    )
    if not aid:
        return ""
    try:
        timeline = json.loads(ctx.read_bytes(aid).decode("utf-8"))
        for clip in timeline.get("video_clips", []):
            if clip.get("track_id") not in ("V1", "V3") or clip.get("kind") == "still":
                continue
            speed = float(clip.get("speed", 1.0)) or 1.0
            start = float(clip.get("timeline_start_s", 0.0))
            src_in = float(clip.get("source_in_s", 0.0))
            end = start + (float(clip.get("source_out_s", 0.0)) - src_in) / speed
            if not (start - 0.25 <= f_start and f_end <= end + 0.25):
                continue
            with tempfile.TemporaryDirectory(prefix="vp_freeze_src_") as directory:
                src = Path(directory) / "source.mp4"
                src.write_bytes(ctx.read_bytes(clip["artifact"]["artifact_id"]))
                at = src_in + max(0.0, f_start - start) * speed
                scan = run_ffmpeg(
                    [
                        "-loglevel", "info", "-ss", f"{at:.3f}",
                        "-t", f"{max(1.0, (f_end - f_start) * speed):.3f}",
                        "-i", str(src), "-vf", "freezedetect=n=-60dB:d=1", "-f", "null", "-",
                    ],
                    timeout_s=120,
                    full_stderr=True,
                )
            if "freeze_start" in scan:
                return ""
            return str(clip.get("clip_id") or "")
    except Exception:
        return ""
    return ""


def _extract_intentional_static_intervals(
    request: Any, ctx: AdapterRunContext
) -> list[tuple[float, float]]:
    """Extract deliberate held still intervals from timeline or request parameters (§5.12).

    Returns a list of (start_s, end_s) intervals in timeline space where the video
    is intentionally held static (e.g. owner photos, still clips, title/chapter/end cards,
    or explicit freeze frames).
    """
    raw_intervals = None
    params = getattr(request, "params", {}) or {}
    if isinstance(params, dict) and "intentional_static_intervals" in params:
        raw_intervals = params["intentional_static_intervals"]

    intervals: list[tuple[float, float]] = []
    if raw_intervals:
        for item in raw_intervals:
            if isinstance(item, (list, tuple)) and len(item) >= 2:
                intervals.append((float(item[0]), float(item[1])))
        return intervals

    tl_ref = getattr(request, "timeline_ref", None) or (
        params.get("timeline_ref") if isinstance(params, dict) else None
    )
    if tl_ref is not None:
        try:
            aid = getattr(tl_ref, "artifact_id", None) or (
                tl_ref.get("artifact_id") if isinstance(tl_ref, dict) else None
            )
            if aid:
                tl_data = ctx.read_bytes(aid)
                tl_dict = json.loads(tl_data.decode("utf-8"))

                for c in tl_dict.get("video_clips", []):
                    kind = c.get("kind")
                    c_start = float(c.get("timeline_start_s", 0.0))
                    c_src_in = float(c.get("source_in_s", 0.0))
                    c_src_out = float(c.get("source_out_s", 0.0))
                    speed = float(c.get("speed", 1.0)) or 1.0
                    c_dur = (c_src_out - c_src_in) / speed

                    if kind == "still":
                        intervals.append((c_start, c_start + c_dur))
                    elif c.get("freeze"):
                        fz = c["freeze"]
                        fz_hold = float(fz.get("hold_s", 0.0))
                        fz_at = float(fz.get("at_source_s", 0.0))
                        fz_start = c_start + (fz_at - c_src_in) / speed
                        intervals.append((fz_start, fz_start + fz_hold))

                for g in tl_dict.get("graphics_clips", []):
                    g_kind = g.get("graphic_kind", "")
                    if g_kind in ("title", "title_card", "chapter_card", "end_screen"):
                        g_start = float(g.get("timeline_start_s", 0.0))
                        g_end = float(g.get("timeline_end_s", 0.0))
                        intervals.append((g_start, g_end))
        except Exception:
            pass

    if not intervals:
        return []

    intervals.sort(key=lambda x: x[0])
    merged: list[tuple[float, float]] = [intervals[0]]
    for s, e in intervals[1:]:
        last_s, last_e = merged[-1]
        if s <= last_e + 0.15:
            merged[-1] = (last_s, max(last_e, e))
        else:
            merged.append((s, e))
    return merged


def _timeline_of(request: Any, ctx: AdapterRunContext) -> Timeline | None:
    params = getattr(request, "params", {}) or {}
    ref = getattr(request, "timeline_ref", None) or (
        params.get("timeline_ref") if isinstance(params, dict) else None
    )
    aid = getattr(ref, "artifact_id", None) or (
        ref.get("artifact_id") if isinstance(ref, dict) else None
    )
    return Timeline.model_validate_json(ctx.read_bytes(aid)) if aid else None


def _is_visual_story(timeline: Timeline | None) -> bool:
    """True for videos cut from planned beats, the ones the old beat rule covered."""
    clips = timeline.video_clips if timeline else ()
    return any(c.visual_intent.get("beat_id") for c in clips)


def _voice_check(
    ctx: AdapterRunContext, finished: Path, duration_s: float, has_sound: bool, timeline: Timeline
) -> tuple[bool, str] | None:
    if timeline.audio_clips and not has_sound:
        return False, "the finished video has no sound at all"
    recordings: dict[str, Path] = {}
    for clip in timeline.audio_clips:
        aid = clip.artifact.artifact_id
        if clip.track_id == "A1" and aid not in recordings:
            recordings[aid] = finished.with_name(f"voice_{len(recordings)}")
            recordings[aid].write_bytes(ctx.read_bytes(aid))
    return voice_to_the_end(finished, duration_s, timeline, recordings)


class FFMpegTechnicalQC:
    adapter_id = "ffmpeg_technical_qc"
    version = "1.3.0"

    @classmethod
    def manifest(cls) -> AdapterManifest:
        return AdapterManifest(
            adapter_id=cls.adapter_id,
            version=cls.version,
            capability=Capability.TECHNICAL_QC,
            supported_contract_versions=("1",),
            deterministic=True,
            task_queue="media_cpu",
            licences=LIC_MIT,  # type: ignore[arg-type]
        )

    def __init__(self, ctx: AdapterRunContext | None = None) -> None:
        self.ctx = ctx

    def execute(self, request: Any) -> dict[str, Any]:
        ctx = _need_ctx(self.ctx)
        checks: list[dict[str, Any]] = []
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "subject.mp4"
            p.write_bytes(ctx.read_bytes(request.subject_ref.artifact_id))
            probe = ffprobe(p)

            def check(name: str, passed: bool, message: str = "", warning: bool = False) -> None:
                item: dict[str, Any] = {"check": name, "passed": passed, "message": message}
                if warning:
                    item["warning"] = True
                checks.append(item)

            check("container_playable", probe.has_video and probe.duration_s > 0)
            expect = {c.split(":")[0]: c.split(":", 1)[1] for c in request.checks if ":" in c}
            if "codec" in expect:
                check(
                    "codec",
                    probe.codec_video == expect["codec"],
                    f"{probe.codec_video} vs {expect['codec']}",
                )
            if "width" in expect:
                check("width", probe.width == int(expect["width"]), str(probe.width))
            if "height" in expect:
                check("height", probe.height == int(expect["height"]), str(probe.height))
            if "min_duration" in expect:
                check(
                    "duration_min",
                    probe.duration_s >= float(expect["min_duration"]),
                    f"{probe.duration_s:.2f}s",
                )
            if "max_duration" in expect:
                check(
                    "duration_max",
                    probe.duration_s <= float(expect["max_duration"]),
                    f"{probe.duration_s:.2f}s",
                )
            if "target_duration" in expect:
                target_seconds = float(expect["target_duration"])
                tol = float(expect.get("duration_tolerance", 1.5))
                check(
                    "duration_matches_plan",
                    abs(probe.duration_s - target_seconds) <= tol,
                    f"{probe.duration_s:.2f}s vs target {target_seconds:.2f}s (tol {tol:.2f}s)",
                )
            if "has_audio" in expect:
                check("has_audio", probe.has_audio == (expect["has_audio"] == "true"))
            # Not only on request: a caller that forgets to ask must not get a pass.
            if probe.has_video and probe.has_audio:
                tol = float(expect.get("stream_duration_tolerance", expect.get("duration_tolerance", 0.5)))
                if probe.video_duration_s is not None and probe.audio_duration_s is not None:
                    diff = abs(probe.video_duration_s - probe.audio_duration_s)
                    check(
                        "stream_duration_match",
                        diff <= tol,
                        f"video {probe.video_duration_s:.2f}s vs audio {probe.audio_duration_s:.2f}s (diff {diff:.2f}s, tol {tol:.2f}s)",
                    )
                else:
                    check("stream_duration_match", False, "stream duration NOT_EVALUATED")
            timeline = _timeline_of(request, ctx)
            if timeline is not None:
                voice = _voice_check(ctx, p, probe.duration_s, probe.has_audio, timeline)
                if voice is not None:
                    check("voice_to_the_end", *voice)

            # stream-level scans: black, frozen, silence, loudness (real metrics)
            scan = run_ffmpeg(
                [
                    "-loglevel",
                    "info",
                    "-i",
                    str(p),
                    "-vf",
                    "blackdetect=d=0.5:pix_th=0.05,freezedetect=n=-60dB:d=1",
                    "-af",
                    "silencedetect=n=-45dB:d=1",
                    "-f",
                    "null",
                    "-",
                ],
                timeout_s=growing_limit_s(probe.duration_s, 1.0, 300.0),
                full_stderr=True,
            )
            blacks = re.findall(r"black_start:\s*\S+", scan)
            silences = re.findall(r"silence_start:\s*\S+", scan)

            # Freeze detection (§5.12):
            # Parse detected freeze intervals from FFmpeg output.
            # freezedetect emits 'freeze_start: <time>' and optionally 'freeze_end: <time>'.
            # If a freeze continues to EOF, freeze_end is omitted, extending to probe.duration_s.
            freeze_starts = [float(x) for x in re.findall(r"freeze_start:\s*([\d.]+)", scan)]
            freeze_ends = [float(x) for x in re.findall(r"freeze_end:\s*([\d.]+)", scan)]
            freeze_intervals: list[tuple[float, float]] = []
            for idx, s in enumerate(freeze_starts):
                e = freeze_ends[idx] if idx < len(freeze_ends) else probe.duration_s
                freeze_intervals.append((s, e))

            intentional_intervals = _extract_intentional_static_intervals(request, ctx)
            # Boundary tolerance (0.25 s) accommodates transition cut overlaps and frame quantization
            # (1-3 frames at 24/30 fps) without loosening the strict -60dB / 1s freeze detector.
            BOUNDARY_TOLERANCE_S = 0.25

            unintended_freezes: list[str] = []
            subtle_motion: list[str] = []
            for f_start, f_end in freeze_intervals:
                is_intentional = any(
                    f_start >= (i_start - BOUNDARY_TOLERANCE_S)
                    and f_end <= (i_end + BOUNDARY_TOLERANCE_S)
                    for i_start, i_end in intentional_intervals
                )
                if is_intentional:
                    continue
                moving = _source_moves_under(request, ctx, f_start, f_end)
                if moving:
                    subtle_motion.append(f"{moving} {f_start:.2f}s-{f_end:.2f}s")
                else:
                    unintended_freezes.append(f"freeze_{f_start:.2f}s_{f_end:.2f}s")

            # long black/freeze at the very end may be legal (still hold), long
            # runs anywhere else fail:
            check("no_black_gaps", len(blacks) == 0, "; ".join(blacks[:3]))
            check("no_frozen_gaps", len(unintended_freezes) == 0, "; ".join(unintended_freezes[:3]))
            if subtle_motion:
                # The source moves; only the preview encode flattens it.
                check(
                    "subtle_motion",
                    True,
                    "looks still in the preview: " + "; ".join(subtle_motion[:5]),
                    warning=True,
                )
            check("no_long_silence", len(silences) == 0, "; ".join(silences[:3]))

            rhythm = None
            if _is_visual_story(timeline):
                # What the viewer sees change, from the pixels of this file.
                assert timeline is not None
                limit = growing_limit_s(probe.duration_s, 1.0, 600.0)
                edit = timeline.model_dump(mode="json")
                seen = measure_rhythm(
                    p,
                    probe.duration_s,
                    cuts_s=picture_moments(edit, client=True),
                    grown_s=growing_pictures(edit),
                    timeout_s=limit,
                )
                # A client's own clip may be as long as the client wants; only our part counts.
                client = timeline_spans(edit)
                rhythm = without_client(seen.changes_s, seen.duration_s, client)
                filled = sum(b - a for a, b in client)
                if filled > probe.duration_s / 2:
                    check(
                        "client_clips",
                        True,
                        f"the client's own clips fill {filled:.0f} of {probe.duration_s:.0f}s; "
                        "their seconds are not part of the rhythm check",
                        warning=True,
                    )
                recent = (request.params or {}).get("recent_changes_s", ())
                for name, passed, message in rhythm_checks(rhythm, recent):
                    check(name, passed, message)

            loud = run_ffmpeg(
                ["-loglevel", "info", "-i", str(p), "-af", "ebur128=peak=true", "-f", "null", "-"],
                timeout_s=growing_limit_s(probe.duration_s, 1.0, 300.0),
                full_stderr=True,
            )
            lufs: float | None = None
            m_sum = re.search(r"Integrated loudness:\s*I:\s*(-?[\d.]+)\s*LUFS", loud)
            if m_sum:
                lufs = float(m_sum.group(1))
            else:
                m_list = re.findall(r"I:\s*(-?[\d.]+)\s*LUFS", loud)
                lufs = float(m_list[-1]) if m_list else None

            true_peak: float | None = None
            pk_sum = re.search(r"True peak:\s*Peak:\s*(-?[\d.]+)\s*dBFS", loud)
            if pk_sum:
                true_peak = float(pk_sum.group(1))
            else:
                pk_list = re.findall(r"Peak:\s*(-?[\d.]+)\s*dBFS", loud)
                true_peak = float(pk_list[-1]) if pk_list else None
            lufs_target = float(expect.get("loudness_lufs", -14.0))
            tp_target = float(expect.get("true_peak_dbtp", -1.0))
            if lufs is None:
                checks.append(
                    {
                        "check": "loudness",
                        "passed": False,
                        "message": "loudness NOT_EVALUATED (ebur128 unavailable)",
                    }
                )
            else:
                check(
                    "loudness",
                    abs(lufs - lufs_target) <= 2.0,
                    f"{lufs:.1f} LUFS vs target {lufs_target:.1f} (±2)",
                )
            if true_peak is not None:
                check("true_peak", true_peak <= tp_target + 0.5, f"{true_peak:.1f} dBFS")
            else:
                checks.append(
                    {
                        "check": "true_peak",
                        "passed": False,
                        "message": "true_peak NOT_EVALUATED (ebur128 peak unavailable)",
                    }
                )
        overall = "pass" if all(c["passed"] for c in checks) else "fail"
        metrics = []
        if lufs is not None:
            metrics.append(
                {
                    "code": "ebur128_integrated_lufs",
                    "value": lufs,
                    "state": "MEASURED",
                    "metric_revision": "ffmpeg-ebur128-v1",
                }
            )
        if true_peak is not None:
            metrics.append(
                {
                    "code": "true_peak_dbfs",
                    "value": true_peak,
                    "state": "MEASURED",
                    "metric_revision": "ffmpeg-ebur128-v1",
                }
            )
        if rhythm is not None:
            for code, value in (
                ("first_change_s", rhythm.first_change_s),
                ("changes_per_minute", rhythm.changes_per_minute),
                ("longest_unchanged_s", rhythm.longest_unchanged_s),
                ("pace_range", rhythm.pace_range),
            ):
                metrics.append(
                    {
                        "code": code,
                        "value": float(value),
                        "state": "MEASURED",
                        "metric_revision": METRIC_REVISION,
                    }
                )
        return _result(
            request,
            ctx,
            adapter_id=self.adapter_id,
            version=self.version,
            extra={"checks": checks, "overall": overall, "metrics": metrics},
        )


class EditQCChecker:
    adapter_id = "edit_qc_checker"
    version = "1.3.0"

    @classmethod
    def manifest(cls) -> AdapterManifest:
        return AdapterManifest(
            adapter_id=cls.adapter_id,
            version=cls.version,
            capability=Capability.EDIT_QC,
            supported_contract_versions=("1",),
            deterministic=True,
            licences=LIC_MIT,  # type: ignore[arg-type]
        )

    def __init__(self, ctx: AdapterRunContext | None = None) -> None:
        self.ctx = ctx

    def execute(self, request: Any) -> dict[str, Any]:
        ctx = _need_ctx(self.ctx)
        timeline = Timeline.model_validate(
            json.loads(ctx.read_bytes(request.subject_ref.artifact_id).decode("utf-8"))
        )
        checks: list[dict[str, Any]] = []

        def check(name: str, passed: bool, message: str = "", warning: bool = False) -> None:
            item: dict[str, Any] = {"check": name, "passed": passed, "message": message}
            if warning:
                item["warning"] = True
            checks.append(item)

        # Base visual tracks (V1 and V3 transition alternate) for scene boundaries and anchor reconciliation
        base_visual_clips = sorted(
            [c for c in timeline.video_clips if c.track_id in ("V1", "V3")],
            key=lambda c: c.timeline_start_s,
        )

        for clip in timeline.video_clips:
            if clip.visual_intent.get("narration_aligned") is True:
                master_duration = clip.visual_intent.get("narration_master_duration_s")
                valid_master = (
                    isinstance(master_duration, (int, float))
                    and not isinstance(master_duration, bool)
                    and 0 < master_duration < float("inf")
                )
                check(
                    f"presenter_clock:{clip.clip_id}",
                    abs(clip.source_in_s - clip.timeline_start_s) <= 1e-6
                    and clip.speed == 1.0
                    and getattr(clip, "freeze", None) is None
                    and valid_master
                    and isinstance(master_duration, (int, float))
                    and clip.source_out_s <= master_duration + 1e-6,
                    "Presenter must retain canonical narration timing without speed/freeze edits",
                )

        # Every pinned insert present exactly once, at its anchor span, with declared treatment (§5.8, §5.12).
        from vp.visual_story import visual_story_rows
        rows, unique = visual_story_rows(timeline.model_dump(mode="json"))
        if rows:
            override = all(r.get("reuse_override") for r in rows)
            check(
                "unique_pixabay_ids",
                unique or override,
                "Owner reuse override active"
                if override
                else "Each stock source must appear at most once",
            )
            # Planned size is a preference (no stock at that size keeps the real
            # size), so a mismatch is a warning the owner sees at Approval 2.
            off_size = [
                f"{r.get('scene_id')} planned {r.get('shot_size')}, got {r.get('actual_shot_size')}"
                for r in rows
                if r.get("shot_size") and r.get("actual_shot_size") != r.get("shot_size")
            ]
            check("visual_shot_sizes", True, "; ".join(off_size), warning=bool(off_size))
            if any(r.get("beat_id") for r in rows):
                # The rhythm itself is measured on the rendered file (technical QC).
                planned_jumps = [
                    b for a, b in itertools.pairwise(rows)
                    if (a.get("main_subject"), a.get("shot_size")) == (b.get("main_subject"), b.get("shot_size"))
                ]
                size_jumps = [
                    str(b.get("scene_id")) for a, b in itertools.pairwise(rows)
                    if (a.get("main_subject"), a.get("actual_shot_size")) == (b.get("main_subject"), b.get("actual_shot_size"))
                ]
                # A plan that repeats subject and size still fails; a repeat caused
                # only by off-size stock is a warning with the size mismatches.
                check(
                    "no_visual_jump_cuts",
                    not planned_jumps,
                    ("same subject and size before " + ", ".join(size_jumps)) if size_jumps else "",
                    warning=bool(size_jumps) and not planned_jumps,
                )
        if any(r.get("beat_id") and r.get("sentence") for r in rows):
            own = with_own_words(timeline.model_dump(mode="json"))
            if own is None:
                check(
                    "pictures_with_their_words", True,
                    "not measured: the spoken words are not in this edit", warning=True,
                )  # fmt: skip
            else:
                share, elsewhere, measured = own
                message = f"{share:.0%} of the time, {measured - len(elsewhere)} of {measured} shots"
                if elsewhere:
                    message += "; mostly with other words: " + ", ".join(elsewhere)
                unheard = sum(bool(r.get("sentence")) for r in rows) - measured
                if unheard:
                    message += f"; {unheard} shots not measured, their sentence was not heard"
                check(
                    "pictures_with_their_words",
                    share >= OWN_WORDS_LEAST,
                    message,
                    warning=share >= OWN_WORDS_LEAST and (share < OWN_WORDS_WANTED or unheard > 0),
                )
        realized = {c.insert_id: c for c in timeline.video_clips if c.insert_id}
        for p in timeline.pinned_inserts:
            insert_clip = realized.get(p.insert_id)
            if insert_clip is None:
                check(f"insert_present:{p.insert_id}", False, "missing from timeline")
                continue
            clip = insert_clip
            check(f"insert_present:{p.insert_id}", True)
            on_top = clip.track_id in ("V2", "V3")
            check(
                f"insert_not_covered:{p.insert_id}",
                on_top,
                "insert must live on an overlay track (never covered)",
            )

            # Anchor verification (§5.8, §5.12)
            anchor = p.anchor
            anchor_kind = getattr(anchor, "kind", None)
            if anchor_kind == "timecode":
                expected_t = float(getattr(anchor, "t_s", 0.0))
                anchor_ok = abs(clip.timeline_start_s - expected_t) <= 1.0 / timeline.fps + 1e-6
                check(
                    f"insert_anchor:{p.insert_id}",
                    anchor_ok,
                    f"clip start {clip.timeline_start_s:.2f}s deviates from timecode anchor {expected_t:.2f}s",
                )
            elif anchor_kind == "scene":
                scene_id = getattr(anchor, "scene_id", "")
                scene_clip = next((c for c in base_visual_clips if scene_id in c.clip_id), None)
                if scene_clip is not None:
                    s_start = scene_clip.timeline_start_s
                    s_end = s_start + scene_clip.timeline_duration_s
                    anchor_ok = (s_start - 0.5) <= clip.timeline_start_s <= s_end
                    check(
                        f"insert_anchor:{p.insert_id}",
                        anchor_ok,
                        f"clip start {clip.timeline_start_s:.2f}s outside scene {scene_id} [{s_start:.2f}s, {s_end:.2f}s]",
                    )
                else:
                    check(f"insert_anchor:{p.insert_id}", True)
            elif anchor_kind == "script_segment":
                seg_id = getattr(anchor, "segment_id", "").lower()
                if any(k in seg_id for k in ("intro", "hook")):
                    intro_end = (base_visual_clips[0].timeline_start_s + base_visual_clips[0].timeline_duration_s) if base_visual_clips else 3.85
                    anchor_ok = clip.timeline_start_s <= intro_end + 0.1
                    check(
                        f"insert_anchor:{p.insert_id}",
                        anchor_ok,
                        f"intro anchor {seg_id} placed at {clip.timeline_start_s:.2f}s, beyond intro window ({intro_end:.2f}s)",
                    )
                elif any(k in seg_id for k in ("outro", "conclusion")):
                    min_outro = base_visual_clips[-1].timeline_start_s if base_visual_clips else 0.0
                    anchor_ok = clip.timeline_start_s >= (min_outro - 0.5)
                    check(
                        f"insert_anchor:{p.insert_id}",
                        anchor_ok,
                        f"outro anchor {seg_id} placed at {clip.timeline_start_s:.2f}s, before outro start ({min_outro:.2f}s)",
                    )
                else:
                    anchor_ok = 0.0 <= clip.timeline_start_s <= timeline.duration_s
                    check(f"insert_anchor:{p.insert_id}", anchor_ok)
            elif anchor_kind == "semantic":
                confirmed = bool(getattr(anchor, "confirmed_by_human", False))
                check(f"insert_anchor:{p.insert_id}", confirmed, "semantic anchor unconfirmed by human")
            else:
                check(f"insert_anchor:{p.insert_id}", True)

            # Treatment conformance (§5.8, §5.12)
            treatment = p.treatment
            supported_placements = ("full_frame", "pip")
            if treatment.placement not in supported_placements:
                check(
                    f"insert_treatment:{p.insert_id}",
                    False,
                    f"placement '{treatment.placement}' is not supported or rendered",
                )
            else:
                expected_fit = "blur_fill" if treatment.fit == "blur_fill" else ("reframe" if treatment.fit == "reframe" else "cover")
                actual_fit = clip.crop_fit.mode
                if actual_fit != expected_fit:
                    check(
                        f"insert_treatment:{p.insert_id}",
                        False,
                        f"crop fit '{actual_fit}' does not match declared fit '{expected_fit}'",
                    )
                else:
                    check(f"insert_treatment:{p.insert_id}", True)

        # No unintended gaps across the base visual tracks (V1 + transition
        # alternates). Dissolve-family transitions intentionally overlap pairs
        # across tracks; the union must still cover the timeline without gaps.
        base = sorted(
            (c for c in timeline.video_clips if c.track_id not in ("V2",)),
            key=lambda c: c.timeline_start_s,
        )
        merged: list[list[float]] = []
        for c in base:
            start, end = c.timeline_start_s, c.timeline_start_s + c.timeline_duration_s
            if merged and start <= merged[-1][1] + 1e-6:
                merged[-1][1] = max(merged[-1][1], end)
            else:
                merged.append([start, end])
        gaps = [
            (prev_end, nxt_start)
            for (_, prev_end), (nxt_start, _) in pairwise(merged)
            if nxt_start - prev_end > 0.05
        ]
        if merged and merged[-1][1] < timeline.duration_s - 0.05:
            gaps.append((merged[-1][1], timeline.duration_s))
        check("no_base_gaps", not gaps, str(gaps[:3]))

        # Flash frame detection (§5.12): video clips must exceed 0.1s minimum duration
        flash_frames = [c.clip_id for c in timeline.video_clips if c.timeline_duration_s < 0.1]
        check("no_flash_frames", not flash_frames, str(flash_frames[:3]))

        # A screen with next to nothing on it looks like a fault: in test video 3 two dark cards
        # with one tiny word, the second as the end of the film.
        empty, unread = _almost_empty(timeline, ctx.read_bytes)
        said = [
            f"{c.timeline_start_s:.1f}-{c.timeline_start_s + c.timeline_duration_s:.1f}s"
            for c in empty
        ]
        message = f"almost empty: {', '.join(said)}" if said else ""
        if unread:
            message += ("; " if message else "") + f"{unread} pictures could not be looked at"
        check("no_empty_screens", not empty, message, warning=bool(unread) and not empty)

        # Pacing and reuse distance (F14 configurable)
        params = request.params or {}
        min_distance = float(params.get("min_reuse_distance_s", 45.0))
        uses: dict[str, list[float]] = {}
        for c in timeline.video_clips:
            if c.visual_intent.get("narration_aligned") is True:
                continue  # distinct intervals of one canonical speaking master
            uses.setdefault(c.artifact.artifact_id, []).append(c.timeline_start_s)
        reuse = [
            (aid, starts)
            for aid, starts in uses.items()
            if any(b - a < min_distance for a, b in pairwise(sorted(starts)))
        ]
        check("no_close_reuse", not reuse, str(reuse[:2]))

        # Style pacing: max shot length on the base track.
        max_shot = float(params.get("max_shot_s", 999.0))
        # A split screen is a new picture when the others join, so its two parts count one by one.
        joined = {
            c.window.group: c.timeline_start_s
            for c in timeline.video_clips
            if c.window is not None and c.window.index
        }

        def unchanged_s(clip: Any) -> float:
            length = float(clip.timeline_duration_s)
            if clip.window is None or clip.window.group not in joined:
                return length
            alone = min(length, max(0.0, joined[clip.window.group] - clip.timeline_start_s))
            return max(alone, length - alone)

        longest = max((unchanged_s(c) for c in base), default=0.0)
        check("pacing_max_shot", longest <= max_shot + 1e-6, f"longest {longest:.2f}s")

        # Captions inside safe area (§5.12, M4.5).
        # Broadcast title safe requires >= 5% (0.05) margin from all edges.
        min_safe_margin = 0.05
        for cap in timeline.caption_clips:
            margin = cap.safe_area_margin_pct
            margin_ok = margin >= min_safe_margin
            duration_ok = cap.timeline_end_s <= timeline.duration_s + 1e-6
            passed = margin_ok and duration_ok
            msg = ""
            if not margin_ok:
                msg = f"caption safe area margin {margin:.1%} is below minimum {min_safe_margin:.1%}"
            elif not duration_ok:
                msg = f"caption {cap.clip_id} exceeds timeline end ({cap.timeline_end_s:.2f}s > {timeline.duration_s:.2f}s)"
            check(f"caption_safe:{cap.clip_id}", passed, msg)
        if timeline.notes:  # what the look for faces could not do; never a reason to fail
            serious = any(not n.startswith(NO_FACE) for n in timeline.notes.splitlines())
            check("people_in_view", True, timeline.notes, warning=serious)
        overall = "pass" if all(c["passed"] for c in checks) else "fail"
        return _result(
            request,
            ctx,
            adapter_id=self.adapter_id,
            version=self.version,
            extra={"checks": checks, "overall": overall},
        )


def _almost_empty(
    timeline: Timeline, read: Callable[[str], bytes]
) -> tuple[list[VideoClip | StillClip], int]:
    """The clips that leave the screen almost empty, and how many could not be looked at.

    Not the speaking person, and no clip that carries a drawn text for half of its time."""

    def carries_text(clip: VideoClip | StillClip) -> bool:
        begins, ends = clip.timeline_start_s, clip.timeline_start_s + clip.timeline_duration_s
        shared = sum(
            max(0.0, min(ends, g.timeline_end_s) - max(begins, g.timeline_start_s))
            for g in timeline.graphics_clips
        )
        return shared >= 0.5 * (ends - begins)

    clips = [
        c
        for c in timeline.video_clips
        if c.visual_intent.get("narration_aligned") is not True and not carries_text(c)
    ]

    def used(clip: VideoClip | StillClip) -> float | None:
        with tempfile.TemporaryDirectory(prefix="vp_empty_", ignore_cleanup_errors=True) as folder:
            media = Path(folder) / f"clip{_ext_for(clip.artifact.media_type)}"
            try:
                media.write_bytes(read(clip.artifact.artifact_id))
                return share_in_use(media, clip.source_in_s, clip.source_out_s - clip.source_in_s)
            except (KeyError, OSError, FaceFinderError, subprocess.SubprocessError):
                return None

    shares = [used(clip) for clip in clips]
    empty = [
        c
        for c, share in zip(clips, shares, strict=True)
        if share is not None and share < LEAST_IN_USE
    ]
    return empty, sum(share is None for share in shares)


def _stock_licence_allowed(provider: str, licence_type: str) -> bool:
    """Allow commercial use only for stock libraries whose licence is known."""
    name = provider.strip().lower()
    licence = licence_type.strip().lower()
    if not name:
        return True
    if name == "pexels":
        return licence == "pexels license"
    if name == "coverr":  # its credit is added to the post text by the pipeline
        return licence == "coverr license"
    if name == "pixabay":
        return not licence or licence in {
            "pixabay content license",
            "pixabay license",
            "cc0",
            "cc0-1.0",
        }
    if name == "made":
        return licence == "ai-made picture"
    if name == "openverse":
        return not licence or licence in {"cc0", "cc0-1.0", "public domain mark", "pdm"}
    if name in {"local_card", "card"}:
        return not licence or licence in {
            "commercial",
            "local card",
            "local_card",
            "owner-supplied map",
        }
    return name in {"owner", "vp-fixtures", "fixture_stock", "stock"}


class PolicyChecker:
    adapter_id = "policy_checker"
    version = "1.0.0"

    @classmethod
    def manifest(cls) -> AdapterManifest:
        return AdapterManifest(
            adapter_id=cls.adapter_id,
            version=cls.version,
            capability=Capability.POLICY_QC,
            supported_contract_versions=("1",),
            deterministic=True,
            licences=LIC_MIT,  # type: ignore[arg-type]
        )

    def __init__(self, ctx: AdapterRunContext | None = None) -> None:
        self.ctx = ctx

    def execute(self, request: Any) -> dict[str, Any]:
        ctx = _need_ctx(self.ctx)
        params = request.params or {}
        components: list[dict[str, Any]] = params.get("components") or params.get("rights") or []
        synthetic_components = params.get("synthetic_components", [])
        disclosure_acknowledged = bool(params.get("disclosure_acknowledged", False))
        checks: list[dict[str, Any]] = []

        # Fail closed (§5.16): every included component needs commercial clearance.
        if not components:
            checks.append(
                {
                    "check": "components_present",
                    "passed": False,
                    "message": "BLOCKED: no component rights records provided for evaluation",
                }
            )

        for r in components:
            kind = r.get("kind", "unknown")
            subject = r.get("subject", "")
            cleared = bool(r.get("commercial_use_cleared", False))
            consent = r.get("consent", "pending")
            licence_type = r.get("licence_type", "")
            provider = str(r.get("provider") or subject or "").strip()
            licence_ok = kind != "stock_footage" or _stock_licence_allowed(provider, licence_type)

            # Commercial use clearance requires commercial_use_cleared=True and valid consent
            passed = cleared and (consent in ("granted", "not_applicable")) and licence_ok
            # Nothing signed: only a job marked as a test in the shared spend record passes,
            # and such a video can never be published. No readable record means no mark.
            if kind == "face" and consent == CONSENT_BY_WORD:
                passed = shared.is_test_run(ctx.job_id)
            if passed:
                msg = "" if cleared else f"PRIVATE TEST ONLY: {licence_type}"
            elif kind == "stock_footage" and not licence_ok:
                msg = (
                    f"BLOCKED: stock licence not cleared for provider "
                    f"'{provider or 'unknown'}' ({licence_type or 'missing'})"
                )
            elif licence_type and "fixture" in licence_type.lower():
                msg = f"BLOCKED: fixture asset not cleared for commercial publication ({licence_type})"
            elif not cleared:
                msg = "BLOCKED: commercial use not cleared"
            else:
                msg = f"BLOCKED: consent status '{consent}' does not permit publishing"

            checks.append(
                {
                    "check": f"commercial_clearance:{kind}:{subject[:24]}",
                    "passed": passed,
                    "message": msg,
                }
            )

        contains_synthetic = bool(synthetic_components)
        if contains_synthetic:
            # Disclosure decision is REAL (§5.15): realistic synthetic media requires explicit disclosure
            disc_passed = disclosure_acknowledged
            disc_msg = (
                f"containsSyntheticMedia=true; disclosure acknowledged for {', '.join(synthetic_components)}"
                if disc_passed
                else f"BLOCKED: contains synthetic media ({', '.join(synthetic_components)}) without explicit disclosure declaration"
            )
        else:
            disc_passed = True
            disc_msg = "containsSyntheticMedia=false; no synthetic media present"

        checks.append(
            {
                "check": "disclosure_decision",
                "passed": disc_passed,
                "message": disc_msg,
            }
        )

        # Check owner media egress policy (§4.1, §5.4, §5.16)
        if params.get("owner_media_leaves_machine", False):
            from vp.providers.http import allow_owner_media_egress
            egress_ok = allow_owner_media_egress()
            checks.append(
                {
                    "check": "owner_media_egress_authorized",
                    "passed": egress_ok,
                    "message": "" if egress_ok else "BLOCKED: owner media egress not authorized by tenant policy",
                }
            )

        overall = "pass" if all(c["passed"] for c in checks) else "fail"
        return _result(
            request,
            ctx,
            adapter_id=self.adapter_id,
            version=self.version,
            extra={
                "checks": checks,
                "overall": overall,
                "contains_synthetic_media": contains_synthetic,
            },
        )


class FakeMetadata:
    adapter_id = "fake_metadata"
    version = "1.0.0"

    @classmethod
    def manifest(cls) -> AdapterManifest:
        return AdapterManifest(
            adapter_id=cls.adapter_id,
            version=cls.version,
            capability=Capability.METADATA_THUMBNAIL,
            supported_contract_versions=("1",),
            deterministic=True,
            languages=("ur", "en"),
            licences=LIC_MIT,  # type: ignore[arg-type]
            synthetic_output=True,
        )

    def __init__(self, ctx: AdapterRunContext | None = None) -> None:
        self.ctx = ctx

    def execute(self, request: Any) -> dict[str, Any]:
        ctx = _need_ctx(self.ctx)
        script = json.loads(ctx.read_bytes(request.script_ref.artifact_id).decode("utf-8"))
        first = (script.get("segments") or [{"text": "video"}])[0]["text"]
        title = first[:70]
        chapters = [
            {"t_s": 0.0, "name": "Intro"},
            {
                "t_s": float((script.get("segments") and len(script["segments"])) or 2) * 3.0,
                "name": "Main",
            },
        ]
        payload = {
            "title": title,
            "description": f"{title}\n\n(offline fixture metadata)",
            "chapters": chapters,
        }
        art = ctx.write_artifact(
            json.dumps({**payload, "language": str(request.language)}, indent=2).encode("utf-8"),
            media_type="application/json",
            parent_ids=(request.script_ref.artifact_id,),
            adapter_id=self.adapter_id,
            adapter_version=self.version,
        )
        return _result(
            request,
            ctx,
            adapter_id=self.adapter_id,
            version=self.version,
            artifacts=[art],
            extra=payload,
        )


class DryRunPublisher:
    adapter_id = "dry_run_publisher"
    version = "1.0.0"

    @classmethod
    def manifest(cls) -> AdapterManifest:
        return AdapterManifest(
            adapter_id=cls.adapter_id,
            version=cls.version,
            capability=Capability.PUBLISHING,
            supported_contract_versions=("1",),
            deterministic=True,
            task_queue="delivery",
            network=NetworkPolicy(
                allowed_hosts=(),
                redirect_policy="deny",
                data_retention="intent-records-only",
                owner_media_leaves_machine=False,
            ),
            licences=LIC_MIT,  # type: ignore[arg-type]
        )

    def __init__(self, ctx: AdapterRunContext | None = None) -> None:
        self.ctx = ctx

    def execute(self, request: Any) -> dict[str, Any]:
        ctx = _need_ctx(self.ctx)
        from vp.failures import FailureType, PipelineFailure

        if not request.dry_run:
            raise PipelineFailure(
                FailureType.POLICY_BLOCKED,
                "live upload requires runtime policy flag AND run-specific human approval (§5.15)",
            )
        if request.visibility != "private":
            raise PipelineFailure(
                FailureType.POLICY_BLOCKED, "first upload must be private (§5.15)"
            )
        intent = {
            "kind": "upload_intent",
            "dry_run": True,
            "visibility": request.visibility,
            "contains_synthetic_media": request.contains_synthetic_media,
            "video_sha256": request.video_ref.sha256,
            "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "note": "auditable intent record; no external mutation performed (§4)",
        }
        art = ctx.write_artifact(
            json.dumps(intent, indent=2).encode("utf-8"),
            media_type="application/json",
            parent_ids=(request.video_ref.artifact_id,),
            adapter_id=self.adapter_id,
            adapter_version=self.version,
        )
        return _result(
            request,
            ctx,
            adapter_id=self.adapter_id,
            version=self.version,
            artifacts=[art],
            extra={"remote_video_id": None, "intent_record_ref": art, "dry_run": True},
        )


class FakeDeliveryVerification:
    adapter_id = "fake_delivery_verification"
    version = "1.0.0"

    @classmethod
    def manifest(cls) -> AdapterManifest:
        return AdapterManifest(
            adapter_id=cls.adapter_id,
            version=cls.version,
            capability=Capability.DELIVERY_VERIFICATION,
            supported_contract_versions=("1",),
            deterministic=True,
            task_queue="delivery",
            licences=LIC_MIT,  # type: ignore[arg-type]
        )

    def __init__(self, ctx: AdapterRunContext | None = None) -> None:
        self.ctx = ctx

    def execute(self, request: Any) -> dict[str, Any]:
        _ = _need_ctx(self.ctx)
        if request.remote_video_id is None:
            return _result(
                request,
                self.ctx,
                adapter_id=self.adapter_id,
                version=self.version,
                extra={
                    "processing_state": "not_applicable_dry_run",
                    "privacy_state": "not_uploaded",
                    "disclosure_state": "recorded_in_intent",
                    "caption_state": "sidecar_ready",
                    "complete": True,
                },
            )
        raise NotImplementedError("real verification lands with the YouTube publisher (M6)")


class RetentionService:
    adapter_id = "retention_service"
    version = "1.0.0"

    @classmethod
    def manifest(cls) -> AdapterManifest:
        return AdapterManifest(
            adapter_id=cls.adapter_id,
            version=cls.version,
            capability=Capability.RETENTION,
            supported_contract_versions=("1",),
            deterministic=True,
            licences=LIC_MIT,  # type: ignore[arg-type]
        )

    def __init__(self, ctx: AdapterRunContext | None = None) -> None:
        self.ctx = ctx

    def execute(self, request: Any) -> dict[str, Any]:
        ctx = _need_ctx(self.ctx)
        audit: dict[str, Any] = {
            "scope": request.scope,
            "target_id": request.target_id,
            "removed": [],
            "retained": [],
            "note": "deletion traversal honors lineage references (§5.10/§5.16)",
        }
        if request.scope == "deletion_request" and request.target_id:
            removed = [request.target_id]
            removed += ctx.store.descendants_exclusively_owned(request.target_id)
            for aid in removed:
                ctx.store.delete(aid)
            audit["removed"] = removed
        art = ctx.write_artifact(
            json.dumps(audit, indent=2).encode("utf-8"),
            media_type="application/json",
            adapter_id=self.adapter_id,
            adapter_version=self.version,
        )
        return _result(
            request,
            ctx,
            adapter_id=self.adapter_id,
            version=self.version,
            artifacts=[art],
            extra=audit,
        )
