"""Builtin offline adapters exposed through the `vp.adapters` entry-point group.

Third-party adapters use the same mechanism with zero core edits (§5.4).
"""

from __future__ import annotations

from typing import Any

from vp.adapters.builtins.edit_adapters import EditPlanCompiler, EditPlanner, FakeEditPlanner, FakeReframing
from vp.adapters.builtins.media_adapters import (
    FakeAnimatic,
    FakeAssetMatching,
    FakeCaptions,
    FakeGraphics,
    FakeImageGen,
    FakeMusic,
    FakeOwnerMediaAnalysis,
    FakeSfx,
    FakeStock,
    FakeVideoGen,
    FakeVoice,
    PlaceholderAvatar,
    SrtCaptions,
)
from vp.adapters.builtins.music_library import MusicLibrary
from vp.adapters.builtins.render_adapters import (
    DryRunPublisher,
    EditQCChecker,
    FakeDeliveryVerification,
    FakeMetadata,
    FFmpegRenderer,
    FFMpegTechnicalQC,
    PolicyChecker,
    RetentionService,
)
from vp.adapters.builtins.text_adapters import (
    BriefNormalizer,
    FakeBrief,
    FakeEvidenceReview,
    FakeResearch,
    FakeScript,
    FakeScriptReview,
    FakeShotPlanner,
)

from vp.adapters.supplied_narration import SuppliedScript, SuppliedVoice

BUILTIN_ADAPTERS: dict[str, type[Any]] = {
    "fake_research": FakeResearch,
    "fake_evidence_review": FakeEvidenceReview,
    "fake_brief": FakeBrief,
    "brief_normalizer": BriefNormalizer,
    "fake_script": FakeScript,
    "fake_script_review": FakeScriptReview,
    "fake_shot_planner": FakeShotPlanner,
    "fake_animatic": FakeAnimatic,
    "fake_voice": FakeVoice,
    "supplied_script": SuppliedScript,
    "supplied_voice": SuppliedVoice,
    "placeholder_avatar": PlaceholderAvatar,
    "fake_stock": FakeStock,
    "fake_video_gen": FakeVideoGen,
    "fake_image_gen": FakeImageGen,
    "fake_owner_media_analysis": FakeOwnerMediaAnalysis,
    "fake_asset_matching": FakeAssetMatching,
    "fake_graphics": FakeGraphics,
    "fake_captions": FakeCaptions,
    "srt_captions": SrtCaptions,
    "fake_music": FakeMusic,
    "music_library": MusicLibrary,
    "fake_sfx": FakeSfx,
    "fake_edit_planner": FakeEditPlanner,
    "edit_planner": EditPlanner,
    "fake_reframing": FakeReframing,
    "edit_plan_compiler": EditPlanCompiler,
    "ffmpeg_renderer": FFmpegRenderer,
    "ffmpeg_technical_qc": FFMpegTechnicalQC,
    "edit_qc_checker": EditQCChecker,
    "policy_checker": PolicyChecker,
    "fake_metadata": FakeMetadata,
    "dry_run_publisher": DryRunPublisher,
    "fake_delivery_verification": FakeDeliveryVerification,
    "retention_service": RetentionService,
}

__all__ = ["BUILTIN_ADAPTERS", "BriefNormalizer", "EditPlanner", "SrtCaptions"]

