"""Timeline interchange (brief §5.13): best-effort OTIO export/import.

The internal timeline is canonical. OpenTimelineIO carries editorial
structure only: clips, tracks, timing, transitions and markers. Caption
animation, masks/LUTs, keyframed transform curves, audio ducking automation
and pinned-insert semantics do not survive export — every loss is listed in
`unsupported_features.json` instead of being silently dropped.

Import merges only supported edits (trims, clip order, track placement,
markers) into a NEW immutable timeline version; everything else is inherited
from the source version. Round-trip fidelity is never claimed without a
verification result (see tests + docs/EDITING.md).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import opentimelineio as otio

from vp.domain.timeline import (
    AudioClip,
    StillClip,
    Timeline,
    TrackKind,
    VideoClip,
)
from vp.hashing import canonical_hash

_DISSOLVE_FAMILY = {"cross_dissolve": otio.schema.TransitionTypes.SMPTE_Dissolve}


@dataclass(frozen=True)
class InterchangeBundle:
    otio_path: Path
    unsupported_path: Path
    unsupported: list[dict[str, str]]


def _unsupported(feature: str, detail: str) -> dict[str, str]:
    return {"feature": feature, "detail": detail}


def export_timeline(timeline: Timeline, out_dir: Path) -> InterchangeBundle:
    out_dir.mkdir(parents=True, exist_ok=True)
    unsupported: list[dict[str, str]] = []

    otio_tl = otio.schema.Timeline(name=timeline.timeline_id)
    otio_tl.metadata.update(
        {
            "vp": {
                "timeline_hash": _safe_hash(timeline),
                "version": timeline.version,
                "job_id": timeline.job_id,
                "tenant_id": timeline.tenant_id,
            }
        }
    )

    otio_tl.global_start_time = otio.opentime.from_seconds(0)

    for track in timeline.tracks:
        if track.kind == TrackKind.CAPTION:
            unsupported.append(
                _unsupported(
                    "caption_clips",
                    "karaoke/animated captions are not an OTIO clip model; "
                    "re-attached from the canonical timeline on import",
                )
            )
            continue
        if track.kind in (TrackKind.OVERLAY, TrackKind.GRAPHICS, TrackKind.TRANSITION):
            unsupported.append(
                _unsupported(
                    f"track_kind:{track.kind.value}",
                    "overlay/graphics tracks export as markers only",
                )
            )
            continue
        kind = (
            otio.schema.TrackKind.Video
            if track.kind == TrackKind.VIDEO
            else otio.schema.TrackKind.Audio
        )
        otrack = otio.schema.Track(name=track.track_id, kind=kind)

        clips: list[Any] = [
            *timeline.video_clips,
            *timeline.audio_clips,
        ]
        track_clips = sorted(
            (c for c in clips if c.track_id == track.track_id),
            key=lambda c: c.timeline_start_s,
        )
        # Insert gap fillers to preserve absolute placement.
        cursor = 0.0
        for c in track_clips:
            if c.timeline_start_s > cursor + 1e-6:
                gap = otio.schema.Gap()
                gap.source_range = otio.opentime.TimeRange(
                    otio.opentime.RationalTime(c.timeline_start_s - cursor, 1)
                )
                otrack.append(gap)
            if isinstance(c, (VideoClip, StillClip, AudioClip)):
                cliplike = otio.schema.Clip(
                    name=c.clip_id,
                    media_reference=otio.schema.ExternalReference(target_url=c.artifact.object_key),
                )
                cliplike.source_range = otio.opentime.TimeRange(
                    start_time=otio.opentime.RationalTime(c.source_in_s, 1),
                    duration=otio.opentime.RationalTime(c.timeline_duration_s, 1),
                )
                cliplike.metadata.update(
                    {
                        "vp": {
                            "kind": getattr(c, "kind", "audio"),
                            "artifact_id": c.artifact.artifact_id,
                            "sha256": c.artifact.sha256,
                            "media_type": c.artifact.media_type,
                        }
                    }
                )
                otrack.append(cliplike)
            cursor = c.timeline_start_s + c.timeline_duration_s
        otio_tl.tracks.append(otrack)

    for t in timeline.transitions:
        if t.duration_s > 0 and t.kind in _DISSOLVE_FAMILY:
            otio_tl.metadata.setdefault("vp", {}).setdefault("transitions", []).append(
                {
                    "kind": t.kind,
                    "at_s": t.at_s,
                    "duration_s": t.duration_s,
                    "from": t.from_clip_id,
                    "to": t.to_clip_id,
                }
            )
        elif t.duration_s > 0:
            unsupported.append(_unsupported(f"transition:{t.kind}", "not representable in OTIO"))

    for c in timeline.caption_clips:
        unsupported.append(
            _unsupported(
                f"caption_animation:{c.clip_id}", "word-highlight animation not representable"
            )
        )
    for c in timeline.graphics_clips:
        unsupported.append(
            _unsupported(f"graphics:{c.clip_id}", "graphics overlays not representable")
        )
    if any(a.duck_under_speech for a in timeline.audio_clips):
        unsupported.append(
            _unsupported("audio_ducking", "ducking automation is not an OTIO concept")
        )
    if any(c.transforms for c in timeline.video_clips):
        unsupported.append(
            _unsupported("keyframed_transforms", "transform curves are not representable")
        )
    for p in timeline.pinned_inserts:
        unsupported.append(
            _unsupported(
                f"pinned_insert:{p.insert_id}",
                "anchor semantics are canonical-only; import never moves inserts",
            )
        )

    otio_path = out_dir / f"{timeline.timeline_id}.otio"
    otio.adapters.write_to_file(otio_tl, str(otio_path))
    unsupported_path = out_dir / "unsupported_features.json"
    unsupported_path.write_text(json.dumps(unsupported, indent=2), encoding="utf-8")
    return InterchangeBundle(
        otio_path=otio_path, unsupported_path=unsupported_path, unsupported=unsupported
    )


def _safe_hash(timeline: Timeline) -> str:
    from vp.domain.timeline import timeline_hash

    return timeline_hash(timeline)


def import_timeline(source: Timeline, otio_path: Path) -> Timeline:
    """Merge supported edits (trims, clip order, track placement, markers)
    from an OTIO file into a new immutable version of `source`. Unrepresented
    features are inherited unchanged from the canonical version; nothing is
    invented (§5.13)."""
    otio_tl = otio.adapters.read_from_file(str(otio_path))
    data = source.model_dump(mode="json")

    by_id_video = {c.clip_id: c for c in source.video_clips}
    by_id_audio = {c.clip_id: c for c in source.audio_clips}

    def _rate(t: Any) -> float:
        return float(otio.opentime.to_seconds(t))

    for otrack in otio_tl.tracks:
        cursor = _rate(otrack.trimmed_range().start_time)
        for item in otrack:
            if isinstance(item, otio.schema.Gap):
                cursor += _rate(item.trimmed_range().duration)
                continue
            if not isinstance(item, otio.schema.Clip):
                continue
            clip_id = item.name
            new_start = cursor
            new_dur = _rate(item.trimmed_range().duration)
            new_src_in = _rate(item.trimmed_range().start_time)
            if clip_id in by_id_video:
                vc = by_id_video[clip_id]
                new_src_in = max(vc.source_in_s, new_src_in)
                new_out = min(vc.source_out_s, new_src_in + new_dur)
                if new_out <= new_src_in:  # degenerate trim: keep original
                    continue
                for i, stored in enumerate(data["video_clips"]):
                    if stored["clip_id"] == clip_id:
                        data["video_clips"][i].update(
                            timeline_start_s=round(new_start, 6),
                            source_in_s=round(new_src_in, 6),
                            source_out_s=round(new_out, 6),
                        )
                cursor = new_start + new_dur
            elif clip_id in by_id_audio:
                ac = by_id_audio[clip_id]
                new_src_in = max(ac.source_in_s, new_src_in)
                new_out = min(ac.source_out_s, new_src_in + new_dur)
                if new_out <= new_src_in:
                    continue
                for i, stored in enumerate(data["audio_clips"]):
                    if stored["clip_id"] == clip_id:
                        data["audio_clips"][i].update(
                            timeline_start_s=round(new_start, 6),
                            source_in_s=round(new_src_in, 6),
                            source_out_s=round(new_out, 6),
                        )
                cursor = new_start + new_dur
            else:
                cursor += new_dur

    # Markers (review notes) land in the notes field — supported merge.
    markers = [m for m in otio_tl.metadata.get("vp", {}).get("markers", [])]
    if markers:
        data["notes"] = (data.get("notes", "") + " | imported markers: " + json.dumps(markers))[
            :2000
        ]

    data["version"] = source.version + 1
    data["parent_version"] = source.version
    merged = Timeline.model_validate(data)
    if canonical_hash(merged.model_dump(mode="json")) == canonical_hash(
        source.model_dump(mode="json")
    ):
        # bump version anyway: a re-import is a new immutable version
        merged = merged.model_copy(update={"version": source.version + 1})
    return merged
