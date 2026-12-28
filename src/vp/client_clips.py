"""Where a client's own clips sit on the clock.

The planner, the compiler and the rhythm check must agree on this, so it is
worked out in one place. A client may show a clip as long as they like (owner,
28 Dec 2026): its seconds do not count in the rhythm check, everything around
them does.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from vp.domain.timeline import InsertTreatment

Span = tuple[float, float]
CLIP_WITHOUT_END_S = 3.0
PHOTO_HOLD_S = 2.5


@dataclass(frozen=True)
class Placement:
    """One client insert on the clock, with the part of the file that is shown."""

    insert: dict[str, Any]
    treatment: InsertTreatment
    start_s: float
    source_in_s: float
    source_out_s: float
    exact: bool
    photo: bool

    @property
    def end_s(self) -> float:
        return self.start_s + self.source_out_s - self.source_in_s


def anchor_scene(
    insert: dict[str, Any],
    scenes: Sequence[dict[str, Any]],
    segment_index: dict[str, int],
    narration_frozen: bool,
) -> dict[str, Any] | None:
    """Resolve an insert anchor to its scene. Unresolvable → None (conflict)."""
    anchor = insert.get("anchor", {})
    kind = anchor.get("kind")
    if kind == "script_segment":
        idx = segment_index.get(anchor.get("segment_id", ""))
        return scenes[min(idx, len(scenes) - 1)] if idx is not None and scenes else None
    if kind == "scene":
        return next((s for s in scenes if s["scene_id"] == anchor.get("scene_id")), None)
    if kind == "semantic":
        if not anchor.get("confirmed_by_human"):
            return None
        return scenes[0] if scenes else None
    if kind == "timecode":
        if not (anchor.get("narration_frozen") or narration_frozen):
            return None
        t_s = float(anchor.get("t_s", 0.0))
        started = [s for s in scenes if float(s.get("timeline_start_s", 0.0)) <= t_s + 1e-6]
        return started[-1] if started else (scenes[0] if scenes else None)
    return None


def place_inserts(
    scenes: Sequence[dict[str, Any]],
    inserts: Iterable[dict[str, Any]],
    media_meta: Mapping[str, Mapping[str, Any]],
) -> tuple[list[Placement], list[str]]:
    """Every insert on the clock, and what a person has to solve."""
    conflicts: list[str] = []
    segment_index: dict[str, int] = {}
    for i, scene in enumerate(scenes):
        for segment in scene.get("script_segment_ids") or ():
            segment_index.setdefault(segment, i)
    by_scene: dict[str, list[dict[str, Any]]] = {}
    for insert in inserts:
        found = anchor_scene(insert, scenes, segment_index, narration_frozen=True)
        if found is None:
            conflicts.append(
                f"insert {insert.get('insert_id')}: anchor cannot be resolved "
                "(blocked for human review)"
            )
            continue
        by_scene.setdefault(found["scene_id"], []).append(insert)

    placed: list[Placement] = []
    for scene_id, group in by_scene.items():
        scene = next(s for s in scenes if s["scene_id"] == scene_id)
        next_free = float(scene.get("timeline_start_s", 0.0))
        for insert in group:
            insert_id = insert["insert_id"]
            anchor = insert.get("anchor", {})
            # A client's second is exact; other anchors follow one another.
            exact = anchor.get("kind") == "timecode"
            media = insert.get("media") or {}
            if not media.get("artifact_id"):
                conflicts.append(f"insert {insert_id}: no media artifact")
                continue
            treatment = InsertTreatment(**(insert.get("treatment") or {}))
            meta = media_meta.get(media["artifact_id"], {})
            photo = meta.get("kind") == "photo" or media.get("media_type") == "image/png"
            if photo:
                source_in, source_out = 0.0, float(treatment.hold_s or PHOTO_HOLD_S)
            else:
                source_in = float(treatment.trim_in_s or 0.0)
                default_out = source_in + CLIP_WITHOUT_END_S
                clip_end = float(meta.get("duration_s") or default_out)
                source_out = float(treatment.trim_out_s or 0.0) or min(clip_end, default_out)
                if source_out <= source_in:
                    conflicts.append(f"insert {insert_id}: starts after the end of its clip")
                    continue
            start = float(anchor.get("t_s", 0.0)) if exact else next_free
            placement = Placement(
                insert, treatment, start, source_in, source_out, exact=exact, photo=photo
            )
            if not exact:
                next_free = placement.end_s
            placed.append(placement)
    return placed, conflicts


def joined(spans: Iterable[Span]) -> tuple[Span, ...]:
    """Spans in order; clips that touch or overlap become one."""
    result: list[Span] = []
    for start, end in sorted(spans):
        if result and start <= result[-1][1] + 0.05:
            result[-1] = (result[-1][0], max(result[-1][1], end))
        else:
            result.append((start, end))
    return tuple(result)


def fixed_spans(
    scenes: Sequence[dict[str, Any]],
    inserts: Iterable[dict[str, Any]],
    media_meta: Mapping[str, Mapping[str, Any]],
) -> tuple[Span, ...]:
    """The part of `planned_spans` that is known before anything is cut: exact seconds."""
    timed = [i for i in inserts if (i.get("anchor") or {}).get("kind") == "timecode"]
    return planned_spans(scenes, timed, media_meta)


def planned_spans(
    scenes: Sequence[dict[str, Any]],
    inserts: Iterable[dict[str, Any]],
    media_meta: Mapping[str, Mapping[str, Any]],
) -> tuple[Span, ...]:
    """The seconds in which a client's clip will fill the whole picture."""
    placed, _ = place_inserts(scenes, inserts, media_meta)
    return joined((p.start_s, p.end_s) for p in placed if p.treatment.placement == "full_frame")


def timeline_spans(timeline: Mapping[str, Any]) -> tuple[Span, ...]:
    """The same, read from a stored timeline. Only clips marked as the client's count."""
    full = {
        pin["insert_id"]
        for pin in timeline.get("pinned_inserts", ())
        if (pin.get("treatment") or {}).get("placement", "full_frame") == "full_frame"
    }
    return joined(
        (
            float(clip["timeline_start_s"]),
            float(clip["timeline_start_s"])
            + (float(clip["source_out_s"]) - float(clip["source_in_s"]))
            / float(clip.get("speed") or 1.0),
        )
        for clip in timeline.get("video_clips", ())
        if clip.get("is_pinned_insert") and clip.get("insert_id") in full
    )
