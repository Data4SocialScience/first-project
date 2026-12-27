"""Derive a presenter-over-footage edit on the canonical narration clock."""

from vp.contracts.base import ArtifactRef
from vp.domain.timeline import CropFit, Timeline, Track, TrackKind, VideoClip


def presenter_top(timeline: Timeline, presenter: ArtifactRef) -> Timeline:
    if timeline.pinned_inserts:
        raise ValueError("Presenter-top layout does not support pinned inserts yet")
    if not timeline.video_clips or any(
        c.visual_intent.get("narration_aligned") or c.artifact.sha256 == presenter.sha256
        for c in timeline.video_clips
    ):
        raise ValueError("Presenter-top layout requires a stock-only bottom timeline")
    cursor = 0.0
    for clip in sorted(timeline.video_clips, key=lambda c: c.timeline_start_s):
        if clip.timeline_start_s > cursor + 1 / timeline.fps:
            raise ValueError("Stock footage must cover the full narration without gaps")
        cursor = max(cursor, clip.timeline_start_s + clip.timeline_duration_s)
    if cursor < timeline.duration_s - 1 / timeline.fps:
        raise ValueError("Stock footage must cover the full narration without gaps")
    if any(t.track_id == "V_presenter" for t in timeline.tracks):
        raise ValueError("Presenter track already exists")
    top = VideoClip(
        clip_id="portrait_presenter",
        track_id="V_presenter",
        artifact=presenter,
        source_in_s=0,
        source_out_s=timeline.duration_s,
        timeline_start_s=0,
        panel="top",
        crop_fit=CropFit(mode="contain"),
        visual_intent={"narration_aligned": True},
    )
    data = timeline.model_dump(mode="json")
    data.update(width=1080, height=1920, aspect_ratio="9:16")
    data["tracks"].append(
        Track(track_id="V_presenter", kind=TrackKind.VIDEO).model_dump(mode="json")
    )
    data["video_clips"] = [
        c.model_copy(update={"panel": "bottom", "window": None}).model_dump(mode="json")
        for c in timeline.video_clips
    ] + [top.model_dump(mode="json")]
    for caption in data["caption_clips"]:
        caption["position"] = "lower_third"
        caption["font_size_px"] = max(96, caption["font_size_px"])
    return Timeline.model_validate(data)
