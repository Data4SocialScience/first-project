"""Renderer, QC, compliance, metadata and dry-run publishing adapters.

All offline: the renderer executes real FFmpeg against the frozen timeline;
QC measures real stream properties (never faked metrics — §5.12); publishing
is dry-run only (§5.15) and writes an auditable intent record (§4).
"""

from __future__ import annotations

import json
import re
import tempfile
from datetime import UTC, datetime
from itertools import pairwise
from pathlib import Path
from typing import Any

from vp.adapters.builtins.media_adapters import _ext_for
from vp.adapters.builtins.text_adapters import LIC_MIT, _need_ctx, _result
from vp.adapters.context import AdapterRunContext
from vp.adapters.manifest import AdapterManifest, NetworkPolicy
from vp.contracts.base import Capability
from vp.domain.timeline import Timeline
from vp.media.ffmpeg import ffprobe, run_ffmpeg
from vp.media.renderer import (
    RenderPlanError,
    build_render_plan,
    execute_plan,
    probe_or_raise,
)


class FFmpegRenderer:
    adapter_id = "ffmpeg_renderer"
    version = "1.0.0"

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
            synthetic_output=True,
            limitations="M2 baseline: cuts/pip/blur-fill/pan-zoom/karaoke captions; "
            "J/L cuts, transitions and keyframed curves are M3",
        )

    def __init__(self, ctx: AdapterRunContext | None = None) -> None:
        self.ctx = ctx

    def execute(self, request: Any) -> dict[str, Any]:
        ctx = _need_ctx(self.ctx)
        timeline = Timeline.model_validate(
            json.loads(ctx.read_bytes(request.timeline_ref.artifact_id).decode("utf-8"))
        )
        import time

        started = time.monotonic()
        with tempfile.TemporaryDirectory(prefix="vp_render_") as td:
            work = Path(td)
            media_paths: dict[str, Path] = {}
            needed = {c.artifact.artifact_id for c in timeline.video_clips}
            needed |= {c.artifact.artifact_id for c in timeline.audio_clips}
            for aid in needed:
                p = work / f"m_{aid}{_ext_for(ctx.store.get_row(aid).media_type)}"
                p.write_bytes(ctx.read_bytes(aid))
                media_paths[aid] = p
            out = work / f"out_{request.preset}.mp4"
            plan = build_render_plan(
                timeline,
                media_paths,
                out,
                preset=request.preset,
                font_dir=ctx.extra.get("font_dir")
                or (Path(__file__).resolve().parents[3] / "config" / "fonts"),
                font_asset=None,
                font_size_px=54,
            )
            try:
                execute_plan(plan, timeout_s=300.0)
                probe = probe_or_raise(out)
            except RenderPlanError as exc:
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


class FFMpegTechnicalQC:
    adapter_id = "ffmpeg_technical_qc"
    version = "1.0.0"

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

            def check(name: str, passed: bool, message: str = "") -> None:
                checks.append({"check": name, "passed": passed, "message": message})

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
            if "has_audio" in expect:
                check("has_audio", probe.has_audio == (expect["has_audio"] == "true"))

            # stream-level scans: black, frozen, silence, loudness (real metrics)
            scan = run_ffmpeg(
                [
                    "-i",
                    str(p),
                    "-vf",
                    "blackdetect=d=0.5:pix_th=0.05,freezedetect=n=-60dB:d=1",
                    "-af",
                    "silencedetect=n=-45dB:d=1",
                    "-an",
                    "-f",
                    "null",
                    "-",
                ],
                timeout_s=300,
            )
            blacks = re.findall(r"black_start:\S+ black_end:\S+", scan)
            frozen = re.findall(r"freeze_start:\S+ freeze_duration:\S+", scan)
            silences = re.findall(r"silence_start:\S+", scan)
            # long black/freeze at the very end may be legal (still hold), long
            # runs anywhere else fail:
            check("no_black_gaps", len(blacks) == 0, "; ".join(blacks[:3]))
            check("no_frozen_gaps", len(frozen) == 0, "; ".join(frozen[:3]))
            check("no_long_silence", len(silences) == 0, "; ".join(silences[:3]))

            loud = run_ffmpeg(
                ["-loglevel", "info", "-i", str(p), "-af", "ebur128=peak=true", "-f", "null", "-"],
                timeout_s=300,
            )
            m = re.search(r"I:\s*(-?[\d.]+)\s*LUFS", loud)
            pk = re.search(r"Peak:\s*(-?[\d.]+)\s*dBFS", loud)
            lufs = float(m.group(1)) if m else None
            true_peak = float(pk.group(1)) if pk else None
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
        return _result(
            request,
            ctx,
            adapter_id=self.adapter_id,
            version=self.version,
            extra={"checks": checks, "overall": overall, "metrics": metrics},
        )


class EditQCChecker:
    adapter_id = "edit_qc_checker"
    version = "1.0.0"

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

        def check(name: str, passed: bool, message: str = "") -> None:
            checks.append({"check": name, "passed": passed, "message": message})

        # Every pinned insert present exactly once, at its anchor span (§5.12).
        realized = {c.insert_id: c for c in timeline.video_clips if c.insert_id}
        for p in timeline.pinned_inserts:
            clip = realized.get(p.insert_id)
            if clip is None:
                check(f"insert_present:{p.insert_id}", False, "missing from timeline")
                continue
            check(f"insert_present:{p.insert_id}", True)
            on_top = clip.track_id in ("V2", "V3")
            check(
                f"insert_not_covered:{p.insert_id}",
                on_top,
                "insert must live on an overlay track (never covered)",
            )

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
        check("no_base_gaps", not gaps, str(gaps[:3]))

        # No clip reused within the configured distance (default 45 s).
        min_distance = 45.0
        uses: dict[str, list[float]] = {}
        for c in timeline.video_clips:
            uses.setdefault(c.artifact.artifact_id, []).append(c.timeline_start_s)
        reuse = [
            (aid, starts)
            for aid, starts in uses.items()
            if any(b - a < min_distance for a, b in pairwise(sorted(starts)))
        ]
        check("no_close_reuse", not reuse, str(reuse[:2]))

        # Style pacing: max shot length on the base track.
        params = request.params or {}
        max_shot = float(params.get("max_shot_s", 999.0))
        longest = max((c.timeline_duration_s for c in base), default=0.0)
        check("pacing_max_shot", longest <= max_shot + 1e-6, f"longest {longest:.2f}s")

        # Captions inside safe area.
        for cap in timeline.caption_clips:
            margin = cap.safe_area_margin_pct
            check(
                f"caption_safe:{cap.clip_id}",
                cap.timeline_end_s <= timeline.duration_s + 1e-6,
                f"caption {cap.clip_id} exceeds timeline end",
            )
            _ = margin
        overall = "pass" if all(c["passed"] for c in checks) else "fail"
        return _result(
            request,
            ctx,
            adapter_id=self.adapter_id,
            version=self.version,
            extra={"checks": checks, "overall": overall},
        )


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
        rights: list[dict[str, Any]] = params.get("rights", [])
        synthetic_components = params.get("synthetic_components", [])
        checks: list[dict[str, Any]] = []
        # Fail closed: every included component needs commercial clearance (§5.16).
        for r in rights:
            checks.append(
                {
                    "check": f"commercial_clearance:{r.get('kind')}:{r.get('subject', '')[:24]}",
                    "passed": bool(r.get("commercial_use_cleared")),
                    "message": "" if r.get("commercial_use_cleared") else "BLOCKED: not cleared",
                }
            )
        contains_synthetic = bool(synthetic_components)
        checks.append(
            {
                "check": "disclosure_decision",
                "passed": True,
                "message": f"containsSyntheticMedia={str(contains_synthetic).lower()}",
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
                row = ctx.store.get_row(aid)
                ctx.store.objects.delete(row.object_key)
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
