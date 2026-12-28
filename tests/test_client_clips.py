"""A client's own clip may be any length; everything around it is judged as strictly as ever."""

from __future__ import annotations

import json
import random
from itertools import pairwise
from pathlib import Path
from typing import Any

import pytest

from test_every_style_passes_its_own_check import STYLES, _narration, _scenes
from test_pipeline_uses_new_editing import Bench, _insert
from test_recipes_and_rhythm import MemoryContext, _ref
from vp.adapters.builtins.render_adapters import FFMpegTechnicalQC
from vp.client_clips import joined, planned_spans, timeline_spans
from vp.contracts.base import Capability
from vp.contracts.capabilities import QCRequest
from vp.domain.timeline import (
    InsertTreatment,
    PinnedInsert,
    TimecodeAnchor,
    Timeline,
    VideoClip,
)
from vp.media.ffmpeg import run_ffmpeg
from vp.media.renderer import build_render_plan, execute_plan
from vp.media.rhythm import opening_likeness, rhythm_checks, timeline_rhythm, without_client
from vp.profiles import load_style_profile
from vp.profiles.style_profile import StyleProfile
from vp.recipes import planned_rhythm
from vp.visual_story import fitted_beat_count, story_plan


def _client(name: str, start_s: float, length_s: float, placement: str = "full_frame") -> Any:
    return {
        "insert_id": name,
        "anchor": {"kind": "timecode", "t_s": start_s, "narration_frozen": True},
        "media": {"artifact_id": name, "media_type": "video/mp4"},
        "treatment": {"trim_in_s": 0.0, "trim_out_s": length_s, "placement": placement},
    }


def _failed(changes: list[float], duration_s: float, client: list[tuple[float, float]]) -> set[str]:
    return {n for n, ok, _ in rhythm_checks(without_client(changes, duration_s, client)) if not ok}


# --- the planner cuts around the clips, in every style ---------------------------------

CASES: dict[str, Any] = {
    **{f"{n}s at the start": lambda total, n=n: [(0.0, n)] for n in (3, 6, 10, 20)},
    **{f"{n}s in the middle": lambda total, n=n: [(17.3, n)] for n in (3, 6, 10, 20)},
    **{f"{n}s at the very end": lambda total, n=n: [(total - n, n)] for n in (3, 6, 10, 20)},
    "two apart": lambda total: [(8.0, 7.0), (30.0, 9.0)],
    "two directly after each other": lambda total: [(20.0, 6.0), (26.0, 9.0)],
    "more than half": lambda total: [(5.0, 15.0), (25.0, 20.0)],
}


@pytest.mark.parametrize("case", CASES)
@pytest.mark.parametrize("path", STYLES, ids=lambda p: p.stem)
def test_no_client_clip_makes_our_own_plan_fail(path: Path, case: str) -> None:
    pacing = load_style_profile(path).pacing.model_dump()
    for seed in range(2):
        rng = random.Random(f"{case}{seed}")
        total = round(60 * rng.uniform(0.9, 1.1), 3)
        words = _narration(total, rng)
        beats = fitted_beat_count(60, pacing, 5)
        assert beats
        inserts = [_client(f"c{i}", at, n) for i, (at, n) in enumerate(CASES[case](total))]
        plan = story_plan(
            _scenes(beats, words),
            {
                "total_duration_s": total,
                "pacing": pacing,
                "word_timings": words,
                "owner_inserts": inserts,
            },
        )
        rhythm = planned_rhythm(plan, total, planned_spans(plan, inserts, {}))
        assert [why for _, ok, why in rhythm_checks(rhythm) if not ok] == []


# --- what is left out, and what is not ---------------------------------------------------


def test_a_picture_of_ours_that_stays_nine_seconds_is_still_stopped() -> None:
    client = [(10.0, 30.0)]
    good = [2.0, 5.0, 7.5, 10.0, 30.0, 33.0, 38.0, 41.0]
    assert _failed(good, 45.0, client) == set()
    after = [2.0, 5.0, 7.5, 10.0, 30.0, 39.0, 41.0]
    assert _failed(after, 45.0, client) == {"longest_unchanged"}
    before = [0.9, 10.0, 30.0, 33.0, 38.0, 41.0]
    assert _failed(before, 45.0, client) == {"longest_unchanged"}


def test_after_a_clip_at_the_start_our_own_opening_must_still_be_quick() -> None:
    assert _failed([10.0, 13.0, 18.0], 22.0, [(0.0, 10.0)]) == set()
    assert _failed([10.0, 14.0, 18.0], 22.0, [(0.0, 10.0)]) == {"opening_change"}


def test_changes_inside_the_clip_do_not_help_our_pace() -> None:
    even = [3.0 * n for n in range(1, 14)]
    inside = [21.0 + n for n in range(1, 9)]
    assert "pace_changes" in _failed([*even, *inside], 42.0, [(21.0, 30.0)])


def test_clips_that_touch_are_one_and_a_video_of_client_clips_only_passes() -> None:
    assert joined([(26.0, 35.0), (20.0, 26.0), (40.0, 41.0)]) == ((20.0, 35.0), (40.0, 41.0))
    assert _failed([12.0], 30.0, [(0.0, 12.0), (12.0, 30.0)]) == set()


def test_a_small_window_and_our_own_footage_are_never_left_out() -> None:
    plan = [{"scene_id": "s", "timeline_start_s": 0.0}]
    assert planned_spans(plan, [_client("c", 5.0, 9.0, "pip")], {}) == ()
    ours = {"timeline_start_s": 5.0, "source_in_s": 0.0, "source_out_s": 9.0}
    pretending = {**ours, "is_pinned_insert": True, "insert_id": "not a client's"}
    assert timeline_spans({"video_clips": [ours, pretending], "pinned_inserts": []}) == ()


def test_the_same_client_intro_does_not_make_two_videos_alike() -> None:
    def video(starts: list[float]) -> dict[str, Any]:
        intro = {"timeline_start_s": 0.0, "source_in_s": 0.0, "source_out_s": 12.0}
        clips = [{"timeline_start_s": t} for t in (0.0, 2.0, 4.5, 7.0, 9.0, 12.0, *starts)]
        return {
            "duration_s": 40.0,
            "video_clips": [*clips, {**intro, "is_pinned_insert": True, "insert_id": "intro"}],
            "pinned_inserts": [{"insert_id": "intro", "treatment": {}}],
        }

    one = timeline_rhythm(video([14.0, 18.0, 20.0, 25.0, 31.0])).changes_s
    other = timeline_rhythm(video([15.0, 16.5, 22.0, 28.0, 30.0])).changes_s
    assert one == (2.0, 6.0, 8.0, 13.0, 19.0)  # our own part, without the intro's 12 s
    assert opening_likeness(one, other) < 0.5


def test_the_planner_gets_the_real_length_of_a_clip_without_an_end(tmp_path: Path) -> None:
    bench = Bench(tmp_path)
    path = tmp_path / "client.mp4"
    run_ffmpeg(["-f", "lavfi", "-i", "testsrc2=size=160x90:rate=25:duration=1.4", str(path)])
    insert = _insert(bench, path.read_bytes())
    bench.build(StyleProfile(name="s"), inserts=[insert])
    meta = bench.requests["edit_planning"].params["insert_meta"]
    assert meta[insert["media"]["artifact_id"]]["duration_s"] == pytest.approx(1.4, abs=0.05)


# --- the finished film ----------------------------------------------------------------------


@pytest.fixture(scope="module")
def film(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Timeline]:
    """Ours for 2 + 2 s, the client's green clip for 10 s over three of our cuts, ours again."""
    folder = tmp_path_factory.mktemp("client")
    media = {}
    for name, colour in (("red", "0xCC2020"), ("blue", "0x2020CC"), ("client", "0x20C040")):
        media[name] = folder / f"{name}.mp4"
        source = f"color={colour}:s=320x180:r=30:d=12"
        run_ffmpeg(["-f", "lavfi", "-i", source, "-pix_fmt", "yuv420p", str(media[name])])
    cuts = [0.0, 2.0, 5.0, 8.0, 11.0, 16.0, 18.0]
    clips = [
        VideoClip(
            clip_id=f"c{i}", track_id="V1", artifact=_ref(("red", "blue")[i % 2], "video/mp4"),
            source_in_s=0, source_out_s=end - start, timeline_start_s=start,
            visual_intent={"beat_id": "b", "provider_clip_id": str(i)},
        )
        for i, (start, end) in enumerate(pairwise(cuts))
    ]  # fmt: skip
    client = VideoClip(
        clip_id="ins_client", track_id="V2", artifact=_ref("client", "video/mp4"), source_in_s=0,
        source_out_s=10.0, timeline_start_s=4.0, is_pinned_insert=True, insert_id="client",
    )  # fmt: skip
    timeline = Timeline(
        timeline_id="tl", job_id="job", tenant_id="t1", width=320, height=180, duration_s=18,
        aspect_ratio="16:9",
        tracks=({"track_id": "V1", "kind": "video"}, {"track_id": "V2", "kind": "video"}),  # type: ignore[arg-type]
        video_clips=(*clips, client),
        pinned_inserts=(
            PinnedInsert(
                insert_id="client", media=client.artifact, treatment=InsertTreatment(),
                anchor=TimecodeAnchor(t_s=4.0, narration_frozen=True), realized_clip_id="ins_client",
            ),
        ),
    )  # fmt: skip
    out = folder / "out.mp4"
    execute_plan(build_render_plan(timeline, media, out, preset="master"), timeout_s=120)
    return out, timeline


def test_our_cuts_never_cover_the_clients_clip(film: tuple[Path, Timeline], tmp_path: Path) -> None:
    raw = tmp_path / "f.raw"
    run_ffmpeg(
        ["-i", str(film[0]), "-vf", "fps=2,scale=1:1:flags=area", "-pix_fmt", "rgb24",
         "-f", "rawvideo", str(raw)]
    )  # fmt: skip
    pixels = raw.read_bytes()
    green = [
        n / 2 for n in range(len(pixels) // 3) if pixels[3 * n + 1] > max(pixels[3 * n], pixels[3 * n + 2])
    ]  # fmt: skip
    assert green[0] == pytest.approx(4.0, abs=0.5) and green[-1] == pytest.approx(13.5, abs=0.5)
    assert len(green) == pytest.approx(20, abs=1)  # ten seconds without a gap


def test_the_finished_file_passes_and_a_large_share_is_noted(film: tuple[Path, Timeline]) -> None:
    out, timeline = film
    ctx = MemoryContext()
    subject = ctx.write_artifact(out.read_bytes(), media_type="video/mp4")
    stored = ctx.write_artifact(json.dumps(timeline.model_dump(mode="json")).encode())
    qc = FFMpegTechnicalQC(ctx).execute(  # type: ignore[arg-type]
        QCRequest(
            tenant_id="t1", job_id="job", capability=Capability.TECHNICAL_QC,
            subject_ref=subject, timeline_ref=stored,
        )
    )  # fmt: skip
    checks = {c["check"]: c for c in qc["checks"]}
    assert checks["opening_change"]["passed"] and checks["longest_unchanged"]["passed"]
    assert checks["client_clips"]["passed"] and checks["client_clips"]["warning"]
    assert "10 of 18s" in checks["client_clips"]["message"]
