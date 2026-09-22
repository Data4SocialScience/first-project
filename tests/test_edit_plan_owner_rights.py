"""Edit plan, owner media anchors, rights fail-closed hooks (§5.13/§5.8/§5.16)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from vp.contracts.base import ArtifactRef
from vp.domain.edit_plan import EditPlan, PlannedScene, SourcePolicy
from vp.domain.owner_media import OwnerMediaItem, validate_anchor
from vp.domain.rights import ConsentStatus, RightsKind, RightsRecord
from vp.domain.timeline import (
    InsertTreatment,
    PinnedInsert,
    SceneAnchor,
    ScriptSegmentAnchor,
    SemanticAnchor,
    TimecodeAnchor,
)


def _ref() -> ArtifactRef:
    return ArtifactRef(
        tenant_id="t1", object_key="t1/x.json", sha256="a" * 64, media_type="application/json"
    )


def plan(**over: object) -> EditPlan:
    data: dict = {
        "plan_id": "plan_1",
        "job_id": "job_1",
        "tenant_id": "t1",
        "script_ref": _ref(),
        "style_profile_name": "fast_explainer",
        "style_profile_hash": "h" * 64,
        "scenes": (
            PlannedScene(
                scene_id="sc_1",
                script_segment_ids=("seg_1",),
                target_duration_s=30.0,
                source_policy=SourcePolicy(primary="stock", fallbacks=("generated_image",)),
            ),
        ),
    }
    data.update(over)
    return EditPlan.model_validate(data)


def test_edit_plan_valid() -> None:
    p = plan()
    assert p.scenes[0].source_policy.fallbacks == ("generated_image",)


def test_edit_plan_duplicate_scenes_rejected() -> None:
    with pytest.raises(ValidationError, match="duplicate scene_ids"):
        plan(
            scenes=(
                PlannedScene(
                    scene_id="sc_1",
                    target_duration_s=1.0,
                    source_policy=SourcePolicy(primary="stock"),
                ),
            )
            * 2
        )


def test_segment_claimed_by_two_scenes_rejected() -> None:
    scenes = (
        PlannedScene(
            scene_id="s1",
            script_segment_ids=("seg_1",),
            target_duration_s=1.0,
            source_policy=SourcePolicy(primary="stock"),
        ),
        PlannedScene(
            scene_id="s2",
            script_segment_ids=("seg_1",),
            target_duration_s=1.0,
            source_policy=SourcePolicy(primary="stock"),
        ),
    )
    with pytest.raises(ValidationError, match="claimed by scenes"):
        plan(scenes=scenes)


# --- anchors (§5.8) -----------------------------------------------------------


def test_anchor_resolution_order() -> None:
    segments = {"seg_1"}
    scenes = {"sc_1"}
    assert (
        validate_anchor(
            ScriptSegmentAnchor(segment_id="seg_1"),
            segment_ids=segments,
            scene_ids=scenes,
            narration_frozen=False,
        )
        is None
    )
    assert (
        validate_anchor(
            ScriptSegmentAnchor(segment_id="seg_x"),
            segment_ids=segments,
            scene_ids=scenes,
            narration_frozen=False,
        )
        is not None
    )
    assert (
        validate_anchor(
            SceneAnchor(scene_id="sc_1"),
            segment_ids=segments,
            scene_ids=scenes,
            narration_frozen=False,
        )
        is None
    )
    # semantic requires human confirmation
    assert (
        validate_anchor(
            SemanticAnchor(description="the moment we talk about X"),
            segment_ids=segments,
            scene_ids=scenes,
            narration_frozen=False,
        )
        == "semantic anchor not human-confirmed"
    )
    assert (
        validate_anchor(
            SemanticAnchor(description="x", confirmed_by_human=True),
            segment_ids=segments,
            scene_ids=scenes,
            narration_frozen=False,
        )
        is None
    )
    # timecode only after narration frozen
    assert (
        validate_anchor(
            TimecodeAnchor(t_s=5.0), segment_ids=segments, scene_ids=scenes, narration_frozen=False
        )
        == "timecode anchor used before narration frozen"
    )
    assert (
        validate_anchor(
            TimecodeAnchor(t_s=5.0, narration_frozen=True),
            segment_ids=segments,
            scene_ids=scenes,
            narration_frozen=True,
        )
        is None
    )


def test_owner_media_item_requires_rights_record() -> None:
    item = OwnerMediaItem(tenant_id="t1", kind="photo", rights_record_id="rgt_1")
    assert item.kind == "photo"
    with pytest.raises(ValidationError):
        OwnerMediaItem(tenant_id="t1", kind="hologram", rights_record_id="rgt_1")


def test_pinned_insert_anchors_are_durable_ids() -> None:
    p = PinnedInsert(
        insert_id="ins_1",
        anchor=ScriptSegmentAnchor(segment_id="seg_1"),
        media=_ref(),
        treatment=InsertTreatment(placement="pip", fit="blur_fill"),
    )
    d = p.model_dump(mode="json")
    assert d["anchor"]["segment_id"] == "seg_1"  # literal text never the anchor


# --- rights (§5.16) ------------------------------------------------------------


def test_rights_fail_closed() -> None:
    fixture = RightsRecord(tenant_id="t1", kind=RightsKind.OWNER_MEDIA)
    assert fixture.synthetic_fixture is True
    assert fixture.allows_publish() is False  # synthetic default never publishes

    authorized = RightsRecord(
        tenant_id="t1",
        kind=RightsKind.OWNER_MEDIA,
        consent=ConsentStatus.GRANTED,
        commercial_use_cleared=True,
        synthetic_fixture=False,
    )
    assert authorized.allows_publish() is True

    denied_consent = authorized.model_copy(update={"consent": ConsentStatus.PENDING})
    assert denied_consent.allows_publish() is False

    uncleared = authorized.model_copy(update={"commercial_use_cleared": False})
    assert uncleared.allows_publish() is False
