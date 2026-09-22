"""Owner media library and pinned-insert requests (brief §5.8).

The owner must be able to insert their own photos and clips at chosen points.
Every item carries a rights record; analysis covers duration, resolution, FPS,
orientation, faces and (video) transcript. Inserts attach to durable anchors;
a conflict blocks for human review and is never resolved silently.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from vp.domain.timeline import (
    Anchor,
    InsertTreatment,
    SceneAnchor,
    ScriptSegmentAnchor,
    SemanticAnchor,
    TimecodeAnchor,
)
from vp.ids import new_id


class OwnerMediaItem(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    item_id: str = Field(default_factory=lambda: new_id("om"))
    tenant_id: str
    kind: Literal["photo", "video"]
    rights_record_id: str  # must exist before use (§5.16)
    analysis: dict[str, Any] = Field(default_factory=dict)
    # analysis keys: duration_s, width, height, fps, orientation, face_count, transcript_ref


class InsertConflict(BaseModel):
    """Raised/persisted when an anchor can no longer be satisfied (§5.8)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    insert_id: str
    reason: str
    blocked_stage: str


def validate_anchor(
    anchor: Anchor, *, segment_ids: set[str], scene_ids: set[str], narration_frozen: bool
) -> str | None:
    """Return a conflict reason when the anchor cannot resolve, else None.

    Resolution order: script_segment → scene → semantic (human-confirmed) →
    timecode (only after narration timings are frozen).
    """
    if isinstance(anchor, ScriptSegmentAnchor):
        return None if anchor.segment_id in segment_ids else f"segment {anchor.segment_id} missing"
    if isinstance(anchor, SceneAnchor):
        return None if anchor.scene_id in scene_ids else f"scene {anchor.scene_id} missing"
    if isinstance(anchor, SemanticAnchor):
        return None if anchor.confirmed_by_human else "semantic anchor not human-confirmed"
    if isinstance(anchor, TimecodeAnchor):
        return None if narration_frozen else "timecode anchor used before narration frozen"
    raise ValueError(f"unknown anchor kind {getattr(anchor, 'kind', anchor)}")


def insert_request(anchor: Anchor, treatment: InsertTreatment | None = None) -> dict[str, Any]:
    """Convenience factory used by the CLI for owner insert requests."""
    return {
        "insert_id": new_id("ins"),
        "anchor": anchor.model_dump(mode="json"),
        "treatment": (treatment or InsertTreatment()).model_dump(mode="json"),
    }
