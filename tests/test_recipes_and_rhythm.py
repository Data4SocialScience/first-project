"""Free pace, recipes, and the rhythm measured on the finished file."""

from __future__ import annotations

import json
from itertools import accumulate, pairwise
from pathlib import Path
from typing import Any

import pytest
from tests.test_editing_repairs import MemoryContext, _ref

from vp.adapters.builtins.edit_adapters import EditPlanCompiler, EditPlanner
from vp.adapters.builtins.render_adapters import EditQCChecker, FFMpegTechnicalQC
from vp.contracts.base import Capability
from vp.contracts.capabilities import EditPlanningRequest, QCRequest, TimelineBuildingRequest
from vp.domain.timeline import Timeline, VideoClip, WindowSlot
from vp.framing import Seen
from vp.media.ffmpeg import run_ffmpeg
from vp.media.people import Face
from vp.media.renderer import build_render_plan, execute_plan, window_rects
from vp.media.rhythm import Rhythm, measure_rhythm, opening_likeness, rhythm_checks
from vp.visual_story import story_plan

HERBS = Path(__file__).parent / "fixtures" / "herbs_run" / "edit_inputs.json"
# Changes measured on the four December videos (rhythm-v1).
DECEMBER = {
    "coffee": (40.733, (5.167, 8.8, 11.333, 16.167, 18.567, 23.5, 25.75, 31.267, 33.6, 38.3)),
    "herbs_1": (
        42.733,
        (4.233, 7.533, 9.967, 14.233, 19.433, 24.0, 27.067, 28.75, 33.033, 35.467, 40.367),
    ),
    "herbs_2": (
        41.68,
        (5.133, 8.667, 11.3, 15.6, 19.133, 21.533, 25.6, 27.833, 32.0, 34.467, 39.233, 40.5),
    ),
    "walk": (
        40.08,
        (5.1, 8.5, 11.167, 15.5, 18.567, 20.8, 24.8, 26.767, 30.867, 33.267, 37.9),
    ),
}


def _herbs() -> dict[str, Any]:
    return json.loads(HERBS.read_text(encoding="utf-8"))


def pace_range(lengths: list[float]) -> float:
    ends = list(accumulate(lengths))
    return Rhythm(ends[-1], tuple(ends[:-1])).pace_range


def _starts(plan: list[dict[str, Any]]) -> list[float]:
    return [s["timeline_start_s"] for s in plan]


# --- the measurements ----------------------------------------------------------


@pytest.mark.parametrize("name", DECEMBER)
def test_every_december_video_is_flagged(name: str) -> None:
    others = [changes for key, (_, changes) in DECEMBER.items() if key != name]
    failed = {n for n, ok, _ in rhythm_checks(Rhythm(*DECEMBER[name]), others) if not ok}
    assert {"opening_change", "pace_changes"} <= failed


def test_the_same_opening_on_two_topics_is_flagged() -> None:
    walk, herbs = DECEMBER["walk"][1], DECEMBER["herbs_2"][1]
    assert opening_likeness(walk, herbs) >= 0.8
    assert opening_likeness(walk, (1.2, 2.9, 6.9, 13.0, 17.1)) < 0.8


def test_a_fixed_cycle_has_no_pace_even_with_different_shots() -> None:
    assert pace_range([5.0, 3.5, 2.5] * 4) == pytest.approx(1.0)
    assert pace_range([1.5, 1.8, 1.4, 4.0, 5.5, 3.0, 2.0]) > 2.0


def _film(path: Path, *shots: str) -> Path:
    """Shots of 3 s in plain colours; `|` between two colours is a 0.3 s cross-fade."""
    inputs = [f"color={c}:s=320x180:r=30:d=3.3" for c in shots]
    args = [part for source in inputs for part in ("-f", "lavfi", "-i", source)]
    chain, last = [], "0:v"
    for i in range(1, len(shots)):
        chain.append(f"[{last}][{i}:v]xfade=duration=0.3:offset={3 * i}[x{i}]")
        last = f"x{i}"
    run_ffmpeg(
        [*args, "-filter_complex", ";".join(chain), "-map", f"[{last}]", "-pix_fmt", "yuv420p",
         str(path)],
        timeout_s=60,
    )  # fmt: skip
    return path


def test_a_cross_fade_counts_as_a_change(tmp_path: Path) -> None:
    film = _film(tmp_path / "fade.mp4", "0x204060", "0x8a8a80", "0x303030")
    changes = measure_rhythm(film, 9.3).changes_s
    assert len(changes) == 2
    assert abs(changes[0] - 3.15) < 0.5 and abs(changes[1] - 6.15) < 0.5


def test_moving_things_are_not_a_new_picture(tmp_path: Path) -> None:
    film = tmp_path / "moving.mp4"
    source = "testsrc2=s=320x180:r=30:d=8"
    run_ffmpeg(["-f", "lavfi", "-i", source, "-pix_fmt", "yuv420p", str(film)], timeout_s=60)
    assert measure_rhythm(film, 8.0).changes_s == ()


def test_text_slamming_in_at_the_start_is_not_a_change(tmp_path: Path) -> None:
    film = tmp_path / "flash.mp4"
    box = "drawbox=y=40:h=80:c=white:t=fill:enable='gte(t,0.2)'"
    run_ffmpeg(
        ["-f", "lavfi", "-i", "color=c=0x204060:s=320x180:r=30:d=5", "-vf", box,
         "-pix_fmt", "yuv420p", str(film)],
        timeout_s=60,
    )  # fmt: skip
    assert measure_rhythm(film, 5.0).first_change_s == 5.0


def test_a_burst_is_one_change_not_a_fast_pace(tmp_path: Path) -> None:
    film = tmp_path / "burst.mp4"
    colours = [("0x204060", 3.0), ("0xd0d0d0", 0.3), ("0x207020", 0.3), ("0xa03030", 3.0)]
    args = [p for c, d in colours for p in ("-f", "lavfi", "-i", f"color={c}:s=320x180:r=30:d={d}")]
    run_ffmpeg(
        [*args, "-filter_complex", "concat=n=4", "-pix_fmt", "yuv420p", str(film)], timeout_s=60
    )
    changes = measure_rhythm(film, 6.6).changes_s
    assert len(changes) == 1 and abs(changes[0] - 3.0) < 0.1


# --- the plan ------------------------------------------------------------------


def test_the_same_december_input_now_has_a_changing_pace() -> None:
    data = _herbs()
    plan = story_plan(data["scenes"], data)
    assert [s["scene_id"] for s in plan] == [s["scene_id"] for s in data["scenes"]]
    assert plan[1]["timeline_start_s"] <= 3.0
    assert plan == story_plan(data["scenes"], data)  # same input, same edit
    changes = sorted(
        {0.0, data["total_duration_s"], *_starts(plan)}
        | {s["timeline_start_s"] + t for s in plan for t in s.get("emphasis_points", [])}
    )
    assert pace_range([b - a for a, b in pairwise(changes)]) >= 1.9
    assert {s["recipe"] for s in plan} >= {"full", "jump_closer"}
    assert any(s["recipe"].startswith("windows_") for s in plan)


@pytest.mark.parametrize(("limit", "largest"), [(1.0, None), (1.15, None), (1.3, 1.3)])
def test_the_style_limits_how_close_a_picture_jumps(limit: float, largest: float | None) -> None:
    data = _herbs()
    pacing = {**data["pacing"], "punch_in_max_zoom": limit}
    plan = story_plan(data["scenes"], {**data, "pacing": pacing})
    scales = [s["punch_in_scale"] for s in plan if "punch_in_scale" in s]
    assert (max(scales) if scales else None) == largest


def test_another_text_gets_another_rhythm() -> None:
    data = _herbs()
    first = _starts(story_plan(data["scenes"], data))
    other = [{**w, "word": f"x{i}"} for i, w in enumerate(data["word_timings"])]
    second = _starts(story_plan(data["scenes"], {**data, "word_timings": other}))
    assert first != second


def test_a_picture_starts_with_its_own_sentence() -> None:
    text = "Boil the water first. Then grind the fresh beans slowly. Now pour it over the filter."
    words, t = [], 0.0
    for token in text.split():
        words.append({"word": token, "start_s": t, "end_s": t + 0.4})
        t += 0.9 if token.endswith(".") else 0.6
    sentences = [s.strip() + "." for s in text.split(".") if s.strip()]
    scenes = [
        {"scene_id": f"s{i}", "shot_size": "wide", "section_id": "a", "sentence": s}
        for i, s in enumerate(sentences)
    ]
    plan = story_plan(
        scenes,
        {
            "word_timings": words,
            "pacing": {"min_shot_s": 1.0, "max_shot_s": 6.0},
            "total_duration_s": t,
        },
    )
    spoken = [w["start_s"] for w in words if w["word"] in ("Then", "Now")]
    assert all(abs(a - b) <= 0.5 for a, b in zip(_starts(plan)[1:], spoken, strict=True))


# --- plan to picture -------------------------------------------------------------


def _edit(ctx: MemoryContext, seconds: float = 30.0) -> tuple[Timeline, Any]:
    data = _herbs()
    shots = ctx.write_artifact(
        json.dumps(
            {
                "scenes": [
                    {
                        **s,
                        "script_segment_ids": ["seg_1"],
                        "visual_source": "stock",
                        "visual_query": s["scene_id"],
                    }
                    for s in data["scenes"]
                ]
            }
        ).encode()
    )
    plan = EditPlanner(ctx).execute(  # type: ignore[arg-type]
        EditPlanningRequest(
            tenant_id=ctx.tenant_id,
            job_id=ctx.job_id,
            script_ref=shots,
            shots_ref=shots,
            style_profile_hash="h",
            params={
                **{k: data[k] for k in ("word_timings", "pacing", "total_duration_s")},
                "visual_story": True,
                "require_scene_match": True,
            },
        )
    )
    stock = [
        {
            **_ref(f"stock_{i}", "video/mp4").model_dump(mode="json"),
            "scene_id": s["scene_id"],
            "query": s["scene_id"],
            "provider": "pixabay",
            "provider_clip_id": str(i),
            "actual_shot_size": s["shot_size"],
        }
        for i, s in enumerate(data["scenes"])
    ]
    built = EditPlanCompiler(ctx).execute(  # type: ignore[arg-type]
        TimelineBuildingRequest(
            tenant_id=ctx.tenant_id,
            job_id=ctx.job_id,
            edit_plan_ref=plan["artifacts"][0],
            style_profile_hash="h",
            format="long_form",
            params={
                "assets": {"stock_clips": stock},
                "media_meta": {f"stock_{i}": {"duration_s": seconds} for i in range(len(stock))},
                "timeline_id": "tl",
                "job_id": ctx.job_id,
                "tenant_id": ctx.tenant_id,
                "total_duration_s": data["total_duration_s"],
                "width": 1920,
                "height": 1080,
            },
        )
    )
    ref = built["artifacts"][0]
    return Timeline.model_validate(json.loads(ctx.data[ref.artifact_id])), ref


def test_recipes_reach_the_timeline_and_no_clip_is_used_twice(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # These clips have no picture. Side by side stay only clips whose person is in view.
    person = Seen(16 / 9, (Face(1.0, 0.45, 0.3, 0.1, 0.18, 0.95),))
    monkeypatch.setattr("vp.framing.look_at", lambda clips, *_: {c.clip_id: person for c in clips})
    ctx = MemoryContext()
    timeline, ref = _edit(ctx)
    clips = timeline.video_clips
    assert len({c.artifact.artifact_id for c in clips}) == len(clips) == 15
    assert any(c.window for c in clips)
    closer = [c for c in clips if c.transforms]
    assert closer and all(max(t.scale for t in c.transforms) > 1.2 for c in closer)
    qc = EditQCChecker(ctx).execute(  # type: ignore[arg-type]
        QCRequest(
            tenant_id=ctx.tenant_id,
            job_id=ctx.job_id,
            capability=Capability.EDIT_QC,
            subject_ref=ref,
            params={"max_shot_s": 6.0},
        )
    )
    assert [c["check"] for c in qc["checks"] if not c["passed"]] == []


def test_a_clip_that_is_a_little_short_plays_slower_instead_of_leaving_a_gap() -> None:
    timeline, _ = _edit(MemoryContext(), seconds=5.0)
    slow = [c for c in timeline.video_clips if c.speed < 1.0]
    assert slow
    longest = max(c.timeline_duration_s for c in timeline.video_clips)
    assert longest > 5.0 and all(c.source_out_s <= 5.0 for c in timeline.video_clips)


@pytest.mark.parametrize("size", [(1920, 1080), (1080, 1920)])
@pytest.mark.parametrize("count", [2, 3, 4, 5])
def test_windows_do_not_touch_and_stay_inside(size: tuple[int, int], count: int) -> None:
    w, h = size
    rects = window_rects(count, w, h)
    assert len(rects) == count
    for x, y, ww, wh in rects:
        assert x > 0 and y > 0 and x + ww < w and y + wh < h and ww % 2 == wh % 2 == 0
    for i, a in enumerate(rects):
        for b in rects[i + 1 :]:
            assert (
                a[0] + a[2] < b[0] or b[0] + b[2] < a[0] or a[1] + a[3] < b[1] or b[1] + b[3] < a[1]
            )


def test_windows_and_rhythm_in_real_pixels(tmp_path: Path) -> None:
    media = {}
    for name, colour in (("red", "0xCC2020"), ("green", "0x60FF60"), ("blue", "0x000070")):
        media[name] = tmp_path / f"{name}.mp4"
        run_ffmpeg(
            ["-f", "lavfi", "-i", f"color={colour}:s=640x360:r=30:d=5", "-pix_fmt", "yuv420p",
             str(media[name])],
            timeout_s=60,
        )  # fmt: skip

    def clip(name: str, track: str, start: float, end: float, slot: WindowSlot | None) -> VideoClip:
        return VideoClip(
            clip_id=name,
            track_id=track,
            artifact=_ref(name, "video/mp4"),
            source_in_s=0,
            source_out_s=end - start,
            timeline_start_s=start,
            window=slot,
            visual_intent={"beat_id": "b1", "provider_clip_id": name},
        )

    timeline = Timeline(
        timeline_id="tl", job_id="job", tenant_id="t1", width=640, height=360, duration_s=6,
        tracks=({"track_id": "V1", "kind": "video"}, {"track_id": "W1", "kind": "video"}),  # type: ignore[arg-type]
        video_clips=(
            clip("red", "V1", 0, 2, None),
            clip("green", "V1", 2, 6, WindowSlot(group="g", index=0, count=2)),
            clip("blue", "W1", 4, 6, WindowSlot(group="g", index=1, count=2)),
        ),
    )  # fmt: skip
    out = tmp_path / "out.mp4"
    execute_plan(build_render_plan(timeline, media, out, preset="master"), timeout_s=120)
    raw = tmp_path / "f.raw"
    run_ffmpeg(
        ["-ss", "5.5", "-i", str(out), "-frames:v", "1", "-vf", "scale=8:1:flags=area",
         "-pix_fmt", "rgb24", "-f", "rawvideo", str(raw)],
        timeout_s=60,
    )  # fmt: skip
    pixels = raw.read_bytes()
    run_ffmpeg(
        ["-ss", "3", "-i", str(out), "-frames:v", "1", "-vf", "scale=8:1:flags=area",
         "-pix_fmt", "rgb24", "-f", "rawvideo", str(raw)],
        timeout_s=60,
    )  # fmt: skip
    alone = raw.read_bytes()
    assert min(alone[1::3]) > 180  # the first clip fills the picture until the second joins
    left, right = pixels[2 * 3 : 2 * 3 + 3], pixels[5 * 3 : 5 * 3 + 3]
    assert left[1] > 180 and right[1] < 90

    changes = measure_rhythm(out, 6.0).changes_s
    assert any(abs(t - 2.0) < 0.1 for t in changes) and any(abs(t - 4.0) < 0.5 for t in changes)

    ctx = MemoryContext()
    subject = ctx.write_artifact(out.read_bytes(), media_type="video/mp4")
    tl_ref = ctx.write_artifact(json.dumps(timeline.model_dump(mode="json")).encode())
    qc = FFMpegTechnicalQC(ctx).execute(  # type: ignore[arg-type]
        QCRequest(
            tenant_id="t1",
            job_id="job",
            capability=Capability.TECHNICAL_QC,
            subject_ref=subject,
            timeline_ref=tl_ref,
        )
    )
    found = {c["check"]: c["passed"] for c in qc["checks"]}
    assert found["opening_change"] and found["longest_unchanged"]
    assert {"first_change_s", "pace_range"} <= {m["code"] for m in qc["metrics"]}
