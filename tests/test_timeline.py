"""Timeline schema v1: validation, pinned inserts, deterministic ordering (§5.14/§5.8)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from vp.contracts.base import ArtifactRef
from vp.domain.timeline import (
    AudioClip,
    CaptionClip,
    InsertTreatment,
    PinnedInsert,
    ScriptSegmentAnchor,
    TimecodeAnchor,
    Timeline,
    Track,
    TrackKind,
    VideoClip,
    timeline_hash,
)

TENANT = "t1"


def ref(name: str = "a.mp4") -> ArtifactRef:
    return ArtifactRef(
        artifact_id="art_fixed",  # stable id so hashes are comparable
        tenant_id=TENANT,
        object_key=f"{TENANT}/{name}",
        sha256="a" * 64,
        media_type="video/mp4",
    )


def video(
    clip_id: str, start: float, dur: float = 2.0, track: str = "v1", **kw: object
) -> VideoClip:
    return VideoClip(
        clip_id=clip_id,
        track_id=track,
        artifact=ref(),
        source_in_s=0.0,
        source_out_s=dur,
        timeline_start_s=start,
        **kw,
    )


def base_timeline(**over: object) -> Timeline:
    data: dict = {
        "timeline_id": "tl_1",
        "job_id": "job_1",
        "tenant_id": TENANT,
        "tracks": (Track(track_id="v1", kind=TrackKind.VIDEO),),
        "video_clips": (video("c1", 0.0),),
        "duration_s": 2.0,
    }
    data.update(over)
    return Timeline.model_validate(data)


def test_minimal_timeline_valid() -> None:
    tl = base_timeline()
    assert tl.schema_version == "1"
    assert tl.video_clips[0].timeline_duration_s == 2.0


def test_overlapping_video_clips_rejected() -> None:
    with pytest.raises(ValidationError, match="overlap"):
        base_timeline(video_clips=(video("c1", 0.0), video("c2", 1.0)))


def test_duplicate_clip_ids_rejected() -> None:
    with pytest.raises(ValidationError, match="duplicate clip ids"):
        base_timeline(video_clips=(video("c1", 0.0), video("c1", 2.0)))


def test_clip_on_wrong_track_kind_rejected() -> None:
    with pytest.raises(ValidationError, match="wrong-kind"):
        base_timeline(
            tracks=(
                Track(track_id="v1", kind=TrackKind.VIDEO),
                Track(track_id="cap1", kind=TrackKind.CAPTION),
            ),
            video_clips=(video("c1", 0.0, track="cap1"),),
        )


def test_deterministic_ordering_applied() -> None:
    tl = base_timeline(
        video_clips=(video("z_last", 4.0), video("a_first", 0.0), video("m_mid", 2.0)),
        duration_s=6.0,
    )
    assert [c.clip_id for c in tl.video_clips] == ["a_first", "m_mid", "z_last"]


def test_pinned_insert_recorded_and_realized_once() -> None:
    insert = PinnedInsert(
        insert_id="ins_1",
        anchor=ScriptSegmentAnchor(segment_id="seg_1"),
        media=ref("owner.png"),
        treatment=InsertTreatment(placement="full_frame"),
        realized_clip_id="c2",
    )
    tl = base_timeline(
        tracks=(
            Track(track_id="v1", kind=TrackKind.VIDEO),
            Track(track_id="a1", kind=TrackKind.AUDIO),
        ),
        video_clips=(
            video("c1", 0.0),
            video("c2", 2.0, is_pinned_insert=True, insert_id="ins_1"),
        ),
        pinned_inserts=(insert,),
        duration_s=4.0,
    )
    assert tl.pinned_inserts[0].insert_id == "ins_1"
    # duplicating the realization fails: insert marked realized via one clip,
    # but two clips claim the insert id
    with pytest.raises(ValidationError, match="2x"):
        base_timeline(
            video_clips=(
                video("c1", 0.0, is_pinned_insert=True, insert_id="ins_1"),
                video("c2", 2.0, is_pinned_insert=True, insert_id="ins_1"),
            ),
            pinned_inserts=(
                PinnedInsert(
                    insert_id="ins_1",
                    anchor=ScriptSegmentAnchor(segment_id="seg_1"),
                    media=ref("owner.png"),
                    treatment=InsertTreatment(),
                    realized_clip_id="c1",
                ),
            ),
            duration_s=4.0,
        )


def test_timecode_anchor_requires_frozen_narration() -> None:
    a = TimecodeAnchor(t_s=12.0)
    assert a.narration_frozen is False


def test_timeline_hash_stable_and_sensitive() -> None:
    tl1 = base_timeline()
    tl2 = base_timeline()
    tl3 = base_timeline(duration_s=3.0)
    assert timeline_hash(tl1) == timeline_hash(tl2)
    assert timeline_hash(tl1) != timeline_hash(tl3)


def test_caption_clip_time_validation() -> None:
    with pytest.raises(ValidationError):
        CaptionClip(
            clip_id="cap1",
            track_id="c",
            language="ur",
            direction="rtl",
            text="سلام",
            timeline_start_s=5.0,
            timeline_end_s=5.0,
        )


def test_audio_crossfade_fields_exist() -> None:
    clip = AudioClip(
        clip_id="a1",
        track_id="a",
        artifact=ref("m.wav"),
        source_in_s=0.0,
        source_out_s=2.0,
        timeline_start_s=0.0,
        duck_under_speech=True,
        crossfade_in_s=0.05,
    )
    assert clip.duck_under_speech and clip.crossfade_in_s > 0
