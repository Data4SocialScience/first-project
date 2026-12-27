"""Offline edit planning + deterministic edit-plan → timeline compiler.

The planner proposes under style-profile rules; the compiler turns the edit
plan into the canonical timeline. Pinned owner inserts are realized at their
anchors and are never dropped, moved or covered (§5.8): a conflict raises and
blocks for human review instead of being resolved silently.
"""

from __future__ import annotations

import json
import math
from itertools import pairwise
from typing import Any, Literal

from vp.adapters.builtins.text_adapters import LIC_MIT, _need_ctx, _result
from vp.adapters.context import AdapterRunContext
from vp.adapters.manifest import AdapterManifest
from vp.contracts.base import ArtifactRef, Capability
from vp.domain.timeline import (
    Anchor,
    AudioClip,
    CaptionClip,
    CaptionWord,
    ColorMetadata,
    CropFit,
    GraphicsClip,
    GraphicSpec,
    InsertTreatment,
    PinnedInsert,
    SceneAnchor,
    ScriptSegmentAnchor,
    SemanticAnchor,
    StillClip,
    TimecodeAnchor,
    Timeline,
    Track,
    TrackKind,
    Transform,
    Transition,
    VideoClip,
    WindowSlot,
    timeline_hash,
)
from vp.failures import FailureType, PipelineFailure


def pause_aligned_cut_times(
    words: list[dict[str, Any]], *, total_s: float, shot_count: int,
    min_shot_s: float, max_shot_s: float,
) -> list[float]:
    """Choose legal shot boundaries near speech pauses, preserving full coverage."""
    if not min_shot_s * shot_count <= total_s <= max_shot_s * shot_count:
        raise ValueError("shot count cannot cover duration inside pacing bounds")
    pauses = []
    for index, word in enumerate(words[:-1]):
        gap = float(words[index + 1]["start_s"]) - float(word["end_s"])
        if gap >= 0.12 or str(word.get("word", "")).endswith(("۔", ".", "!", "?", "؟")):
            pauses.append((float(word["end_s"]), gap))
    cuts = [0.0]
    for index in range(1, shot_count):
        remaining = shot_count - index
        low = max(cuts[-1] + min_shot_s, total_s - remaining * max_shot_s)
        high = min(cuts[-1] + max_shot_s, total_s - remaining * min_shot_s)
        ideal = min(high, max(low, total_s * index / shot_count))
        options = [(t, gap) for t, gap in pauses if low <= t <= high]
        chosen = min(options, key=lambda item: abs(item[0] - ideal) - min(item[1], .5) * .1)[0] if options else ideal
        cuts.append(round(chosen, 3))
    return [*cuts, round(total_s, 3)]


class FakeEditPlanner:
    adapter_id = "fake_edit_planner"
    version = "1.0.0"

    @classmethod
    def manifest(cls) -> AdapterManifest:
        return AdapterManifest(
            adapter_id=cls.adapter_id,
            version=cls.version,
            capability=Capability.EDIT_PLANNING,
            supported_contract_versions=("1",),
            deterministic=True,
            licences=LIC_MIT,  # type: ignore[arg-type]
            synthetic_output=True,
        )

    def __init__(self, ctx: AdapterRunContext | None = None) -> None:
        self.ctx = ctx

    def execute(self, request: Any) -> dict[str, Any]:
        ctx = _need_ctx(self.ctx)
        shots = json.loads(ctx.read_bytes(request.shots_ref.artifact_id).decode("utf-8"))
        params = request.params or {}
        word_timings = params.get("word_timings", [])
        pacing = params.get("pacing", {"max_shot_s": 6.0, "min_shot_s": 1.2})
        gen_budget_s = float(params.get("gen_footage_max_s", 45.0))
        owner_inserts = params.get("owner_inserts", [])

        scenes_in = shots.get("scenes", [])
        total_duration = float(params.get("total_duration_s") or (
            (word_timings[-1]["end_s"] + 1.0)
            if word_timings
            else float(params.get("total_duration_s", 20.0))
        ))
        max_s = float(pacing.get("max_shot_s", 6.0))
        task15_edit = bool(params.get("require_scene_match", False))
        overlap_d = 0.3 if task15_edit else 0.5
        available_stock = params.get("available_stock_clips")
        allow_stock_reuse = bool(params.get("allow_stock_reuse", False))
        visual_story = bool(params.get("visual_story"))
        if visual_story:
            from vp.visual_story import story_plan
            scenes_in = story_plan(scenes_in, params)
        if available_stock is not None and scenes_in and not visual_story:
            required = max(
                len(scenes_in),
                math.ceil(total_duration / (max_s - overlap_d)) if task15_edit
                else math.ceil((total_duration - overlap_d) / (max_s - overlap_d)),
            )
            minimum = math.ceil(required / 2) if allow_stock_reuse else required
            if len(available_stock) < minimum:
                raise PipelineFailure(
                    FailureType.INTEGRITY_FAILED,
                    f"Only {len(available_stock)} usable stock clips for {required} paced shots"
                    f" (minimum {minimum} with curated reuse)",
                )
            base, remainder = divmod(required, len(scenes_in))
            scenes_in = [
                {**scene, "scene_id": scene["scene_id"] if part == 0 else f"{scene['scene_id']}_part_{part + 1}"}
                for index, scene in enumerate(scenes_in)
                for part in range(base + (index < remainder))
            ]
        n_scenes = max(1, len(scenes_in))
        cut_times = (
            pause_aligned_cut_times(
                word_timings, total_s=total_duration, shot_count=n_scenes,
                min_shot_s=max(3.0, float(pacing.get("min_shot_s", 1.0))),
                max_shot_s=max_s - overlap_d,
            ) if task15_edit and not visual_story else []
        )
        total_words = max(1, len(word_timings))
        words_per_scene = max(1, -(-total_words // max(1, len(scenes_in))))
        min_s = float(pacing.get("min_shot_s", 1.0))
        raw_duration = total_duration + (n_scenes - 1) * overlap_d
        base_dur = round(raw_duration / n_scenes, 3)

        scenes = []
        gen_used = 0.0
        cur_start = 0.0
        for i, scene in enumerate(scenes_in):
            span = word_timings[i * words_per_scene : (i + 1) * words_per_scene]
            start = span[0]["start_s"] if span else 0.0
            end = span[-1]["end_s"] if span else float(i + 1)
            span_dur = end - start
            if visual_story:
                dur = scene["target_duration_s"]
                cur_start = scene["timeline_start_s"]
            elif task15_edit:
                next_section = i + 1 < n_scenes and (
                    str(scene["scene_id"]).split("_part_")[0]
                    != str(scenes_in[i + 1]["scene_id"]).split("_part_")[0]
                )
                dur = cut_times[i + 1] - cut_times[i] + (overlap_d if next_section else 0.0)
                cur_start = cut_times[i]
            elif n_scenes > 3:
                if i == n_scenes - 1:
                    dur = round(max(min_s, total_duration - cur_start), 3)
                else:
                    dur = max(min_s, min(base_dur, max_s))
            else:
                dur = max(min_s, min(span_dur, max_s))
            source = scene["visual_source"]
            gen_s = 0.0
            if source == "generated_video":
                gen_s = min(4.0, max(0.0, gen_budget_s - gen_used))
                gen_used += gen_s
            scenes.append(
                {
                    **({key: scene.get(key) for key in ("sentence", "main_subject", "context", "shot_size", "beat_id", "section_id", "card_text", "recipe", "window", "punch_in_scale")} if visual_story else {}),
                    "scene_id": scene["scene_id"],
                    "script_segment_ids": scene["script_segment_ids"],
                    "visual_query": scene.get("visual_query") or scene.get("query", ""),
                    "continuity_group": scene.get("continuity_group", "cg_main"),
                    "target_duration_s": round(dur, 3),
                    "timeline_start_s": round(cur_start, 3),
                    "section_start": scene.get("section_start", False) if visual_story else task15_edit and i > 0 and (
                        str(scene["scene_id"]).split("_part_")[0]
                        != str(scenes_in[i - 1]["scene_id"]).split("_part_")[0]
                    ),
                    "source_policy": {
                        "primary": source,
                        "fallbacks": ["stock", "generated_image"],
                        "gen_footage_s": gen_s,
                    },
                    "emphasis_points": scene.get("emphasis_points", []) if visual_story else [],
                    "graphics": list(scene.get("graphics") or []),
                }
            )
            if not task15_edit:
                cur_start += dur - overlap_d

        plan = {
            "visual_story": visual_story,
            "reuse_override": allow_stock_reuse and not visual_story,
            "scenes": scenes,
            "require_unique_stock": available_stock is not None and not allow_stock_reuse,
            "require_scene_match": bool(params.get("require_scene_match", False)),
            "section_crossfade_s": overlap_d if task15_edit else None,
            "owner_inserts": owner_inserts,
            "captions": params.get("captions", {"mode": "sidecar", "language": "en"}),
            "audio": params.get(
                "audio",
                {
                    "music_bed": "fixture",
                    "ducking_db": -12.0,
                    "loudness_lufs": -14.0,
                    "true_peak_dbtp": -1.0,
                },
            ),
            "style_profile_name": params.get("style_profile_name", "fast_explainer"),
            "style_profile_hash": request.style_profile_hash,
        }
        art = ctx.write_artifact(
            json.dumps(plan, indent=2).encode("utf-8"),
            media_type="application/json",
            parent_ids=(request.script_ref.artifact_id, request.shots_ref.artifact_id),
            adapter_id=self.adapter_id,
            adapter_version=self.version,
        )
        return _result(
            request, ctx, adapter_id=self.adapter_id, version=self.version, artifacts=[art]
        )


class EditPlanner(FakeEditPlanner):
    adapter_id = "edit_planner"
    version = "1.2.0"

    @classmethod
    def manifest(cls) -> AdapterManifest:
        return AdapterManifest(
            adapter_id=cls.adapter_id,
            version=cls.version,
            capability=Capability.EDIT_PLANNING,
            supported_contract_versions=("1",),
            deterministic=True,
            licences=LIC_MIT,  # type: ignore[arg-type]
            synthetic_output=False,
        )


def _find_insert_anchor_scene(
    insert: dict[str, Any],
    scenes: list[dict[str, Any]],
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


def _anchor_model(anchor: dict[str, Any]) -> Anchor:
    kind = anchor.get("kind")
    if kind == "script_segment":
        return ScriptSegmentAnchor(segment_id=anchor["segment_id"])
    if kind == "scene":
        return SceneAnchor(scene_id=anchor["scene_id"])
    if kind == "semantic":
        return SemanticAnchor(description=anchor.get("description", ""), confirmed_by_human=True)
    return TimecodeAnchor(t_s=anchor.get("t_s", 0.0), narration_frozen=True)


def _as_ref(data: dict[str, Any]) -> ArtifactRef:
    return ArtifactRef.model_validate(data)


_FIT_MODES: dict[str, Literal["cover", "blur_fill", "reframe"]] = {
    "crop": "cover",
    "blur_fill": "blur_fill",
    "reframe": "reframe",
}


MIN_FILL_SPEED = 0.75
GRAPHIC_HOLD_S = 2.6


def _jump_closer(scene: dict[str, Any], dur: float) -> tuple[Transform, ...]:
    """One clip that steps closer on a spoken word, then keeps moving very slowly.

    This is one use of the clip, so the rule "no clip twice" is not touched.
    """
    scale = float(scene.get("punch_in_scale") or 1.3)
    keys = [Transform(t_s=0.0)]
    for at in scene.get("emphasis_points", [])[:1]:
        keys += [
            Transform(t_s=at),
            Transform(t_s=at, scale=scale),
            Transform(t_s=max(at, dur), scale=round(scale + 0.05, 3)),
        ]
    return tuple(keys) if len(keys) > 1 else ()


def _graphics_clips(
    scenes: list[dict[str, Any]], language: str, total_s: float, conflicts: list[str]
) -> tuple[GraphicsClip, ...]:
    """Text a scene asks for. The words come from the script; nothing is invented here."""
    clips: list[GraphicsClip] = []
    for scene in scenes:
        begins = float(scene.get("timeline_start_s", 0.0))
        for n, wanted in enumerate(scene.get("graphics") or []):
            spec = {k: v for k, v in wanted.items() if k not in ("at_s", "hold_s")}
            clip_id = f"text_{scene['scene_id']}_{n}"
            start = begins + float(wanted.get("at_s", 0.0))
            hold = float(wanted.get("hold_s", GRAPHIC_HOLD_S))
            try:
                clips.append(
                    GraphicsClip(
                        clip_id=clip_id,
                        track_id="G1",
                        graphic_kind=str(spec.get("template", "")),
                        spec=GraphicSpec.model_validate({"language": language, **spec}),
                        timeline_start_s=round(start, 3),
                        timeline_end_s=round(min(total_s, start + hold), 3),
                    )
                )
            except ValueError as exc:
                conflicts.append(f"{clip_id}: {exc} (blocked for human review)")
    clips.sort(key=lambda c: c.timeline_start_s)
    for a, b in pairwise(clips):
        if b.timeline_start_s < a.timeline_end_s - 1e-6:
            conflicts.append(
                f"{a.clip_id} and {b.clip_id} would be on screen together (blocked for human review)"
            )
    return tuple(clips)


PRESENTER_FPS = 25.0  # what every lip-sync clip has


def _fit_mode(fit: str) -> Literal["cover", "blur_fill", "reframe"]:
    return _FIT_MODES[fit]


class EditPlanCompiler:
    """edit plan + assets → canonical timeline v1 (`timeline_building`)."""

    adapter_id = "edit_plan_compiler"
    version = "1.2.0"

    @classmethod
    def manifest(cls) -> AdapterManifest:
        return AdapterManifest(
            adapter_id=cls.adapter_id,
            version=cls.version,
            capability=Capability.TIMELINE_BUILDING,
            supported_contract_versions=("1",),
            deterministic=True,
            licences=LIC_MIT,  # type: ignore[arg-type]
            synthetic_output=False,
        )

    def __init__(self, ctx: AdapterRunContext | None = None) -> None:
        self.ctx = ctx

    def execute(self, request: Any) -> dict[str, Any]:
        ctx = _need_ctx(self.ctx)
        p = request.params or {}
        plan = json.loads(ctx.read_bytes(request.edit_plan_ref.artifact_id).decode("utf-8"))
        assets: dict[str, Any] = p["assets"]  # role → ArtifactRef dict
        media_meta: dict[str, dict[str, Any]] = p.get("media_meta", {})
        width, height = int(p.get("width", 1920)), int(p.get("height", 1080))
        fps = float(p.get("fps", 30.0))
        presenter = assets.get("avatar")
        if (
            presenter
            and media_meta.get(presenter["artifact_id"], {}).get("narration_aligned") is True
        ):
            # Lips are made at 25. At 30 every fifth picture would be shown twice.
            fps = PRESENTER_FPS
        language = p.get("language", "en")

        scenes: list[dict[str, Any]] = plan["scenes"]
        tracks = (
            Track(track_id="V1", kind=TrackKind.VIDEO, name="base"),
            Track(track_id="V2", kind=TrackKind.VIDEO, name="inserts"),
            Track(track_id="V3", kind=TrackKind.VIDEO, name="transition_alt"),
            *(
                Track(track_id=f"W{n}", kind=TrackKind.VIDEO, name=f"window_{n + 1}")
                for n in range(1, 5)
                if any((s.get("window") or {}).get("index") == n for s in scenes)
            ),
            Track(track_id="A1", kind=TrackKind.AUDIO, name="narration"),
            Track(track_id="A2", kind=TrackKind.MUSIC, name="music"),
            Track(track_id="A3", kind=TrackKind.SFX, name="sfx"),
            Track(track_id="A4", kind=TrackKind.AUDIO, name="owner_audio"),
            Track(track_id="C1", kind=TrackKind.CAPTION, name="captions"),
            *(
                (Track(track_id="G1", kind=TrackKind.GRAPHICS, name="text"),)
                if any(s.get("graphics") for s in scenes)
                else ()
            ),
        )

        video_clips: list[VideoClip | StillClip] = []
        audio_clips: list[AudioClip] = []
        pinned: list[PinnedInsert] = []
        transitions: list[Transition] = []

        # Style-driven transitions (§5.13): the style profile decides the
        # allowed set; the planner only picks within it. Dissolve-family
        # transitions overlap the two clips by `d` on alternating video
        # tracks (same-track overlap is invalid).
        style_transitions: list[str] = list(p.get("style_transitions", ["cut"]))
        dxf = [
            t for t in style_transitions if t in ("cross_dissolve", "dip_to_color", "slide", "zoom")
        ]
        fade_s = plan.get("section_crossfade_s")
        if fade_s is None:
            fade_s = p.get("transition_duration_s", 0.5)
        overlap_d = min(0.5, max(0.2, float(fade_s))) if float(fade_s) > 0 else 0.0

        prev_clip_id: str | None = None
        prev_end = 0.0
        alt = False

        stock_clips: list[dict[str, Any]] = []
        if "stock_clips" in assets and isinstance(assets["stock_clips"], list) and assets["stock_clips"]:
            stock_clips = assets["stock_clips"]
        elif "stock" in assets:
            stock_clips = [assets["stock"]]

        query_to_clips: dict[str, list[dict[str, Any]]] = {}
        for c in stock_clips:
            q = c.get("query")
            if q:
                norm_q = str(q).strip().lower()
                query_to_clips.setdefault(norm_q, []).append(c)

        query_rotation_idx: dict[str, int] = {}
        matched_scenes_count = 0
        total_stock_scenes = 0

        clip_reuse_counts: dict[str, int] = {}
        prev_aid: str | None = None
        used_provider_ids: set[str] = set()
        story_previous = None

        for idx, scene in enumerate(scenes):
            primary = scene["source_policy"]["primary"]
            if primary == "stock" and stock_clips:
                total_stock_scenes += 1
                scene_query = str(scene.get("visual_query") or scene.get("query") or "").strip().lower()
                matching_clips = query_to_clips.get(scene_query, [])
                if not plan.get("reuse_override") and not plan.get("visual_story"):
                    from vp.visual_story import source_key
                    matching_clips = [c for c in matching_clips if not c.get("provider_clip_id") or source_key(c) not in used_provider_ids]
                if plan.get("require_scene_match"):
                    base_scene_id = str(scene["scene_id"]).split("_part_")[0]
                    if not matching_clips:
                        # A clip found through a substitute subject keeps its scene id
                        # but was searched under the substitute, not the planned query.
                        matching_clips = [
                            c
                            for c in stock_clips
                            if c.get("scene_id") == base_scene_id and c.get("grounded_from")
                        ]
                    matching_clips = [c for c in matching_clips if c.get("scene_id") == base_scene_id]
                    if not matching_clips:
                        raise PipelineFailure(FailureType.INTEGRITY_FAILED, f"No subject-matched stock for {base_scene_id}")
                if plan.get("visual_story"):
                    matching_clips = [c for c in stock_clips if c.get("scene_id") == scene["scene_id"]]
                    if not matching_clips:
                        raise PipelineFailure(FailureType.INTEGRITY_FAILED, f"No precise visual for {scene['scene_id']}")
                    ref = matching_clips[0]
                    from vp.visual_story import require, source_key
                    if ref.get("provider") == "pixabay":
                        identity = source_key(ref)
                        require(identity not in used_provider_ids, f"Repeated Pixabay source {identity}")
                        used_provider_ids.add(identity)
                    # Shot size is a preference: when stock had no clip at the planned
                    # size, the clip's real size is kept and render QC warns, so the
                    # owner judges it at Approval 2 instead of the run stopping.
                    current = (scene["main_subject"], scene["shot_size"])
                    require(current != story_previous, "Consecutive subject/size jump cut")
                    story_previous = current
                    matched_scenes_count += 1
                elif plan.get("require_unique_stock"):
                    available_matches = [c for c in matching_clips if c["artifact_id"] not in clip_reuse_counts]
                    available_any = [c for c in stock_clips if c["artifact_id"] not in clip_reuse_counts]
                    if not available_any:
                        raise PipelineFailure(FailureType.INTEGRITY_FAILED, "Not enough distinct stock clips to cover the timeline")
                    ref = (available_matches or available_any)[0]
                    if available_matches:
                        matched_scenes_count += 1
                elif matching_clips:
                    matched_scenes_count += 1
                    q_idx = query_rotation_idx.get(scene_query, 0)
                    pick_idx = q_idx % len(matching_clips)
                    if len(matching_clips) > 1 and matching_clips[pick_idx]["artifact_id"] == prev_aid:
                        pick_idx = (pick_idx + 1) % len(matching_clips)
                    ref = matching_clips[pick_idx]
                    query_rotation_idx[scene_query] = pick_idx + 1
                else:
                    unused = [c for c in stock_clips if not c.get("provider_clip_id") or f"{c.get('media_kind', 'video')}:{c['provider_clip_id']}" not in used_provider_ids]
                    if not unused and not plan.get("reuse_override"):
                        raise PipelineFailure(FailureType.INTEGRITY_FAILED, "Insufficient unique Pixabay sources")
                    pool = stock_clips if plan.get("reuse_override") else unused
                    n_stock = len(pool)
                    pick_idx = idx % n_stock
                    if n_stock > 1 and pool[pick_idx]["artifact_id"] == prev_aid:
                        pick_idx = (pick_idx + 1) % n_stock
                    ref = pool[pick_idx]
            else:
                fallback_ref = assets.get(primary) or (
                    stock_clips[0] if stock_clips else assets.get("stock")
                )
                if fallback_ref is None:
                    raise PipelineFailure(FailureType.INTEGRITY_FAILED, "Missing visual asset")
                ref = fallback_ref

            aid = ref["artifact_id"]
            if not plan.get("visual_story") and ref.get("provider_clip_id"):
                from vp.visual_story import require, source_key
                identity = source_key(ref)
                require(identity not in used_provider_ids or bool(plan.get("reuse_override")),
                        f"Repeated Pixabay source {identity}")
                used_provider_ids.add(identity)
            prev_aid = aid
            is_still = ref["media_type"].startswith("image/")
            dur = float(scene["target_duration_s"])
            start = float(scene.get("timeline_start_s", 0.0))
            kind = "cut"
            window: dict[str, Any] = scene.get("window") or {}
            # Later windows of a group open on their own track inside the first one's time.
            side_window = window.get("index", 0) > 0
            if side_window:
                pass
            elif (
                idx > 0
                and overlap_d > 0
                and plan.get("require_scene_match")
                and scene.get("section_start")
            ):
                kind = "cross_dissolve"
                start = prev_end - overlap_d
                alt = not alt
            elif idx > 0 and plan.get("require_scene_match"):
                start = prev_end
            elif idx > 0 and dxf and overlap_d > 0:
                kind = dxf[(idx - 1) % len(dxf)]
                start = prev_end - overlap_d  # overlap for xfade
                alt = not alt
            elif idx > 0:
                start = prev_end
            total_dur = p.get("total_duration_s")
            if idx == len(scenes) - 1 and total_dur:
                dur = max(0.2, float(total_dur) - start)

            clip_real_dur = float(media_meta.get(aid, {}).get("duration_s", dur)) or dur

            # When a clip must be reused, use a different in-point, never starting at 0.0s each time
            reuse_idx = clip_reuse_counts.get(aid, 0)
            clip_reuse_counts[aid] = reuse_idx + 1
            if primary == "avatar" and media_meta.get(aid, {}).get("narration_aligned") is True:
                in_s = start
                if in_s < 0 or in_s + dur > clip_real_dur + 1e-6:
                    raise PipelineFailure(
                        FailureType.INTEGRITY_FAILED,
                        "Presenter appearance exceeds the canonical lip-sync master interval",
                    )
            elif reuse_idx > 0 and clip_real_dur > dur + 0.5:
                max_in = max(0.0, clip_real_dur - dur)
                in_s = round((reuse_idx * 2.5) % max_in, 3)
            else:
                in_s = 0.0

            speed = 1.0
            if primary != "avatar" and not is_still and 0.0 < clip_real_dur - in_s < dur:
                # A clip a little too short plays slower instead of leaving a gap.
                speed = max(MIN_FILL_SPEED, math.ceil((clip_real_dur - in_s) / dur * 1e4) / 1e4)
            src_out = min(clip_real_dur, in_s + dur * speed)
            common = dict(
                clip_id=f"clip_{scene['scene_id']}",
                track_id=f"W{window['index']}" if side_window else "V1" if not alt else "V3",
                source_in_s=in_s,
                source_out_s=max(round(in_s + 0.2, 3), round(src_out, 3)),
                timeline_start_s=round(start, 6),
                continuity_group=scene.get("continuity_group", ""),
                visual_intent={
                    **scene,
                    **{
                        key: ref.get(key)
                        for key in (
                            "provider",
                            "provider_clip_id",
                            "media_kind",
                            "visual_score",
                            "actual_shot_size",
                            "source_page_url",
                            "grounded_from",
                        )
                    },
                    "source_key": f"{ref.get('media_kind', 'video')}:{ref.get('provider_clip_id')}",
                    "reuse_override": bool(plan.get("reuse_override")),
                }
                if plan.get("visual_story") or ref.get("provider_clip_id")
                else {},
            )
            if primary == "avatar" and media_meta.get(aid, {}).get("narration_aligned") is True:
                common["visual_intent"].update(
                    narration_aligned=True,
                    narration_master_duration_s=clip_real_dur,
                )
            if window:
                common["window"] = WindowSlot.model_validate(window)
            if speed != 1.0:
                common["speed"] = speed
            if scene.get("recipe") == "jump_closer" and primary != "avatar":
                common["transforms"] = _jump_closer(scene, dur)
            if is_still:
                clip: VideoClip | StillClip = StillClip(
                    kind="still", pan_zoom=ref.get("media_kind") != "card", artifact=_as_ref(ref), **common
                )
            else:
                clip = VideoClip(artifact=_as_ref(ref), **common)
            video_clips.append(clip)
            if side_window:
                continue
            if prev_clip_id is not None:
                transitions.append(
                    Transition(
                        transition_id=f"tr_{idx}",
                        kind=kind,
                        at_s=common["timeline_start_s"],
                        duration_s=overlap_d if kind != "cut" else 0.0,
                        from_clip_id=prev_clip_id,
                        to_clip_id=clip.clip_id,
                    )
                )
            else:
                transitions.append(
                    Transition(transition_id="tr_0", kind="cut", at_s=start, duration_s=0.0)
                )
            prev_clip_id = clip.clip_id
            prev_end = start + dur

        # --- pinned inserts (§5.8): realized on the inserts track; the
        # renderer layers V2 over V1, so a full-frame insert covers the base
        # scene for its window (a cutaway) while never being covered itself.
        conflicts: list[str] = []
        segment_index: dict[str, int] = {}
        for i, scene in enumerate(scenes):
            for seg in scene["script_segment_ids"]:
                segment_index.setdefault(seg, i)
        by_scene: dict[str, list[dict[str, Any]]] = {}
        for insert in plan.get("owner_inserts", []):
            resolved = _find_insert_anchor_scene(
                insert, scenes, segment_index, narration_frozen=True
            )
            if resolved is None:
                conflicts.append(
                    f"insert {insert.get('insert_id')}: anchor cannot be resolved "
                    "(blocked for human review)"
                )
                continue
            by_scene.setdefault(resolved["scene_id"], []).append(insert)

        for scene_id, inserts in by_scene.items():
            scene = next(s for s in scenes if s["scene_id"] == scene_id)
            next_free = float(scene.get("timeline_start_s", 0.0))
            for insert in inserts:
                insert_id = insert["insert_id"]
                anchor = insert.get("anchor", {})
                exact = anchor.get("kind") == "timecode"
                # A client's second is exact; other anchors follow one another.
                start = float(anchor.get("t_s", 0.0)) if exact else next_free
                media = insert.get("media") or {}
                aid = media.get("artifact_id")
                if not aid:
                    conflicts.append(f"insert {insert_id}: no media artifact")
                    continue
                treatment = InsertTreatment(**(insert.get("treatment") or {}))
                meta = media_meta.get(aid, {})
                if meta.get("kind") == "photo" or media["media_type"] == "image/png":
                    dur = float(treatment.hold_s or 2.5)
                    insert_clip: StillClip | VideoClip = StillClip(
                        clip_id=f"ins_{insert_id}",
                        track_id="V2",
                        artifact=_as_ref(media),
                        source_in_s=0.0,
                        source_out_s=dur,
                        timeline_start_s=start,
                        pan_zoom=treatment.photo_animation != "none",
                        crop_fit=CropFit(mode=_fit_mode(treatment.fit)),
                        is_pinned_insert=True,
                        insert_id=insert_id,
                    )
                else:
                    trim_in = float(treatment.trim_in_s or 0.0)
                    clip_end = float(meta.get("duration_s") or trim_in + 3.0)
                    trim_out = float(treatment.trim_out_s or 0.0) or min(clip_end, trim_in + 3.0)
                    if trim_out <= trim_in:
                        conflicts.append(f"insert {insert_id}: starts after the end of its clip")
                        continue
                    dur = trim_out - trim_in
                    insert_clip = VideoClip(
                        clip_id=f"ins_{insert_id}",
                        track_id="V2",
                        artifact=_as_ref(media),
                        source_in_s=trim_in,
                        source_out_s=trim_out,
                        timeline_start_s=start,
                        crop_fit=CropFit(mode=_fit_mode(treatment.fit)),
                        is_pinned_insert=True,
                        insert_id=insert_id,
                    )
                    if treatment.audio != "mute" and meta.get("has_audio") is not False:
                        gain = 0.0 if treatment.audio in ("use_own", "clip_audio") else -12.0
                        audio_clips.append(
                            AudioClip(
                                clip_id=f"aud_ins_{insert_id}",
                                track_id="A4",
                                artifact=_as_ref(media),
                                source_in_s=trim_in,
                                source_out_s=trim_out,
                                timeline_start_s=start,
                                kind="audio",
                                gain_db=gain,
                            )
                        )
                end = start + dur
                timeline_end = float(p.get("total_duration_s") or prev_end)
                if exact and end > timeline_end + 0.05:
                    conflicts.append(
                        f"insert {insert_id}: {start:g}-{end:g}s does not fit in a video of "
                        f"{timeline_end:g}s (blocked for human review)"
                    )
                    continue
                if not exact:
                    next_free = end
                video_clips.append(insert_clip)
                pinned.append(
                    PinnedInsert(
                        insert_id=insert_id,
                        anchor=_anchor_model(insert.get("anchor", {})),
                        media=_as_ref(media),
                        treatment=treatment,
                        realized_clip_id=insert_clip.clip_id,
                    )
                )

        graphics_clips = _graphics_clips(
            scenes,
            str(p.get("language") or "en"),
            float(p.get("total_duration_s") or prev_end),
            conflicts,
        )
        if conflicts:
            raise ValueError("; ".join(conflicts))

        narration = assets.get("narration")
        if narration:
            voice_s = float(p.get("narration_duration_s") or 0.0)
            if voice_s <= 0:
                # Never guess: a guessed second once cut the voice of six test videos.
                raise PipelineFailure(
                    FailureType.INTEGRITY_FAILED,
                    "The length of the narration is missing, so the voice would be cut off",
                )
            audio_clips.append(
                AudioClip(
                    clip_id="aud_narration",
                    track_id="A1",
                    artifact=_as_ref(narration),
                    source_in_s=0.0,
                    source_out_s=voice_s,
                    timeline_start_s=0.0,
                    kind="audio",
                )
            )
        music = assets.get("music")
        if music:
            audio_clips.append(
                AudioClip(
                    clip_id="aud_music",
                    track_id="A2",
                    artifact=_as_ref(music),
                    source_in_s=0.0,
                    source_out_s=float(p.get("total_duration_s") or prev_end),
                    timeline_start_s=0.0,
                    kind="music",
                    gain_db=-8.0,
                    duck_under_speech=True,
                    fade_in_s=0.5,
                    fade_out_s=1.0,
                    crossfade_in_s=0.05,
                    crossfade_out_s=0.05,
                )
            )

        caption_clips: list[CaptionClip] = []
        word_timings = p.get("word_timings", [])
        if p.get("captions_burned") and word_timings:
            from vp.media.captions import caption_typeface, group_caption_words

            face, face_px = caption_typeface(
                language, p.get("font_asset"), int(p.get("font_size_px", 54))
            )
            caption_limit = float(p.get("total_duration_s") or prev_end)
            for i, chunk in enumerate(group_caption_words(word_timings, limit_s=caption_limit)):
                caption_clips.append(
                    CaptionClip(
                        clip_id=f"cap_{i}",
                        track_id="C1",
                        language=language,
                        direction="rtl" if language == "ur" else "ltr",
                        text=" ".join(w["word"] for w in chunk),
                        words=tuple(
                            CaptionWord(word=w["word"], start_s=w["start_s"], end_s=w["end_s"])
                            for w in chunk
                        ),
                        animation=str(p.get("caption_style") or "word_highlight"),
                        font_asset_id=face,
                        font_size_px=face_px,
                        timeline_start_s=chunk[0]["start_s"],
                        timeline_end_s=chunk[-1]["end_s"],
                    )
                )

        total = p.get("total_duration_s") or max(
            c.timeline_start_s + c.timeline_duration_s for c in video_clips
        )
        timeline = Timeline(
            timeline_id=p["timeline_id"],
            version=int(p.get("timeline_version", 1)),
            parent_version=p.get("parent_version"),
            job_id=p["job_id"],
            tenant_id=p["tenant_id"],
            fps=fps,
            width=width,
            height=height,
            aspect_ratio="16:9" if width >= height else "9:16",
            color=ColorMetadata(look=str(p.get("color_look") or "neutral")),
            tracks=tracks,
            video_clips=tuple(video_clips),
            audio_clips=tuple(audio_clips),
            caption_clips=tuple(caption_clips),
            graphics_clips=graphics_clips,
            transitions=tuple(transitions),
            pinned_inserts=tuple(pinned),
            duration_s=round(float(total), 3),
        )
        art = ctx.write_artifact(
            json.dumps(timeline.model_dump(mode="json"), indent=2).encode("utf-8"),
            media_type="application/json",
            parent_ids=(request.edit_plan_ref.artifact_id,),
            adapter_id=self.adapter_id,
            adapter_version=self.version,
        )
        return _result(
            request,
            ctx,
            adapter_id=self.adapter_id,
            version=self.version,
            artifacts=[art],
            extra={
                "timeline_hash": timeline_hash(timeline),
                "scenes_matching_own_query_count": matched_scenes_count,
                "total_stock_scenes_count": total_stock_scenes,
            },
        )


class FakeReframing:
    """16:9 → 9:16 derived timeline: separate crops + caption layout (§5.13)."""

    adapter_id = "fake_reframing"
    version = "1.1.0"

    @classmethod
    def manifest(cls) -> AdapterManifest:
        return AdapterManifest(
            adapter_id=cls.adapter_id,
            version=cls.version,
            capability=Capability.REFRAMING,
            supported_contract_versions=("1",),
            deterministic=True,
            licences=LIC_MIT,  # type: ignore[arg-type]
            synthetic_output=True,
        )

    def __init__(self, ctx: AdapterRunContext | None = None) -> None:
        self.ctx = ctx

    def execute(self, request: Any) -> dict[str, Any]:
        ctx = _need_ctx(self.ctx)
        timeline = Timeline.model_validate(
            json.loads(ctx.read_bytes(request.timeline_ref.artifact_id).decode("utf-8"))
        )
        # Derived edit, not a crop of the master: per-clip reframe fit, larger
        # captions; subject-aware framing flags arrive with M3 face tracking.
        data = timeline.model_dump(mode="json")
        data.update({"width": 1080, "height": 1920, "aspect_ratio": "9:16"})
        video_clips = []
        flagged_scenes: list[str] = []
        for c in data["video_clips"]:
            current_mode = c.get("crop_fit", {}).get("mode", "cover")
            if c.get("visual_intent", {}).get("narration_aligned") is True:
                video_clips.append(
                    {**c, "crop_fit": {**c.get("crop_fit", {}), "mode": "blur_fill"}}
                )
            elif current_mode in ("blur_fill", "contain") or c.get("is_pinned_insert"):
                video_clips.append(c)
            else:
                video_clips.append({**c, "crop_fit": {**c.get("crop_fit", {}), "mode": "reframe"}})
                if c.get("notes") and "reframe_flag" in c.get("notes"):
                    flagged_scenes.append(c["clip_id"])
        data["video_clips"] = video_clips
        style_profile = getattr(request, "style_profile", None) or {}
        shorts_cap = style_profile.get("shorts_captions")
        new_captions = []
        for c in data["caption_clips"]:
            nc = {**c}
            if shorts_cap:
                for k in ("font_size_px", "position", "safe_area_margin_pct", "style", "font"):
                    if k in shorts_cap:
                        if k == "style":
                            nc["animation"] = shorts_cap["style"]
                        elif k == "font":
                            pass # font processing might be complex, maybe skip or map to font_asset_id
                        else:
                            nc[k] = shorts_cap[k]
            else:
                nc["font_size_px"] = max(64, int(c.get("font_size_px", 64)))
            new_captions.append(nc)
        data["caption_clips"] = new_captions
        derived = Timeline.model_validate(data)
        parents = [request.timeline_ref.artifact_id]
        if style_profile.get("portrait_layout") == "presenter_top":
            from vp.media.portrait import presenter_top

            try:
                presenter = ArtifactRef.model_validate(request.params.get("presenter_ref"))
                derived = presenter_top(derived, presenter)
                parents.append(presenter.artifact_id)
            except ValueError as exc:
                raise PipelineFailure(FailureType.USER_INPUT, str(exc)) from exc
        art = ctx.write_artifact(
            json.dumps(derived.model_dump(mode="json"), indent=2).encode("utf-8"),
            media_type="application/json",
            parent_ids=tuple(parents),
            adapter_id=self.adapter_id,
            adapter_version=self.version,
        )
        return _result(
            request,
            ctx,
            adapter_id=self.adapter_id,
            version=self.version,
            artifacts=[art],
            extra={"flagged_scene_ids": flagged_scenes},
        )
