"""Edit plan schema (brief §5.13).

Editing is a first-class capability: the edit planner produces the edit plan
(data describing every editing decision); a deterministic compiler turns the
edit plan into the timeline. If an LLM contributes to the plan, its output is
schema-validated and constrained by the style profile's rules — it never
writes the timeline directly.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from vp.domain.timeline import Anchor, InsertTreatment
from vp.hashing import canonical_hash

EDIT_PLAN_SCHEMA_VERSION = "1"


class SourcePolicy(BaseModel):
    """Visual source policy per scene (§5.7), with ordered fallbacks."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    primary: Literal[
        "avatar", "stock", "generated_video", "generated_image", "owner_media", "graphics"
    ]
    fallbacks: tuple[str, ...] = ()
    gen_footage_s: float = Field(default=0.0, ge=0)  # AI footage seconds this scene consumes


class PlannedScene(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    scene_id: str
    script_segment_ids: tuple[str, ...] = ()
    continuity_group: str = ""
    target_duration_s: float = Field(gt=0)
    source_policy: SourcePolicy
    emphasis_points: tuple[float, ...] = ()  # scene-local times for punch-ins / SFX
    graphics: tuple[dict[str, Any], ...] = ()  # titles/callouts planned for this scene


class OwnerInsertPlan(BaseModel):
    """Owner insert as planned by the edit planner; anchors survive re-timing."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    insert_id: str
    anchor: Anchor
    media: Any  # ArtifactRef (kept Any to avoid import cycle in docs; validated)
    treatment: InsertTreatment


class CaptionPlan(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    mode: Literal["sidecar", "burned"] = "sidecar"
    language: str = "en"
    animation: str = "word_highlight"


class AudioPlan(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    music_bed: str | None = None
    ducking_db: float = Field(default=-12.0, le=0.0)
    sfx_at_emphasis: bool = True
    loudness_lufs: float = -14.0
    true_peak_dbtp: float = -1.0


class EditPlan(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = EDIT_PLAN_SCHEMA_VERSION
    plan_id: str
    job_id: str
    tenant_id: str
    script_ref: Any  # ArtifactRef
    style_profile_name: str
    style_profile_hash: str
    format: Literal["long_form", "shorts"] = "long_form"
    scenes: tuple[PlannedScene, ...] = Field(min_length=1)
    owner_inserts: tuple[OwnerInsertPlan, ...] = ()
    captions: CaptionPlan = CaptionPlan()
    audio: AudioPlan = AudioPlan()

    @model_validator(mode="after")
    def _validate(self) -> EditPlan:
        scene_ids = [s.scene_id for s in self.scenes]
        if len(scene_ids) != len(set(scene_ids)):
            raise ValueError("duplicate scene_ids in edit plan")
        insert_ids = [p.insert_id for p in self.owner_inserts]
        if len(insert_ids) != len(set(insert_ids)):
            raise ValueError("duplicate insert ids in edit plan")
        all_segments = {seg for s in self.scenes for seg in s.script_segment_ids}
        for seg in all_segments:
            covering = [s.scene_id for s in self.scenes if seg in s.script_segment_ids]
            if len(covering) > 1:
                raise ValueError(f"script segment {seg} claimed by scenes {covering}")
        return self


def edit_plan_hash(plan: EditPlan) -> str:
    return canonical_hash(plan)
