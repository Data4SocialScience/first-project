"""Avatar adapter template and mock external implementation (brief §5.6, §9 M5).

The owner develops avatar models separately. This module provides:
1. AvatarAdapterTemplate: reference base class for integrating external avatar
   services (hosted API, local model, or remote-GPU pod).
2. MockExternalAvatarAdapter: a concrete, configuration-pluggable mock adapter
   used for contract testing, continuity group validation, and benchmark evaluation.
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Any

from vp.adapters.context import AdapterRunContext
from vp.adapters.manifest import (
    AdapterManifest,
    LicenceInfo,
    NetworkPolicy,
    ProviderIdentity,
)
from vp.contracts.base import ArtifactRef, Capability
from vp.contracts.capabilities import AvatarRequest, AvatarResult
from vp.failures import FailureType, PipelineFailure
from vp.hashing import sha256_hex
from vp.media.ffmpeg import run_ffmpeg

LIC_MIT = LicenceInfo(
    code="MIT",
    commercial_use_status="cleared",
)


def _need_ctx(ctx: AdapterRunContext | None) -> AdapterRunContext:
    if ctx is None:
        raise PipelineFailure(
            FailureType.INTEGRITY_FAILED, "avatar adapter requires execution context"
        )
    return ctx


class AvatarAdapterTemplate:
    """Base template for authoring external or remote-GPU avatar adapters."""

    adapter_id = "avatar_template"
    version = "1.0.0"
    capability = Capability.AVATAR
    allowed_hosts: tuple[str, ...] = ()
    required_secrets: tuple[str, ...] = ()
    owner_media_leaves_machine: bool = True

    @classmethod
    def manifest(cls) -> AdapterManifest:
        return AdapterManifest(
            adapter_id=cls.adapter_id,
            version=cls.version,
            capability=cls.capability,
            supported_contract_versions=("1",),
            deterministic=False,
            languages=("ur", "en"),
            aspect_ratios=("16:9", "9:16"),
            licences=LIC_MIT,
            network=NetworkPolicy(
                allowed_hosts=cls.allowed_hosts,
                redirect_policy="same_host",
                data_retention="ephemeral; deleted after fetch",
                owner_media_leaves_machine=cls.owner_media_leaves_machine,
            ),
            provider=ProviderIdentity(
                provider_id=cls.adapter_id,
                model_id=None,
                revision_resolution="pinned",
            ),
            required_secrets=cls.required_secrets,
            synthetic_output=True,
            limitations="template adapter; requires remote engine or local model plugin",
        )

    def __init__(self, ctx: AdapterRunContext | None = None) -> None:
        self.ctx = ctx

    def execute(self, request: Any) -> dict[str, Any]:
        """Subclasses implement external inference, alignment calculation, and artifact creation."""
        raise NotImplementedError("Subclasses must implement execute()")


class MockExternalAvatarAdapter(AvatarAdapterTemplate):
    """Concrete mock avatar adapter for M5 contract testing and benchmarking.

    Plugs in by configuration alone without touching core pipeline or timeline logic.
    """

    adapter_id = "mock_external_avatar"
    version = "1.0.0"
    allowed_hosts = ("mock.avatar.local",)
    owner_media_leaves_machine = True

    @classmethod
    def manifest(cls) -> AdapterManifest:
        m = super().manifest()
        return m.model_copy(
            update={
                "adapter_id": cls.adapter_id,
                "version": cls.version,
                "deterministic": True,
                "limitations": "mock avatar: renders synthetic talking-head video with continuity metadata",
            }
        )

    def execute(self, request: Any) -> dict[str, Any]:
        ctx = _need_ctx(self.ctx)

        req: AvatarRequest = (
            request if isinstance(request, AvatarRequest) else AvatarRequest.model_validate(request)
        )

        # Unpack input audio artifact
        audio_bytes = ctx.read_bytes(req.narration_ref.artifact_id)
        duration_s = req.duration_s
        is_vertical = req.aspect_ratio == "9:16"
        width, height = (540, 960) if is_vertical else (960, 540)

        # Continuity group tracking: verify continuity group is specified (§5.6)
        if not req.continuity_group:
            raise PipelineFailure(
                FailureType.INTEGRITY_FAILED,
                "AvatarRequest must specify a continuity_group (§5.6)",
            )

        with tempfile.TemporaryDirectory() as td:
            out_mp4 = Path(td) / "mock_avatar.mp4"
            audio_tmp = Path(td) / "input.wav"
            audio_tmp.write_bytes(audio_bytes if audio_bytes else b"\x00" * 44)

            clean_ratio = req.aspect_ratio.replace(":", "x")
            clean_grp = req.continuity_group.replace(":", "_").replace("'", "")
            label = f"Avatar [{clean_grp}] ({clean_ratio})"
            run_ffmpeg(
                [
                    "-f",
                    "lavfi",
                    "-i",
                    f"testsrc=size={width}x{height}:rate=30:duration={duration_s:.3f}",
                    "-vf",
                    f"drawtext=text='{label}':fontcolor=white:fontsize=24:x=(w-text_w)/2:y=(h-text_h)/2",
                    "-c:v",
                    "libx264",
                    "-preset",
                    "ultrafast",
                    "-pix_fmt",
                    "yuv420p",
                    str(out_mp4),
                ],
                timeout_s=120,
            )

            video_data = out_mp4.read_bytes()

        video_art = ctx.write_artifact(
            video_data,
            media_type="video/mp4",
            parent_ids=(req.narration_ref.artifact_id, req.timing_map_ref.artifact_id),
            adapter_id=self.adapter_id,
            adapter_version=self.version,
            exact_params={
                "continuity_group": req.continuity_group,
                "aspect_ratio": req.aspect_ratio,
                "duration_s": duration_s,
            },
        )

        art_ref = ArtifactRef.model_validate(video_art)
        material = json.dumps(req.model_dump(mode="json"), sort_keys=True).encode("utf-8")
        req_id = f"req_{sha256_hex(material)[:12]}"

        result = AvatarResult(
            request_id=req_id,
            adapter_id=self.adapter_id,
            adapter_version=self.version,
            artifacts=(art_ref,),
            video=art_ref,
            returned_audio=req.narration_ref,
            native_width=width,
            native_height=height,
            native_fps=30.0,
            codec="h264",
            audio_alignment_offset_s=0.0,
            watermark="absent",
            licence_status="cleared",
        )
        return result.model_dump(mode="json")
