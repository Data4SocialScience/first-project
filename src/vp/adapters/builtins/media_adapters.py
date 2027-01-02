"""Offline fake adapters that synthesize real media locally (no network).

Voice = locally synthesized tone with synthetic word timings; avatar =
placeholder colour video; stock/generated footage and images = ffmpeg lavfi
fixtures; music/SFX = synthesized beds; captions = SRT sidecars; owner-media
analysis = ffprobe on the stored artifact. Everything is `synthetic`.
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Any

from vp.adapters.builtins.text_adapters import LIC_MIT, _need_ctx, _result
from vp.adapters.context import AdapterRunContext
from vp.adapters.manifest import AdapterManifest, NetworkPolicy
from vp.contracts.base import Capability
from vp.hashing import sha256_hex
from vp.media.ffmpeg import ffprobe, run_ffmpeg

WORDS_PER_SECOND = 2.6


def _estimate_duration_s(text: str) -> float:
    words = [w for w in text.split() if w.strip()]
    return max(1.0, round(len(words) / WORDS_PER_SECOND, 2))


def _word_timings(text: str, duration_s: float) -> list[dict[str, Any]]:
    words = [w for w in text.split() if w.strip()]
    if not words:
        return []
    step = duration_s / len(words)
    return [
        {"word": w, "start_s": round(i * step, 3), "end_s": round((i + 1) * step, 3)}
        for i, w in enumerate(words)
    ]


class FakeVoice:
    adapter_id = "fake_voice"
    version = "1.0.0"

    @classmethod
    def manifest(cls) -> AdapterManifest:
        return AdapterManifest(
            adapter_id=cls.adapter_id,
            version=cls.version,
            capability=Capability.VOICE,
            supported_contract_versions=("1",),
            deterministic=True,
            languages=("ur", "en"),
            min_duration_s=1.0,
            max_duration_s=3600.0,
            licences=LIC_MIT,  # type: ignore[arg-type]
            synthetic_output=True,
            limitations="synthesized tone, not real speech — offline profile only",
        )

    def __init__(self, ctx: AdapterRunContext | None = None) -> None:
        self.ctx = ctx

    def execute(self, request: Any) -> dict[str, Any]:
        ctx = _need_ctx(self.ctx)
        text = json.loads(ctx.read_bytes(request.text_ref.artifact_id).decode("utf-8"))
        segments = text.get("segments", [])
        full_text = " ".join(s["text"] for s in segments)
        duration = _estimate_duration_s(full_text)
        with tempfile.TemporaryDirectory() as td:
            wav = Path(td) / "voice.wav"
            # speech-like modulated tone: keeps QC (silence/loudness checks) honest
            run_ffmpeg(
                [
                    "-f",
                    "lavfi",
                    "-i",
                    f"sine=frequency=196:duration={duration:.3f}:sample_rate=48000",
                    "-af",
                    "tremolo=f=6.5:d=0.7,volume=0.9",
                    "-ac",
                    "2",
                    str(wav),
                ],
                timeout_s=120,
            )
            data = wav.read_bytes()
        timings = _word_timings(full_text, duration)
        art = ctx.write_artifact(
            data,
            media_type="audio/wav",
            parent_ids=(request.text_ref.artifact_id,),
            adapter_id=self.adapter_id,
            adapter_version=self.version,
            exact_params={"estimated_duration_s": duration},
        )
        timings_art = ctx.write_artifact(
            json.dumps({"word_timings": timings, "duration_s": duration}, indent=2).encode("utf-8"),
            media_type="application/json",
            parent_ids=(request.text_ref.artifact_id,),
            adapter_id=self.adapter_id,
            adapter_version=self.version,
        )
        return _result(
            request,
            ctx,
            adapter_id=self.adapter_id,
            version=self.version,
            artifacts=[art, timings_art],
            extra={"word_timings": timings, "measured_duration_s": duration},
        )


class PlaceholderAvatar:
    adapter_id = "placeholder_avatar"
    version = "1.0.0"

    @classmethod
    def manifest(cls) -> AdapterManifest:
        return AdapterManifest(
            adapter_id=cls.adapter_id,
            version=cls.version,
            capability=Capability.AVATAR,
            supported_contract_versions=("1",),
            deterministic=True,
            languages=("ur", "en"),
            aspect_ratios=("16:9", "9:16"),
            licences=LIC_MIT,  # type: ignore[arg-type]
            synthetic_output=True,
            limitations="permanent placeholder: flat colour scene, no lip-sync",
        )

    def __init__(self, ctx: AdapterRunContext | None = None) -> None:
        self.ctx = ctx

    def execute(self, request: Any) -> dict[str, Any]:
        ctx = _need_ctx(self.ctx)
        size = "640x360" if request.aspect_ratio == "16:9" else "360x640"
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "avatar.mp4"
            src = _lavfi_video("gradients", request.duration_s, size, 42)
            run_ffmpeg(
                [
                    "-f",
                    "lavfi",
                    "-i",
                    src,
                    "-c:v",
                    "libx264",
                    "-preset",
                    "veryfast",
                    "-crf",
                    "28",
                    "-pix_fmt",
                    "yuv420p",
                    str(out),
                ],
                timeout_s=120,
            )
            data = out.read_bytes()
        art = ctx.write_artifact(
            data,
            media_type="video/mp4",
            parent_ids=(request.narration_ref.artifact_id, request.timing_map_ref.artifact_id),
            adapter_id=self.adapter_id,
            adapter_version=self.version,
            exact_params={"continuity_group": request.continuity_group},
        )
        return _result(
            request,
            ctx,
            adapter_id=self.adapter_id,
            version=self.version,
            artifacts=[art],
            extra={
                "video": art,
                "native_width": 640,
                "native_height": 360,
                "native_fps": 30.0,
                "codec": "h264",
                "audio_alignment_offset_s": 0.0,
                "watermark": "absent",
                "licence_status": "cleared",
            },
        )


def _lavfi_video(kind: str, duration: float, size: str, seed: int) -> str:
    """Deterministic, fast lavfi sources for fixture media."""
    if kind == "testsrc":
        return f"testsrc2=duration={duration:.3f}:size={size}:rate=30"
    if kind == "rgbtestsrc":
        return f"rgbtestsrc=duration={duration:.3f}:size={size}:rate=30"
    if kind == "smptebars":
        return f"smptebars=duration={duration:.3f}:size={size}:rate=30"
    return f"testsrc2=duration={duration:.3f}:size={size}:rate=30"


class FakeStock:
    adapter_id = "fake_stock"
    version = "1.0.0"

    @classmethod
    def manifest(cls) -> AdapterManifest:
        return AdapterManifest(
            adapter_id=cls.adapter_id,
            version=cls.version,
            capability=Capability.STOCK_BROLL,
            supported_contract_versions=("1",),
            deterministic=True,
            aspect_ratios=("16:9", "9:16"),
            licences=LIC_MIT,  # type: ignore[arg-type]
            synthetic_output=True,
            limitations="locally generated fixture clips standing in for licensed B-roll",
        )

    def __init__(self, ctx: AdapterRunContext | None = None) -> None:
        self.ctx = ctx

    def execute(self, request: Any) -> dict[str, Any]:
        ctx = _need_ctx(self.ctx)
        candidates = []
        arts: list[dict[str, Any]] = []
        for n, query in enumerate(request.queries[: request.max_candidates]):
            seed = int(sha256_hex(query.encode())[:8], 16)
            with tempfile.TemporaryDirectory() as td:
                out = Path(td) / "clip.mp4"
                src = _lavfi_video("testsrc" if n % 2 == 0 else "gradients", 6.0, "640x360", seed)
                run_ffmpeg(
                    [
                        "-f",
                        "lavfi",
                        "-i",
                        src,
                        "-c:v",
                        "libx264",
                        "-preset",
                        "veryfast",
                        "-crf",
                        "28",
                        "-pix_fmt",
                        "yuv420p",
                        str(out),
                    ],
                    timeout_s=120,
                )
                data = out.read_bytes()
            art = ctx.write_artifact(
                data,
                media_type="video/mp4",
                adapter_id=self.adapter_id,
                adapter_version=self.version,
                exact_params={"query": query, "kind": "stock_fixture"},
            )
            arts.append(art)
            candidates.append(
                {
                    "provider": "vp-fixtures",
                    "licence_type": "CC0-1.0",
                    "attribution_required": False,
                    "retrieval_date": "2026-09-21",
                    "duration_s": 6.0,
                    "query": query,
                    "clip": art,
                }
            )
        return _result(
            request,
            ctx,
            adapter_id=self.adapter_id,
            version=self.version,
            artifacts=arts,
            extra={"candidates": candidates},
        )


class FakeVideoGen:
    adapter_id = "fake_video_gen"
    version = "1.0.0"

    @classmethod
    def manifest(cls) -> AdapterManifest:
        return AdapterManifest(
            adapter_id=cls.adapter_id,
            version=cls.version,
            capability=Capability.VIDEO_GENERATION,
            supported_contract_versions=("1",),
            deterministic=True,
            aspect_ratios=("16:9", "9:16"),
            licences=LIC_MIT,  # type: ignore[arg-type]
            synthetic_output=True,
            task_queue="gpu",
            limitations="mandelbrot fixture stands in for generated footage",
        )

    def __init__(self, ctx: AdapterRunContext | None = None) -> None:
        self.ctx = ctx

    def execute(self, request: Any) -> dict[str, Any]:
        ctx = _need_ctx(self.ctx)
        prompt = json.loads(ctx.read_bytes(request.prompt_ref.artifact_id).decode("utf-8"))
        size = "640x360" if request.aspect_ratio == "16:9" else "360x640"
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "gen.mp4"
            run_ffmpeg(
                [
                    "-f",
                    "lavfi",
                    "-i",
                    _lavfi_video("gradients", min(request.duration_s, 10.0), size, 7),
                    "-c:v",
                    "libx264",
                    "-preset",
                    "veryfast",
                    "-crf",
                    "28",
                    "-pix_fmt",
                    "yuv420p",
                    str(out),
                ],
                timeout_s=180,
            )
            data = out.read_bytes()
        art = ctx.write_artifact(
            data,
            media_type="video/mp4",
            parent_ids=(request.prompt_ref.artifact_id,),
            adapter_id=self.adapter_id,
            adapter_version=self.version,
            synthetic=True,
            exact_params={
                "prompt_sha": sha256_hex(json.dumps(prompt, sort_keys=True).encode())[:16]
            },
        )
        return _result(
            request, ctx, adapter_id=self.adapter_id, version=self.version, artifacts=[art]
        )


class FakeImageGen:
    adapter_id = "fake_image_gen"
    version = "1.0.0"

    @classmethod
    def manifest(cls) -> AdapterManifest:
        return AdapterManifest(
            adapter_id=cls.adapter_id,
            version=cls.version,
            capability=Capability.IMAGE_GENERATION,
            supported_contract_versions=("1",),
            deterministic=True,
            aspect_ratios=("16:9", "9:16"),
            licences=LIC_MIT,  # type: ignore[arg-type]
            synthetic_output=True,
            task_queue="gpu",
        )

    def __init__(self, ctx: AdapterRunContext | None = None) -> None:
        self.ctx = ctx

    def execute(self, request: Any) -> dict[str, Any]:
        ctx = _need_ctx(self.ctx)
        size = "960x540" if request.aspect_ratio == "16:9" else "540x960"
        # Strong colours, and a pattern that follows from the words: FFmpeg's own random colours are
        # now and then almost one plain colour, which is an empty screen.
        words = ctx.read_bytes(request.prompt_ref.artifact_id)
        pattern = f"seed={int(sha256_hex(words)[:7], 16)}:c0=0x203060:c1=0xe0c040:c2=0xa03050"
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "image.png"
            run_ffmpeg(
                [
                    "-f",
                    "lavfi",
                    "-i",
                    f"gradients=size={size}:speed=0.02:type=linear:nb_colors=3:{pattern}",
                    "-frames:v",
                    "1",
                    str(out),
                ],
                timeout_s=60,
            )
            data = out.read_bytes()
        art = ctx.write_artifact(
            data,
            media_type="image/png",
            parent_ids=(request.prompt_ref.artifact_id,),
            adapter_id=self.adapter_id,
            adapter_version=self.version,
        )
        return _result(
            request, ctx, adapter_id=self.adapter_id, version=self.version, artifacts=[art]
        )


class FakeOwnerMediaAnalysis:
    adapter_id = "fake_owner_media_analysis"
    version = "1.0.0"

    @classmethod
    def manifest(cls) -> AdapterManifest:
        return AdapterManifest(
            adapter_id=cls.adapter_id,
            version=cls.version,
            capability=Capability.OWNER_MEDIA_ANALYSIS,
            supported_contract_versions=("1",),
            deterministic=True,
            licences=LIC_MIT,  # type: ignore[arg-type]
            synthetic_output=False,
            network=NetworkPolicy(
                allowed_hosts=(),
                redirect_policy="deny",
                data_retention="local-only",
                owner_media_leaves_machine=False,
            ),
        )

    def __init__(self, ctx: AdapterRunContext | None = None) -> None:
        self.ctx = ctx

    def execute(self, request: Any) -> dict[str, Any]:
        ctx = _need_ctx(self.ctx)
        data = ctx.read_bytes(request.media_ref.artifact_id)
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / ("media.bin" + _ext_for(request.media_ref.media_type))
            p.write_bytes(data)
            probe = ffprobe(p)
        orientation = None
        if probe.width and probe.height:
            orientation = (
                "landscape"
                if probe.width > probe.height
                else "portrait"
                if probe.height > probe.width
                else "square"
            )
        return _result(
            request,
            ctx,
            adapter_id=self.adapter_id,
            version=self.version,
            extra={
                "duration_s": probe.duration_s or None,
                "width": probe.width,
                "height": probe.height,
                "fps": probe.fps,
                "orientation": orientation,
                "face_count": None,  # real face detection is M4 (cleared components)
                "transcript_ref": None,  # owner speech transcription is M4
                "faces": "NOT_EVALUATED",  # explicit state, never a silent pass (§5.12)
            },
        )


class FakeAssetMatching:
    adapter_id = "fake_asset_matching"
    version = "1.0.0"

    @classmethod
    def manifest(cls) -> AdapterManifest:
        return AdapterManifest(
            adapter_id=cls.adapter_id,
            version=cls.version,
            capability=Capability.ASSET_MATCHING,
            supported_contract_versions=("1",),
            deterministic=True,
            licences=LIC_MIT,  # type: ignore[arg-type]
            synthetic_output=True,
        )

    def __init__(self, ctx: AdapterRunContext | None = None) -> None:
        self.ctx = ctx

    def execute(self, request: Any) -> dict[str, Any]:
        ctx = _need_ctx(self.ctx)
        script = json.loads(ctx.read_bytes(request.script_ref.artifact_id).decode("utf-8"))
        candidates = json.loads(ctx.read_bytes(request.candidates_ref.artifact_id).decode("utf-8"))
        matches: list[dict[str, Any]] = []
        words = {w.lower() for w in json.dumps(script).split()}
        for i, cand in enumerate(candidates.get("candidates", [])):
            qwords = set((cand.get("query") or "").lower().split())
            overlap = len(words & qwords)
            matches.append(
                {
                    "candidate_index": i,
                    "score": overlap / (overlap + 1),
                    "rationale": "keyword overlap v1 (fixture)",
                }
            )
        matches.sort(key=lambda m: -float(m["score"]))
        return _result(
            request,
            self.ctx,
            adapter_id=self.adapter_id,
            version=self.version,
            extra={"matches": matches, "ranking_method": request.ranking_method},
        )


class FakeGraphics:
    adapter_id = "fake_graphics"
    version = "1.0.0"

    @classmethod
    def manifest(cls) -> AdapterManifest:
        return AdapterManifest(
            adapter_id=cls.adapter_id,
            version=cls.version,
            capability=Capability.GRAPHICS,
            supported_contract_versions=("1",),
            deterministic=True,
            languages=("ur", "en"),
            aspect_ratios=("16:9", "9:16"),
            licences=LIC_MIT,  # type: ignore[arg-type]
            synthetic_output=True,
        )

    def __init__(self, ctx: AdapterRunContext | None = None) -> None:
        self.ctx = ctx

    def execute(self, request: Any) -> dict[str, Any]:
        ctx = _need_ctx(self.ctx)
        size = "960x540" if request.aspect_ratio == "16:9" else "540x960"
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "graphic.png"
            run_ffmpeg(
                [
                    "-f",
                    "lavfi",
                    "-i",
                    f"color=c=0x101820:size={size},format=rgba",
                    "-frames:v",
                    "1",
                    str(out),
                ],
                timeout_s=60,
            )
            data = out.read_bytes()
        art = ctx.write_artifact(
            data, media_type="image/png", adapter_id=self.adapter_id, adapter_version=self.version
        )
        return _result(
            request, ctx, adapter_id=self.adapter_id, version=self.version, artifacts=[art]
        )


class SrtCaptions:
    adapter_id = "srt_captions"
    version = "1.1.0"

    @classmethod
    def manifest(cls) -> AdapterManifest:
        return AdapterManifest(
            adapter_id=cls.adapter_id,
            version=cls.version,
            capability=Capability.CAPTIONS,
            supported_contract_versions=("1",),
            deterministic=True,
            languages=("ur", "en"),
            licences=LIC_MIT,  # type: ignore[arg-type]
            synthetic_output=False,
        )

    def __init__(self, ctx: AdapterRunContext | None = None) -> None:
        self.ctx = ctx

    def execute(self, request: Any) -> dict[str, Any]:
        ctx = _need_ctx(self.ctx)
        timings = json.loads(ctx.read_bytes(request.word_timings_ref.artifact_id).decode("utf-8"))
        words = timings.get("word_timings", [])
        from vp.media.captions import build_srt

        art = ctx.write_artifact(
            build_srt(words).encode("utf-8"),
            media_type="application/x-subrip",
            parent_ids=(request.word_timings_ref.artifact_id,),
            adapter_id=self.adapter_id,
            adapter_version=self.version,
        )
        return _result(
            request, ctx, adapter_id=self.adapter_id, version=self.version, artifacts=[art]
        )


class FakeCaptions(SrtCaptions):
    adapter_id = "fake_captions"

    @classmethod
    def manifest(cls) -> AdapterManifest:
        m = super().manifest()
        return m.model_copy(update={"adapter_id": cls.adapter_id, "synthetic_output": True})


class FakeMusic:
    adapter_id = "fake_music"
    version = "1.0.0"

    @classmethod
    def manifest(cls) -> AdapterManifest:
        return AdapterManifest(
            adapter_id=cls.adapter_id,
            version=cls.version,
            capability=Capability.MUSIC,
            supported_contract_versions=("1",),
            deterministic=True,
            licences=LIC_MIT,  # type: ignore[arg-type]
            synthetic_output=True,
            limitations="synthesized chord bed — royalty-free by construction (fixture)",
        )

    def __init__(self, ctx: AdapterRunContext | None = None) -> None:
        self.ctx = ctx

    def execute(self, request: Any) -> dict[str, Any]:
        ctx = _need_ctx(self.ctx)
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "music.wav"
            dur = min(request.duration_s, 3600.0)
            run_ffmpeg(
                [
                    "-f",
                    "lavfi",
                    "-i",
                    f"sine=frequency=220:duration={dur:.3f}:sample_rate=48000",
                    "-f",
                    "lavfi",
                    "-i",
                    f"sine=frequency=277:duration={dur:.3f}:sample_rate=48000",
                    "-f",
                    "lavfi",
                    "-i",
                    f"sine=frequency=330:duration={dur:.3f}:sample_rate=48000",
                    "-filter_complex",
                    "[0:a][1:a][2:a]amix=inputs=3:normalize=1,tremolo=f=0.5:d=0.3,volume=0.5",
                    "-ac",
                    "2",
                    str(out),
                ],
                timeout_s=180,
            )
            data = out.read_bytes()
        art = ctx.write_artifact(
            data, media_type="audio/wav", adapter_id=self.adapter_id, adapter_version=self.version
        )
        return _result(
            request, ctx, adapter_id=self.adapter_id, version=self.version, artifacts=[art]
        )


class FakeSfx:
    adapter_id = "fake_sfx"
    version = "1.0.0"

    @classmethod
    def manifest(cls) -> AdapterManifest:
        return AdapterManifest(
            adapter_id=cls.adapter_id,
            version=cls.version,
            capability=Capability.SFX,
            supported_contract_versions=("1",),
            deterministic=True,
            licences=LIC_MIT,  # type: ignore[arg-type]
            synthetic_output=True,
        )

    def __init__(self, ctx: AdapterRunContext | None = None) -> None:
        self.ctx = ctx

    def execute(self, request: Any) -> dict[str, Any]:
        ctx = _need_ctx(self.ctx)
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "sfx.wav"
            run_ffmpeg(
                [
                    "-f",
                    "lavfi",
                    "-i",
                    "aevalsrc='sin(2*PI*(400+1200*t))*exp(-6*t)':d=0.6:s=48000",
                    "-af",
                    "volume=0.6",
                    "-ac",
                    "2",
                    str(out),
                ],
                timeout_s=60,
            )
            data = out.read_bytes()
        art = ctx.write_artifact(
            data, media_type="audio/wav", adapter_id=self.adapter_id, adapter_version=self.version
        )
        return _result(
            request, ctx, adapter_id=self.adapter_id, version=self.version, artifacts=[art]
        )


class FakeAnimatic:
    adapter_id = "fake_animatic"
    version = "1.0.0"

    @classmethod
    def manifest(cls) -> AdapterManifest:
        return AdapterManifest(
            adapter_id=cls.adapter_id,
            version=cls.version,
            capability=Capability.PLANNING_PREVIEW,
            supported_contract_versions=("1",),
            deterministic=True,
            licences=LIC_MIT,  # type: ignore[arg-type]
            synthetic_output=True,
        )

    def __init__(self, ctx: AdapterRunContext | None = None) -> None:
        self.ctx = ctx

    def execute(self, request: Any) -> dict[str, Any]:
        ctx = _need_ctx(self.ctx)
        plan = json.loads(ctx.read_bytes(request.edit_plan_ref.artifact_id).decode("utf-8"))
        storyboard = {
            "scenes": [
                {
                    "scene_id": s["scene_id"],
                    "target_duration_s": s["target_duration_s"],
                    "source": s["source_policy"]["primary"],
                }
                for s in plan.get("scenes", [])
            ],
            "note": "JSON storyboard; rendered animatic is M3",
        }
        art = ctx.write_artifact(
            json.dumps(storyboard, indent=2).encode("utf-8"),
            media_type="application/json",
            parent_ids=(request.edit_plan_ref.artifact_id,),
            adapter_id=self.adapter_id,
            adapter_version=self.version,
        )
        return _result(
            request, ctx, adapter_id=self.adapter_id, version=self.version, artifacts=[art]
        )


def _ext_for(media_type: str) -> str:
    return {
        "video/mp4": ".mp4",
        "image/png": ".png",
        "image/jpeg": ".jpg",
        "image/webp": ".webp",
        "audio/wav": ".wav",
        "audio/mpeg": ".mp3",
        "audio/mp3": ".mp3",
    }.get(media_type, ".bin")
